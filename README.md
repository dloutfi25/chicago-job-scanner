# Chicago Entry-Level Job Scanner

Finds **entry-level jobs in/around Chicago** every day — data entry,
logistics, analytics, financial services, operations, admin/office,
and entry-level sales roles — screens them for common scam red flags,
and gives you a report + optional email digest. Built to stay fully
within each site's Terms of Service — no scraping of sites that
prohibit it.

## How it sources jobs

| Source | Method | Why |
|---|---|---|
| **Adzuna** | Free API (signup required) | Licensed aggregator; indexes many boards incl. Indeed-sourced listings |
| **Jooble** | Free API (signup required) | Licensed aggregator covering thousands of job sites |
| **Direct employer ATS APIs** | Official public Greenhouse/Lever JSON endpoints | Companies' own careers-page data feeds — not scraping, no aggregator middleman, no paywall |
| **Indeed** | Manual Quick Link | No free public API anymore; scraping violates their ToS and gets IPs blocked |
| **LinkedIn** | Manual Quick Link | Scraping/automation violates ToS; LinkedIn actively bans/sues scrapers |
| **Craigslist Chicago** | Manual Quick Link | Their search RSS feeds are discontinued (403); scraping HTML pages has the same ToS risk as Indeed/LinkedIn |

Every report includes a **Quick Links** section with pre-filtered Indeed,
LinkedIn, Handshake, and Craigslist search URLs across all the role
categories the scanner covers (entry level, Chicago, last 24 hours) — one
click away, fully legitimate since it's just you browsing a normal search
page. A separate **Direct Employer Applications (no paywall)** section
links straight to employer career sites via Google `site:` search against
major ATS domains.

### Direct employer ATS source (`sources/direct_employers.py`)

Queries each employer's own public Greenhouse/Lever job-board API directly
(e.g. `boards-api.greenhouse.io/v1/boards/{token}/jobs`) — the same data
that powers their own "Careers" page, intentionally exposed by the company.
Applying from these results goes straight to the employer's own apply form,
with no aggregator account wall or resume-upload paywall in the way.

Add employers to the `EMPLOYERS` list in that file as you find relevant
ones; an invalid/retired token just yields 0 jobs instead of breaking the
scan. Currently includes Chicago-area / Chicago-office companies: Sprout
Social, Relativity, Enova International, Chicago Trading Company,
project44, FourKites, Arrive Logistics, and Flexport.

## Legitimacy screening

Every job pulled via API is checked against common scam patterns before it
reaches your report (see `legitimacy.py`): upfront fees, wire transfers,
gift-card payment requests, "no interview necessary," suspiciously high pay
for data entry, vague/no company name, etc. Flagged postings are excluded
from the main report and saved separately to
`output/flagged_<date>.html` for your own review.

## Setup

1. **Install dependencies**
   ```powershell
   cd C:\Users\dylan\DataEntryJobScanner
   python -m pip install -r requirements.txt
   ```

2. **Get free API keys** (both take ~2 minutes, no cost):
   - Adzuna: https://developer.adzuna.com/ → get `APP_ID` + `APP_KEY`
   - Jooble: https://jooble.org/api/about → get `API_KEY`

3. **Configure**
   ```powershell
   Copy-Item .env.example .env
   notepad .env
   ```
   Fill in the Adzuna/Jooble keys. Optionally fill in SMTP settings to get
   an email digest (Gmail users: create an "App Password", not your real
   password — https://myaccount.google.com/apppasswords).

4. **Run it once manually**
   ```powershell
   python main.py
   ```
   Check `output/latest.html` for the report.

5. **Schedule it to run daily**
   ```powershell
   .\schedule_task.ps1
   ```
   This registers a Windows Task Scheduler job ("ChicagoDataEntryJobScanner")
   that runs every morning at 8:00 AM. Test it immediately with:
   ```powershell
   Start-ScheduledTask -TaskName "ChicagoDataEntryJobScanner"
   ```

## Output

- `output/latest.html` — always the most recent full report (open in a browser)
- `output/jobs_<date>.csv` / `.html` — dated snapshot of that day's run
- `output/new_jobs_<date>.html` — only jobs new since the previous run (what gets emailed)
- `output/flagged_<date>.html` — postings excluded for possible scam signals
- `seen_jobs.json` — dedup memory so you don't see the same listing twice
- `logs/run_history.log` — one line per run with counts

## Phone app (PWA)

The daily job list is also published as an installable web app, hosted free
on GitHub Pages and updated automatically every time the daily scan runs:

**https://dloutfi25.github.io/chicago-job-scanner/**

### Install it on your phone

- **iPhone:** open the link above in **Safari** → tap the Share icon →
  **Add to Home Screen**.
- **Android:** open the link above in **Chrome** → tap the **⋮** menu →
  **Add to Home screen** / **Install app**.

It then behaves like a normal app icon (its own window, no browser bar) and
shows a searchable, filterable list (All / New today / Hybrid Chicago /
Remote Midwest / Remote US) of today's legitimate matches. Tapping a job
opens the employer's/board's real apply page.

### How it stays updated

Each daily run (`main.py`, via the existing `schedule_task.ps1` 8 AM task)
now also writes `docs/jobs.json` and pushes it to this GitHub repo
(`publish_to_github()` in `main.py`). GitHub Pages serves whatever's in
`docs/` on the `main` branch, so the installed app shows fresh data as soon
as that push lands — no manual redeploy needed. A failed push (e.g. no
network) is logged but never blocks the scan or email digest.

The data is public (anyone with the link can view it) but isn't indexed or
promoted anywhere.

## Tuning

- Search radius/keywords: edit `where`/`what` params in `sources/adzuna.py`
  and `sources/jooble.py`.
- Entry-level/location/keyword filters: `filters.py`
- Scam-signal rules: `legitimacy.py`
