"""Stage 2: Website Validator — keeps only businesses with live, working website links."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx

from ..models import LocalBusiness
from ..utils import extract_domain, normalize_url


@dataclass
class ValidatedWebsiteBusiness:
    """A business from Stage 1 verified to have a working HTTP(S) website."""

    business: LocalBusiness
    website: str
    final_url: str
    domain: str
    http_status: int


class WebsiteValidator:
    """Stage 2: Filters Stage 1 businesses to those with live, reachable websites."""

    def __init__(
        self,
        user_agent: str = "LeadScraperBot/1.0 (+https://example.local/bot)",
        timeout: float = 10.0,
    ) -> None:
        self.user_agent = user_agent
        self.timeout = timeout

    def check_url(self, client: httpx.Client, raw_url: str) -> tuple[bool, str, int]:
        """Return (is_working, final_url, status_code) for a candidate URL."""
        url = normalize_url(raw_url)
        if not url:
            return False, "", 0
        try:
            resp = client.head(url)
            if resp.status_code in (403, 405, 406, 501) or resp.status_code >= 400:
                resp = client.get(url)
            if 200 <= resp.status_code < 400:
                return True, str(resp.url), resp.status_code
            return False, str(resp.url), resp.status_code
        except httpx.HTTPError:
            return False, url, 0

    def run(
        self,
        businesses: list[LocalBusiness],
        stage_dir: str | Path | None = None,
    ) -> list[ValidatedWebsiteBusiness]:
        """Validate websites and return only businesses with working links."""
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        validated: list[ValidatedWebsiteBusiness] = []
        seen_domains: set[str] = set()

        with httpx.Client(headers=headers, follow_redirects=True, timeout=self.timeout) as client:
            for biz in businesses:
                if not biz.website:
                    continue
                is_working, final_url, status_code = self.check_url(client, biz.website)
                if not is_working:
                    continue
                domain = extract_domain(final_url) or extract_domain(biz.website)
                if not domain or domain in seen_domains:
                    continue
                seen_domains.add(domain)
                validated.append(
                    ValidatedWebsiteBusiness(
                        business=biz,
                        website=normalize_url(biz.website),
                        final_url=final_url,
                        domain=domain,
                        http_status=status_code,
                    )
                )

        if stage_dir is not None:
            self.save(validated, stage_dir)

        return validated

    @staticmethod
    def save(items: list[ValidatedWebsiteBusiness], stage_dir: str | Path) -> tuple[Path, Path]:
        out_dir = Path(stage_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        json_path = out_dir / "stage2_working_websites.json"
        csv_path = out_dir / "stage2_working_websites.csv"

        json_path.write_text(
            json.dumps([asdict(item) for item in items], indent=2),
            encoding="utf-8",
        )
        with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["shop_name", "domain", "final_url", "http_status", "phone", "address", "city"])
            for item in items:
                writer.writerow([
                    item.business.name,
                    item.domain,
                    item.final_url,
                    item.http_status,
                    item.business.phone,
                    item.business.address,
                    item.business.city,
                ])
        return json_path, csv_path
