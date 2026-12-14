"""Queries employers' own public Applicant Tracking System (ATS) APIs
directly - bypassing aggregators like Adzuna/Jooble entirely. These are
official, public, documented JSON endpoints that companies host themselves
to power their own careers pages (not scraping), so there is no paywall,
no ToS violation, and no 3rd-party lead-gen middleman in the way.

Supported: Greenhouse (boards-api.greenhouse.io) and Lever (api.lever.co).
Add more employers to EMPLOYERS below as you find ones relevant to your
search - any invalid/retired token is skipped silently.
"""
import requests
from filters import passes_filters, detect_tools, detect_work_mode, experience_score, growth_signal_score

HEADERS = {"User-Agent": "Mozilla/5.0 (data-entry-job-scanner; contact: local use only)"}

# Chicago-area (or Chicago-office) employers known to publish a public
# Greenhouse or Lever board. Expand this list over time - each entry is
# validated at request time, so a stale/wrong token just yields 0 jobs
# rather than breaking the scan.
EMPLOYERS = [
    {"name": "Sprout Social", "ats": "greenhouse", "token": "sproutsocial"},
    {"name": "Relativity", "ats": "greenhouse", "token": "relativity"},
    {"name": "Enova International", "ats": "greenhouse", "token": "enova"},
    {"name": "Chicago Trading Company", "ats": "greenhouse", "token": "chicagotrading"},
    {"name": "project44", "ats": "greenhouse", "token": "project44"},
    {"name": "FourKites", "ats": "greenhouse", "token": "fourkites"},
    {"name": "Arrive Logistics", "ats": "greenhouse", "token": "arrivelogistics"},
    {"name": "Flexport", "ats": "greenhouse", "token": "flexport"},
    {"name": "William Blair", "ats": "greenhouse", "token": "williamblair"},
    # Added for broader source diversity (confirmed live boards with real
    # Chicago and/or genuine US-remote postings, not just HQ-city noise).
    {"name": "Groupon", "ats": "greenhouse", "token": "groupon"},
    {"name": "SpotHero", "ats": "greenhouse", "token": "spothero"},
    {"name": "Cameo", "ats": "greenhouse", "token": "cameo"},
    {"name": "dscout", "ats": "greenhouse", "token": "dscout"},
    {"name": "Jellyvision", "ats": "greenhouse", "token": "jellyvision"},
    {"name": "Instacart", "ats": "greenhouse", "token": "instacart"},
    {"name": "Affirm", "ats": "greenhouse", "token": "affirm"},
    {"name": "Coinbase", "ats": "greenhouse", "token": "coinbase"},
    {"name": "Chime", "ats": "greenhouse", "token": "chime"},
    {"name": "GitLab", "ats": "greenhouse", "token": "gitlab"},
    {"name": "Robinhood", "ats": "greenhouse", "token": "robinhood"},
    {"name": "Samsara", "ats": "greenhouse", "token": "samsara"},
    {"name": "Asana", "ats": "greenhouse", "token": "asana"},
    {"name": "Reddit", "ats": "greenhouse", "token": "reddit"},
]


def fetch_greenhouse(employer):
    token = employer["token"]
    url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return []
        data = resp.json()
    except (requests.RequestException, ValueError):
        return []

    results = []
    for job in data.get("jobs", []):
        title = job.get("title", "")
        location = job.get("location", {}).get("name", "")
        description = job.get("content", "")
        url_ = job.get("absolute_url", "")

        if not passes_filters(title, location, description, location_only=True, company=employer["name"]):
            continue

        results.append({
            "title": title,
            "company": employer["name"],
            "location": location or "Chicago, IL",
            "url": url_,
            "source": f"Direct - {employer['name']} (Greenhouse)",
            "posted": job.get("updated_at", ""),
            "tools": detect_tools(title, description),
            "work_mode": detect_work_mode(title, location, description),
            "experience_score": experience_score(title, description),
            "growth_score": growth_signal_score(title, description),
        })
    return results


def fetch_lever(employer):
    token = employer["token"]
    url = f"https://api.lever.co/v0/postings/{token}?mode=json"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return []
        data = resp.json()
    except (requests.RequestException, ValueError):
        return []

    results = []
    for job in data:
        title = job.get("text", "")
        location = job.get("categories", {}).get("location", "")
        description = job.get("descriptionPlain", "") or job.get("description", "")
        url_ = job.get("hostedUrl", "")

        if not passes_filters(title, location, description, location_only=True, company=employer["name"]):
            continue

        results.append({
            "title": title,
            "company": employer["name"],
            "location": location or "Chicago, IL",
            "url": url_,
            "source": f"Direct - {employer['name']} (Lever)",
            "posted": "",
            "tools": detect_tools(title, description),
            "work_mode": detect_work_mode(title, location, description),
            "experience_score": experience_score(title, description),
            "growth_score": growth_signal_score(title, description),
        })
    return results


def fetch():
    results = []
    for employer in EMPLOYERS:
        try:
            if employer["ats"] == "greenhouse":
                results.extend(fetch_greenhouse(employer))
            elif employer["ats"] == "lever":
                results.extend(fetch_lever(employer))
        except Exception as e:
            print(f"[direct_employers] {employer['name']} failed: {e}")
    return results
