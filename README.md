# LeadForge — 4-Stage Lead Discovery, Contact Scraper & Verification System

A modular Python & FastAPI tool for discovering local businesses, validating working websites, crawling public contact/team pages, verifying email deliverability (DNS/MX/SPF), and exporting organized **Excel (`.xlsx`)** and **CSV (`.csv`)** lead sheets.

---

## Architecture (4-Stage Pipeline)

1. **Stage 1 — Business Discovery** (`lead_scraper/stages/stage1_discover.py`)
   - Searches local businesses by category and city/state (auto-expands US state names/codes like `Florida` or `SD` across major cities).
   - Uses **Google Places API (New)** when `GOOGLE_PLACES_API_KEY` is set in `.env`, or **OpenStreetMap** (Overpass + Nominatim) out-of-the-box with zero API keys.
   - Saves `stage1_businesses.json` & `stage1_businesses.csv`.
2. **Stage 2 — Working Website Validator** (`lead_scraper/stages/stage2_validate_websites.py`)
   - Filters Stage 1 results to businesses with live, reachable HTTP(S) websites (`200 <= status < 400`).
   - Saves `stage2_working_websites.json` & `stage2_working_websites.csv`.
3. **Stage 3 — Multi-Page & Sitemap Source Crawler** (`lead_scraper/stages/stage3_crawl_sources.py`)
   - Respects `robots.txt` and per-host delays.
   - Checks `sitemap.xml` and crawls `/contact`, `/about`, `/team`, `/staff`, `/leadership`, `/privacy`, and `/terms` pages.
   - Saves `stage3_crawled_sources.json`.
4. **Stage 4 — Contact, Name & Email Extractor + Export** (`lead_scraper/stages/stage4_extract_leads.py`)
   - Extracts **Shop/Company Name**, **Website**, **First Name / Last Name** (from JSON-LD `Person`, team/about role patterns, and personal email patterns), **Emails** (`mailto:`, visible text, Cloudflare `data-cfemail` decoding), **Phone Numbers**, and **Social Links**.
   - Verifies emails via syntax, role/disposable checks, DNS/MX/SPF, mail provider detection (Google Workspace, Microsoft 365, Mimecast, etc.), and optional SMTP `RCPT TO` (`--smtp-verify`).
   - Exports a multi-tab `.xlsx` workbook (`Leads`, `Email Verification`, `Domain Checks`, `Local Businesses`, `Summary`) and a `.csv` file.

---

## Setup Guide (Windows / macOS / Linux)

### 1. Clone the repository
```bash
git clone <YOUR_REPO_URL>
cd leadforge-lead-scraper
```

### 2. Create a Python virtual environment & install dependencies
**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -r requirements.txt
```

### 3. Optional API Keys (`.env`)
The tool works out-of-the-box with zero API keys. For higher website/phone coverage on local business searches, copy `.env.example` to `.env` and add your keys:
```powershell
copy .env.example .env
```
- `GOOGLE_PLACES_API_KEY` — Enables Google Places API (New) in Stage 1.
- `HUNTER_API_KEY` — Enables optional Hunter.io domain enrichment in Stage 4.
- `LEAD_SCRAPER_REQUEST_DELAY` — Delay in seconds between page requests on the same host (default `0.8`).

---

## Usage

### Option A: Browser-Based Web UI (Recommended)
```powershell
.\.venv\Scripts\python.exe main.py ui --port 8000
```
Open **http://127.0.0.1:8000** in your browser to:
- Run **4-Stage Pipeline**, **Websites**, or **Verify** jobs.
- Toggle **Require phone or email** (excludes rows without contact info).
- Filter results (`All`, `Has Email`, `Has Phone`, `Has Website`) and inspect `Leads`, `Email Verification`, and `Domain Checks`.
- Download `.xlsx` or `.csv` spreadsheets directly.

### Option B: Command Line (CLI)

**Full 4-stage pipeline (supports city or full US state):**
```powershell
.\.venv\Scripts\python.exe main.py pipeline --category "auto repair" --location "South Dakota" --limit 50 -o output/sd_auto.xlsx --csv output/sd_auto.csv
```

**Scrape specific company websites (or pass `--input domains.txt`):**
```powershell
.\.venv\Scripts\python.exe main.py scrape stripe.com linear.app -o output/companies.xlsx --csv output/companies.csv
```

**Verify emails and/or domains:**
```powershell
.\.venv\Scripts\python.exe main.py verify contact@python.org python.org -o output/verified.xlsx --csv output/verified.csv
```

---

## Running Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Responsible Use
This tool only accesses public web pages and official/public APIs, respects `robots.txt` and rate limits, and does not bypass authentication or CAPTCHAs. When using extracted contacts for outreach, comply with applicable laws (such as CAN-SPAM and GDPR).
