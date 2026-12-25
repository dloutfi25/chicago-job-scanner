"""Adzuna job search API (free tier). Sign up: https://developer.adzuna.com/"""
import os
import time
import requests
from filters import passes_filters, detect_tools, detect_work_mode, experience_score, growth_signal_score

BASE_URL = "https://api.adzuna.com/v1/api/jobs/us/search/1"
REQUEST_DELAY_SECONDS = 0.4
MAX_RETRIES = 3

SEARCH_QUERIES = [
    "data entry",
    "logistics coordinator", "supply chain clerk", "warehouse inventory clerk",
    "supply chain analyst", "logistics analyst", "procurement analyst",
    "data analyst", "entry level sql", "entry level python developer",
    "business intelligence analyst", "reporting analyst",
    "business analyst", "research analyst",
    "accounts payable clerk", "accounts receivable clerk", "financial analyst",
    "banking operations entry level", "credit analyst",
    "auditor", "payroll clerk", "underwriter",
    "financial operations analyst", "treasury analyst",
    "compliance analyst",
    "operations coordinator", "operations associate",
    "operations analyst", "business operations analyst",
    "hr coordinator entry level", "project coordinator entry level",
    "it support specialist entry level", "junior qa tester",
    "sales development representative", "business development representative",
    "inside sales representative", "account executive", "account manager",
    "sales associate", "customer success associate",
    "medical sales representative", "entry level medical sales",
    "medical device sales representative", "healthcare sales representative",
    # Explicit "hybrid" queries across the same role families, so postings
    # that spell out a hybrid arrangement (the user's top-priority Chicago
    # focus) surface even when they'd otherwise rank low among a bare-title
    # search's results. Adzuna AND-matches all query words, so these pull a
    # distinct, narrower slice of genuinely hybrid-labeled postings.
    "hybrid data entry", "hybrid data analyst", "hybrid business analyst",
    "hybrid operations coordinator", "hybrid operations analyst",
    "hybrid project coordinator", "hybrid hr coordinator",
    "hybrid accounts payable clerk", "hybrid financial analyst",
    "hybrid customer success associate", "hybrid account executive",
    "hybrid sales development representative", "hybrid medical sales representative",
]

# Same role categories, searched nationwide (no "where"/"distance") and
# biased toward remote postings - results are still screened by
# passes_filters() in filters.py, which accepts any remote posting that
# isn't explicitly offshore/outside the US (is_us_remote()), not just
# Chicago/Midwest-tied ones, per the user's request to broaden beyond data
# entry and beyond the Midwest for remote-eligible roles. Bare job-family
# terms (e.g. "financial analyst" instead of "entry level financial
# analyst") are used here too - Adzuna's search matches all words in the
# query, so adding "entry level"/"junior" qualifiers sharply cuts raw
# result volume; the actual seniority screening happens downstream in
# filters.is_entry_level().
REMOTE_SEARCH_QUERIES = [
    "remote data entry",
    "remote logistics coordinator", "remote supply chain analyst",
    "remote logistics analyst", "remote procurement analyst",
    "remote data analyst", "remote entry level sql", "remote entry level python developer",
    "remote business intelligence analyst", "remote reporting analyst",
    "remote business analyst", "remote research analyst",
    "remote accounts payable clerk", "remote financial analyst",
    "remote credit analyst",
    "remote financial operations analyst", "remote treasury analyst",
    "remote compliance analyst", "remote underwriter",
    "remote operations coordinator", "remote operations analyst",
    "remote business operations analyst",
    "remote hr coordinator entry level", "remote project coordinator entry level",
    "remote junior qa tester", "remote help desk technician entry level",
    "remote it support specialist entry level",
    "remote sales development representative", "remote business development representative",
    "remote inside sales representative", "remote account executive",
    "remote account manager", "remote customer success associate",
    "remote medical sales representative", "remote entry level medical sales",
]


def _process_results(data, seen_urls):
    jobs = []
    for job in data.get("results", []):
        title = job.get("title", "")
        description = job.get("description", "")
        location = job.get("location", {}).get("display_name", "Chicago, IL")
        company = job.get("company", {}).get("display_name", "Unknown")
        url = job.get("redirect_url", "")

        if url in seen_urls:
            continue
        # Adzuna's API returns salary_min/salary_max already annualized
        # when present (not hourly/weekly) - pass them through directly so
        # passes_filters() can enforce the $50k+ floor exactly instead of
        # falling back to regex-parsing the description text.
        salary_min = job.get("salary_min")
        salary_max = job.get("salary_max")
        if not passes_filters(title, location, description, company=company,
                               salary_min=salary_min, salary_max=salary_max):
            continue

        seen_urls.add(url)
        salary_text = ""
        if salary_min and salary_max and salary_min != salary_max:
            salary_text = f"${int(salary_min):,} - ${int(salary_max):,}/yr"
        elif salary_min or salary_max:
            salary_text = f"${int(salary_min or salary_max):,}/yr"
        jobs.append({
            "title": title,
            "company": company,
            "location": location,
            "url": url,
            "source": "Adzuna",
            "posted": job.get("created", ""),
            "tools": detect_tools(title, description),
            "work_mode": detect_work_mode(title, location, description),
            "experience_score": experience_score(title, description),
            "growth_score": growth_signal_score(title, description),
            "salary": salary_text,
        })
    return jobs


def _get_with_retry(params):
    """Adzuna occasionally returns 503 under moderate query volume; a short
    pause + retry resolves this without needing to cut back the query list."""
    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            resp = requests.get(BASE_URL, params=params, timeout=20)
            if resp.status_code == 503:
                time.sleep(1.5 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            last_error = e
            time.sleep(1.5 * (attempt + 1))
    if last_error:
        raise last_error
    return {}


def fetch():
    app_id = os.getenv("ADZUNA_APP_ID", "").strip()
    app_key = os.getenv("ADZUNA_APP_KEY", "").strip()
    if not app_id or not app_key:
        return []

    results = []
    seen_urls = set()

    for query in SEARCH_QUERIES:
        params = {
            "app_id": app_id,
            "app_key": app_key,
            "results_per_page": 50,
            "what": query,
            "where": "Chicago, IL",
            "distance": 30,
            "content-type": "application/json",
        }
        try:
            data = _get_with_retry(params)
        except requests.RequestException as e:
            print(f"[adzuna] request failed for '{query}': {e}")
            continue
        results.extend(_process_results(data, seen_urls))
        time.sleep(REQUEST_DELAY_SECONDS)

    for query in REMOTE_SEARCH_QUERIES:
        params = {
            "app_id": app_id,
            "app_key": app_key,
            "results_per_page": 50,
            "what": query,
            "content-type": "application/json",
        }
        try:
            data = _get_with_retry(params)
        except requests.RequestException as e:
            print(f"[adzuna] request failed for '{query}' (remote/midwest): {e}")
            continue
        results.extend(_process_results(data, seen_urls))
        time.sleep(REQUEST_DELAY_SECONDS)

    return results
