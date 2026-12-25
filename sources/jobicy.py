"""Jobicy (jobicy.com) public remote job feed - a legitimate, documented,
no-signup/no-key REST API (https://jobi.cy/apidocs). Returns listings
published in the last 7 days with server-side filters for geography,
category, and experience level (we ask for entry-level/junior only -
Jobicy's own taxonomy, not a post-hoc guess).

No API key is used here, so `url` always points to the job's own Jobicy
listing page rather than the original employer's ATS - per Jobicy's terms
this is the free/public access tier, and every listing still links through
to the real posting from there. Jobicy's own usage terms ask integrations
to credit Jobicy and keep that link - this project's "source" field and
report links already do both.

Every posting is a remote role by definition, so (like RemoteOK) it's only
kept if passes_filters()'s is_midwest_remote() check finds an explicit
Midwest/Illinois tie in the title/description - Jobicy itself has no
city-level location field, only broad geo regions like "USA"."""
import time

import requests
from filters import passes_filters, detect_tools, detect_work_mode, experience_score, growth_signal_score
from sources.remoteok import _strip_html

API_URL = "https://jobicy.com/api/jobs"
HEADERS = {"User-Agent": "Mozilla/5.0 (data-entry-job-scanner; contact: local use only)"}

# Jobicy's own category taxonomy, narrowed to the office/clerical/
# corporate role families this scanner targets - excludes its many
# software-engineering/design/dev-focused categories.
INDUSTRIES = (
    "admin-support,business,supporting,data-science,accounting-finance,"
    "hr,management,project-management,seller,technical-support"
)
LEVELS = "entry-level,junior"
PAGE_SIZE = 100
MAX_PAGES = 5


def fetch():
    results = []
    cursor = None
    for _ in range(MAX_PAGES):
        params = {
            "count": PAGE_SIZE,
            "geo": "usa",
            "industry": INDUSTRIES,
            "level": LEVELS,
        }
        if cursor:
            params["cursor"] = cursor
        try:
            resp = requests.get(API_URL, headers=HEADERS, params=params, timeout=20)
            if resp.status_code == 429:
                break
            resp.raise_for_status()
            data = resp.json()
        except (requests.RequestException, ValueError) as e:
            print(f"[jobicy] request failed: {e}")
            break

        for job in data.get("jobs", []):
            title = job.get("jobTitle", "")
            company = job.get("companyName", "Unknown")
            raw_location = job.get("jobGeo", "") or "USA"
            location = f"{raw_location} - Remote"
            description = _strip_html(job.get("jobDescription", "") or job.get("jobExcerpt", ""))
            url = job.get("url", "")
            if not url:
                continue

            if not passes_filters(title, location, description, company=company):
                continue

            results.append({
                "title": title,
                "company": company,
                "location": raw_location,
                "url": url,
                "source": "Jobicy",
                "posted": job.get("pubDate", ""),
                "tools": detect_tools(title, description),
                "work_mode": detect_work_mode(title, location, description),
                "experience_score": experience_score(title, description),
                "growth_score": growth_signal_score(title, description),
            })

        cursor = data.get("nextCursor")
        if not cursor or not data.get("hasMore"):
            break
        time.sleep(1)

    return results
