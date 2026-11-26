"""Generates pre-filtered manual search links for sites without legitimate
free APIs (Indeed, LinkedIn), and direct-to-employer ATS search links that
bypass aggregator "lead" pages entirely. These are NOT scraped - they are
plain search URLs meant for a human to click and browse themselves, which
fully respects each site's Terms of Service (no automated access).
"""
from urllib.parse import urlencode, quote_plus

CHICAGO_LOCATION = "Chicago, IL"

# Major Applicant Tracking System (ATS) vendors. Employers host their actual
# application forms directly on these branded subdomains. None of these
# platforms charge candidates to apply - if you land on a company's own
# workday/greenhouse/lever/icims page, there is never a legitimate paywall.
ATS_DOMAINS = {
    "Workday": "myworkdayjobs.com",
    "Greenhouse": "boards.greenhouse.io",
    "Lever": "jobs.lever.co",
    "iCIMS": "icims.com",
    "SmartRecruiters": "jobs.smartrecruiters.com",
    "BambooHR": "bamboohr.com/jobs",
}


def direct_ats_search_url(ats_name, domain):
    query = f'site:{domain} "data entry" Chicago "entry level"'
    return f"https://www.google.com/search?q={quote_plus(query)}"


def get_direct_ats_links():
    """Direct-to-employer links - guaranteed no paywall, no 3rd-party account
    wall, since these are the employer's own application system."""
    return [
        {"label": f"{name} - direct employer applications (data entry, Chicago)",
         "url": direct_ats_search_url(name, domain)}
        for name, domain in ATS_DOMAINS.items()
    ]


def indeed_search_url(query="data entry entry level hybrid"):
    params = {
        "q": query,
        "l": CHICAGO_LOCATION,
        "radius": "25",
        "fromage": "1",  # posted in last 1 day
        "sort": "date",
    }
    return "https://www.indeed.com/jobs?" + urlencode(params)


def craigslist_search_url():
    # Craigslist discontinued search RSS feeds (now 403s) and their ToS
    # restricts automated scraping like Indeed/LinkedIn, so this is a manual
    # click-through link rather than an automated fetch.
    params = {"query": "data entry", "sort": "date"}
    return "https://chicago.craigslist.org/search/jjj?" + urlencode(params)


def linkedin_search_url(query="data entry"):
    params = {
        "keywords": query,
        "location": CHICAGO_LOCATION,
        "f_E": "1,2",  # experience level: internship, entry level
        "f_WT": "3",  # workplace type: 3 = hybrid
        "f_TPR": "r86400",  # posted in last 24 hours
        "sortBy": "DD",  # sort by date
    }
    return "https://www.linkedin.com/jobs/search/?" + urlencode(params)


def handshake_search_url(query="data entry"):
    # Handshake job search is gated behind a student/alumni school login -
    # there is no public unauthenticated search API, and scraping behind
    # that login would violate both Handshake's ToS and your school's
    # account agreement. This link takes you to Handshake's own job search
    # with filters pre-filled; you log in with your .edu/alumni account and
    # Handshake shows you the matching postings itself (no scraping).
    params = {
        "query": query,
        "location": CHICAGO_LOCATION,
        "employment_types[]": "Full-Time",
    }
    return "https://app.joinhandshake.com/job-search?" + urlencode(params)


# Role categories to search across each secondary platform - mirrors the
# target categories the API sources already cover (data entry, logistics,
# analytics-growth), with "hybrid" emphasized per the user's focus.
QUICK_LINK_ROLE_QUERIES = [
    ("Data Entry", "data entry entry level hybrid"),
    ("Logistics/Supply Chain", "logistics coordinator entry level hybrid"),
    ("Junior Data/BI Analyst", "junior data analyst hybrid"),
]


def get_quick_links():
    """Secondary aggregator search links. These sites themselves are
    legitimate, but postings on them are sometimes cross-posted to smaller
    job boards that require a free account - or, rarely, a scammy paid
    "unlock" page. If any apply flow asks for payment, close the tab; no
    legitimate employer charges candidates to apply."""
    links = []
    for label, query in QUICK_LINK_ROLE_QUERIES:
        links.append({"label": f"Indeed - {label}, Hybrid, Chicago (last 24h)", "url": indeed_search_url(query)})
        links.append({"label": f"LinkedIn - {label}, Hybrid, Chicago (last 24h)", "url": linkedin_search_url(query)})
    links.append({
        "label": "Handshake - Data Entry/Logistics/Analyst, Chicago (log in with your school account)",
        "url": handshake_search_url("data entry logistics analyst"),
    })
    links.append({"label": "Craigslist Chicago - Data Entry jobs (sorted by date)", "url": craigslist_search_url()})
    return links
