"""
Daily Chicago-area Data Entry Job Scanner
==========================================
Pulls entry-level data entry job listings from legitimate sources:
  - Adzuna API (free tier - requires signup)
  - Jooble API (free - requires signup)
  - RemoteOK API (free, keyless)
  - Direct employer ATS feeds (Greenhouse/Lever/Workday - keyless)
  - USAJobs.gov API (free, official U.S. federal job board - requires signup)

Deduplicates against previously-seen jobs, writes an HTML + CSV report to
output/, and optionally emails a digest of new listings.

Run manually:   python main.py
Schedule daily: see schedule_task.ps1
"""
import csv
import json
import os
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

# Safety net: per-request `timeout=` kwargs (used throughout sources/)
# don't cover a stalled DNS lookup on some networks, which can hang a
# socket indefinitely with no way to interrupt it. A process-wide default
# socket timeout guarantees every network op (including DNS) eventually
# raises instead of hanging the whole daily run forever.
socket.setdefaulttimeout(20)

sys.path.insert(0, str(Path(__file__).parent))

from filters import normalize_key, is_hybrid_chicago, is_midwest_remote
from sources import adzuna, direct_employers, jobicy, jooble, remoteok, usajobs
from emailer import send_digest
from legitimacy import split_by_legitimacy
from quick_links import get_quick_links, get_direct_ats_links

BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "output"
LOG_DIR = BASE_DIR / "logs"
SEEN_FILE = BASE_DIR / "seen_jobs.json"
DOCS_DIR = BASE_DIR / "docs"

SOURCES = [adzuna, direct_employers, jobicy, jooble, remoteok, usajobs]


def load_seen():
    if SEEN_FILE.exists():
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()


def save_seen(seen_keys):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(seen_keys), f, indent=2)


def collect_jobs():
    all_jobs = []
    for module in SOURCES:
        name = module.__name__.rsplit(".", 1)[-1]
        try:
            jobs = module.fetch()
            print(f"[{name}] found {len(jobs)} matching job(s)")
            all_jobs.extend(jobs)
        except Exception as e:
            print(f"[{name}] ERROR: {e}")
    return all_jobs


def dedupe(jobs):
    seen_in_batch = set()
    unique = []
    for job in jobs:
        key = normalize_key(job["title"], job["company"])
        if key in seen_in_batch:
            continue
        seen_in_batch.add(key)
        unique.append(job)
    return unique


def sort_by_focus(jobs):
    """Primary sort: hybrid jobs physically based in Chicago surface first
    (the user's main focus), then genuinely Midwest-tied remote jobs, then
    jobs requiring less experience (early-career friendly), then postings
    with real career-growth/skillset-building signals (mentorship,
    training programs, path to promotion), then by tool-exposure value
    (SQL > Python > etc)."""
    from filters import TOOL_KEYWORDS_ORDERED, is_hybrid_chicago, is_midwest_remote
    tool_priority = {name: i for i, (name, _) in enumerate(TOOL_KEYWORDS_ORDERED)}

    def score(job):
        location = job.get("location", "")
        work_mode = job.get("work_mode", "Unknown")
        hybrid_chicago = is_hybrid_chicago(location, work_mode)
        midwest_remote = is_midwest_remote(location, work_mode)
        if hybrid_chicago:
            loc_rank = 0
        elif midwest_remote:
            loc_rank = 1
        else:
            loc_rank = 2
        exp_rank = job.get("experience_score", 1)
        growth_rank = job.get("growth_score", 1)
        tools = job.get("tools", [])
        tool_rank = min((tool_priority.get(t, 99) for t in tools), default=99)
        return (loc_rank, exp_rank, growth_rank, tool_rank, -len(tools))

    return sorted(jobs, key=score)


def write_csv(jobs, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["title", "company", "location", "work_mode", "source", "posted", "tools", "salary", "url"])
        writer.writeheader()
        for job in jobs:
            row = {k: job.get(k, "") for k in writer.fieldnames}
            row["tools"] = ", ".join(job.get("tools", []))
            writer.writerow(row)


def write_html(jobs, path, title, show_flags=False, quick_links=None, ats_links=None):
    from filters import is_hybrid_chicago, is_midwest_remote

    def row(j):
        status_cell = ""
        if show_flags:
            if j.get("legit_status") == "Flagged":
                reasons = "; ".join(j.get("legit_flags", []))
                status_cell = f'<td style="color:#b00"><b>Flagged</b><br><small>{reasons}</small></td>'
            else:
                status_cell = '<td style="color:#070">OK</td>'
        tools = j.get("tools", [])
        tools_cell = (
            f'<td style="color:#070"><b>{", ".join(tools)}</b></td>' if tools
            else '<td style="color:#999">-</td>'
        )
        location = j.get("location", "")
        work_mode = j.get("work_mode", "Unknown")
        hybrid_chicago = is_hybrid_chicago(location, work_mode)
        midwest_remote = is_midwest_remote(location, work_mode)
        salary_cell = (
            f'<td style="color:#070"><b>{j["salary"]}</b></td>' if j.get("salary")
            else '<td style="color:#999">-</td>'
        )
        if hybrid_chicago:
            mode_cell = f'<td style="color:#070"><b>{work_mode} \u2605</b></td>'
            row_style = ' style="background:#eaffea"'
        elif midwest_remote:
            mode_cell = f'<td style="color:#036"><b>{work_mode} (Midwest)</b></td>'
            row_style = ' style="background:#e8f2ff"'
        else:
            mode_cell = f'<td>{work_mode}</td>'
            row_style = ""
        return f"""<tr{row_style}>
            <td>{j['title']}</td>
            <td>{j['company']}</td>
            <td>{j['location']}</td>
            {mode_cell}
            <td>{j['source']}</td>
            <td>{j.get('posted', '')}</td>
            {tools_cell}
            {salary_cell}
            <td><a href="{j['url']}" target="_blank">View</a></td>
            {status_cell}
        </tr>"""

    rows = "\n".join(row(j) for j in jobs)
    status_header = "<th>Legitimacy</th>" if show_flags else ""

    ats_html = ""
    if ats_links:
        items = "\n".join(f'<li><a href="{l["url"]}" target="_blank">{l["label"]}</a></li>' for l in ats_links)
        ats_html = f"""<h3 style="color:#070">Direct Employer Applications (no paywall, ever)</h3>
<p><small>These search a company's own hiring system (Workday, Greenhouse, Lever,
iCIMS, etc.). You apply directly on the employer's site - no 3rd-party account,
no "unlock" fee, no aggregator middleman. Start here first.</small></p>
<ul>{items}</ul>"""

    links_html = ""
    if quick_links:
        items = "\n".join(f'<li><a href="{l["url"]}" target="_blank">{l["label"]}</a></li>' for l in quick_links)
        links_html = f"""<h3>Secondary Search Links (use with caution)</h3>
<p><small>Indeed, LinkedIn, and Craigslist postings are sometimes cross-posted
to small job boards that demand a free account, or rarely a paid "unlock" page.
<b>No legitimate employer ever charges you to apply</b> - if an apply flow asks
for payment or a paid subscription, close the tab and skip that listing.</small></p>
<ul>{items}</ul>"""

    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{title}</title>
<style>
body {{ font-family: Arial, sans-serif; margin: 2em; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #ccc; padding: 8px; text-align: left; vertical-align: top; }}
th {{ background: #2c3e50; color: white; }}
tr:nth-child(even) {{ background: #f7f7f7; }}
</style></head>
<body>
<h2>{title}</h2>
<p>Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
<p>{len(jobs)} job(s). <span style="background:#eaffea;padding:2px 6px">&#9733; Hybrid + Chicago-based (focus match)</span> <span style="background:#e8f2ff;padding:2px 6px">Remote (Midwest) - genuinely Midwest-tied remote role</span></p>
{ats_html}
{links_html}
<table>
<tr><th>Title</th><th>Company</th><th>Location</th><th>Work Mode</th><th>Source</th><th>Posted</th><th>Tools (SQL/Python/etc)</th><th>Salary (if stated, $50k+ min enforced)</th><th>Link</th>{status_header}</tr>
{rows}
</table>
</body></html>"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)


def write_pwa_json(jobs, new_keys, path):
    """Writes docs/jobs.json - the data file the phone PWA (docs/index.html)
    fetches. Keeping this separate from the HTML/CSV reports so the mobile
    app has a small, purpose-built payload instead of parsing HTML."""
    payload_jobs = []
    for job in jobs:
        location = job.get("location", "")
        work_mode = job.get("work_mode", "Unknown")
        if is_hybrid_chicago(location, work_mode):
            focus = "hybrid_chicago"
        elif is_midwest_remote(location, work_mode):
            focus = "remote_midwest"
        elif work_mode == "Remote":
            focus = "remote_us"
        else:
            focus = "other"
        key = normalize_key(job["title"], job["company"])
        payload_jobs.append({
            "title": job.get("title", ""),
            "company": job.get("company", ""),
            "location": location,
            "work_mode": work_mode,
            "source": job.get("source", ""),
            "posted": job.get("posted", ""),
            "tools": job.get("tools", []),
            "url": job.get("url", ""),
            "salary": job.get("salary", ""),
            "focus": focus,
            "is_new": key in new_keys,
            "has_growth_signal": job.get("growth_score", 1) == 0,
        })

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(payload_jobs),
        "jobs": payload_jobs,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)


def publish_to_github(commit_message):
    """Commits docs/jobs.json (the phone app's data) and pushes it so the
    GitHub Pages-hosted PWA picks up today's jobs. Best-effort: a failure
    here (e.g. no network, no git remote configured) is logged but never
    aborts the scan - the email digest and local reports still succeed."""
    try:
        subprocess.run(["git", "add", "docs"], cwd=BASE_DIR, check=True, capture_output=True)
        result = subprocess.run(
            ["git", "commit", "-m", commit_message], cwd=BASE_DIR, capture_output=True, text=True
        )
        if result.returncode != 0 and "nothing to commit" not in (result.stdout + result.stderr).lower():
            print(f"[publish] git commit warning: {result.stdout}{result.stderr}")
            return
        push = subprocess.run(["git", "push"], cwd=BASE_DIR, capture_output=True, text=True)
        if push.returncode != 0:
            print(f"[publish] git push failed: {push.stdout}{push.stderr}")
        else:
            print("[publish] Pushed today's jobs.json to GitHub Pages.")
    except Exception as e:
        print(f"[publish] ERROR: {e}")


def main():
    load_dotenv(BASE_DIR / ".env")
    OUTPUT_DIR.mkdir(exist_ok=True)
    LOG_DIR.mkdir(exist_ok=True)

    print(f"=== Job scan started {datetime.now()} ===")

    all_jobs = dedupe(collect_jobs())
    clean_jobs, flagged_jobs = split_by_legitimacy(all_jobs)
    if flagged_jobs:
        print(f"Legitimacy check: {len(flagged_jobs)} posting(s) flagged and excluded from main report")

    clean_jobs = sort_by_focus(clean_jobs)
    seen = load_seen()

    new_jobs = []
    all_keys = set()
    for job in clean_jobs:
        key = normalize_key(job["title"], job["company"])
        all_keys.add(key)
        if key not in seen:
            new_jobs.append(job)
    new_jobs = sort_by_focus(new_jobs)

    date_str = datetime.now().strftime("%Y-%m-%d")
    full_csv = OUTPUT_DIR / f"jobs_{date_str}.csv"
    full_html = OUTPUT_DIR / f"jobs_{date_str}.html"
    latest_html = OUTPUT_DIR / "latest.html"
    flagged_html = OUTPUT_DIR / f"flagged_{date_str}.html"

    quick_links = get_quick_links()
    ats_links = get_direct_ats_links()

    write_csv(clean_jobs, full_csv)
    write_html(clean_jobs, full_html, "Chicago Entry-Level Jobs - Full List", quick_links=quick_links, ats_links=ats_links)
    write_html(clean_jobs, latest_html, "Chicago Entry-Level Jobs - Full List", quick_links=quick_links, ats_links=ats_links)

    if flagged_jobs:
        write_html(flagged_jobs, flagged_html, "Excluded - Flagged for Possible Scam Signals", show_flags=True)

    print(f"Legitimate matching jobs: {len(clean_jobs)} | New since last run: {len(new_jobs)}")

    if new_jobs:
        new_html = OUTPUT_DIR / f"new_jobs_{date_str}.html"
        write_html(new_jobs, new_html, "New Chicago Entry-Level Jobs Today", quick_links=quick_links, ats_links=ats_links)
        send_digest(new_jobs, new_html)
    else:
        print("No new jobs since last run - skipping email.")

    save_seen(seen | all_keys)

    new_keys = {normalize_key(job["title"], job["company"]) for job in new_jobs}
    write_pwa_json(clean_jobs, new_keys, DOCS_DIR / "jobs.json")
    publish_to_github(f"Daily job update {date_str}: {len(clean_jobs)} jobs ({len(new_jobs)} new)")

    with open(LOG_DIR / "run_history.log", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now()} | total={len(clean_jobs)} new={len(new_jobs)} flagged={len(flagged_jobs)}\n")

    print(f"=== Job scan finished. Report: {full_html} ===")


if __name__ == "__main__":
    main()
