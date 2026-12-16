"""RemoteOK (remoteok.com) public job feed - a well-known, long-running
remote job board. No signup/API key required: this calls the same public
JSON feed (https://remoteok.com/api) that powers the site itself, which it
has offered openly for years for exactly this kind of use.

The feed returns ~100 most-recently-posted remote jobs (not a searchable
corpus), so unlike Adzuna/Jooble/Workday there's no query loop here - one
request per scan is enough, and every posting is screened by the same
passes_filters() pipeline as every other source.
"""
import re

import requests
from filters import passes_filters, detect_tools, detect_work_mode, experience_score, growth_signal_score

API_URL = "https://remoteok.com/api"
HEADERS = {"User-Agent": "Mozilla/5.0 (data-entry-job-scanner; contact: local use only)"}

_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(html):
    return _TAG_RE.sub(" ", html or "")


def fetch():
    try:
        resp = requests.get(API_URL, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as e:
        print(f"[remoteok] request failed: {e}")
        return []

    results = []
    for job in data:
        if not isinstance(job, dict) or not job.get("id"):
            # The feed's first element is a legal/metadata notice, not a
            # job posting - skip anything without a real job id.
            continue

        title = job.get("position", "")
        company = job.get("company", "Unknown")
        raw_location = job.get("location", "") or "Remote"
        # Every RemoteOK listing is remote by definition, but the title/
        # location text often doesn't literally say "remote" - append it so
        # detect_work_mode() (shared with every other source) correctly
        # classifies these as Remote instead of Unknown/On-site.
        location = f"{raw_location} - Remote"
        description = _strip_html(job.get("description", ""))
        url = job.get("apply_url") or job.get("url", "")
        if url and url.startswith("/"):
            url = f"https://remoteok.com{url}"
        if not url:
            continue

        if not passes_filters(title, location, description, company=company):
            continue

        results.append({
            "title": title,
            "company": company,
            "location": raw_location,
            "url": url,
            "source": "RemoteOK",
            "posted": job.get("date", ""),
            "tools": detect_tools(title, description),
            "work_mode": detect_work_mode(title, location, description),
            "experience_score": experience_score(title, description),
            "growth_score": growth_signal_score(title, description),
        })
    return results
