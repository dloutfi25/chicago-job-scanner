"""Heuristic legitimacy screening for job postings.

Flags common red flags associated with data-entry job scams: upfront fees,
"too good to be true" pay, requests for personal/financial info before an
interview, vague/no company identity, and personal (non-corporate) contact
emails. This does not guarantee a posting is legitimate, but filters out
the most common scam patterns so lower-risk, reputable listings surface.
"""
import re

SCAM_PHRASES = [
    "wire transfer", "send money", "cash the check", "deposit the check",
    "pay a fee", "processing fee", "registration fee", "starter kit",
    "buy equipment", "purchase your own equipment", "gift card",
    "western union", "moneygram", "bitcoin", "cryptocurrency payment",
    "work from home guaranteed", "no interview necessary", "no interview required",
    "immediate hire no experience", "text only to apply", "whatsapp to apply",
    "ssn before interview", "social security number to apply",
    "pay upfront", "investment required", "earn $",
    # Pay-to-apply / resume-upsell patterns
    "subscribe to apply", "premium membership required", "unlock this application",
    "create a paid account", "upgrade to apply", "pay to download your resume",
    "subscription required to apply", "unlock to view contact",
    # Paid survey/focus-group recruiters disguised as "data entry" jobs -
    # these are not employment, they are paid-opinion panels with no actual
    # data entry work performed.
    "consumer research panel", "focus group panel", "survey panel",
    "paid research study", "paid focus group", "compensated research study",
    # Reshipping/"money mule" scams disguised as data entry/logistics jobs -
    # a classic pattern where "inventory" or "shipping" work is actually
    # laundering stolen goods/money.
    "reship", "reshipping", "package forwarding", "forward packages",
    "mystery shopper", "quality control shopper", "receive and repackage",
    "receive packages at home", "ship items from your home",
    # Requests to pay/communicate through channels no legitimate employer uses.
    "zelle payment", "cashapp payment", "venmo payment", "pay via zelle",
    "pay via cashapp", "pay via venmo", "telegram to apply", "signal app to apply",
    "message us on telegram", "whatsapp only to apply",
    "interview via text message only", "interview conducted by text only",
    # "Remote travel agent" referral/host-agency scams disguised as customer
    # service/logistics/scheduling-coordinator jobs - the "job" is really
    # paying to join a travel-booking referral program, not W-2 employment.
    "host travel agency", "independent travel advisor", "travel agent certification",
    "certified travel advisor", "travel agent business opportunity",
    "book your own travel business", "no cost to start your travel business",
    "travel perks as a benefit of the job", "earn travel commissions from home",
]

SUSPICIOUS_COMPANY_PATTERNS = [
    "only data entry", "data entry jobs", "data entry hub", "data entry inc",
    "overseas", "recruit monitor", "jobconversion",
    "apex focus group", "focus group", "research panel", "survey panel",
    "logistics authority", "data entry direct",
    # Observed "remote travel booking" referral-scam shells that rotate
    # names but reuse the same customer-service/scheduling-coordinator
    # bait-and-switch pattern.
    "destination careers", "nogigiddy", "httravels", "network travel careers",
    "xperience xscape travels", "beyondthetravelsco",
    # "SynergisticIT": well-documented pay-upfront-for-training-then-job
    # placement scheme (reported ~$25k fee, contract "bench" placements) -
    # see r/cscareerquestions threads flagging it as predatory, not a real
    # direct employer.
    "synergisticit",
    # "Jobsultant Solutions" / "Easy Recruiter": generic recruiter-sounding
    # shell names (not real employers) observed posting the same handful of
    # entry-level data entry/data analyst/administrative assistant titles
    # across many scattered, unrelated cities nationwide in a single day -
    # a lead-gen funnel pattern, not one company's real hiring. jobsultant's
    # own domain also carries a medium-risk scam-detector rating.
    "jobsultant", "easy recruiter",
]

# How many *distinct* cities the same company may post entry-level/remote
# clerical-style roles in within one day before it's treated as a
# nationwide lead-gen mill scattering generic listings, rather than one
# real employer's regional hiring - even when the exact titles differ
# slightly (e.g. "Data Entry Clerk" in one city, "Data Analyst Entry
# Level" in another). This catches shell "recruiter" company names that
# the literal-title and sales-template checks below don't, since those
# require a repeated/templated title rather than just city sprawl.
MAX_CITIES_PER_COMPANY = 4

MAX_POSTINGS_PER_COMPANY = 2

# A single large employer legitimately posts many distinct real openings
# with distinct titles (e.g. "Commercial Credit Analyst - Renewable Energy
# Finance" vs "- Consumer & Retail Vertical") - that isn't job-mill spam.
# The mass-posting check below only fires when a company ALSO posts the
# exact same normalized title more than this many times, which is the real
# duplicate-repost/lead-gen signal.
MAX_IDENTICAL_TITLE_PER_COMPANY = 2

# How many *distinct* companies may post the exact same templated remote
# job title before it's treated as a lead-gen/template-mill pattern rather
# than independent employers happening to use a common title. Legitimate
# generic titles (e.g. "Logistics Coordinator") are still posted by many
# real, identifiable employers, but a template title combined with a long
# tail of unrelated/unverifiable one-off company names (seen repeatedly
# with "Virtual Assistant (remote)", "Customer Support Specialist Remote",
# "Scheduling Coordinator Remote" postings) is a strong lead-gen signal.
MAX_COMPANIES_PER_TEMPLATED_REMOTE_TITLE = 4
TEMPLATED_REMOTE_TITLE_HINTS = [
    "virtual assistant", "customer support specialist", "scheduling coordinator",
    "booking and scheduling coordinator", "booking & scheduling coordinator",
]

# Sales-role titles are common across many legitimate independent employers
# (e.g. "Account Executive" at dozens of unrelated real companies), so they
# are NOT added to TEMPLATED_REMOTE_TITLE_HINTS above - that would make the
# cross-company check fire on totally normal market variety. Instead, these
# are only used for the per-company repeat check below: the red flag isn't
# "many companies use this title" (normal), it's "the SAME company posts
# several reworded variants of it across unrelated cities in one day".
SALES_TEMPLATED_TITLE_HINTS = [
    "business development representative", "account executive",
    "sales development representative", "inside sales representative",
]

# How many of these templated sales titles (after stripping "remote"/"work
# from home" noise) the SAME company may post in one day before it's
# treated as one employer/lead-gen shell reposting slight rewordings of the
# same role across many unrelated cities, rather than one legitimate team
# hiring for a handful of real openings.
MAX_TEMPLATED_TITLE_PER_COMPANY = 2


def _normalize_title(title):
    text = re.sub(r"[^a-z0-9 ]", " ", title.lower())
    return re.sub(r"\s+", " ", text).strip()

# Well-known, publicly-verifiable staffing/recruiting firms that legitimately
# post many real openings per day - exempt from the mass-posting/job-mill
# check so a high daily volume doesn't get mistaken for lead-gen spam.
TRUSTED_HIGH_VOLUME_EMPLOYERS = {
    "robert half", "robert half international", "insight global", "aerotek",
    "randstad", "adecco", "kelly services", "lasalle network", "addison group",
    "beacon hill staffing group", "accountemps", "roberthalf",
    "manpowergroup", "manpower", "spherion", "staffing now", "creative financial staffing",
}

VAGUE_COMPANY_NAMES = [
    "confidential", "private employer", "a growing company",
    "n/a", "(see posting)", "undisclosed",
]

PERSONAL_EMAIL_DOMAINS = [
    "@gmail.com", "@yahoo.com", "@hotmail.com", "@aol.com", "@outlook.com",
]

# Reputable aggregator/source allow-list; posting source must be one of these.
TRUSTED_SOURCES = {"Craigslist Chicago", "Adzuna", "Jooble", "RemoteOK"}


def _normalize_remote_title(title):
    text = title.lower()
    text = re.sub(r"[\u2013\u2014-]", " ", text)  # en/em dash, hyphen -> space
    text = re.sub(
        r"\(remote\)|remote only|fully remote|work from home|wfh|remote",
        " ", text,
    )
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _sales_grouping_key(normalized_title):
    """Further strip filler words like "virtual" from an already-normalized
    remote title, purely for grouping same-company sales-title variants
    together (e.g. "virtual account executive" and "account executive"
    should collapse to the same key). Not used for hint matching, since
    TEMPLATED_REMOTE_TITLE_HINTS still needs "virtual assistant" intact."""
    text = re.sub(r"\bvirtual\b", " ", normalized_title)
    return re.sub(r"\s+", " ", text).strip()


def legitimacy_flags(job, company_counts=None, templated_title_counts=None, company_title_counts=None,
                      company_sales_template_counts=None, company_city_counts=None):
    """Return a list of human-readable concern strings for a job dict.
    Empty list == no red flags detected. company_counts is an optional
    dict of {company_lower: count_in_this_batch} to catch mass-posting
    lead-gen mills. company_title_counts is an optional dict of
    {(company_lower, normalized_title): count_in_this_batch} used to
    confirm the mass-posting signal only fires on genuine duplicate/
    near-identical reposts, not a large employer's many distinct real
    openings. templated_title_counts is an optional dict of
    {normalized_remote_title: distinct_company_count} to catch the same
    templated remote title posted by many unrelated/unverifiable
    companies - a lead-gen funnel pattern distinct from one company
    reposting many times. company_city_counts is an optional dict of
    {company_lower: distinct_city_count_in_this_batch} to catch a shell
    "recruiter" company name scattering generic entry-level listings
    across many unrelated cities, even when the titles aren't identical."""
    flags = []
    text = f"{job.get('title','')} {job.get('company','')} {job.get('description','')}".lower()

    for phrase in SCAM_PHRASES:
        if phrase in text:
            flags.append(f"Contains common scam phrase: '{phrase}'")

    company = job.get("company", "").strip().lower()
    if company in VAGUE_COMPANY_NAMES or not company:
        flags.append("No verifiable company name listed")

    if "@" in company:
        flags.append("Company name is an email address, not a real business name")

    if not str(job.get("url", "")).strip().lower().startswith(("http://", "https://")):
        flags.append("No valid application link provided - cannot verify legitimacy")

    for pattern in SUSPICIOUS_COMPANY_PATTERNS:
        if pattern in company:
            flags.append(f"Company name matches known spam/lead-gen pattern: '{pattern}'")

    # Direct-employer-ATS sources are a real company's own careers page, so
    # multiple genuine openings from the same employer is normal hiring
    # activity, not job-mill spam - skip the mass-posting check for those.
    # Same exemption for well-known staffing agencies that legitimately post
    # high daily volumes of real openings (e.g. Robert Half, Aerotek). A
    # large employer (e.g. a big bank) posting many DISTINCT real roles
    # (different titles) in one day is normal hiring, not spam - this only
    # fires when the company also reposts the exact same title repeatedly.
    is_direct_source = str(job.get("source", "")).startswith("Direct - ")
    is_trusted_high_volume = company in TRUSTED_HIGH_VOLUME_EMPLOYERS
    title_key = (company, _normalize_title(job.get("title", "")))
    if (
        not is_direct_source
        and not is_trusted_high_volume
        and company_counts
        and company_counts.get(company, 0) > MAX_POSTINGS_PER_COMPANY
        and company_title_counts
        and company_title_counts.get(title_key, 0) > MAX_IDENTICAL_TITLE_PER_COMPANY
    ):
        flags.append(
            f"'{job.get('company')}' posted the same title "
            f"{company_title_counts[title_key]} times today - "
            f"typical of lead-gen/job-mill spam, not a real single employer"
        )

    if (
        not is_direct_source
        and not is_trusted_high_volume
        and company_city_counts
        and company_city_counts.get(company, 0) > MAX_CITIES_PER_COMPANY
    ):
        flags.append(
            f"'{job.get('company')}' posted entry-level/remote listings across "
            f"{company_city_counts[company]} different unrelated cities today - "
            f"typical of a nationwide lead-gen mill, not one real employer's hiring"
        )

    if not is_direct_source:
        normalized_title = _normalize_remote_title(job.get("title", ""))
        if (
            any(hint in normalized_title for hint in TEMPLATED_REMOTE_TITLE_HINTS)
            and templated_title_counts
            and templated_title_counts.get(normalized_title, 0) > MAX_COMPANIES_PER_TEMPLATED_REMOTE_TITLE
        ):
            flags.append(
                f"Same templated remote title ('{job.get('title')}') posted by "
                f"{templated_title_counts[normalized_title]} different unrelated companies today - "
                f"typical of a lead-gen/referral funnel, not independent real openings"
            )

        if (
            not is_trusted_high_volume
            and any(hint in normalized_title for hint in SALES_TEMPLATED_TITLE_HINTS)
            and company_sales_template_counts
        ):
            sales_key = (company, _sales_grouping_key(normalized_title))
            if company_sales_template_counts.get(sales_key, 0) > MAX_TEMPLATED_TITLE_PER_COMPANY:
                flags.append(
                    f"'{job.get('company')}' posted {company_sales_template_counts[sales_key]} "
                    f"reworded variants of this same sales role across different cities today - "
                    f"typical of a lead-gen/commission-mill reposting pattern, not one team's real openings"
                )

    for domain in PERSONAL_EMAIL_DOMAINS:
        if domain in text and "apply" in text:
            flags.append(f"Asks applicants to contact a personal email ({domain})")

    pay_match = re.search(r"\$(\d{2,4})\s*(/|\s)?\s*(hour|hr)", text)
    if pay_match and int(pay_match.group(1)) >= 75:
        flags.append(f"Unusually high hourly pay claim (${pay_match.group(1)}/hr) for data entry")

    weekly_match = re.search(r"\$([\d,]{3,6})\s*(to|-)\s*\$?([\d,]{3,6})\s*(/|\s)?\s*weekly", text)
    if weekly_match:
        high = int(weekly_match.group(3).replace(",", ""))
        if high >= 1500:
            flags.append(
                f"Unrealistic weekly pay claim (up to ${high:,}/week, "
                f"~${high*52:,}/yr) for an entry-level clerical role"
            )

    salary_match = re.search(r"\$([\d,]{4,6})\s*(to|-)\s*\$?([\d,]{4,6})\s*(/|\s)?\s*(year|yr|annually)", text)
    if salary_match:
        high = int(salary_match.group(3).replace(",", ""))
        if high >= 90000:
            flags.append(
                f"Unusually high salary claim (up to ${high:,}/yr) for an entry-level clerical role"
            )

    # Direct-employer-ATS sources (e.g. "Direct - Flexport (Greenhouse)") are
    # a company's own official careers API, which is inherently more
    # trustworthy than any 3rd-party aggregator - always trusted.
    source = str(job.get("source", ""))
    if source not in TRUSTED_SOURCES and not source.startswith("Direct - "):
        flags.append(f"Untrusted/unknown source: {job.get('source')}")

    return flags


def is_legitimate(job):
    return len(legitimacy_flags(job)) == 0


def annotate(jobs):
    """Attach a legitimacy verdict + flags to each job dict in place."""
    company_counts = {}
    company_title_counts = {}
    for job in jobs:
        company = job.get("company", "").strip().lower()
        company_counts[company] = company_counts.get(company, 0) + 1
        title_key = (company, _normalize_title(job.get("title", "")))
        company_title_counts[title_key] = company_title_counts.get(title_key, 0) + 1

    # Count distinct companies per normalized templated remote title (not
    # raw posting count) - the signal is "many unrelated businesses using
    # the identical phrasing", not simple volume.
    title_companies = {}
    for job in jobs:
        normalized_title = _normalize_remote_title(job.get("title", ""))
        if not any(hint in normalized_title for hint in TEMPLATED_REMOTE_TITLE_HINTS):
            continue
        company = job.get("company", "").strip().lower()
        title_companies.setdefault(normalized_title, set()).add(company)
    templated_title_counts = {title: len(companies) for title, companies in title_companies.items()}

    # Count how many reworded variants of the same sales-role template
    # (e.g. "Account Executive" vs "Work From Home Account Executive") the
    # SAME company posts in one day, after stripping "remote"/"work from
    # home" noise words so slight rewordings collapse into one key.
    company_sales_template_counts = {}
    for job in jobs:
        normalized_title = _normalize_remote_title(job.get("title", ""))
        if not any(hint in normalized_title for hint in SALES_TEMPLATED_TITLE_HINTS):
            continue
        company = job.get("company", "").strip().lower()
        key = (company, _sales_grouping_key(normalized_title))
        company_sales_template_counts[key] = company_sales_template_counts.get(key, 0) + 1

    # Count distinct cities (first comma-separated segment of the location
    # string, e.g. "Chicago" from "Chicago, Cook County") each company
    # posts in today, regardless of title wording - catches shell
    # "recruiter" names scattering generic entry-level listings nationwide.
    company_city_counts = {}
    company_cities_seen = {}
    for job in jobs:
        company = job.get("company", "").strip().lower()
        city = job.get("location", "").split(",")[0].strip().lower()
        if not city:
            continue
        cities = company_cities_seen.setdefault(company, set())
        cities.add(city)
    company_city_counts = {company: len(cities) for company, cities in company_cities_seen.items()}

    for job in jobs:
        flags = legitimacy_flags(
            job, company_counts, templated_title_counts, company_title_counts,
            company_sales_template_counts, company_city_counts,
        )
        job["legit_flags"] = flags
        job["legit_status"] = "Flagged" if flags else "OK"
    return jobs


def split_by_legitimacy(jobs):
    """Return (clean_jobs, flagged_jobs) after annotating."""
    annotate(jobs)
    clean = [j for j in jobs if j["legit_status"] == "OK"]
    flagged = [j for j in jobs if j["legit_status"] == "Flagged"]
    return clean, flagged
