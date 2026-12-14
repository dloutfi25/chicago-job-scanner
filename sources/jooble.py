"""Jooble job search API (free). Sign up: https://jooble.org/api/about"""
import os
import requests
from filters import passes_filters, detect_tools, detect_work_mode, experience_score, growth_signal_score

SEARCH_QUERIES = [
    "data entry entry level",
    "logistics coordinator entry level",
    "supply chain clerk entry level",
    "warehouse inventory clerk entry level",
    "junior data analyst",
    "entry level sql",
    "entry level python developer",
    "junior business intelligence analyst",
    "reporting analyst entry level",
    "accounts payable clerk entry level",
    "accounts receivable clerk entry level",
    "entry level financial analyst",
    "banking operations entry level",
    "credit analyst entry level",
    "entry level auditor",
    "payroll clerk entry level",
    "operations coordinator entry level",
    "operations associate entry level",
    "junior operations analyst",
    "administrative assistant entry level",
    "customer service representative entry level",
    "hr coordinator entry level",
    "marketing coordinator entry level",
    "project coordinator entry level",
    "junior qa tester",
    "it support specialist entry level",
    "medical sales representative entry level",
    "medical device sales representative entry level",
]

# Same role categories searched with no location restriction, biased toward
# remote postings. Results are screened by passes_filters() in filters.py,
# which now accepts any remote posting that isn't explicitly offshore/
# outside the US (is_us_remote()), not just Chicago/Midwest-tied ones, per
# the user's request to broaden beyond data entry and beyond the Midwest.
REMOTE_SEARCH_QUERIES = [
    "remote data entry entry level",
    "remote logistics coordinator entry level",
    "remote supply chain analyst entry level",
    "remote junior data analyst",
    "remote entry level sql",
    "remote entry level python developer",
    "remote junior business intelligence analyst",
    "remote reporting analyst entry level",
    "remote accounts payable clerk entry level",
    "remote entry level financial analyst",
    "remote operations coordinator entry level",
    "remote junior operations analyst",
    "remote administrative assistant entry level",
    "remote virtual assistant",
    "remote customer service representative entry level",
    "remote customer support specialist",
    "remote hr coordinator entry level",
    "remote marketing coordinator entry level",
    "remote project coordinator entry level",
    "remote scheduling coordinator",
    "remote junior qa tester",
    "remote help desk technician entry level",
    "remote it support specialist entry level",
    "remote medical sales representative entry level",
]


def _process_results(data, seen_links):
    jobs = []
    for job in data.get("jobs", []):
        title = job.get("title", "")
        description = job.get("snippet", "")
        location = job.get("location", "Chicago, IL")
        company = job.get("company", "Unknown")
        link = job.get("link", "")

        if link in seen_links:
            continue
        if not passes_filters(title, location, description, company=company):
            continue

        seen_links.add(link)
        jobs.append({
            "title": title,
            "company": company,
            "location": location,
            "url": link,
            "source": "Jooble",
            "posted": job.get("updated", ""),
            "tools": detect_tools(title, description),
            "work_mode": detect_work_mode(title, location, description),
            "experience_score": experience_score(title, description),
            "growth_score": growth_signal_score(title, description),
        })
    return jobs


def fetch():
    api_key = os.getenv("JOOBLE_API_KEY", "").strip()
    if not api_key:
        return []

    url = f"https://jooble.org/api/{api_key}"
    results = []
    seen_links = set()

    for keywords in SEARCH_QUERIES:
        payload = {
            "keywords": keywords,
            "location": "Chicago, IL",
            "radius": "30",
        }
        try:
            resp = requests.post(url, json=payload, timeout=20)
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as e:
            print(f"[jooble] request failed for '{keywords}': {e}")
            continue
        results.extend(_process_results(data, seen_links))

    for keywords in REMOTE_SEARCH_QUERIES:
        payload = {
            "keywords": keywords,
            "location": "",
        }
        try:
            resp = requests.post(url, json=payload, timeout=20)
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as e:
            print(f"[jooble] request failed for '{keywords}' (remote/midwest): {e}")
            continue
        results.extend(_process_results(data, seen_links))

    return results
