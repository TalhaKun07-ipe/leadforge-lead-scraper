"""CLI entry point for the Lead Discovery, Scraping, Verification & Spreadsheet tool."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from dotenv import load_dotenv

from lead_scraper.pipeline import LeadPipeline


def _load_lines_from_file(file_path: str | None) -> list[str]:
    if not file_path:
        return []
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    items: list[str] = []
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            for row in reader:
                if not row:
                    continue
                val = row[0].strip()
                if val and val.lower() not in ("url", "website", "domain", "email"):
                    items.append(val)
    else:
        for line in path.read_text(encoding="utf-8").splitlines():
            cleaned = line.strip()
            if cleaned and not cleaned.startswith("#"):
                items.append(cleaned)
    return items


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lead-scraper",
        description="Discover local businesses, scrape public company contacts, verify domains/emails, and export organized Excel spreadsheets.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. Full waterfall pipeline
    p_pipe = sub.add_parser(
        "pipeline",
        help="Run local business discovery + website contact scraping + verification -> Excel/CSV.",
    )
    p_pipe.add_argument("--category", default="", help='Business category, e.g. "dentist", "coffee shop", "plumber"')
    p_pipe.add_argument("--location", default="", help='City/area to search, e.g. "Austin, TX"')
    p_pipe.add_argument("--limit", type=int, default=15, help="Max local businesses to fetch (default: 15)")
    p_pipe.add_argument("--provider", choices=("auto", "osm", "google"), default="auto", help="Local discovery provider")
    p_pipe.add_argument("--urls", nargs="*", default=[], help="Additional website URLs or domains to scrape")
    p_pipe.add_argument("--input", help="Optional .txt or .csv file containing URLs/domains")
    p_pipe.add_argument("--no-scrape-discovered", action="store_true", help="Skip scraping websites of discovered local businesses")
    p_pipe.add_argument("--smtp-verify", action="store_true", help="Enable best-effort SMTP RCPT TO check (port 25)")
    p_pipe.add_argument("--include-no-contact", action="store_true", help="Include places that have neither phone numbers nor emails")
    p_pipe.add_argument("-o", "--output", default="output/leads.xlsx", help="Output Excel .xlsx path (default: output/leads.xlsx)")
    p_pipe.add_argument("--csv", default="output/leads.csv", help="Output CSV path (default: output/leads.csv)")

    # 2. Local business discovery
    p_disc = sub.add_parser(
        "discover",
        help="Discover local businesses by category & location (and optionally scrape their websites).",
    )
    p_disc.add_argument("--category", required=True, help='Business category, e.g. "dentist", "restaurant", "lawyer"')
    p_disc.add_argument("--location", required=True, help='City/area, e.g. "Seattle, WA"')
    p_disc.add_argument("--limit", type=int, default=20, help="Max businesses to return (default: 20)")
    p_disc.add_argument("--provider", choices=("auto", "osm", "google"), default="auto", help="Discovery provider")
    p_disc.add_argument("--no-scrape", action="store_true", help="Only collect directory listing data without crawling websites")
    p_disc.add_argument("--smtp-verify", action="store_true", help="Enable best-effort SMTP RCPT TO check")
    p_disc.add_argument("--include-no-contact", action="store_true", help="Include places that have neither phone numbers nor emails")
    p_disc.add_argument("-o", "--output", default="output/local_leads.xlsx", help="Output Excel .xlsx path")
    p_disc.add_argument("--csv", default="output/local_leads.csv", help="Output CSV path")

    # 3. Website contact scraper
    p_scrape = sub.add_parser(
        "scrape",
        help="Scrape public contact info (emails, phones, socials) from company websites + verify emails.",
    )
    p_scrape.add_argument("urls", nargs="*", help="One or more URLs or domains (e.g. stripe.com https://example.org)")
    p_scrape.add_argument("--input", help="Optional .txt or .csv file containing URLs/domains")
    p_scrape.add_argument("--max-pages", type=int, default=6, help="Max pages to crawl per site (default: 6)")
    p_scrape.add_argument("--smtp-verify", action="store_true", help="Enable best-effort SMTP RCPT TO check")
    p_scrape.add_argument("-o", "--output", default="output/scraped_leads.xlsx", help="Output Excel .xlsx path")
    p_scrape.add_argument("--csv", default="output/scraped_leads.csv", help="Output CSV path")

    # 4. Domain & email verification
    p_verify = sub.add_parser(
        "verify",
        help="Verify emails and/or domains (syntax, DNS/MX, SPF, mail provider, optional SMTP).",
    )
    p_verify.add_argument("targets", nargs="*", help="Emails or domains to verify")
    p_verify.add_argument("--input", help="Optional .txt or .csv file containing emails or domains")
    p_verify.add_argument("--smtp-verify", action="store_true", help="Enable best-effort SMTP RCPT TO check")
    p_verify.add_argument("-o", "--output", default="output/verified_leads.xlsx", help="Output Excel .xlsx path")
    p_verify.add_argument("--csv", default="output/verified_leads.csv", help="Output CSV path")

    # 5. Browser-based Web UI
    p_ui = sub.add_parser("ui", help="Launch the browser-based Lead Scraper UI.")
    p_ui.add_argument("--host", default="127.0.0.1", help="Host to bind (default: 127.0.0.1)")
    p_ui.add_argument("--port", type=int, default=8000, help="Port to listen on (default: 8000)")

    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)
    pipeline = LeadPipeline()

    if args.command == "pipeline":
        urls = list(args.urls) + _load_lines_from_file(args.input)
        if not urls and not (args.category and args.location):
            parser.error("Provide --category and --location, or --urls / --input.")
        res = pipeline.run(
            urls=urls,
            category=args.category,
            location=args.location,
            limit=args.limit,
            provider=args.provider,
            scrape_discovered=not args.no_scrape_discovered,
            smtp_verify=args.smtp_verify,
            require_contact=not args.include_no_contact,
            output_xlsx=args.output,
            output_csv=args.csv,
        )
    elif args.command == "discover":
        res = pipeline.run(
            category=args.category,
            location=args.location,
            limit=args.limit,
            provider=args.provider,
            scrape_discovered=not args.no_scrape,
            smtp_verify=args.smtp_verify,
            require_contact=not args.include_no_contact,
            output_xlsx=args.output,
            output_csv=args.csv,
        )
    elif args.command == "scrape":
        urls = list(args.urls) + _load_lines_from_file(args.input)
        if not urls:
            parser.error("Provide at least one URL/domain or --input file.")
        pipeline.scraper.max_pages = args.max_pages
        res = pipeline.run(
            urls=urls,
            smtp_verify=args.smtp_verify,
            output_xlsx=args.output,
            output_csv=args.csv,
        )
    elif args.command == "verify":
        targets = list(args.targets) + _load_lines_from_file(args.input)
        if not targets:
            parser.error("Provide at least one email/domain or --input file.")
        emails = [t for t in targets if "@" in t]
        domains = [t for t in targets if "@" not in t]
        # Verify domains directly without scraping when running `verify`
        res = pipeline.run(
            urls=[],
            emails=emails,
            smtp_verify=args.smtp_verify,
            require_contact=False,
            output_xlsx=args.output,
            output_csv=args.csv,
        )
        if domains:
            # Also audit standalone domains
            from lead_scraper.models import LeadRecord
            from lead_scraper.spreadsheet import export_spreadsheet
            from lead_scraper.utils import extract_domain

            for d in domains:
                dom = extract_domain(d)
                dv = pipeline.verifier.verify_domain(dom)
                if not any(x.domain == dom for x in res.domain_verifications):
                    res.domain_verifications.append(dv)
                if not any(x.domain == dom for x in res.leads):
                    res.leads.append(
                        LeadRecord(
                            company_name=dom,
                            website=f"https://{dom}",
                            domain=dom,
                            mail_provider=dv.mail_provider,
                            source="domain_verify",
                            notes="MX Active" if dv.has_mx else (dv.error or "No MX records"),
                        )
                    )
            export_spreadsheet(
                output_xlsx=args.output,
                leads=res.leads,
                email_verifications=res.email_verifications,
                domain_verifications=res.domain_verifications,
                local_businesses=res.local_businesses,
                output_csv=args.csv,
            )
    elif args.command == "ui":
        import uvicorn

        uvicorn.run("lead_scraper.web:app", host=args.host, port=args.port, reload=False)
        return 0
    else:  # pragma: no cover
        parser.print_help()
        return 1

    print(f"Leads exported: {len(res.leads)}")
    print(f"Emails verified: {len(res.email_verifications)}")
    print(f"Domains checked: {len(res.domain_verifications)}")
    print(f"Local businesses found: {len(res.local_businesses)}")
    print(f"Excel workbook: {res.xlsx_path}")
    if res.csv_path:
        print(f"CSV file: {res.csv_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
