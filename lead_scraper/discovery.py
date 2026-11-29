"""Local business discovery using OpenStreetMap (free, no key) or Google Places API."""

from __future__ import annotations

import os
import re
import time
from typing import Any

import httpx

from .models import LocalBusiness
from .utils import normalize_url

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URLS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)
GOOGLE_PLACES_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"

# Maps user-friendly category keywords to OpenStreetMap key=value pairs
OSM_CATEGORY_TAGS: dict[str, list[tuple[str, str]]] = {
    "restaurant": [("amenity", "restaurant")],
    "restaurants": [("amenity", "restaurant")],
    "cafe": [("amenity", "cafe")],
    "coffee": [("amenity", "cafe")],
    "coffee shop": [("amenity", "cafe")],
    "bakery": [("shop", "bakery")],
    "bar": [("amenity", "bar"), ("amenity", "pub")],
    "dentist": [("amenity", "dentist"), ("healthcare", "dentist")],
    "doctor": [("amenity", "doctors"), ("healthcare", "doctor")],
    "clinic": [("amenity", "clinic"), ("healthcare", "clinic")],
    "hospital": [("amenity", "hospital")],
    "pharmacy": [("amenity", "pharmacy")],
    "veterinarian": [("amenity", "veterinary")],
    "vet": [("amenity", "veterinary")],
    "gym": [("leisure", "fitness_centre"), ("leisure", "sports_centre")],
    "fitness": [("leisure", "fitness_centre")],
    "salon": [("shop", "hairdresser"), ("shop", "beauty")],
    "barber": [("shop", "hairdresser")],
    "hotel": [("tourism", "hotel")],
    "plumber": [("craft", "plumber")],
    "electrician": [("craft", "electrician")],
    "carpenter": [("craft", "carpenter")],
    "roofer": [("craft", "roofer")],
    "hvac": [("craft", "hvac")],
    "lawyer": [("office", "lawyer")],
    "attorney": [("office", "lawyer")],
    "law firm": [("office", "lawyer")],
    "accountant": [("office", "accountant")],
    "accounting": [("office", "accountant")],
    "real estate": [("office", "estate_agent")],
    "realtor": [("office", "estate_agent")],
    "insurance": [("office", "insurance")],
    "agency": [("office", "advertising_agency"), ("office", "company")],
    "software": [("office", "it"), ("office", "company")],
    "it": [("office", "it")],
    "auto repair": [("shop", "car_repair")],
    "auto body": [("shop", "car_repair")],
    "mechanic": [("shop", "car_repair")],
    "tire shop": [("shop", "tyres")],
    "auto parts": [("shop", "car_parts")],
    "car dealer": [("shop", "car")],
    "car wash": [("amenity", "car_wash")],
    "bank": [("amenity", "bank")],
    "school": [("amenity", "school")],
    "supermarket": [("shop", "supermarket")],
    "florist": [("shop", "florist")],
    "bookstore": [("shop", "books")],
}


def _escape_overpass_regex(text: str) -> str:
    return re.escape(text.strip()).replace('"', '\\"')


class LocalBusinessDiscoverer:
    """Discovers local businesses by category and location."""

    def __init__(
        self,
        user_agent: str = "LeadScraperBot/1.0 (+https://example.local/bot)",
        google_api_key: str | None = None,
        timeout: float = 25.0,
    ) -> None:
        self.user_agent = user_agent
        self.google_api_key = (google_api_key or os.getenv("GOOGLE_PLACES_API_KEY", "")).strip()
        self.timeout = timeout

    def discover(
        self,
        category: str,
        location: str,
        limit: int = 25,
        provider: str = "auto",
    ) -> list[LocalBusiness]:
        """Search for local businesses using Google Places (if configured) or OpenStreetMap."""
        chosen = provider.lower().strip()
        if chosen == "auto":
            chosen = "google" if self.google_api_key else "osm"

        if chosen == "google":
            if not self.google_api_key:
                raise ValueError("GOOGLE_PLACES_API_KEY is required for provider='google'.")
            return self._discover_google_places(category=category, location=location, limit=limit)
        if chosen in ("osm", "openstreetmap"):
            return self._discover_osm(category=category, location=location, limit=limit)
        raise ValueError(f"Unsupported discovery provider: {provider}")

    def _discover_osm(self, category: str, location: str, limit: int) -> list[LocalBusiness]:
        headers = {"User-Agent": self.user_agent, "Accept": "application/json"}
        with httpx.Client(headers=headers, timeout=self.timeout, follow_redirects=True) as client:
            # 1. Geocode location via Nominatim
            geo_resp = client.get(
                NOMINATIM_URL,
                params={"q": location, "format": "jsonv2", "limit": 1},
            )
            geo_resp.raise_for_status()
            geo_results = geo_resp.json()
            if not geo_results:
                return []

            place = geo_results[0]
            bbox = place.get("boundingbox")
            if not bbox or len(bbox) != 4:
                return []
            # Nominatim returns [south, north, west, east]
            south, north, west, east = map(float, bbox)
            # Keep bounding box compact (~15-20km across) so Overpass responds quickly
            lat = float(place["lat"])
            lon = float(place["lon"])
            if abs(north - south) > 0.22 or abs(east - west) > 0.22:
                south, north = lat - 0.10, lat + 0.10
                west, east = lon - 0.10, lon + 0.10

            overpass_query = self._build_overpass_query(
                category=category,
                south=south,
                west=west,
                north=north,
                east=east,
                limit=max(limit * 2, 30),
            )

            time.sleep(1.0)  # Polite pause between Nominatim and Overpass
            elements: list[dict[str, Any]] = []
            last_error: Exception | None = None
            for endpoint in OVERPASS_URLS:
                try:
                    op_resp = client.post(
                        endpoint,
                        data={"data": overpass_query},
                        timeout=min(self.timeout, 8.0),
                    )
                    op_resp.raise_for_status()
                    elements = op_resp.json().get("elements", [])
                    last_error = None
                    break
                except (httpx.HTTPError, ValueError) as exc:
                    last_error = exc
                    continue

            if not elements:
                # Fallback to Nominatim bounded POI search with extratags when Overpass is busy or empty
                return self._discover_nominatim_fallback(
                    client=client,
                    category=category,
                    location=location,
                    south=south,
                    west=west,
                    north=north,
                    east=east,
                    limit=limit,
                )

        businesses: list[LocalBusiness] = []
        seen_keys: set[tuple[str, str]] = set()
        for el in elements:
            tags = el.get("tags") or {}
            name = str(tags.get("name", "")).strip()
            if not name:
                continue

            addr_parts = [
                str(tags.get("addr:housenumber", "")).strip(),
                str(tags.get("addr:street", "")).strip(),
            ]
            street_line = " ".join(p for p in addr_parts if p)
            city = str(tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:suburb") or "").strip()
            postcode = str(tags.get("addr:postcode", "")).strip()
            country = str(tags.get("addr:country", "")).strip()
            full_address = ", ".join(p for p in (street_line, city, postcode, country) if p)

            website_raw = str(tags.get("website") or tags.get("contact:website") or tags.get("url") or "").strip()
            website = normalize_url(website_raw) if website_raw else ""
            phone = str(tags.get("phone") or tags.get("contact:phone") or "").strip()
            email = str(tags.get("email") or tags.get("contact:email") or "").strip().lower()
            detected_cat = (
                str(
                    tags.get("amenity")
                    or tags.get("shop")
                    or tags.get("office")
                    or tags.get("craft")
                    or tags.get("healthcare")
                    or tags.get("tourism")
                    or tags.get("leisure")
                    or category
                )
                .replace("_", " ")
                .strip()
            )

            dedupe_key = (name.lower(), street_line.lower())
            if dedupe_key in seen_keys:
                continue
            seen_keys.add(dedupe_key)

            center = el.get("center") or {}
            lat = el.get("lat") if el.get("lat") is not None else center.get("lat")
            lon = el.get("lon") if el.get("lon") is not None else center.get("lon")

            businesses.append(
                LocalBusiness(
                    name=name,
                    category=detected_cat,
                    address=full_address,
                    city=city or location,
                    postcode=postcode,
                    country=country,
                    phone=phone,
                    website=website,
                    email=email,
                    opening_hours=str(tags.get("opening_hours", "")).strip(),
                    latitude=float(lat) if lat is not None else None,
                    longitude=float(lon) if lon is not None else None,
                    source="openstreetmap",
                    source_id=f"{el.get('type', 'node')}/{el.get('id', '')}",
                )
            )
            if len(businesses) >= limit:
                break

        return businesses

    @staticmethod
    def _build_overpass_query(
        category: str,
        south: float,
        west: float,
        north: float,
        east: float,
        limit: int,
    ) -> str:
        bbox = f"{south:.6f},{west:.6f},{north:.6f},{east:.6f}"
        cat_lower = category.strip().lower()
        tag_pairs = OSM_CATEGORY_TAGS.get(cat_lower)
        clauses: list[str] = []

        if tag_pairs:
            for key, value in tag_pairs:
                clauses.append(f'nw["{key}"="{value}"]["name"]({bbox});')
        else:
            pattern = _escape_overpass_regex(category.replace(" ", "[ _-]"))
            for key in ("amenity", "shop", "office", "craft", "healthcare", "tourism", "leisure", "name"):
                clauses.append(f'nw["{key}"~"{pattern}",i]["name"]({bbox});')

        body = "\n  ".join(clauses)
        return f"[out:json][timeout:10];\n(\n  {body}\n);\nout center {limit};"

    @staticmethod
    def _discover_nominatim_fallback(
        client: httpx.Client,
        category: str,
        location: str,
        south: float,
        west: float,
        north: float,
        east: float,
        limit: int,
    ) -> list[LocalBusiness]:
        viewbox = f"{west:.6f},{north:.6f},{east:.6f},{south:.6f}"
        cat_lower = category.strip().lower()
        tag_pairs = OSM_CATEGORY_TAGS.get(cat_lower)
        queries: list[str] = []
        if tag_pairs:
            for key, value in tag_pairs:
                queries.append(f"[{key}={value}]")
        queries.append(category.strip())

        businesses: list[LocalBusiness] = []
        seen_keys: set[tuple[str, str]] = set()
        for q in queries:
            if len(businesses) >= limit:
                break
            time.sleep(1.0)
            resp = client.get(
                NOMINATIM_URL,
                params={
                    "q": q,
                    "viewbox": viewbox,
                    "bounded": 1,
                    "format": "jsonv2",
                    "extratags": 1,
                    "addressdetails": 1,
                    "limit": min(max(limit, 1), 40),
                },
            )
            resp.raise_for_status()
            for item in resp.json():
                name = str(item.get("name") or "").strip()
                if not name:
                    continue
                extratags = item.get("extratags") or {}
                addr = item.get("address") or {}
                street = " ".join(
                    p for p in (str(addr.get("house_number") or "").strip(), str(addr.get("road") or "").strip()) if p
                )
                dedupe_key = (name.lower(), street.lower())
                if dedupe_key in seen_keys:
                    continue
                seen_keys.add(dedupe_key)

                city = str(addr.get("city") or addr.get("town") or addr.get("village") or location)
                postcode = str(addr.get("postcode") or "")
                country = str(addr.get("country") or "")
                display_addr = ", ".join(p for p in (street, city, postcode, country) if p) or str(
                    item.get("display_name") or ""
                )
                website_raw = str(
                    extratags.get("website") or extratags.get("contact:website") or extratags.get("url") or ""
                ).strip()
                businesses.append(
                    LocalBusiness(
                        name=name,
                        category=str(item.get("type") or category).replace("_", " "),
                        address=display_addr,
                        city=city,
                        postcode=postcode,
                        country=country,
                        phone=str(extratags.get("phone") or extratags.get("contact:phone") or "").strip(),
                        website=normalize_url(website_raw) if website_raw else "",
                        email=str(extratags.get("email") or extratags.get("contact:email") or "").strip().lower(),
                        opening_hours=str(extratags.get("opening_hours") or "").strip(),
                        latitude=float(item["lat"]) if item.get("lat") is not None else None,
                        longitude=float(item["lon"]) if item.get("lon") is not None else None,
                        source="openstreetmap_nominatim",
                        source_id=f"{item.get('osm_type', 'node')}/{item.get('osm_id', '')}",
                    )
                )
                if len(businesses) >= limit:
                    break
        return businesses

    def _discover_google_places(self, category: str, location: str, limit: int) -> list[LocalBusiness]:
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.google_api_key,
            "X-Goog-FieldMask": (
                "places.id,places.displayName,places.formattedAddress,"
                "places.nationalPhoneNumber,places.internationalPhoneNumber,"
                "places.websiteUri,places.primaryTypeDisplayName,places.location"
            ),
        }
        payload = {
            "textQuery": f"{category} in {location}".strip(),
            "pageSize": min(max(limit, 1), 20),
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(GOOGLE_PLACES_SEARCH_URL, headers=headers, json=payload)
            resp.raise_for_status()
            places = resp.json().get("places", [])

        businesses: list[LocalBusiness] = []
        for place in places[:limit]:
            display_name = (place.get("displayName") or {}).get("text", "")
            if not display_name:
                continue
            loc = place.get("location") or {}
            website = place.get("websiteUri") or ""
            businesses.append(
                LocalBusiness(
                    name=display_name,
                    category=(place.get("primaryTypeDisplayName") or {}).get("text", category),
                    address=place.get("formattedAddress", ""),
                    city=location,
                    phone=place.get("internationalPhoneNumber") or place.get("nationalPhoneNumber") or "",
                    website=normalize_url(website) if website else "",
                    latitude=loc.get("latitude"),
                    longitude=loc.get("longitude"),
                    source="google_places",
                    source_id=str(place.get("id", "")),
                )
            )
        return businesses
