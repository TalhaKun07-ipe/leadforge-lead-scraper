"""Optional official API connectors (e.g., Hunter.io domain search)."""

from __future__ import annotations

import os
from dataclasses import dataclass

import httpx


@dataclass
class HunterDomainResult:
    """Emails and organization info returned by Hunter.io Domain Search API."""

    domain: str
    organization: str = ""
    emails: list[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.emails is None:
            self.emails = []


class HunterConnector:
    """Official Hunter.io API v2 connector (active only when HUNTER_API_KEY is set)."""

    BASE_URL = "https://api.hunter.io/v2"

    def __init__(self, api_key: str | None = None, timeout: float = 15.0) -> None:
        self.api_key = (api_key or os.getenv("HUNTER_API_KEY", "")).strip()
        self.timeout = timeout

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def domain_search(self, domain: str, limit: int = 10) -> HunterDomainResult:
        """Query Hunter.io Domain Search API for a given domain."""
        if not self.enabled:
            return HunterDomainResult(domain=domain)
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(
                f"{self.BASE_URL}/domain-search",
                params={"domain": domain, "api_key": self.api_key, "limit": limit},
            )
            resp.raise_for_status()
            data = resp.json().get("data") or {}
        emails = [
            str(item.get("value", "")).strip().lower()
            for item in (data.get("emails") or [])
            if item.get("value")
        ]
        return HunterDomainResult(
            domain=domain,
            organization=str(data.get("organization") or "").strip(),
            emails=emails,
        )
