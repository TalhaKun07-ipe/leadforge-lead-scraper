"""End-to-end waterfall pipeline combining discovery, scraping, verification, and export."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .connectors import HunterConnector
from .discovery import LocalBusinessDiscoverer
from .models import DomainVerification, EmailVerification, LeadRecord, LocalBusiness, WebsiteContactResult
from .scraper import WebsiteContactScraper
from .spreadsheet import export_spreadsheet
from .utils import extract_domain, normalize_url, unique_preserve_order
from .verifier import DomainEmailVerifier

STATUS_PRIORITY = {"valid": 0, "risky": 1, "unknown": 2, "unverified": 3, "invalid": 4}


@dataclass
class PipelineResult:
    """Outputs produced by a pipeline run."""

    leads: list[LeadRecord] = field(default_factory=list)
    email_verifications: list[EmailVerification] = field(default_factory=list)
    domain_verifications: list[DomainVerification] = field(default_factory=list)
    local_businesses: list[LocalBusiness] = field(default_factory=list)
    xlsx_path: Path | None = None
    csv_path: Path | None = None
    stage1_count: int = 0
    stage2_count: int = 0
    stage3_pages_count: int = 0
    stage_dir: Path | None = None


class LeadPipeline:
    """Coordinates local business discovery, website scraping, verification, and export."""

    def __init__(
        self,
        scraper: WebsiteContactScraper | None = None,
        verifier: DomainEmailVerifier | None = None,
        discoverer: LocalBusinessDiscoverer | None = None,
        hunter: HunterConnector | None = None,
    ) -> None:
        user_agent = os.getenv("LEAD_SCRAPER_USER_AGENT", "LeadScraperBot/1.0 (+https://example.local/bot)")
        delay = float(os.getenv("LEAD_SCRAPER_REQUEST_DELAY", "0.8"))
        timeout = float(os.getenv("LEAD_SCRAPER_TIMEOUT", "15.0"))

        self.scraper = scraper or WebsiteContactScraper(
            user_agent=user_agent,
            timeout=timeout,
            delay_seconds=delay,
        )
        self.verifier = verifier or DomainEmailVerifier()
        self.discoverer = discoverer or LocalBusinessDiscoverer(user_agent=user_agent)
        self.hunter = hunter or HunterConnector()

    def run(
        self,
        urls: list[str] | None = None,
        emails: list[str] | None = None,
        category: str = "",
        location: str = "",
        limit: int = 20,
        provider: str = "auto",
        scrape_discovered: bool = True,
        smtp_verify: bool = False,
        require_contact: bool = True,
        output_xlsx: str | Path = "output/leads.xlsx",
        output_csv: str | Path | None = "output/leads.csv",
    ) -> PipelineResult:
        """Execute configured stages and write an organized Excel workbook + CSV."""
        result = PipelineResult()
        merged_by_key: dict[str, LeadRecord] = {}
        scraped_domains: dict[str, WebsiteContactResult] = {}

        # Stage 1: Local Business Discovery (with automatic state expansion)
        if category and location:
            from .stages.stage1_discover import BusinessDiscoveryScraper
            from .stages.stage2_validate_websites import WebsiteValidator
            from .stages.stage3_crawl_sources import WebsiteSourceCrawler
            from .stages.stage4_extract_leads import ContactAndLeadExtractor

            stage_dir = Path(output_xlsx).parent / f"{Path(output_xlsx).stem}_stages"
            stage1 = BusinessDiscoveryScraper(discoverer=self.discoverer)
            businesses = stage1.run(
                category=category,
                location=location,
                limit=limit,
                provider=provider,
                expand_states=True,
                stage_dir=stage_dir,
            )
            result.local_businesses = businesses
            result.stage1_count = len(businesses)
            result.stage_dir = stage_dir

            if scrape_discovered and not urls and not emails:
                # Full 4-stage pipeline:
                # Stage 2: Keep only businesses with working websites
                stage2 = WebsiteValidator(user_agent=self.scraper.user_agent)
                validated_sites = stage2.run(businesses, stage_dir=stage_dir)
                result.stage2_count = len(validated_sites)

                # Stage 3: Multi-page & sitemap HTML source crawler
                stage3 = WebsiteSourceCrawler(
                    user_agent=self.scraper.user_agent,
                    timeout=self.scraper.timeout,
                    delay_seconds=self.scraper.delay_seconds,
                    max_pages=self.scraper.max_pages,
                    respect_robots=self.scraper.respect_robots,
                )
                crawled_bundles = stage3.run(validated_sites, stage_dir=stage_dir)
                result.stage3_pages_count = sum(len(b.pages) for b in crawled_bundles)

                # Stage 4: Extract First/Last Name, Email, Phone, Socials & verify -> CSV/XLSX
                stage4 = ContactAndLeadExtractor(verifier=self.verifier, hunter=self.hunter)
                kept_businesses = [v.business for v in validated_sites]
                leads, email_vers, domain_vers, xlsx_path, csv_path = stage4.run(
                    bundles=crawled_bundles,
                    local_businesses=kept_businesses,
                    require_contact=require_contact,
                    smtp_verify=smtp_verify,
                    output_xlsx=output_xlsx,
                    output_csv=output_csv,
                )
                if require_contact:
                    kept_domains = {l.domain for l in leads if l.domain}
                    kept_names = {l.company_name.strip().lower() for l in leads}
                    result.local_businesses = [
                        b for b in kept_businesses
                        if b.name.strip().lower() in kept_names
                        or (b.website and extract_domain(b.website) in kept_domains)
                    ]
                result.leads = leads
                result.email_verifications = email_vers
                result.domain_verifications = domain_vers
                result.xlsx_path = xlsx_path
                result.csv_path = csv_path
                return result

            for biz in businesses:
                domain = extract_domain(biz.website) if biz.website else ""
                key = domain or f"biz:{biz.name.lower()}|{biz.address.lower()}"
                socials_other: list[str] = []
                lead = merged_by_key.get(key)
                if lead is None:
                    lead = LeadRecord(
                        company_name=biz.name,
                        category=biz.category,
                        website=biz.website,
                        domain=domain,
                        all_emails=unique_preserve_order([biz.email] if biz.email else []),
                        phones=unique_preserve_order([biz.phone] if biz.phone else []),
                        address=biz.address,
                        city=biz.city,
                        source=biz.source,
                        other_socials=socials_other,
                    )
                    merged_by_key[key] = lead
                else:
                    if biz.phone:
                        lead.phones = unique_preserve_order([*lead.phones, biz.phone])
                    if biz.email:
                        lead.all_emails = unique_preserve_order([*lead.all_emails, biz.email])

        # Collect URLs to scrape (explicit + discovered websites)
        urls_to_scrape: list[str] = list(urls or [])
        if scrape_discovered:
            for biz in result.local_businesses:
                if biz.website:
                    urls_to_scrape.append(biz.website)

        # Stage 2: Company Website Contact Scraper (+ optional Hunter API)
        for raw_url in unique_preserve_order(urls_to_scrape):
            norm_url = normalize_url(raw_url)
            domain = extract_domain(norm_url)
            if not domain:
                continue
            if domain not in scraped_domains:
                scraped_domains[domain] = self.scraper.scrape(norm_url)
            scraped = scraped_domains[domain]

            combined_emails = list(scraped.emails)
            if self.hunter.enabled:
                try:
                    hunter_res = self.hunter.domain_search(domain)
                    combined_emails.extend(hunter_res.emails)
                    if hunter_res.organization and not scraped.organization_name:
                        scraped.organization_name = hunter_res.organization
                except Exception as exc:  # pragma: no cover - optional network connector
                    scraped.errors.append(f"Hunter API error: {exc}")

            linkedin_url = (scraped.socials.get("linkedin") or [""])[0]
            other_socials = [
                link
                for platform, links in scraped.socials.items()
                if platform != "linkedin"
                for link in links
            ]
            notes_parts: list[str] = []
            if scraped.robots_blocked:
                notes_parts.append("Blocked by robots.txt")
            if scraped.errors:
                notes_parts.append("; ".join(scraped.errors[:2]))
            if scraped.pages_crawled:
                notes_parts.append(f"Crawled {len(scraped.pages_crawled)} page(s)")

            lead = merged_by_key.get(domain)
            if lead is None:
                company_name = scraped.organization_name or scraped.title or domain
                lead = LeadRecord(
                    company_name=company_name[:120],
                    category=category,
                    website=scraped.url,
                    domain=domain,
                    all_emails=unique_preserve_order(combined_emails),
                    phones=unique_preserve_order(scraped.phones),
                    address=scraped.address,
                    city=location,
                    source="website_scraper",
                    linkedin=linkedin_url,
                    other_socials=unique_preserve_order(other_socials),
                    description=scraped.description[:300],
                    notes="; ".join(notes_parts),
                )
                merged_by_key[domain] = lead
            else:
                lead.all_emails = unique_preserve_order([*lead.all_emails, *combined_emails])
                lead.phones = unique_preserve_order([*lead.phones, *scraped.phones])
                if not lead.address and scraped.address:
                    lead.address = scraped.address
                if not lead.linkedin and linkedin_url:
                    lead.linkedin = linkedin_url
                lead.other_socials = unique_preserve_order([*lead.other_socials, *other_socials])
                if not lead.description and scraped.description:
                    lead.description = scraped.description[:300]
                if "website_scraper" not in lead.source:
                    lead.source = f"{lead.source}, website_scraper" if lead.source else "website_scraper"
                if notes_parts:
                    lead.notes = "; ".join(p for p in (lead.notes, *notes_parts) if p)

        # Standalone email inputs (when running verify/pipeline with direct emails)
        for raw_email in unique_preserve_order(emails or []):
            email = raw_email.strip().lower()
            domain = extract_domain(email)
            key = domain or f"email:{email}"
            lead = merged_by_key.get(key)
            if lead is None:
                lead = LeadRecord(
                    company_name=domain or email,
                    website=f"https://{domain}" if domain else "",
                    domain=domain,
                    all_emails=[email],
                    source="manual_input",
                )
                merged_by_key[key] = lead
            else:
                lead.all_emails = unique_preserve_order([*lead.all_emails, email])

        # Stage 3: Domain & Email Verification
        checked_domains: dict[str, DomainVerification] = {}
        seen_emails: set[str] = set()
        email_verifications: list[EmailVerification] = []

        for lead in merged_by_key.values():
            if lead.domain and lead.domain not in checked_domains:
                checked_domains[lead.domain] = self.verifier.verify_domain(lead.domain)

            lead_verifications: list[EmailVerification] = []
            for email in lead.all_emails:
                ev = self.verifier.verify_email(
                    email,
                    company=lead.company_name,
                    smtp_verify=smtp_verify,
                )
                lead_verifications.append(ev)
                if email.lower() not in seen_emails:
                    seen_emails.add(email.lower())
                    email_verifications.append(ev)
                if ev.domain and ev.domain not in checked_domains:
                    checked_domains[ev.domain] = self.verifier.verify_domain(ev.domain)

            if lead_verifications:
                best = min(
                    lead_verifications,
                    key=lambda item: (
                        STATUS_PRIORITY.get(item.status, 9),
                        item.domain != lead.domain,
                        item.is_role_based,
                    ),
                )
                lead.primary_email = best.email
                lead.email_status = best.status
                lead.email_type = "Role-Based" if best.is_role_based else "Direct / Personal"
                lead.mail_provider = best.mail_provider
            elif lead.domain and lead.domain in checked_domains:
                dv = checked_domains[lead.domain]
                lead.mail_provider = dv.mail_provider
                if dv.has_mx:
                    lead.notes = "; ".join(p for p in (lead.notes, f"Domain MX active ({dv.mail_provider})") if p)

        leads_list = list(merged_by_key.values())
        if require_contact:
            leads_list = [
                lead
                for lead in leads_list
                if lead.primary_email or lead.all_emails or lead.phones
            ]
            kept_names = {lead.company_name.strip().lower() for lead in leads_list}
            kept_domains = {lead.domain for lead in leads_list if lead.domain}
            result.local_businesses = [
                biz
                for biz in result.local_businesses
                if biz.phone
                or biz.email
                or biz.name.strip().lower() in kept_names
                or (biz.website and extract_domain(biz.website) in kept_domains)
            ]

        result.leads = leads_list
        result.email_verifications = email_verifications
        result.domain_verifications = list(checked_domains.values())

        # Stage 4: Export Spreadsheet
        xlsx_path, csv_path = export_spreadsheet(
            output_xlsx=output_xlsx,
            leads=result.leads,
            email_verifications=result.email_verifications,
            domain_verifications=result.domain_verifications,
            local_businesses=result.local_businesses,
            output_csv=output_csv,
        )
        result.xlsx_path = xlsx_path
        result.csv_path = csv_path
        return result
