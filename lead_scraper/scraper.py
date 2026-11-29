"""Polite public company website contact scraper."""

from __future__ import annotations

import json
import re
import time
from collections import deque
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from .models import WebsiteContactResult
from .utils import (
    extract_domain,
    extract_emails_from_text,
    extract_phones_from_text,
    is_plausible_email,
    normalize_phone,
    normalize_url,
    unique_preserve_order,
)

PRIORITY_PATH_KEYWORDS = (
    "contact",
    "about",
    "team",
    "leadership",
    "people",
    "staff",
    "company",
    "impressum",
    "imprint",
    "support",
    "reach",
    "get-in-touch",
    "connect",
)

SKIP_EXTENSIONS = (
    ".pdf",
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".svg",
    ".webp",
    ".zip",
    ".rar",
    ".mp4",
    ".mp3",
    ".css",
    ".js",
    ".xml",
    ".json",
)

SOCIAL_PLATFORMS: dict[str, tuple[str, ...]] = {
    "linkedin": ("linkedin.com/company/", "linkedin.com/in/", "linkedin.com/school/"),
    "x": ("twitter.com/", "x.com/"),
    "facebook": ("facebook.com/", "fb.com/"),
    "instagram": ("instagram.com/",),
    "youtube": ("youtube.com/", "youtu.be/"),
    "github": ("github.com/",),
    "tiktok": ("tiktok.com/",),
}

SOCIAL_IGNORE_SUBSTRINGS = (
    "/sharer",
    "/share?",
    "/intent/tweet",
    "twitter.com/share",
    "facebook.com/sharer",
    "linkedin.com/sharearticle",
    "linkedin.com/sharing",
    "youtube.com/watch",
)


class WebsiteContactScraper:
    """Crawls a company's public pages (respecting robots.txt) to extract contacts."""

    def __init__(
        self,
        user_agent: str = "LeadScraperBot/1.0 (+https://example.local/bot)",
        timeout: float = 15.0,
        delay_seconds: float = 0.8,
        max_pages: int = 6,
        respect_robots: bool = True,
    ) -> None:
        self.user_agent = user_agent
        self.timeout = timeout
        self.delay_seconds = delay_seconds
        self.max_pages = max_pages
        self.respect_robots = respect_robots
        self._robots_cache: dict[str, RobotFileParser | None] = {}

    def _get_robot_parser(self, client: httpx.Client, origin: str) -> RobotFileParser | None:
        if origin in self._robots_cache:
            return self._robots_cache[origin]
        robots_url = f"{origin}/robots.txt"
        rp = RobotFileParser()
        rp.set_url(robots_url)
        try:
            resp = client.get(robots_url, timeout=min(self.timeout, 6.0))
            if resp.status_code == 200 and resp.text:
                rp.parse(resp.text.splitlines())
                self._robots_cache[origin] = rp
                return rp
        except httpx.HTTPError:
            pass
        self._robots_cache[origin] = None
        return None

    def _is_allowed(self, client: httpx.Client, url: str) -> bool:
        if not self.respect_robots:
            return True
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        rp = self._get_robot_parser(client, origin)
        if rp is None:
            return True
        return rp.can_fetch(self.user_agent, url)

    def scrape(self, raw_url: str) -> WebsiteContactResult:
        """Scrape the starting URL and prioritized internal contact/about pages."""
        start_url = normalize_url(raw_url)
        domain = extract_domain(start_url)
        result = WebsiteContactResult(url=start_url, domain=domain)
        if not start_url:
            result.errors.append("Empty URL")
            return result

        emails: list[str] = []
        phones: list[str] = []
        socials: dict[str, list[str]] = {k: [] for k in SOCIAL_PLATFORMS}
        visited: set[str] = set()
        priority_queue: deque[str] = deque()
        regular_queue: deque[str] = deque([start_url])

        headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }

        with httpx.Client(headers=headers, follow_redirects=True, timeout=self.timeout) as client:
            while (priority_queue or regular_queue) and len(result.pages_crawled) < self.max_pages:
                current_url = priority_queue.popleft() if priority_queue else regular_queue.popleft()
                canonical = current_url.split("#", 1)[0].rstrip("/") or current_url
                if canonical in visited:
                    continue
                visited.add(canonical)

                if not self._is_allowed(client, current_url):
                    if current_url == start_url:
                        result.robots_blocked = True
                    continue

                if result.pages_crawled and self.delay_seconds > 0:
                    time.sleep(self.delay_seconds)

                try:
                    resp = client.get(current_url)
                    if resp.status_code >= 400:
                        result.errors.append(f"HTTP {resp.status_code} on {current_url}")
                        continue
                    content_type = resp.headers.get("content-type", "").lower()
                    if "html" not in content_type and "xml" not in content_type:
                        continue
                except httpx.HTTPError as exc:
                    result.errors.append(f"{type(exc).__name__} on {current_url}: {exc}")
                    continue

                result.pages_crawled.append(str(resp.url))
                # Update domain if redirected to canonical host (e.g., naked -> https://...)
                final_domain = extract_domain(str(resp.url))
                if final_domain and len(result.pages_crawled) == 1:
                    result.domain = final_domain
                    domain = final_domain

                soup = BeautifulSoup(resp.text, "html.parser")
                if len(result.pages_crawled) == 1:
                    self._extract_page_metadata(soup, result)

                self._extract_json_ld(soup, result, emails, phones, socials)
                self._extract_links_and_contacts(
                    soup=soup,
                    base_url=str(resp.url),
                    target_domain=domain,
                    visited=visited,
                    priority_queue=priority_queue,
                    regular_queue=regular_queue,
                    emails=emails,
                    phones=phones,
                    socials=socials,
                )

                # Extract from visible page text (remove script/style noise first)
                for tag in soup(["script", "style", "noscript"]):
                    tag.decompose()
                visible_text = soup.get_text(separator=" ", strip=True)
                emails.extend(extract_emails_from_text(visible_text))
                phones.extend(extract_phones_from_text(visible_text))

        result.emails = unique_preserve_order(emails)
        result.phones = self._dedupe_phones(phones)
        result.socials = {k: unique_preserve_order(v) for k, v in socials.items() if v}
        return result

    @staticmethod
    def _dedupe_phones(phones: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for phone in phones:
            norm = normalize_phone(phone)
            if not norm:
                continue
            digits = re.sub(r"\D", "", norm)
            if digits not in seen:
                seen.add(digits)
                out.append(norm)
        return out

    @staticmethod
    def _extract_page_metadata(soup: BeautifulSoup, result: WebsiteContactResult) -> None:
        if soup.title and soup.title.string:
            result.title = soup.title.string.strip()
        meta_desc = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
        if meta_desc and meta_desc.get("content"):
            result.description = str(meta_desc["content"]).strip()
        og_site = soup.find("meta", attrs={"property": "og:site_name"})
        if og_site and og_site.get("content") and not result.organization_name:
            result.organization_name = str(og_site["content"]).strip()

    @staticmethod
    def _extract_json_ld(
        soup: BeautifulSoup,
        result: WebsiteContactResult,
        emails: list[str],
        phones: list[str],
        socials: dict[str, list[str]],
    ) -> None:
        for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
            raw = script.string or script.get_text()
            if not raw:
                continue
            try:
                data = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                continue

            nodes: list[dict[str, Any]] = []
            if isinstance(data, dict):
                if isinstance(data.get("@graph"), list):
                    nodes.extend(item for item in data["@graph"] if isinstance(item, dict))
                else:
                    nodes.append(data)
            elif isinstance(data, list):
                nodes.extend(item for item in data if isinstance(item, dict))

            for node in nodes:
                if not result.organization_name and isinstance(node.get("name"), str):
                    result.organization_name = node["name"].strip()
                if isinstance(node.get("email"), str):
                    candidate = node["email"].replace("mailto:", "").strip().lower()
                    if is_plausible_email(candidate):
                        emails.append(candidate)
                if isinstance(node.get("telephone"), str):
                    norm = normalize_phone(node["telephone"])
                    if norm:
                        phones.append(norm)
                addr = node.get("address")
                if isinstance(addr, dict) and not result.address:
                    parts = [
                        str(addr.get(k, "")).strip()
                        for k in ("streetAddress", "addressLocality", "addressRegion", "postalCode", "addressCountry")
                    ]
                    joined = ", ".join(p for p in parts if p)
                    if joined:
                        result.address = joined
                elif isinstance(addr, str) and not result.address:
                    result.address = addr.strip()

                same_as = node.get("sameAs")
                if isinstance(same_as, list):
                    for link in same_as:
                        if isinstance(link, str):
                            _classify_social(link, socials)

    @staticmethod
    def _extract_links_and_contacts(
        soup: BeautifulSoup,
        base_url: str,
        target_domain: str,
        visited: set[str],
        priority_queue: deque[str],
        regular_queue: deque[str],
        emails: list[str],
        phones: list[str],
        socials: dict[str, list[str]],
    ) -> None:
        for anchor in soup.find_all("a", href=True):
            href = str(anchor["href"]).strip()
            if not href or href.startswith(("#", "javascript:")):
                continue
            lower_href = href.lower()

            if lower_href.startswith("mailto:"):
                raw_email = href[7:].split("?", 1)[0].strip().lower()
                if is_plausible_email(raw_email):
                    emails.append(raw_email)
                continue

            if lower_href.startswith("tel:"):
                norm_phone = normalize_phone(href[4:].split("?", 1)[0])
                if norm_phone:
                    phones.append(norm_phone)
                continue

            absolute = urljoin(base_url, href)
            if _classify_social(absolute, socials):
                continue

            link_domain = extract_domain(absolute)
            if not link_domain or link_domain != target_domain:
                continue

            parsed = urlparse(absolute)
            if parsed.scheme not in ("http", "https"):
                continue
            path_lower = parsed.path.lower()
            if any(path_lower.endswith(ext) for ext in SKIP_EXTENSIONS):
                continue

            clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
            canonical = clean_url.rstrip("/") or clean_url
            if canonical in visited:
                continue

            anchor_text = anchor.get_text(" ", strip=True).lower()
            if any(kw in path_lower or kw in anchor_text for kw in PRIORITY_PATH_KEYWORDS):
                if clean_url not in priority_queue:
                    priority_queue.append(clean_url)
            elif len(regular_queue) < 20 and clean_url not in regular_queue:
                regular_queue.append(clean_url)


def _classify_social(url: str, socials: dict[str, list[str]]) -> bool:
    lower = url.lower()
    if any(ignored in lower for ignored in SOCIAL_IGNORE_SUBSTRINGS):
        return False
    for platform, patterns in SOCIAL_PLATFORMS.items():
        if any(pat in lower for pat in patterns):
            cleaned = url.split("#", 1)[0].split("?", 1)[0].rstrip("/")
            socials[platform].append(cleaned)
            return True
    return False
