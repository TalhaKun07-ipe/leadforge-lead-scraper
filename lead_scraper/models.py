"""Data models for lead discovery, scraping, verification, and export."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")


@dataclass
class LocalBusiness:
    """Represents a business discovered from a local directory/maps source."""

    name: str
    category: str = ""
    address: str = ""
    city: str = ""
    postcode: str = ""
    country: str = ""
    phone: str = ""
    website: str = ""
    email: str = ""
    opening_hours: str = ""
    latitude: float | None = None
    longitude: float | None = None
    source: str = "openstreetmap"
    source_id: str = ""


@dataclass
class WebsiteContactResult:
    """Contact information and metadata scraped from a company's public website."""

    url: str
    domain: str
    title: str = ""
    description: str = ""
    organization_name: str = ""
    address: str = ""
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    socials: dict[str, list[str]] = field(default_factory=dict)
    pages_crawled: list[str] = field(default_factory=list)
    robots_blocked: bool = False
    errors: list[str] = field(default_factory=list)


@dataclass
class DomainVerification:
    """DNS/MX/SPF verification details for a domain."""

    domain: str
    resolves: bool = False
    has_mx: bool = False
    mx_records: list[str] = field(default_factory=list)
    mail_provider: str = ""
    has_spf: bool = False
    spf_record: str = ""
    error: str = ""


@dataclass
class EmailVerification:
    """Verification status and metadata for an individual email address."""

    email: str
    domain: str
    company: str = ""
    syntax_valid: bool = False
    is_role_based: bool = False
    is_disposable: bool = False
    domain_has_mx: bool = False
    mx_records: list[str] = field(default_factory=list)
    mail_provider: str = ""
    has_spf: bool = False
    smtp_status: str = "skipped"
    status: str = "unknown"  # valid | risky | invalid | unknown
    reason: str = ""


@dataclass
class LeadRecord:
    """Unified, deduplicated lead row for master spreadsheet output."""

    company_name: str
    category: str = ""
    website: str = ""
    domain: str = ""
    first_name: str = ""
    last_name: str = ""
    primary_email: str = ""
    all_emails: list[str] = field(default_factory=list)
    email_status: str = "unverified"
    email_type: str = ""
    mail_provider: str = ""
    phones: list[str] = field(default_factory=list)
    address: str = ""
    city: str = ""
    source: str = ""
    linkedin: str = ""
    other_socials: list[str] = field(default_factory=list)
    description: str = ""
    notes: str = ""
    discovered_at: str = field(default_factory=utc_now_iso)
