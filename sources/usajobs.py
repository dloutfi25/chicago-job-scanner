"""USAJobs.gov API (free, official U.S. federal government job board).
Sign up: https://developer.usajobs.gov/apirequest/ - just an email address,
key is issued instantly, no approval wait. This is the single most
"legitimate" possible source: every posting is a real federal government
job opportunity (IRS, SSA, VA, GSA, DOL, etc. all post openings here,
including clerical/data-entry/administrative entry-level roles at their
Chicago-area regional offices), so there is zero risk of a scam/MLM/lead-
gen posting slipping through this source the way it occasionally can with
broader commercial aggregators."""
import os

import requests
from filters import passes_filters, detect_tools, detect_work_mode, experience_score, growth_signal_score

BASE_URL = "https://data.usajobs.gov/api/search"

# Same role-family search terms used against the other aggregators,
# trimmed to ones that realistically map to federal job titles/series
# (e.g. federal postings use "Data Entry", "Clerk", "Analyst", "Support
# Specialist" far more than private-sector titles like "coordinator").
SEARCH_QUERIES = [
    "data entry",
    "data entry clerk",
    "administrative assistant",
    "office automation clerk",
    "records clerk",
    "program support assistant",
    "data analyst",
    "financial analyst",
    "accounts payable",
    "payroll technician",
    "logistics management specialist",
    "supply technician",
    "customer service representative",
    "it support specialist",
]


def _process_results(data, seen_ids):
    jobs = []
    for item in data.get("SearchResult", {}).get("SearchResultItems", []):
        descriptor = item.get("MatchedObjectDescriptor", {})
        job_id = item.get("MatchedObjectId", "")
        title = descriptor.get("PositionTitle", "")
        url_ = descriptor.get("PositionURI", "")
        organization = descriptor.get("OrganizationName", "") or descriptor.get("DepartmentName", "")
        locations = descriptor.get("PositionLocationDisplay", "") or ", ".join(
            loc.get("LocationName", "") for loc in descriptor.get("PositionLocation", [])
        )
        summary = descriptor.get("UserArea", {}).get("Details", {}).get("JobSummary", "") or descriptor.get("QualificationSummary", "")

        if job_id in seen_ids:
            continue
        if not passes_filters(title, locations, summary, company=organization):
            continue

        seen_ids.add(job_id)
        jobs.append({
            "title": title,
            "company": organization or "U.S. Federal Government",
            "location": locations or "Chicago, IL",
            "url": url_,
            "source": "USAJobs.gov",
            "posted": descriptor.get("PublicationStartDate", ""),
            "tools": detect_tools(title, summary),
            "work_mode": detect_work_mode(title, locations, summary),
            "experience_score": experience_score(title, summary),
            "growth_score": growth_signal_score(title, summary),
        })
    return jobs


def fetch():
    api_key = os.getenv("USAJOBS_API_KEY", "").strip()
    user_agent = os.getenv("USAJOBS_EMAIL", "").strip()
    if not api_key or not user_agent:
        return []

    headers = {
        "Host": "data.usajobs.gov",
        "User-Agent": user_agent,
        "Authorization-Key": api_key,
    }

    results = []
    seen_ids = set()
    for keywords in SEARCH_QUERIES:
        params = {
            "Keyword": keywords,
            "LocationName": "Chicago, Illinois",
            "Radius": "50",
            "ResultsPerPage": "50",
            "WhoMayApply": "public",
        }
        try:
            resp = requests.get(BASE_URL, headers=headers, params=params, timeout=20)
            if resp.status_code != 200:
                print(f"[usajobs] '{keywords}' failed: HTTP {resp.status_code}")
                continue
            data = resp.json()
        except (requests.RequestException, ValueError) as e:
            print(f"[usajobs] '{keywords}' failed: {e}")
            continue
        results.extend(_process_results(data, seen_ids))

    return results
