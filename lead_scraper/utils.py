"""Shared normalization, extraction, and deduplication utilities."""

from __future__ import annotations

import re
from collections.abc import Iterable
from urllib.parse import urlparse, urlunparse

EMAIL_REGEX = re.compile(
    r"(?<![a-zA-Z0-9._%+-])([a-zA-Z0-9._%+-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+)(?![a-zA-Z0-9._%+-])"
)

OBFUSCATED_EMAIL_REGEX = re.compile(
    r"([a-zA-Z0-9._%+-]+)\s*(?:\[\s*at\s*\]|\(\s*at\s*\)|\s+at\s+)\s*([a-zA-Z0-9-]+(?:\s*(?:\[\s*dot\s*\]|\(\s*dot\s*\))\s*[a-zA-Z0-9-]+|\.[a-zA-Z0-9-]+)+)",
    re.IGNORECASE,
)

PHONE_REGEX = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)|\d{2,4})[\s.-]\d{3,4}[\s.-]\d{4}(?!\d)|(?<!\d)\+\d{1,3}[\s.-]?(?:\(\d{2,4}\)|\d{2,4})[\s.-]?\d{3,4}[\s.-]?\d{3,4}(?!\d)"
)

INVALID_EMAIL_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".webp",
    ".ico",
    ".css",
    ".js",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".pdf",
    ".mp4",
    ".mp3",
}

PLACEHOLDER_EMAIL_DOMAINS = {
    "example.com",
    "example.org",
    "example.net",
    "domain.com",
    "yourdomain.com",
    "email.com",
    "test.com",
    "sentry.io",
    "sentry.wixpress.com",
    "wixpress.com",
    "w3.org",
    "schema.org",
}


def unique_preserve_order(items: Iterable[str]) -> list[str]:
    """Deduplicate non-empty strings while preserving insertion order."""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        cleaned = item.strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


def normalize_url(raw_url: str) -> str:
    """Ensure a URL or domain string has a valid http(s) scheme and clean path."""
    url = raw_url.strip()
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    parsed = urlparse(url)
    scheme = parsed.scheme.lower() or "https"
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    return urlunparse((scheme, netloc, path, "", parsed.query, ""))


def extract_domain(url_or_domain: str) -> str:
    """Extract lowercase root/host domain without scheme, port, or leading www."""
    value = url_or_domain.strip().lower()
    if not value:
        return ""
    if "@" in value and not value.startswith(("http://", "https://")):
        value = value.split("@", 1)[1]
    if "://" not in value:
        value = f"https://{value}"
    netloc = urlparse(value).netloc.lower()
    host = netloc.split(":", 1)[0]
    if host.startswith("www."):
        host = host[4:]
    return host


def is_plausible_email(email: str) -> bool:
    """Filter out asset filenames, placeholders, and malformed email candidates."""
    cleaned = email.strip().lower()
    if "@" not in cleaned or len(cleaned) > 254:
        return False
    local, _, domain = cleaned.partition("@")
    if not local or not domain or "." not in domain:
        return False
    if domain in PLACEHOLDER_EMAIL_DOMAINS:
        return False
    if any(cleaned.endswith(ext) for ext in INVALID_EMAIL_EXTENSIONS):
        return False
    tld = domain.rsplit(".", 1)[-1]
    if len(tld) < 2 or not tld.isalpha():
        return False
    return True


def extract_emails_from_text(text: str) -> list[str]:
    """Extract standard and simple obfuscated emails from visible text."""
    candidates: list[str] = []
    for match in EMAIL_REGEX.findall(text):
        cleaned = match.strip(".,;:!?\"'()[]<>").lower()
        if is_plausible_email(cleaned):
            candidates.append(cleaned)

    for local, domain_raw in OBFUSCATED_EMAIL_REGEX.findall(text):
        domain = re.sub(r"\s*(?:\[\s*dot\s*\]|\(\s*dot\s*\))\s*", ".", domain_raw, flags=re.IGNORECASE)
        domain = re.sub(r"\s+", "", domain).lower()
        candidate = f"{local.strip().lower()}@{domain}"
        if is_plausible_email(candidate):
            candidates.append(candidate)

    return unique_preserve_order(candidates)


def normalize_phone(raw_phone: str) -> str:
    """Clean and validate a candidate phone number string."""
    cleaned = re.sub(r"[^\d+()\-.\s]", "", raw_phone).strip()
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) < 7 or len(digits) > 15:
        return ""
    # Avoid matching dates like 2024-01-01 or 01.02.2025
    if re.fullmatch(r"(?:19|20)\d{2}[-./]\d{2}[-./]\d{2}", cleaned):
        return ""
    # Collapse repeated whitespace
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def extract_phones_from_text(text: str) -> list[str]:
    """Extract and deduplicate plausible phone numbers from text."""
    results: list[str] = []
    seen_digits: set[str] = set()
    for match in PHONE_REGEX.findall(text):
        normalized = normalize_phone(match)
        if not normalized:
            continue
        digits = re.sub(r"\D", "", normalized)
        if digits not in seen_digits:
            seen_digits.add(digits)
            results.append(normalized)
    return results
