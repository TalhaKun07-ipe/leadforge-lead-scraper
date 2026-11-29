"""Stage 1: Business Discovery Scraper (local places & directories)."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path

from ..discovery import LocalBusinessDiscoverer
from ..models import LocalBusiness
from .states import expand_location_queries


class BusinessDiscoveryScraper:
    """Stage 1: Finds businesses for a category + location (auto-expanding states)."""

    def __init__(self, discoverer: LocalBusinessDiscoverer | None = None) -> None:
        self.discoverer = discoverer or LocalBusinessDiscoverer()

    def run(
        self,
        category: str,
        location: str,
        limit: int = 30,
        provider: str = "auto",
        expand_states: bool = True,
        stage_dir: str | Path | None = None,
    ) -> list[LocalBusiness]:
        """Discover businesses and optionally persist Stage 1 JSON & CSV."""
        locations = expand_location_queries(location) if expand_states else [location.strip()]
        per_city_limit = min(max(limit, 10), 40)
        businesses: list[LocalBusiness] = []
        seen: set[tuple[str, str]] = set()

        for loc in locations:
            if len(businesses) >= limit:
                break
            found = self.discoverer.discover(
                category=category,
                location=loc,
                limit=per_city_limit,
                provider=provider,
            )
            for biz in found:
                key = (biz.name.strip().lower(), biz.address.strip().lower())
                if key in seen:
                    continue
                seen.add(key)
                businesses.append(biz)
                if len(businesses) >= limit:
                    break

        if stage_dir is not None:
            self.save(businesses, stage_dir)

        return businesses

    @staticmethod
    def save(businesses: list[LocalBusiness], stage_dir: str | Path) -> tuple[Path, Path]:
        out_dir = Path(stage_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        json_path = out_dir / "stage1_businesses.json"
        csv_path = out_dir / "stage1_businesses.csv"

        json_path.write_text(
            json.dumps([asdict(b) for b in businesses], indent=2),
            encoding="utf-8",
        )

        headers = [
            "name", "category", "address", "city", "postcode", "country",
            "phone", "website", "email", "opening_hours", "latitude", "longitude",
            "source", "source_id",
        ]
        with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            for b in businesses:
                writer.writerow([
                    b.name, b.category, b.address, b.city, b.postcode, b.country,
                    b.phone, b.website, b.email, b.opening_hours,
                    b.latitude if b.latitude is not None else "",
                    b.longitude if b.longitude is not None else "",
                    b.source, b.source_id,
                ])
        return json_path, csv_path
