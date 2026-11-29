"""Stage 4: Contact, Person Name (First/Last), Email & Social Extractor + Verification."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup, Comment

from ..connectors import HunterConnector
from ..models import DomainVerification, EmailVerification, LeadRecord, LocalBusiness
from ..scraper import SOCIAL_PLATFORMS, _classify_social
from ..spreadsheet import export_spreadsheet
from ..utils import (
    extract_emails_from_text,
    extract_phones_from_text,
    is_plausible_email,
    normalize_phone,
    unique_preserve_order,
)
from ..verifier import ROLE_PREFIXES, DomainEmailVerifier
from .stage3_crawl_sources import CrawledSiteBundle

STATUS_PRIORITY = {"valid": 0, "risky": 1, "unknown": 2, "unverified": 3, "invalid": 4}

ROLE_NAME_BEFORE_REGEX = re.compile(
    r"(?:owner|founder|co-founder|president|ceo|manager|director|proprietor)\s*[:\-–—]\s*([A-Z][a-z]{1,20})\s+([A-Z][a-z]{1,24})\b"
)
ROLE_NAME_AFTER_REGEX = re.compile(
    r"\b([A-Z][a-z]{1,20})\s+([A-Z][a-z]{1,24})\s*(?:,|[-–—|])\s*(?:owner|founder|co-founder|president|ceo|service manager|general manager|manager|director)\b",
    re.IGNORECASE,
)


def decode_cfemail(encoded_hex: str) -> str:
    """Decode Cloudflare's public data-cfemail XOR-obfuscated email attribute."""
    raw = encoded_hex.strip()
    if len(raw) < 4 or len(raw) % 2 != 0:
        return ""
    try:
        key = int(raw[:2], 16)
        chars = [chr(int(raw[i : i + 2], 16) ^ key) for i in range(2, len(raw), 2)]
        candidate = "".join(chars).strip().lower()
        return candidate if is_plausible_email(candidate) else ""
    except ValueError:
        return ""


def infer_name_from_email(email: str) -> tuple[str, str]:
    """Infer (first_name, last_name) from personal email patterns like john.doe@domain.com."""
    if "@" not in email:
        return "", ""
    local = email.split("@", 1)[0].split("+", 1)[0].lower()
    if local in ROLE_PREFIXES:
        return "", ""
    parts = [p for p in re.split(r"[._-]+", local) if p.isalpha() and 2 <= len(p) <= 20]
    if len(parts) == 2:
        return parts[0].capitalize(), parts[1].capitalize()
    return "", ""


def _split_full_name(full_name: str) -> tuple[str, str]:
    tokens = [t for t in re.split(r"\s+", full_name.strip()) if t]
    if len(tokens) >= 2:
        return tokens[0], tokens[-1]
    return "", ""


class ContactAndLeadExtractor:
    """Stage 4: Extracts names, emails, phones, socials from crawled sources and exports CSV/XLSX."""

    def __init__(
        self,
        verifier: DomainEmailVerifier | None = None,
        hunter: HunterConnector | None = None,
    ) -> None:
        self.verifier = verifier or DomainEmailVerifier()
        self.hunter = hunter or HunterConnector()

    def extract_from_bundle(self, bundle: CrawledSiteBundle) -> LeadRecord:
        emails: list[str] = [bundle.directory_email] if bundle.directory_email else []
        phones: list[str] = [bundle.directory_phone] if bundle.directory_phone else []
        socials: dict[str, list[str]] = {k: [] for k in SOCIAL_PLATFORMS}
        first_name = ""
        last_name = ""
        description = ""
        address = bundle.address

        for page in bundle.pages:
            soup = BeautifulSoup(page.html, "html.parser")

            if not description:
                meta_desc = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
                if meta_desc and meta_desc.get("content"):
                    description = str(meta_desc["content"]).strip()

            # 1. Cloudflare data-cfemail attributes
            for cf_tag in soup.find_all(attrs={"data-cfemail": True}):
                decoded = decode_cfemail(str(cf_tag.get("data-cfemail", "")))
                if decoded:
                    emails.append(decoded)

            # 2. mailto:, tel:, and social links
            for anchor in soup.find_all("a", href=True):
                href = str(anchor["href"]).strip()
                lower = href.lower()
                if lower.startswith("mailto:"):
                    em = href[7:].split("?", 1)[0].strip().lower()
                    if is_plausible_email(em):
                        emails.append(em)
                elif lower.startswith("tel:"):
                    ph = normalize_phone(href[4:].split("?", 1)[0])
                    if ph:
                        phones.append(ph)
                else:
                    _classify_social(href, socials)

            # 3. JSON-LD Organization & Person extraction
            for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
                raw = script.string or script.get_text()
                if not raw:
                    continue
                try:
                    data = json.loads(raw)
                except (json.JSONDecodeError, TypeError):
                    continue
                nodes = self._flatten_json_ld(data)
                for node in nodes:
                    if isinstance(node.get("email"), str):
                        em = node["email"].replace("mailto:", "").strip().lower()
                        if is_plausible_email(em):
                            emails.append(em)
                    if isinstance(node.get("telephone"), str):
                        ph = normalize_phone(node["telephone"])
                        if ph:
                            phones.append(ph)
                    same_as = node.get("sameAs")
                    if isinstance(same_as, list):
                        for link in same_as:
                            if isinstance(link, str):
                                _classify_social(link, socials)
                    if not first_name and not last_name:
                        fn, ln = self._extract_person_from_json_ld(node)
                        if fn and ln:
                            first_name, last_name = fn, ln

            # 4. Visible text extraction (strip style/script/comments to avoid font/theme author emails)
            for comment in soup.find_all(string=lambda s: isinstance(s, Comment)):
                comment.extract()
            for tag in soup(["script", "style", "noscript"]):
                tag.decompose()
            visible_text = soup.get_text(separator=" ", strip=True)
            emails.extend(extract_emails_from_text(visible_text))
            phones.extend(extract_phones_from_text(visible_text))

            # Also scan cleaned HTML (without style/script/comments) for data-attribute emails
            cleaned_html = str(soup).replace("\\u003e", " ").replace("\\u003c", " ")
            emails.extend(extract_emails_from_text(cleaned_html))

            if not first_name and not last_name:
                m1 = ROLE_NAME_BEFORE_REGEX.search(visible_text)
                if m1:
                    first_name, last_name = m1.group(1), m1.group(2)
                else:
                    m2 = ROLE_NAME_AFTER_REGEX.search(visible_text)
                    if m2:
                        first_name, last_name = m2.group(1).capitalize(), m2.group(2).capitalize()

        if self.hunter.enabled and bundle.domain:
            try:
                hunter_res = self.hunter.domain_search(bundle.domain)
                emails.extend(hunter_res.emails)
            except Exception:
                pass

        deduped_emails = unique_preserve_order(emails)
        if not first_name and not last_name:
            for em in deduped_emails:
                fn, ln = infer_name_from_email(em)
                if fn and ln:
                    first_name, last_name = fn, ln
                    break

        linkedin_url = (socials.get("linkedin") or [""])[0]
        other_socials = unique_preserve_order(
            link for platform, links in socials.items() if platform != "linkedin" for link in links
        )
        notes = f"Crawled {len(bundle.pages)} page(s)" if bundle.pages else "; ".join(bundle.errors[:2])

        return LeadRecord(
            company_name=bundle.shop_name,
            category=bundle.category,
            website=bundle.website,
            domain=bundle.domain,
            first_name=first_name,
            last_name=last_name,
            all_emails=deduped_emails,
            phones=self._dedupe_phones(phones),
            address=address,
            city=bundle.city,
            source=f"{bundle.source}, website_scraper" if bundle.source else "website_scraper",
            linkedin=linkedin_url,
            other_socials=other_socials,
            description=description[:300],
            notes=notes,
        )

    def run(
        self,
        bundles: list[CrawledSiteBundle],
        local_businesses: list[LocalBusiness] | None = None,
        require_contact: bool = True,
        smtp_verify: bool = False,
        output_xlsx: str | Path = "output/leads.xlsx",
        output_csv: str | Path | None = "output/leads.csv",
    ) -> tuple[list[LeadRecord], list[EmailVerification], list[DomainVerification], Path, Path | None]:
        """Extract leads from crawled bundles, verify emails/domains, and export CSV & XLSX."""
        leads = [self.extract_from_bundle(b) for b in bundles]
        if require_contact:
            leads = [l for l in leads if l.all_emails or l.phones]

        checked_domains: dict[str, DomainVerification] = {}
        email_verifications: list[EmailVerification] = []
        seen_emails: set[str] = set()

        for lead in leads:
            if lead.domain and lead.domain not in checked_domains:
                checked_domains[lead.domain] = self.verifier.verify_domain(lead.domain)
            lead_evs: list[EmailVerification] = []
            for em in lead.all_emails:
                ev = self.verifier.verify_email(em, company=lead.company_name, smtp_verify=smtp_verify)
                lead_evs.append(ev)
                if em.lower() not in seen_emails:
                    seen_emails.add(em.lower())
                    email_verifications.append(ev)
                if ev.domain and ev.domain not in checked_domains:
                    checked_domains[ev.domain] = self.verifier.verify_domain(ev.domain)
            if lead_evs:
                best = min(
                    lead_evs,
                    key=lambda x: (STATUS_PRIORITY.get(x.status, 9), x.domain != lead.domain, x.is_role_based),
                )
                lead.primary_email = best.email
                lead.email_status = best.status
                lead.email_type = "Role-Based" if best.is_role_based else "Direct / Personal"
                lead.mail_provider = best.mail_provider
            elif lead.domain and lead.domain in checked_domains:
                lead.mail_provider = checked_domains[lead.domain].mail_provider

        xlsx_path, csv_path = export_spreadsheet(
            output_xlsx=output_xlsx,
            leads=leads,
            email_verifications=email_verifications,
            domain_verifications=list(checked_domains.values()),
            local_businesses=local_businesses or [],
            output_csv=output_csv,
        )
        return leads, email_verifications, list(checked_domains.values()), xlsx_path, csv_path

    @staticmethod
    def _flatten_json_ld(data: Any) -> list[dict[str, Any]]:
        nodes: list[dict[str, Any]] = []
        if isinstance(data, dict):
            if isinstance(data.get("@graph"), list):
                nodes.extend(item for item in data["@graph"] if isinstance(item, dict))
            else:
                nodes.append(data)
        elif isinstance(data, list):
            nodes.extend(item for item in data if isinstance(item, dict))
        return nodes

    @staticmethod
    def _extract_person_from_json_ld(node: dict[str, Any]) -> tuple[str, str]:
        node_type = str(node.get("@type") or "").lower()
        if node_type == "person":
            gn = str(node.get("givenName") or "").strip()
            fn = str(node.get("familyName") or "").strip()
            if gn and fn:
                return gn, fn
            if isinstance(node.get("name"), str):
                return _split_full_name(node["name"])
        for key in ("founder", "employee", "author"):
            sub = node.get(key)
            if isinstance(sub, dict):
                gn = str(sub.get("givenName") or "").strip()
                fn = str(sub.get("familyName") or "").strip()
                if gn and fn:
                    return gn, fn
                if isinstance(sub.get("name"), str):
                    return _split_full_name(sub["name"])
        return "", ""

    @staticmethod
    def _dedupe_phones(phones: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for p in phones:
            norm = normalize_phone(p)
            if not norm:
                continue
            digits = re.sub(r"\D", "", norm)
            if digits not in seen:
                seen.add(digits)
                out.append(norm)
        return out
