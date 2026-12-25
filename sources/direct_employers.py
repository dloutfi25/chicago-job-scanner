"""Queries employers' own public Applicant Tracking System (ATS) APIs
directly - bypassing aggregators like Adzuna/Jooble entirely. These are
official, public, documented JSON/XML endpoints that companies host
themselves to power their own careers pages (not scraping), so there is no
paywall, no ToS violation, and no 3rd-party lead-gen middleman in the way.

Supported: Greenhouse (boards-api.greenhouse.io), Lever (api.lever.co),
Workday (the "CXS" JSON API that powers a company's own
myworkdayjobs.com careers site search box), SmartRecruiters
(api.smartrecruiters.com's public postings API), Taleo (a company's own
public careersection RSS job feed), Ashby (api.ashbyhq.com's public
job-board API), Workable (apply.workable.com's public widget API), and
Recruitee ({company}.recruitee.com's public Careers Site API) - each the
same public endpoint a browser/feed-reader calls when visiting that
company's real jobs page, not scraping.

Investigated but NOT implemented: iCIMS (no public, keyless JSON/XML feed
exists - programmatic access requires a paid "Job Distribution" partner
agreement) and SAP SuccessFactors "Career Site Builder" (only exposes
server-rendered HTML with no JSON/XML/RSS contract). Oracle Fusion
Recruiting Cloud's public recruitingCEJobRequisitions REST API was
confirmed working, but the only Chicago-area employer found on it
(Albertsons/Jewel-Osco) returns exclusively retail/grocery/pharmacy roles
outside this scanner's corporate/office scope, so no employer entry uses it
yet - add an "oraclecloud" EMPLOYERS entry + fetch_oraclecloud() if a
suitable employer is confirmed later.
Add more employers to EMPLOYERS below as you find ones relevant to your
search - any invalid/retired token is skipped silently.
"""
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from filters import passes_filters, detect_tools, detect_work_mode, experience_score, growth_signal_score

HEADERS = {"User-Agent": "Mozilla/5.0 (data-entry-job-scanner; contact: local use only)"}

# A real browser User-Agent is needed for Workday's CXS endpoint - it 429s
# the plain identifying UA used for Greenhouse/Lever above.
WORKDAY_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
    "Content-Type": "application/json",
    "Accept": "application/json",
}

# Short, targeted search terms run against each Workday employer's own job
# search - this is the same query a real applicant would type into that
# company's careers site search box, and keeps requests to a few per
# employer instead of pulling every posting (large employers can have
# 500-2,000+ total openings, most irrelevant to entry-level clerical/
# analyst/coordinator work).
WORKDAY_SEARCH_QUERIES = ["entry level", "analyst", "coordinator"]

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
    # Large/established Chicago-headquartered (or major Chicago-office)
    # corporate employers whose careers sites run on Workday - verified
    # live CXS endpoints (tenant/host/site all confirmed responding with
    # real postings). These are stable, real W-2 corporate employers
    # across financial services, healthcare/insurance, pharma, logistics,
    # tech, and real estate - exactly the "big Chicago employer" category
    # Greenhouse/Lever startups don't cover.
    {"name": "Northern Trust", "ats": "workday", "tenant": "ntrs", "host": "wd1", "site": "northerntrust"},
    {"name": "Health Care Service Corporation (BCBS IL)", "ats": "workday", "tenant": "hcsc", "host": "wd1", "site": "HCSC_External"},
    {"name": "Baxter International", "ats": "workday", "tenant": "baxter", "host": "wd1", "site": "baxter"},
    {"name": "CNA Financial", "ats": "workday", "tenant": "cna", "host": "wd1", "site": "CNA_Careers"},
    {"name": "Allstate", "ats": "workday", "tenant": "allstate", "host": "wd5", "site": "allstate_careers"},
    {"name": "CDW", "ats": "workday", "tenant": "cdw", "host": "wd5", "site": "Careers"},
    {"name": "Abbott Laboratories", "ats": "workday", "tenant": "abbott", "host": "wd5", "site": "abbottcareers2"},
    {"name": "Zebra Technologies", "ats": "workday", "tenant": "zebra", "host": "wd501", "site": "Zebra_careers"},
    {"name": "JLL (Jones Lang LaSalle)", "ats": "workday", "tenant": "jll", "host": "wd1", "site": "jllcareers"},
    {"name": "CME Group", "ats": "workday", "tenant": "cmegroup", "host": "wd1", "site": "cme_careers"},
    {"name": "Conagra Brands", "ats": "workday", "tenant": "conagrabrands", "host": "wd1", "site": "Careers_US"},
    {"name": "LKQ Corporation", "ats": "workday", "tenant": "lkqcorp", "host": "wd5", "site": "ExternalCareerSite-LKQ"},
    {"name": "Motorola Solutions", "ats": "workday", "tenant": "motorolasolutions", "host": "wd5", "site": "Careers"},
    # Additional verified employers - Chicago-based proprietary/prop-trading
    # firms and tech companies on Greenhouse, plus more large Chicago-area
    # corporates on Workday (insurance, electronics, medical supply,
    # recruiting, auto claims/SaaS).
    {"name": "Jump Trading", "ats": "greenhouse", "token": "jumptrading"},
    {"name": "IMC Trading", "ats": "greenhouse", "token": "imc"},
    {"name": "Akuna Capital", "ats": "greenhouse", "token": "akunacapital"},
    {"name": "DV Trading", "ats": "greenhouse", "token": "dvtrading"},
    {"name": "Geneva Trading", "ats": "greenhouse", "token": "genevatrading"},
    {"name": "TransMarket Group", "ats": "greenhouse", "token": "transmarketgroup"},
    {"name": "SimpleX Trading", "ats": "greenhouse", "token": "simplextrading"},
    {"name": "Vivid Seats", "ats": "greenhouse", "token": "vividseatsllc"},
    {"name": "Beyond Finance", "ats": "greenhouse", "token": "beyondfinance"},
    {"name": "Civis Analytics", "ats": "greenhouse", "token": "civisanalytics"},
    {"name": "Chowbus", "ats": "greenhouse", "token": "chowbus"},
    {"name": "Home Chef", "ats": "greenhouse", "token": "homechef"},
    {"name": "bswift", "ats": "greenhouse", "token": "bswift"},
    {"name": "Old Republic International", "ats": "workday", "tenant": "oldrepublic", "host": "wd1", "site": "oldrepublictitle"},
    {"name": "Wintrust Financial", "ats": "workday", "tenant": "wintrust", "host": "wd1", "site": "Search"},
    {"name": "Littelfuse", "ats": "workday", "tenant": "littelfuse", "host": "wd1", "site": "Littelfuse-Careers"},
    {"name": "Medline Industries", "ats": "workday", "tenant": "medline", "host": "wd5", "site": "Medline"},
    {"name": "Heidrick & Struggles", "ats": "workday", "tenant": "heidrick", "host": "wd1", "site": "heidrickandstruggles"},
    {"name": "CCC Intelligent Solutions", "ats": "workday", "tenant": "cccis", "host": "wd1", "site": "broadbean_external"},
    # Additional verified Chicago-area employers added via 200-biggest-employers
    # expansion - every entry below was confirmed live via a real HTTP request
    # to its own public Greenhouse/Lever/Workday endpoint returning genuine,
    # non-empty posting data before being added (fintech/consumer lenders,
    # healthcare systems, insurance/financial, logistics, prop trading, and
    # professional services headquartered in or with a major Chicago-area
    # office presence).
    {"name": "OppFi (OppLoans)", "ats": "greenhouse", "token": "opploans"},
    {"name": "HealthJoy", "ats": "greenhouse", "token": "healthjoy"},
    {"name": "Rush Street Interactive", "ats": "greenhouse", "token": "rushstreetinteractive"},
    {"name": "SPINS", "ats": "greenhouse", "token": "spins"},
    {"name": "Cleo", "ats": "greenhouse", "token": "cleo"},
    {"name": "Attain", "ats": "greenhouse", "token": "attain"},
    {"name": "Basis Technologies", "ats": "lever", "token": "basis"},
    {"name": "ActiveCampaign", "ats": "lever", "token": "activecampaign"},
    {"name": "Tovala", "ats": "lever", "token": "tovala"},
    {"name": "Belvedere Trading", "ats": "lever", "token": "belvederetrading"},
    {"name": "Lessen (SMS Assist)", "ats": "lever", "token": "lessen"},
    {"name": "Rush University Medical Center", "ats": "workday", "tenant": "rush", "host": "wd501", "site": "JoinRush"},
    {"name": "Advocate Health", "ats": "workday", "tenant": "aah", "host": "wd115", "site": "External"},
    {"name": "Morningstar", "ats": "workday", "tenant": "morningstar", "host": "wd5", "site": "Confidential"},
    {"name": "Mondelez International", "ats": "workday", "tenant": "mdlz", "host": "wd3", "site": "External"},
    {"name": "Cboe Global Markets", "ats": "workday", "tenant": "cboe", "host": "wd1", "site": "External_Career_CBOE"},
    {"name": "TransUnion", "ats": "workday", "tenant": "transunion", "host": "wd5", "site": "transunion"},
    {"name": "Ventas", "ats": "workday", "tenant": "ventas", "host": "wd503", "site": "ventas_careers"},
    {"name": "Option Care Health", "ats": "workday", "tenant": "optioncare", "host": "wd1", "site": "OptionCare"},
    {"name": "Echo Global Logistics", "ats": "workday", "tenant": "echo", "host": "wd1", "site": "Echo_Logistics"},
    {"name": "BMO Harris Bank", "ats": "workday", "tenant": "bmo", "host": "wd3", "site": "External"},
    {"name": "HUB International", "ats": "workday", "tenant": "hubinternational", "host": "wd1", "site": "HUBInternational"},
    {"name": "Walsh Group", "ats": "workday", "tenant": "walshgroup", "host": "wd12", "site": "walshgroup"},
    {"name": "Guaranteed Rate", "ats": "workday", "tenant": "rate", "host": "wd108", "site": "Guaranteed_Rate_Inc_External"},
    {"name": "Nuveen", "ats": "workday", "tenant": "tiaa", "host": "wd1", "site": "Search"},
    {"name": "Options Clearing Corporation", "ats": "workday", "tenant": "theocc", "host": "wd5", "site": "careers"},
    {"name": "Guggenheim Partners", "ats": "workday", "tenant": "guggenheim", "host": "wd1", "site": "Guggenheim_Careers_Campus"},
    {"name": "Huron Consulting Group", "ats": "workday", "tenant": "huron", "host": "wd1", "site": "huroncareers"},
    {"name": "Blue Cross Blue Shield Association", "ats": "workday", "tenant": "bcbsa", "host": "wd1", "site": "Careers"},
    {"name": "Chamberlain Group", "ats": "workday", "tenant": "chamberlain", "host": "wd1", "site": "Chamberlain_Group"},
    {"name": "Tate & Lyle", "ats": "workday", "tenant": "tateandlyle", "host": "wd3", "site": "TLCareers"},
    {"name": "LaSalle Investment Management", "ats": "workday", "tenant": "jll", "host": "wd1", "site": "lasallecareers"},
    {"name": "McDermott Will & Emery", "ats": "workday", "tenant": "mwe", "host": "wd5", "site": "mwe_careers"},
    {"name": "Dover Corporation", "ats": "workday", "tenant": "dover", "host": "wd103", "site": "Dover"},
    {"name": "Edelman", "ats": "workday", "tenant": "djeholdings", "host": "wd5", "site": "edelman-careers-E200"},
    {"name": "Kemper Corporation", "ats": "workday", "tenant": "kemper", "host": "wd5", "site": "Kemper_Careers"},
    {"name": "US Foods", "ats": "workday", "tenant": "usfoods", "host": "wd1", "site": "usfoodscareersExternal"},
    {"name": "Avant", "ats": "workday", "tenant": "avant", "host": "wd503", "site": "External_Careers"},
    {"name": "Camping World / Good Sam", "ats": "workday", "tenant": "campingworld", "host": "wd5", "site": "Jobs"},
    {"name": "Shirley Ryan AbilityLab", "ats": "workday", "tenant": "sralab", "host": "wd1", "site": "SRAlabCareers"},
    # Round 2 additions - healthcare systems, law firms, prop trading/asset
    # management, suburban industrials, and banks with genuine Chicago-area
    # postings (each verified live via a Workday CXS or Greenhouse request).
    {"name": "Endeavor Health (NorthShore + Edward-Elmhurst)", "ats": "workday", "tenant": "nshs", "host": "wd1", "site": "ns-eeh"},
    {"name": "Ann & Robert H. Lurie Children's Hospital of Chicago", "ats": "workday", "tenant": "luriechildrens", "host": "wd1", "site": "externalportal"},
    {"name": "Sidley Austin", "ats": "workday", "tenant": "sidley", "host": "wd501", "site": "US"},
    {"name": "Fifth Third Bank", "ats": "workday", "tenant": "fifththird", "host": "wd5", "site": "53careers"},
    {"name": "CF Industries", "ats": "workday", "tenant": "cfindustries", "host": "wd1", "site": "careers"},
    {"name": "Brunswick Corporation", "ats": "workday", "tenant": "brunswick", "host": "wd1", "site": "search"},
    {"name": "GCM Grosvenor", "ats": "greenhouse", "token": "gcmgrosvenor"},
    {"name": "CIBC Bank USA (PrivateBank)", "ats": "workday", "tenant": "cibc", "host": "wd3", "site": "search"},
    {"name": "Duly Health and Care", "ats": "workday", "tenant": "dulyhealthandcare", "host": "wd1", "site": "Duly"},
    {"name": "Ace Hardware Corporation", "ats": "workday", "tenant": "acehardware", "host": "wd1", "site": "external"},
    {"name": "Panduit", "ats": "workday", "tenant": "panduit", "host": "wd1", "site": "International"},
    {"name": "Loyola Medicine (Trinity Health)", "ats": "workday", "tenant": "trinityhealth", "host": "wd1", "site": "Jobs"},
    # Round 3 additions - verified live via Workday CXS request (HTTP 200 +
    # jobPostings) during a Chicago-metro Workday-coverage sweep.
    {"name": "Grubhub (Wonder Group)", "ats": "workday", "tenant": "wonder", "host": "wd1", "site": "Grubhub_Careers"},
    {"name": "Methode Electronics", "ats": "workday", "tenant": "methode", "host": "wd5", "site": "methode"},
    {"name": "Sargent & Lundy", "ats": "workday", "tenant": "sargentlundy", "host": "wd503", "site": "SargentLundyCareers"},
    # Round 4 additions - new ATS types (SmartRecruiters, Taleo) added to
    # reach employers that don't run Greenhouse/Lever/Workday. Each
    # verified live via a direct request to the employer's own public API.
    {"name": "R.R. Donnelley", "ats": "smartrecruiters", "identifier": "RRDonnelley"},
    {"name": "AbbVie", "ats": "smartrecruiters", "identifier": "AbbVie"},
    {"name": "AAR Corp", "ats": "taleo", "tenant": "aarcorp", "portal": "101430233"},
    # Round 5 additions - verified live via a direct request to each
    # employer's own Greenhouse/Lever/Workday/SmartRecruiters endpoint
    # (non-empty real job postings confirmed before adding). Includes
    # Chicago-area prop trading/fintech/professional-services firms, plus
    # major national employers with confirmed Chicago-office postings.
    {"name": "Strata Decision Technology", "ats": "greenhouse", "token": "stratacareers"},
    {"name": "tastytrade", "ats": "greenhouse", "token": "tastytrade"},
    {"name": "Built In", "ats": "greenhouse", "token": "builtin"},
    {"name": "Cision", "ats": "greenhouse", "token": "cision"},
    {"name": "Showpad", "ats": "greenhouse", "token": "showpad"},
    {"name": "Keeper Security", "ats": "greenhouse", "token": "keepersecurity"},
    {"name": "Adams Street Partners", "ats": "greenhouse", "token": "adamsstreetpartners"},
    {"name": "Flow Traders", "ats": "greenhouse", "token": "flowtraders"},
    {"name": "Point72", "ats": "greenhouse", "token": "point72"},
    {"name": "Qualtrics", "ats": "greenhouse", "token": "qualtrics"},
    {"name": "Stripe", "ats": "greenhouse", "token": "stripe"},
    {"name": "Block", "ats": "greenhouse", "token": "block"},
    {"name": "Datadog", "ats": "greenhouse", "token": "datadog"},
    {"name": "Databricks", "ats": "greenhouse", "token": "databricks"},
    {"name": "Braze", "ats": "greenhouse", "token": "braze"},
    {"name": "Zoro", "ats": "greenhouse", "token": "zoro"},
    {"name": "Uber Freight", "ats": "greenhouse", "token": "uberfreight"},
    {"name": "DRW", "ats": "greenhouse", "token": "drweng"},
    {"name": "ShipBob", "ats": "greenhouse", "token": "shipbobinc"},
    {"name": "Gelber Group", "ats": "greenhouse", "token": "gelbergroup"},
    {"name": "Optiver", "ats": "greenhouse", "token": "optiverus"},
    {"name": "Energy CX", "ats": "greenhouse", "token": "energycx"},
    {"name": "iManage", "ats": "greenhouse", "token": "imanage"},
    {"name": "Prolaio", "ats": "greenhouse", "token": "prolaio"},
    {"name": "Engine", "ats": "greenhouse", "token": "engine"},
    {"name": "Smartly", "ats": "greenhouse", "token": "smartlyio"},
    {"name": "Adyen", "ats": "greenhouse", "token": "adyen"},
    {"name": "Clear Street", "ats": "greenhouse", "token": "clearstreet"},
    {"name": "McMaster-Carr", "ats": "greenhouse", "token": "mcmastercarr"},
    {"name": "Toro TMS", "ats": "greenhouse", "token": "torotms"},
    {"name": "Loadsmart", "ats": "lever", "token": "loadsmart"},
    {"name": "Purchasing Platform", "ats": "lever", "token": "purchasingplatform"},
    {"name": "Crypto.com", "ats": "lever", "token": "crypto"},
    {"name": "Ryan Specialty", "ats": "workday", "tenant": "ryansg", "host": "wd5", "site": "Ryan_Specialty_Career_Site"},
    {"name": "Xeris Biopharma", "ats": "workday", "tenant": "xerispharma", "host": "wd503", "site": "xerispharmaceuticalscareers"},
    {"name": "TopBloc", "ats": "workday", "tenant": "topbloc", "host": "wd5", "site": "TopBloc_Careers"},
    {"name": "M1 Finance", "ats": "smartrecruiters", "identifier": "M1Finance"},
    {"name": "Shippeo", "ats": "smartrecruiters", "identifier": "Shippeo"},
    {"name": "NielsenIQ", "ats": "smartrecruiters", "identifier": "NielsenIQ"},
    {"name": "AIR Communities", "ats": "smartrecruiters", "identifier": "AIRCommunities"},
    {"name": "LinkedIn", "ats": "smartrecruiters", "identifier": "LinkedIn3"},
    {"name": "Fortune Brands Innovations", "ats": "smartrecruiters", "identifier": "FortuneBrands"},
    # Round 6 additions - first wave of Ashby/Workable/Recruitee entries
    # (3 newly-added ATS types), plus a few more Greenhouse/Lever finds.
    # Each verified live via a direct request to its own public API
    # before being added.
    {"name": "Coinflow", "ats": "ashby", "slug": "Coinflow"},
    {"name": "Frontier Audio", "ats": "ashby", "slug": "frontier"},
    {"name": "FleetPulse", "ats": "ashby", "slug": "fleetpulse"},
    {"name": "Harvey", "ats": "ashby", "slug": "Harvey"},
    {"name": "Webflow", "ats": "ashby", "slug": "webflow"},
    {"name": "Grindr", "ats": "ashby", "slug": "Grindr LLC"},
    {"name": "OpenGov", "ats": "ashby", "slug": "opengov"},
    {"name": "Kong", "ats": "ashby", "slug": "kong"},
    {"name": "Renterra", "ats": "ashby", "slug": "renterra"},
    {"name": "Vinyl Equity", "ats": "ashby", "slug": "vinylequity"},
    {"name": "Horizon3.ai", "ats": "ashby", "slug": "horizon3ai"},
    {"name": "CADDi", "ats": "workable", "slug": "caddi"},
    {"name": "Albi", "ats": "workable", "slug": "albi"},
    {"name": "Braven", "ats": "workable", "slug": "braven"},
    {"name": "Diversified Services Network", "ats": "workable", "slug": "dsn"},
    {"name": "CYM Living", "ats": "workable", "slug": "cym-living"},
    {"name": "Path Construction", "ats": "workable", "slug": "path-construction"},
    {"name": "Prenosis", "ats": "recruitee", "slug": "prenosis"},
    {"name": "Vesper", "ats": "recruitee", "slug": "vesper"},
    {"name": "Makersite", "ats": "recruitee", "slug": "makersitegmbh"},
    {"name": "Aikido Security", "ats": "recruitee", "slug": "aikidosecurity"},
    {"name": "Brunswick Group", "ats": "greenhouse", "token": "brunswickgroup"},
    {"name": "C-4 Analytics", "ats": "greenhouse", "token": "c4analytics"},
    {"name": "The Brattle Group", "ats": "greenhouse", "token": "thebrattlegroup"},
    {"name": "Obra Real Estate", "ats": "greenhouse", "token": "obrarealestate"},
    {"name": "ION Group", "ats": "lever", "token": "ion"},
    {"name": "D.A. Davidson", "ats": "lever", "token": "dadavidson"},
    {"name": "Harrison Street", "ats": "lever", "token": "harrisonst"},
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


# Workday's CXS endpoint caps "limit" at 20 per page (a higher value 400s),
# so broader coverage per search term comes from paginating a few pages of
# 20 rather than asking for more per page. Its default relevance sort also
# means the first page alone is often dominated by senior/offshore roles
# that happen to rank high for a generic term like "analyst" - a few pages
# deep is needed to actually reach the Chicago/remote entry-level postings
# mixed in further down.
WORKDAY_PAGE_SIZE = 20
WORKDAY_MAX_PAGES = 3


def fetch_workday(employer):
    """Queries a company's own Workday "CXS" search API - the same public
    JSON endpoint its myworkdayjobs.com careers site calls when a visitor
    types into the job search box. No login, no scraping: this is the
    documented public search contract for Workday-hosted career sites.

    Only title/location (no full job description) comes back from the
    search-results endpoint without an extra per-job request, so filtering
    here relies on passes_filters()'s title-based entry-level/job-family
    screening - same approach already used for Lever postings that lack a
    descriptionPlain field."""
    tenant, host, site = employer["tenant"], employer["host"], employer["site"]
    base = f"https://{tenant}.{host}.myworkdayjobs.com"
    url = f"{base}/wday/cxs/{tenant}/{site}/jobs"

    seen_paths = set()
    results = []
    for query in WORKDAY_SEARCH_QUERIES:
        for page in range(WORKDAY_MAX_PAGES):
            offset = page * WORKDAY_PAGE_SIZE
            body = {"appliedFacets": {}, "limit": WORKDAY_PAGE_SIZE, "offset": offset, "searchText": query}
            data = None
            for attempt in range(3):
                try:
                    resp = requests.post(url, headers=WORKDAY_HEADERS, json=body, timeout=15)
                except requests.RequestException:
                    break
                if resp.status_code == 200:
                    try:
                        data = resp.json()
                    except ValueError:
                        data = None
                    break
                if resp.status_code == 429:
                    # Back off and retry a couple times - Workday's CXS
                    # endpoint rate-limits bursts, but a short-lived one,
                    # not a hard daily ban.
                    time.sleep(5 * (attempt + 1))
                    continue
                break
            # Pause between pages/queries/employers regardless of outcome
            # so the next request doesn't immediately re-trigger the same
            # rate limit.
            time.sleep(3)
            if not data:
                break

            postings = data.get("jobPostings", [])
            for job in postings:
                external_path = job.get("externalPath", "")
                if not external_path or external_path in seen_paths:
                    continue
                seen_paths.add(external_path)

                title = job.get("title", "")
                location = job.get("locationsText", "")
                url_ = f"{base}/en-US/{site}{external_path}"

                if not passes_filters(title, location, "", location_only=True, company=employer["name"]):
                    continue

                results.append({
                    "title": title,
                    "company": employer["name"],
                    "location": location or "Chicago, IL",
                    "url": url_,
                    "source": f"Direct - {employer['name']} (Workday)",
                    "posted": job.get("postedOn", ""),
                    "tools": detect_tools(title, ""),
                    "work_mode": detect_work_mode(title, location, ""),
                    "experience_score": experience_score(title, ""),
                    "growth_score": growth_signal_score(title, ""),
                })

            if len(postings) < WORKDAY_PAGE_SIZE:
                # Last page - no need to request further offsets for this
                # query.
                break
    return results


SMARTRECRUITERS_PAGE_SIZE = 100


def fetch_smartrecruiters(employer):
    """Queries a company's own SmartRecruiters public postings API - the
    same documented, no-auth JSON endpoint that powers its
    jobs.smartrecruiters.com careers site. Only title/location come back
    from the postings-list endpoint without an extra per-posting request,
    so - same as fetch_workday() - filtering here relies on
    passes_filters()'s title-based entry-level/job-family screening via
    location_only=True rather than paying for one extra request per
    posting (companies here can have 600-2,000+ postings)."""
    identifier = employer["identifier"]
    base = f"https://api.smartrecruiters.com/v1/companies/{identifier}/postings"

    results = []
    offset = 0
    while True:
        try:
            resp = requests.get(
                base,
                headers=HEADERS,
                params={"limit": SMARTRECRUITERS_PAGE_SIZE, "offset": offset},
                timeout=15,
            )
            if resp.status_code != 200:
                break
            data = resp.json()
        except (requests.RequestException, ValueError):
            break

        postings = data.get("content", [])
        if not postings:
            break

        for job in postings:
            title = job.get("name", "")
            location_data = job.get("location", {}) or {}
            location = location_data.get("fullLocation", "")
            url_ = f"https://jobs.smartrecruiters.com/{identifier}/{job.get('id', '')}"

            if not passes_filters(title, location, "", location_only=True, company=employer["name"]):
                continue

            results.append({
                "title": title,
                "company": employer["name"],
                "location": location or "Chicago, IL",
                "url": url_,
                "source": f"Direct - {employer['name']} (SmartRecruiters)",
                "posted": job.get("releasedDate", ""),
                "tools": detect_tools(title, ""),
                "work_mode": detect_work_mode(title, location, ""),
                "experience_score": experience_score(title, ""),
                "growth_score": growth_signal_score(title, ""),
            })

        offset += SMARTRECRUITERS_PAGE_SIZE
        total_found = data.get("totalFound", 0)
        if offset >= total_found or len(postings) < SMARTRECRUITERS_PAGE_SIZE:
            break

    return results


# Best-effort trailing "- City[, ST]" extractor applied to TITLE ONLY.
# Deliberately NOT applied to description text: Taleo job descriptions on
# at least one confirmed tenant (AAR Corp) contain generic corporate
# boilerplate mentioning Chicago on nearly every posting regardless of the
# job's actual location, which would cause false-positive Chicago matches
# if description text were used for location detection.
_TALEO_TITLE_LOCATION_RE = re.compile(r"[-\u2013]\s*([A-Za-z][A-Za-z.\s]+(?:,\s*[A-Z]{2})?)\s*$")
_TALEO_BRACKET_SUFFIX_RE = re.compile(r"\s*[\[(][^\])]*[\])]\s*$")


def _taleo_location_from_title(title):
    # Strip trailing bracketed tags like "[Urgent need job]" before looking
    # for a trailing "- City[, ST]" location suffix.
    cleaned = _TALEO_BRACKET_SUFFIX_RE.sub("", title)
    m = _TALEO_TITLE_LOCATION_RE.search(cleaned)
    return m.group(1).strip() if m else ""


def fetch_taleo(employer):
    """Queries a company's own Taleo public RSS job feed - the same
    public, keyless XML endpoint a browser calls from that company's own
    careers section. Feed caps at ~10 latest postings and has no
    structured location field, so location is derived from the title only
    (see _taleo_location_from_title - description text risks false
    Chicago-HQ-boilerplate matches)."""
    tenant = employer["tenant"]
    portal = employer["portal"]
    url = (
        f"https://{tenant}.taleo.net/careersection/feed/joblist.rss"
        f"?lang=en&portal={portal}&searchtype=3"
    )
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return []
        root = ET.fromstring(resp.content)
    except (requests.RequestException, ET.ParseError):
        return []

    results = []
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not title or not link or title.lower().startswith("more jobs"):
            continue
        description = (item.findtext("description") or "").strip()
        pub_date = (item.findtext("pubDate") or "").strip()
        location = _taleo_location_from_title(title)

        if not passes_filters(title, location, "", location_only=True, company=employer["name"]):
            continue

        results.append({
            "title": title,
            "company": employer["name"],
            "location": location or "Chicago, IL",
            "url": link,
            "source": f"Direct - {employer['name']} (Taleo)",
            "posted": pub_date,
            "tools": detect_tools(title, description),
            "work_mode": detect_work_mode(title, location, description),
            "experience_score": experience_score(title, description),
            "growth_score": growth_signal_score(title, description),
        })
    return results


def fetch_ashby(employer):
    """Queries a company's own Ashby public job-board API - the same
    documented, no-auth JSON endpoint (api.ashbyhq.com/posting-api/
    job-board/{slug}) that powers its Ashby-hosted careers page. Returns a
    full plain-text description per posting, so (unlike Workday/
    SmartRecruiters/Taleo above) filtering can use the real description
    text, not just the title."""
    slug = employer["slug"]
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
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
        location = job.get("location", "") or job.get("address", {}).get("postalAddress", {}).get("addressLocality", "")
        description = job.get("descriptionPlain", "") or ""
        url_ = job.get("jobUrl") or job.get("applyUrl", "")
        if not url_:
            continue

        if not passes_filters(title, location, description, company=employer["name"]):
            continue

        results.append({
            "title": title,
            "company": employer["name"],
            "location": location or "Chicago, IL",
            "url": url_,
            "source": f"Direct - {employer['name']} (Ashby)",
            "posted": job.get("publishedAt", ""),
            "tools": detect_tools(title, description),
            "work_mode": detect_work_mode(title, location, description),
            "experience_score": experience_score(title, description),
            "growth_score": growth_signal_score(title, description),
        })
    return results


def fetch_workable(employer):
    """Queries a company's own Workable public "widget" API
    (apply.workable.com/api/v1/widget/accounts/{slug}) - the same no-auth
    JSON endpoint its own careers page JS widget calls. Returns structured
    city/state/country fields but only a short teaser, not a full
    description, so (like Lever/Workday above) filtering relies on
    passes_filters()'s title + structured-location screening."""
    slug = employer["slug"]
    url = f"https://apply.workable.com/api/v1/widget/accounts/{slug}"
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
        city = job.get("city", "")
        state = job.get("state", "")
        location = ", ".join(p for p in (city, state) if p) or job.get("country", "")
        url_ = job.get("application_url") or job.get("url", "")
        if not url_:
            continue

        if not passes_filters(title, location, "", location_only=True, company=employer["name"]):
            continue

        results.append({
            "title": title,
            "company": employer["name"],
            "location": location or "Chicago, IL",
            "url": url_,
            "source": f"Direct - {employer['name']} (Workable)",
            "posted": job.get("published_on", ""),
            "tools": detect_tools(title, ""),
            "work_mode": detect_work_mode(title, location, ""),
            "experience_score": experience_score(title, ""),
            "growth_score": growth_signal_score(title, ""),
        })
    return results


# Recruitee's "salary" object has min/max as numbers-or-numeric-strings,
# plus a pay "period" and ISO "currency" - unlike Adzuna's API it is NOT
# pre-annualized, and it can be in a non-USD currency. Only a confident,
# known period is annualized, and only when the currency is USD (or
# unspecified, which every Chicago-area posting observed so far leaves
# blank); anything else is left as None so meets_salary_minimum() falls
# back to its own text parsing instead of risking a wrong conversion.
_RECRUITEE_PERIOD_MULTIPLIERS = {
    "hour": 2080, "hourly": 2080,
    "day": 260, "daily": 260,
    "week": 52, "weekly": 52,
    "month": 12, "monthly": 12,
    "year": 1, "yearly": 1, "annual": 1, "annually": 1,
}


def _recruitee_annual_salary(salary):
    currency = (salary.get("currency") or "").upper()
    if currency not in ("", "USD"):
        return None, None
    period = (salary.get("period") or "").lower()
    multiplier = _RECRUITEE_PERIOD_MULTIPLIERS.get(period)
    if multiplier is None:
        return None, None

    def _num(value):
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    salary_min = _num(salary.get("min"))
    salary_max = _num(salary.get("max"))
    salary_min = salary_min * multiplier if salary_min else None
    salary_max = salary_max * multiplier if salary_max else None
    return salary_min, salary_max


def fetch_recruitee(employer):
    """Queries a company's own Recruitee "Careers Site API"
    ({slug}.recruitee.com/api/offers/) - the same no-auth JSON endpoint
    that powers its Recruitee-hosted careers page. Returns a full
    description plus (when the employer has published one) a structured
    salary object, which is passed through to passes_filters() the same
    way Adzuna's numeric salary_min/salary_max is.

    Per Recruitee's own published API docs, this endpoint is slated to
    require an API token starting 2027-02-10 - until then it is openly
    public with no key, same as Greenhouse/Lever/Ashby/Workable above. If
    that date passes and this starts 401ing, it will simply return no
    results (see the try/except below) rather than breaking the scan."""
    slug = employer["slug"]
    url = f"https://{slug}.recruitee.com/api/offers/"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return []
        data = resp.json()
    except (requests.RequestException, ValueError):
        return []

    results = []
    for job in data.get("offers", []):
        title = job.get("title", "")
        location = job.get("location", "") or ", ".join(
            p for p in (job.get("city", ""), job.get("state_name", "")) if p
        )
        description = (job.get("description", "") or "") + " " + (job.get("requirements", "") or "")
        url_ = job.get("careers_apply_url") or job.get("careers_url", "")
        if not url_:
            continue

        salary_min, salary_max = _recruitee_annual_salary(job.get("salary") or {})

        if not passes_filters(title, location, description, company=employer["name"],
                               salary_min=salary_min, salary_max=salary_max):
            continue

        results.append({
            "title": title,
            "company": employer["name"],
            "location": location or "Chicago, IL",
            "url": url_,
            "source": f"Direct - {employer['name']} (Recruitee)",
            "posted": job.get("published_at", ""),
            "tools": detect_tools(title, description),
            "work_mode": detect_work_mode(title, location, description),
            "experience_score": experience_score(title, description),
            "growth_score": growth_signal_score(title, description),
        })
    return results


def _fetch_one(employer):
    if employer["ats"] == "greenhouse":
        return fetch_greenhouse(employer)
    if employer["ats"] == "lever":
        return fetch_lever(employer)
    if employer["ats"] == "workday":
        return fetch_workday(employer)
    if employer["ats"] == "smartrecruiters":
        return fetch_smartrecruiters(employer)
    if employer["ats"] == "taleo":
        return fetch_taleo(employer)
    if employer["ats"] == "ashby":
        return fetch_ashby(employer)
    if employer["ats"] == "workable":
        return fetch_workable(employer)
    if employer["ats"] == "recruitee":
        return fetch_recruitee(employer)
    return []


# Each employer is an independent host (its own Greenhouse/Lever/Workday
# tenant), so there's no shared rate limit forcing employers to be queried
# one at a time - only the pacing *within* a single employer's own
# requests (e.g. Workday's per-page sleep/backoff) matters. Running
# employers concurrently cuts this source's wall-clock time roughly
# proportionally to the worker count, since most of the previous runtime
# was simply waiting on one employer's requests before starting the next.
# Scaled up alongside EMPLOYERS growing toward ~200 entries so this
# source's wall-clock time doesn't creep back up as more employers (most
# of them slower Workday lookups) are added.
MAX_CONCURRENT_EMPLOYERS = 20


def fetch():
    results = []
    with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_EMPLOYERS) as executor:
        future_to_employer = {executor.submit(_fetch_one, employer): employer for employer in EMPLOYERS}
        for future in as_completed(future_to_employer):
            employer = future_to_employer[future]
            try:
                results.extend(future.result())
            except Exception as e:
                print(f"[direct_employers] {employer['name']} failed: {e}")
    return results
