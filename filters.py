"""Shared filtering/dedup logic for entry-level data entry job listings."""
import re

from legitimacy import _min_dollar_amount

ENTRY_LEVEL_KEYWORDS = [
    "entry level", "entry-level", "no experience", "no experience required",
    "no experience necessary", "will train", "training provided",
    "beginner", "junior", "associate", "entry", "entry level data entry",
]

EXCLUDE_KEYWORDS = [
    "senior", "sr.", "sr ", "manager", "director", "lead ", "principal",
    "5+ years", "5 years", "7+ years", "10+ years", "3-5 years",
    "bachelor's required", "master's required", "phd",
]

# Regex-based experience-requirement excludes - catches "3+ years", "minimum
# of 4 years", "at least 3 years experience", etc. without false-matching
# early-career-friendly phrasing like "0-2 years" or "1-2 years".
_EXPERIENCE_EXCLUDE_PATTERNS = [
    re.compile(r"(\d+)\s*\+\s*years"),
    re.compile(r"minimum\s*(?:of\s*)?(\d+)\s*years"),
    re.compile(r"at least\s*(\d+)\s*years"),
    re.compile(r"(\d+)\s*-\s*\d+\s*years"),
]
MAX_ACCEPTABLE_YEARS_EXPERIENCE = 2

DATA_ENTRY_KEYWORDS = [
    "data entry", "data entry clerk", "data entry specialist",
    "data entry operator", "typist", "data processor", "data input",
]

LOGISTICS_KEYWORDS = [
    "logistics", "supply chain", "inventory clerk", "inventory associate",
    "warehouse clerk", "shipping and receiving", "shipping clerk",
    "receiving clerk", "dispatch coordinator", "freight coordinator",
    "order entry", "procurement clerk", "logistics coordinator",
    "supply chain coordinator", "supply chain analyst entry",
]

# Entry-level roles that build toward analytical/technical skills rather
# than pure clerical work - these give real exposure to SQL, Python, and
# other data tools while still being realistic for an entry-level applicant.
ANALYTICS_GROWTH_KEYWORDS = [
    "data analyst", "junior data analyst", "entry level data analyst", "data analyst i",
    "reporting analyst", "business analyst", "junior business analyst", "business analyst entry level",
    "business intelligence analyst", "junior business intelligence analyst",
    "business intelligence analyst entry level",
    "junior sql developer", "entry level sql", "sql developer entry level",
    "entry level python developer", "junior python developer",
    "data analytics associate", "junior data engineer", "entry level data engineer", "data engineer i",
    "research analyst", "research analyst entry level", "operations analyst", "operations analyst entry level",
    "junior reporting analyst", "entry level reporting",
]

# Entry-level financial services roles (banking operations, credit/treasury
# analyst, accounts payable/receivable, compliance) - these are stable,
# W-2, corporate-track roles, distinct from commission-only insurance sales.
# Bare job-family titles (e.g. "financial analyst", "credit analyst") are
# included alongside the explicit "entry level"/"junior" phrasing, since
# most real postings for genuinely entry-level roles simply don't restate
# "entry level" in the title - the actual seniority screening happens in
# is_entry_level() (years-of-experience/seniority-keyword checks), so this
# keyword list only needs to identify the job family, not the seniority.
FINANCIAL_SERVICES_KEYWORDS = [
    "accounts payable clerk", "accounts receivable clerk", "ap clerk", "ar clerk",
    "accounting clerk", "bookkeeping clerk", "bank teller", "banking operations",
    "financial operations analyst", "financial operations associate",
    "financial analyst", "entry level financial analyst", "junior financial analyst",
    "credit analyst", "credit analyst entry level", "junior credit analyst",
    "treasury analyst", "treasury analyst entry level", "junior treasury analyst",
    "compliance analyst", "compliance analyst entry level", "junior compliance analyst",
    "underwriter", "junior underwriter", "entry level underwriter",
    "loan processor", "mortgage processor entry level",
    "trust operations associate", "fund accounting associate",
    "auditor", "junior auditor", "entry level auditor", "payroll clerk",
    "billing clerk", "claims processor entry level",
]

# General "operations" roles - common across industries (not just
# financial/logistics) and often a stable, growth-track entry point. Bare
# "operations analyst"/"business operations analyst" included for the same
# reason as above - seniority is screened separately in is_entry_level().
OPERATIONS_KEYWORDS = [
    "operations coordinator", "operations associate", "operations specialist",
    "operations clerk", "operations analyst", "junior operations analyst", "operations analyst entry level",
    "business operations analyst", "business operations analyst entry level", "entry level operations",
    "operations support associate", "operations assistant",
]

# Entry-level B2B/tech/professional sales roles - stable, salaried (usually
# base + commission, not commission-only) career-track positions distinct
# from the life-insurance/door-to-door/timeshare sales patterns excluded
# below. Bare job-family titles included alongside "entry level"/"junior"
# phrasing for the same raw-API-yield reason as other categories.
SALES_KEYWORDS = [
    "sales development representative", "junior sales development representative",
    "business development representative", "junior business development representative",
    "inside sales representative", "entry level inside sales",
    "account executive", "junior account executive", "entry level account executive",
    "sales associate", "entry level sales associate",
    "account manager", "junior account manager", "entry level account manager",
    "territory sales representative entry level",
    "sales representative", "entry level sales representative", "junior sales representative",
    "customer success associate", "customer success representative",
    "sales support specialist", "sales operations analyst", "sales operations coordinator",
    "medical sales representative", "entry level medical sales", "junior medical sales representative",
    "medical device sales representative", "entry level medical device sales",
    "medical sales associate", "healthcare sales representative", "entry level healthcare sales",
    "clinical sales representative entry level", "medical equipment sales representative",
    "surgical sales representative entry level", "diagnostics sales representative entry level",
]

# Broader entry-level corporate/office roles beyond data entry - the user
# wants exposure to other career paths too, not just data-entry-adjacent
# work, as long as they're stable W-2 roles (not commission sales/gig work).
GENERAL_OFFICE_KEYWORDS = [
    "administrative assistant", "admin assistant", "office assistant",
    "executive assistant entry level", "virtual assistant",
    "customer service representative", "customer support specialist",
    "customer support representative", "client support associate",
    "hr coordinator", "human resources coordinator", "hr assistant entry level",
    "recruiting coordinator entry level", "talent acquisition coordinator",
    "marketing coordinator entry level", "marketing assistant entry level",
    "project coordinator entry level", "junior project coordinator",
    "scheduling coordinator", "office coordinator", "program coordinator entry level",
    "contract administrator entry level", "quality assurance tester entry level",
    "junior qa tester", "content moderator", "technical support specialist entry level",
    "help desk technician entry level", "it support specialist entry level",
]

# Companies/roles to steer away from per user request: commission-only life
# insurance sales positions often advertised as "entry level" but are really
# 1099 independent-contractor sales gigs with no base salary or job
# security - the opposite of the "stable career" criteria requested.
LIFE_INSURANCE_EXCLUDE_KEYWORDS = [
    "life insurance agent", "life insurance sales", "licensed insurance agent",
    "final expense", "whole life insurance", "term life insurance",
    "insurance sales representative", "insurance sales agent",
    "independent insurance agent", "annuity sales", "mortgage protection",
]

# Company names/brands known for mass-recruiting life-insurance sales agents
# through disguised "entry level"/"underwriter"/"analyst" job titles - a
# classic bait-and-switch the user explicitly wants excluded.
LIFE_INSURANCE_COMPANY_PATTERNS = [
    "insurance professionals", "american income life", "ail life",
    "primerica", "family heritage", "globe life", "bankers life",
    "combined insurance", "new york life agent", "northwestern mutual",
    "mutual of omaha agent", "symmetry financial", "equis financial",
]

# Signals of unstable/commission-only "gig" work disguised as a normal job -
# not inherently scams, but not the "stable career opportunity" requested.
UNSTABLE_WORK_EXCLUDE_KEYWORDS = [
    "commission only", "commission-only", "1099 independent contractor",
    "unlimited earning potential", "be your own boss", "no base salary",
    "straight commission", "uncapped commission only",
]

# Known-predatory non-insurance sales patterns - door-to-door, timeshare,
# solar, and MLM/network-marketing postings frequently advertise as "entry
# level sales" or "account executive" but are commission-only or require
# upfront purchases/kits, the same red flags the user wants avoided.
PREDATORY_SALES_EXCLUDE_KEYWORDS = [
    "door to door", "door-to-door", "d2d sales",
    "timeshare", "vacation ownership", "travel club membership",
    "solar sales", "solar consultant", "residential solar",
    "multi-level marketing", "multi level marketing", "network marketing",
    "mlm", "pyramid", "independent distributor", "buy a starter kit",
    "knife sales", "book sales door", "vector marketing", "cutco",
    "southwestern advantage",
]


# then Python, then other common analytical tools. Used to rank/label
# postings by how much real tool exposure they offer.
TOOL_KEYWORDS_ORDERED = [
    ("SQL", ["sql", "mysql", "postgresql", "t-sql", "microsoft sql server", "oracle sql"]),
    ("Python", ["python"]),
    ("Excel (Advanced)", ["advanced excel", "excel macros", "vba", "pivot tables"]),
    ("Power BI", ["power bi", "powerbi"]),
    ("Tableau", ["tableau"]),
    ("R", [" r programming", "r studio", "rstudio"]),
    ("Looker", ["looker"]),
    ("ETL/Data Pipelines", ["etl", "data pipeline", "data warehouse"]),
]

CHICAGO_LOCATION_HINTS = [
    "chicago", "cook county", "evanston", "oak park", "cicero",
    "skokie", "schaumburg", "naperville", "aurora, il", "arlington heights",
    "des plaines", "elgin", "joliet", "waukegan", "illinois",
]

# Midwest states/cities - used to qualify "remote" listings as genuinely
# Midwest-based (vs. remote-from-anywhere-in-the-US postings that have no
# real tie to the region the user wants to work in).
MIDWEST_STATE_NAMES = [
    "illinois", "indiana", "iowa", "kansas", "michigan", "minnesota",
    "missouri", "nebraska", "north dakota", "ohio", "south dakota", "wisconsin",
]
MIDWEST_CITY_HINTS = [
    "chicago", "indianapolis", "milwaukee", "minneapolis", "st. paul", "saint paul",
    "detroit", "columbus, oh", "cincinnati", "cleveland", "kansas city", "omaha",
    "des moines", "st. louis", "saint louis", "madison, wi", "grand rapids",
    "springfield, il", "naperville", "evanston", "ann arbor", "fort wayne",
    "wichita", "topeka", "sioux falls", "fargo", "rockford", "peoria, il",
]
# Matches addressing-convention state abbreviations like "Columbus, OH" -
# case-sensitive (not lowered first) so a bare lowercase "in"/"oh" inside
# ordinary prose can't falsely match.
_MIDWEST_ABBR_PATTERN = re.compile(r",\s*(IL|IN|IA|KS|MI|MN|MO|NE|ND|OH|SD|WI)\b\.?")

# Hints that are prone to false-positive substring matches inside long job
# descriptions (e.g. bare "il" matching "detail", "email") - matched with
# word-boundary regex instead of plain substring matching.
_WORD_BOUNDARY_HINTS = {"il"}
CHICAGO_LOCATION_HINTS_REGEX = [re.compile(r"\b" + re.escape(h) + r"\b") for h in _WORD_BOUNDARY_HINTS]


def is_data_entry(title, description=""):
    text = f"{title} {description}".lower()
    return any(kw in text for kw in DATA_ENTRY_KEYWORDS)


def is_logistics(title, description=""):
    text = f"{title} {description}".lower()
    return any(kw in text for kw in LOGISTICS_KEYWORDS)


def is_analytics_growth(title, description=""):
    text = f"{title} {description}".lower()
    return any(kw in text for kw in ANALYTICS_GROWTH_KEYWORDS)


def is_financial_services(title, description=""):
    text = f"{title} {description}".lower()
    return any(kw in text for kw in FINANCIAL_SERVICES_KEYWORDS)


def is_operations(title, description=""):
    text = f"{title} {description}".lower()
    return any(kw in text for kw in OPERATIONS_KEYWORDS)


def is_general_office(title, description=""):
    text = f"{title} {description}".lower()
    return any(kw in text for kw in GENERAL_OFFICE_KEYWORDS)


def is_sales(title, description=""):
    text = f"{title} {description}".lower()
    return any(kw in text for kw in SALES_KEYWORDS)


def is_predatory_sales(title, description=""):
    text = f"{title} {description}".lower()
    return any(kw in text for kw in PREDATORY_SALES_EXCLUDE_KEYWORDS)


def is_life_insurance_sales(title, description="", company=""):
    text = f"{title} {description}".lower()
    if any(kw in text for kw in LIFE_INSURANCE_EXCLUDE_KEYWORDS):
        return True
    company_text = f"{company} {text}".lower()
    company_text_nospace = re.sub(r"[^a-z0-9]", "", company_text)
    for pat in LIFE_INSURANCE_COMPANY_PATTERNS:
        if pat in company_text or pat.replace(" ", "") in company_text_nospace:
            return True
    # The user explicitly asked for non-insurance sales roles - any posting
    # in the sales category (SDR/BDR/account exec/etc.) at a company with
    # "insurance" in its name is excluded outright, even if it isn't an
    # exact match for the known life-insurance agent-recruiting patterns
    # above, since there's no reliable way to confirm it isn't agent sales.
    if is_sales(title, description) and "insurance" in company.lower():
        return True
    return False


def is_unstable_commission_work(title, description=""):
    text = f"{title} {description}".lower()
    return any(kw in text for kw in UNSTABLE_WORK_EXCLUDE_KEYWORDS)


def detect_tools(title, description=""):
    """Return the tools/skills mentioned in this posting, in priority order
    (SQL first, then Python, etc.) so postings offering the most valuable
    skill exposure can be surfaced first."""
    text = f"{title} {description}".lower()
    found = []
    for tool_name, patterns in TOOL_KEYWORDS_ORDERED:
        if any(p in text for p in patterns):
            found.append(tool_name)
    return found


def is_target_role(title, description=""):
    return (
        is_data_entry(title, description)
        or is_logistics(title, description)
        or is_analytics_growth(title, description)
        or is_financial_services(title, description)
        or is_operations(title, description)
        or is_general_office(title, description)
        or is_sales(title, description)
    )


def is_entry_level(title, description="", company=""):
    text = f"{title} {description}".lower()
    if any(kw in text for kw in EXCLUDE_KEYWORDS):
        return False
    if is_life_insurance_sales(title, description, company) or is_unstable_commission_work(title, description):
        return False
    if is_predatory_sales(title, description):
        return False
    for pattern in _EXPERIENCE_EXCLUDE_PATTERNS:
        for match in pattern.finditer(text):
            if int(match.group(1)) > MAX_ACCEPTABLE_YEARS_EXPERIENCE:
                return False
    # Data entry roles are overwhelmingly entry-level by nature; only exclude
    # explicit senior/management/years-of-experience signals above. Still
    # prefer explicit matches.
    if any(kw in text for kw in ENTRY_LEVEL_KEYWORDS):
        return True
    return True  # default allow unless excluded, since most data entry = entry level


def experience_score(title, description=""):
    """Lower = less experience required = higher priority for an early-career
    applicant. 0 = explicit no-experience/entry-level signal, 1 = no
    experience signal mentioned either way, 2 = mentions 1-2 years (still
    passes filters but slightly more experienced)."""
    text = f"{title} {description}".lower()
    if any(kw in text for kw in ["no experience", "entry level", "entry-level", "will train", "training provided"]):
        return 0
    for pattern in _EXPERIENCE_EXCLUDE_PATTERNS:
        if pattern.search(text):
            return 2
    return 1


# Work-mode detection - user wants hybrid Chicago-based roles prioritized.
HYBRID_KEYWORDS = ["hybrid"]
REMOTE_KEYWORDS = ["fully remote", "100% remote", "remote-only", "remote only", "work from home", "wfh", "remote"]
ONSITE_KEYWORDS = ["on-site", "onsite", "on site", "in-office", "in office", "in-person"]


def detect_work_mode(title, location="", description=""):
    """Returns 'Hybrid', 'Remote', 'On-site', or 'Unknown' based on keyword
    signals in the title/location/description. Hybrid is checked first since
    some postings mention both "remote" (benefits boilerplate) and "hybrid"
    (actual arrangement) - hybrid is the more specific/reliable signal."""
    text = f"{title} {location} {description}".lower()
    if any(kw in text for kw in HYBRID_KEYWORDS):
        return "Hybrid"
    if any(kw in text for kw in REMOTE_KEYWORDS):
        return "Remote"
    if any(kw in text for kw in ONSITE_KEYWORDS):
        return "On-site"
    return "Unknown"


def is_hybrid_chicago(location, work_mode):
    """True when a posting is both a hybrid role and physically tied to
    Chicago (not just "remote, anywhere" or a generic multi-city listing)."""
    loc_text = location.lower()
    chicago_hit = "chicago" in loc_text or any(hint in loc_text for hint in CHICAGO_LOCATION_HINTS)
    return work_mode == "Hybrid" and chicago_hit


# Signals that a posting invests in the person, not just the task - used to
# surface entry-level roles with real career runway (mentorship, structured
# training, a path to promotion, skill-building) ahead of similar roles that
# don't mention any of this, per the user's ask to emphasize career
# potential and skillset building.
GROWTH_SIGNAL_KEYWORDS = [
    "career growth", "career development", "career path", "career progression",
    "professional development", "growth opportunit", "advancement opportunit",
    "mentorship", "mentor program", "training program", "rotational program",
    "leadership development", "tuition reimbursement", "upskilling",
    "skill development", "develop your skills", "build your skillset",
    "learn new skills", "fast-growing company", "high-growth company",
    "promote from within", "path to promotion", "invest in your growth",
    "ongoing training", "paid training", "certification support",
]


def growth_signal_score(title, description=""):
    """Returns 0 if the posting mentions real career-growth/skill-building
    signals (mentorship, training program, path to promotion, etc.), else 1.
    Used as a sort tiebreaker so entry-level roles with real growth
    potential surface ahead of otherwise-similar roles that don't."""
    text = f"{title} {description}".lower()
    return 0 if any(kw in text for kw in GROWTH_SIGNAL_KEYWORDS) else 1


def is_near_chicago(location, description=""):
    text = f"{location} {description}".lower()
    if any(hint in text for hint in CHICAGO_LOCATION_HINTS):
        return True
    return any(pattern.search(text) for pattern in CHICAGO_LOCATION_HINTS_REGEX)


def is_midwest_location(location, description=""):
    """True if a posting's location (or, failing that, its description) is
    explicitly tied to a Midwest state/city - used to qualify "remote"
    listings as actually Midwest-based rather than remote-from-anywhere."""
    text_lower = f"{location} {description}".lower()
    if any(name in text_lower for name in MIDWEST_STATE_NAMES):
        return True
    if any(city in text_lower for city in MIDWEST_CITY_HINTS):
        return True
    raw_text = f"{location} {description}"
    return bool(_MIDWEST_ABBR_PATTERN.search(raw_text))


def is_midwest_remote(location, work_mode, description=""):
    """True for a genuinely Midwest-tied remote posting (vs. a nationwide
    'remote, anywhere in the US' listing with no regional connection)."""
    return work_mode == "Remote" and is_midwest_location(location, description)


# Signals a "remote" posting is actually based/restricted outside the US -
# offshore BPO/outsourcing gigs disguised as "remote" roles that wouldn't be
# a legitimate W-2 US employment opportunity for the user.
NON_US_REMOTE_EXCLUDE_HINTS = [
    "india", "philippines", "pakistan", "nigeria", "bangladesh", "kenya",
    "sri lanka", "indonesia", "vietnam", "egypt", "worldwide",
    "anywhere in the world", "international remote", "remote - international",
    "latin america", "eastern europe", "remote (global)", "work from home - international",
]


def is_us_remote(location, description=""):
    """True unless the posting explicitly signals it's based/restricted
    outside the US - used to open up remote search broadly to "anywhere in
    the US" (not just the Midwest) while still screening out offshore gigs.

    No longer used by passes_filters() directly (remote postings must now
    be Midwest-tied per is_midwest_remote()), but kept/exported since other
    source modules reference it in comments describing their query intent."""
    text = f"{location} {description}".lower()
    return not any(hint in text for hint in NON_US_REMOTE_EXCLUDE_HINTS)


# Minimum acceptable annual pay floor, per the user's requirement that
# every job meet or exceed this - converted to hourly/weekly equivalents
# (2,080 working hours/year, 52 weeks/year) for postings that state pay in
# those units instead of an annual figure.
MIN_ANNUAL_SALARY = 50000
MIN_HOURLY_RATE = MIN_ANNUAL_SALARY / 2080
MIN_WEEKLY_PAY = MIN_ANNUAL_SALARY / 52


def meets_salary_minimum(title, description="", salary_min=None, salary_max=None):
    """Excludes a job ONLY when its pay is explicitly stated and that
    stated floor falls below MIN_ANNUAL_SALARY (annualized). A job that
    doesn't mention pay at all is given the benefit of the doubt and
    passes - most legitimate corporate postings (and every one of this
    project's direct-employer ATS feeds) don't expose a salary figure at
    all, so requiring an explicit stated floor would wipe out the bulk of
    otherwise-legitimate results rather than just the underpaid ones.

    salary_min/salary_max are optional numeric annual figures from a
    source that provides them directly (e.g. Adzuna's API, which already
    annualizes pay) - these take priority over text parsing since they're
    exact rather than regex-inferred."""
    if salary_min is not None and salary_min > 0:
        return salary_min >= MIN_ANNUAL_SALARY
    if salary_max is not None and salary_max > 0:
        return salary_max >= MIN_ANNUAL_SALARY

    text = f"{title} {description}"
    hourly_min = _min_dollar_amount(text, r"hour|hr")
    if hourly_min is not None and hourly_min < MIN_HOURLY_RATE:
        return False
    weekly_min = _min_dollar_amount(text, r"weekly|week|wk")
    if weekly_min is not None and weekly_min < MIN_WEEKLY_PAY:
        return False
    annual_min = _min_dollar_amount(text, r"year|yr|annually|yearly")
    if annual_min is not None and annual_min < MIN_ANNUAL_SALARY:
        return False
    return True


def normalize_key(title, company):
    key = f"{title}|{company}".lower()
    key = re.sub(r"[^a-z0-9|]", "", key)
    return key


def passes_filters(title, location, description="", location_only=False, company="",
                    salary_min=None, salary_max=None):
    """location_only=True skips using the description text for the
    Chicago-proximity check - useful for sources (like direct employer ATS
    feeds) where the location field is precise but the description is long
    boilerplate that may mention other office cities (e.g. "our Chicago,
    Bangalore, and Seattle offices") that don't apply to this specific req.

    A "Remote" posting is only accepted if it's explicitly tied to the
    Midwest/Illinois (via is_midwest_remote()) - nationwide "remote,
    anywhere in the US" postings with no regional connection are excluded
    so every job in the final list is local to the Chicago area, whether
    on-site, hybrid, or Midwest-based remote.

    salary_min/salary_max (optional, annual) enforce the $50k+ pay floor
    via meets_salary_minimum() - see that function for how postings with
    no stated salary are handled."""
    loc_description = "" if location_only else description
    if not (is_target_role(title, description) and is_entry_level(title, description, company)):
        return False
    if not meets_salary_minimum(title, description, salary_min, salary_max):
        return False
    work_mode = detect_work_mode(title, location, description)
    if work_mode == "Remote":
        return is_midwest_remote(location, work_mode, loc_description)
    return is_near_chicago(location, loc_description)
