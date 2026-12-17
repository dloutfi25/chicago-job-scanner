"""Jooble job search API (free). Sign up: https://jooble.org/api/about"""
import os
import time

import requests
from filters import passes_filters, detect_tools, detect_work_mode, experience_score, growth_signal_score

# Jooble's free-tier key is aggressively rate-limited when ~30-40+ search
# queries fire back-to-back with no pause - this was previously happening
# with zero delay between requests, which made the whole source reliably
# die partway through (0 jobs some days). A short pause plus retry/backoff
# on 429 keeps it from failing out entirely.
REQUEST_DELAY_SECONDS = 1.5
MAX_RETRIES = 3

# If this many queries IN A ROW exhaust all retries still 429'd, the key's
# daily quota is almost certainly exhausted (not a transient blip) - bail
# out of the remaining ~60 queries instead of spending ~4-5 minutes per
# query retrying a dead key for no benefit.
CIRCUIT_BREAKER_THRESHOLD = 5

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


class JoobleRateLimited(Exception):
    """Raised when Jooble keeps returning 429 after all retries - lets
    callers distinguish "still rate-limited/quota exhausted" from a
    transient network error, and crucially makes that failure visible
    instead of silently returning an empty result set."""


def _post_with_retry(url, payload):
    """POSTs to Jooble with retry/backoff on 429 - mirrors the pattern
    already used for Adzuna/Workday so a transient rate-limit doesn't
    silently zero out this entire source for the day. Previously, if
    every retry also came back 429, the loop fell through with no
    exception raised and no log line - the query silently contributed 0
    jobs with no visible sign anything had gone wrong. Now that case
    raises JoobleRateLimited so it's always logged by the caller."""
    last_error = None
    exhausted_rate_limit = False
    for attempt in range(MAX_RETRIES):
        try:
            resp = requests.post(url, json=payload, timeout=20)
            if resp.status_code == 429:
                exhausted_rate_limit = True
                time.sleep(4 * (attempt + 1))
                continue
            exhausted_rate_limit = False
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            last_error = e
            exhausted_rate_limit = False
            time.sleep(2 * (attempt + 1))
    if exhausted_rate_limit:
        raise JoobleRateLimited(f"429 after {MAX_RETRIES} attempts")
    if last_error:
        raise last_error
    return {}


def fetch():
    api_key = os.getenv("JOOBLE_API_KEY", "").strip()
    if not api_key:
        return []

    url = f"https://jooble.org/api/{api_key}"
    results = []
    seen_links = set()
    consecutive_rate_limits = 0

    def run_query(keywords, payload, context=""):
        nonlocal consecutive_rate_limits
        try:
            data = _post_with_retry(url, payload)
        except JoobleRateLimited as e:
            consecutive_rate_limits += 1
            print(f"[jooble] rate-limited for '{keywords}'{context}: {e}")
            return None
        except requests.RequestException as e:
            print(f"[jooble] request failed for '{keywords}'{context}: {e}")
            time.sleep(REQUEST_DELAY_SECONDS)
            return None
        consecutive_rate_limits = 0
        time.sleep(REQUEST_DELAY_SECONDS)
        return data

    for keywords in SEARCH_QUERIES:
        if consecutive_rate_limits >= CIRCUIT_BREAKER_THRESHOLD:
            print(
                f"[jooble] {consecutive_rate_limits} consecutive rate-limit failures - "
                f"daily quota is likely exhausted, skipping remaining queries"
            )
            return results
        payload = {
            "keywords": keywords,
            "location": "Chicago, IL",
            "radius": "30",
        }
        data = run_query(keywords, payload)
        if data:
            results.extend(_process_results(data, seen_links))

    for keywords in REMOTE_SEARCH_QUERIES:
        if consecutive_rate_limits >= CIRCUIT_BREAKER_THRESHOLD:
            print(
                f"[jooble] {consecutive_rate_limits} consecutive rate-limit failures - "
                f"daily quota is likely exhausted, skipping remaining queries"
            )
            return results
        payload = {
            "keywords": keywords,
            "location": "",
        }
        data = run_query(keywords, payload, " (remote/midwest)")
        if data:
            results.extend(_process_results(data, seen_links))

    return results
