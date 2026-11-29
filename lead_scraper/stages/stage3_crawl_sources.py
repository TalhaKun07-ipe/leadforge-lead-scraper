"""Stage 3: Multi-page Website Source & Sitemap Crawler."""

from __future__ import annotations

import json
import re
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from ..utils import extract_domain, normalize_url
from .stage2_validate_websites import ValidatedWebsiteBusiness

PRIORITY_PATH_KEYWORDS = (
    "contact",
    "about",
    "team",
    "staff",
    "leadership",
    "people",
    "our-team",
    "meet-the-team",
    "company",
    "impressum",
    "imprint",
    "support",
    "reach",
    "get-in-touch",
    "connect",
    "privacy",
    "terms",
)

SKIP_EXTENSIONS = (
    ".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp",
    ".zip", ".rar", ".mp4", ".mp3", ".css", ".js", ".json",
)


@dataclass
class CrawledPage:
    """Raw source and text captured from a single crawled page."""

    url: str
    html: str
    title: str = ""


@dataclass
class CrawledSiteBundle:
    """All crawled page sources for a validated business website."""

    shop_name: str
    website: str
    domain: str
    city: str = ""
    address: str = ""
    directory_phone: str = ""
    directory_email: str = ""
    category: str = ""
    source: str = ""
    pages: list[CrawledPage] = field(default_factory=list)
    robots_blocked: bool = False
    errors: list[str] = field(default_factory=list)


class WebsiteSourceCrawler:
    """Stage 3: Crawls multiple pages and sitemaps of working websites to collect HTML sources."""

    def __init__(
        self,
        user_agent: str = "LeadScraperBot/1.0 (+https://example.local/bot)",
        timeout: float = 15.0,
        delay_seconds: float = 0.5,
        max_pages: int = 8,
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
            resp = client.get(robots_url, timeout=min(self.timeout, 5.0))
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
        return True if rp is None else rp.can_fetch(self.user_agent, url)

    def _discover_sitemap_urls(self, client: httpx.Client, origin: str, target_domain: str) -> list[str]:
        """Check sitemap.xml for contact/about/team/staff pages."""
        sitemap_url = f"{origin}/sitemap.xml"
        found: list[str] = []
        try:
            resp = client.get(sitemap_url, timeout=min(self.timeout, 6.0))
            if resp.status_code != 200 or "<loc>" not in resp.text:
                return []
            for loc in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", resp.text, flags=re.IGNORECASE):
                if extract_domain(loc) != target_domain:
                    continue
                lower = loc.lower()
                if any(kw in lower for kw in PRIORITY_PATH_KEYWORDS):
                    found.append(loc)
                    if len(found) >= 8:
                        break
        except httpx.HTTPError:
            pass
        return found

    def crawl_site(self, item: ValidatedWebsiteBusiness) -> CrawledSiteBundle:
        start_url = normalize_url(item.final_url or item.website)
        domain = item.domain or extract_domain(start_url)
        bundle = CrawledSiteBundle(
            shop_name=item.business.name,
            website=start_url,
            domain=domain,
            city=item.business.city,
            address=item.business.address,
            directory_phone=item.business.phone,
            directory_email=item.business.email,
            category=item.business.category,
            source=item.business.source,
        )

        visited: set[str] = set()
        priority_queue: deque[str] = deque()
        regular_queue: deque[str] = deque([start_url])

        headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }

        with httpx.Client(headers=headers, follow_redirects=True, timeout=self.timeout) as client:
            parsed_start = urlparse(start_url)
            origin = f"{parsed_start.scheme}://{parsed_start.netloc}"
            for sm_url in self._discover_sitemap_urls(client, origin, domain):
                priority_queue.append(sm_url)

            while (priority_queue or regular_queue) and len(bundle.pages) < self.max_pages:
                current_url = priority_queue.popleft() if priority_queue else regular_queue.popleft()
                canonical = current_url.split("#", 1)[0].rstrip("/") or current_url
                if canonical in visited:
                    continue
                visited.add(canonical)

                if not self._is_allowed(client, current_url):
                    if current_url == start_url:
                        bundle.robots_blocked = True
                    continue

                if bundle.pages and self.delay_seconds > 0:
                    time.sleep(self.delay_seconds)

                try:
                    resp = client.get(current_url)
                    if resp.status_code >= 400:
                        bundle.errors.append(f"HTTP {resp.status_code} on {current_url}")
                        continue
                    ctype = resp.headers.get("content-type", "").lower()
                    if "html" not in ctype and "xml" not in ctype:
                        continue
                except httpx.HTTPError as exc:
                    bundle.errors.append(f"{type(exc).__name__} on {current_url}")
                    continue

                soup = BeautifulSoup(resp.text, "html.parser")
                title = soup.title.string.strip() if soup.title and soup.title.string else ""
                bundle.pages.append(CrawledPage(url=str(resp.url), html=resp.text, title=title))

                for anchor in soup.find_all("a", href=True):
                    href = str(anchor["href"]).strip()
                    if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
                        continue
                    absolute = urljoin(str(resp.url), href)
                    if extract_domain(absolute) != domain:
                        continue
                    parsed = urlparse(absolute)
                    if parsed.scheme not in ("http", "https"):
                        continue
                    path_lower = parsed.path.lower()
                    if any(path_lower.endswith(ext) for ext in SKIP_EXTENSIONS):
                        continue
                    clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
                    canon = clean_url.rstrip("/") or clean_url
                    if canon in visited:
                        continue
                    anchor_text = anchor.get_text(" ", strip=True).lower()
                    if any(kw in path_lower or kw in anchor_text for kw in PRIORITY_PATH_KEYWORDS):
                        if clean_url not in priority_queue:
                            priority_queue.append(clean_url)
                    elif len(regular_queue) < 20 and clean_url not in regular_queue:
                        regular_queue.append(clean_url)

        return bundle

    def run(
        self,
        validated_businesses: list[ValidatedWebsiteBusiness],
        stage_dir: str | Path | None = None,
    ) -> list[CrawledSiteBundle]:
        """Crawl all validated websites and optionally save Stage 3 JSON."""
        bundles = [self.crawl_site(item) for item in validated_businesses]
        if stage_dir is not None:
            self.save(bundles, stage_dir)
        return bundles

    @staticmethod
    def save(bundles: list[CrawledSiteBundle], stage_dir: str | Path) -> Path:
        out_dir = Path(stage_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        json_path = out_dir / "stage3_crawled_sources.json"
        # Save structured metadata + bounded HTML per page so files remain fast to inspect
        serializable = []
        for b in bundles:
            d = asdict(b)
            d["pages"] = [
                {"url": p.url, "title": p.title, "html_length": len(p.html)}
                for p in b.pages
            ]
            serializable.append(d)
        json_path.write_text(json.dumps(serializable, indent=2), encoding="utf-8")
        return json_path
