"""Unit and integration tests for lead_scraper modules."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
from openpyxl import load_workbook

from lead_scraper.discovery import LocalBusinessDiscoverer
from lead_scraper.models import LocalBusiness
from lead_scraper.pipeline import LeadPipeline
from lead_scraper.scraper import WebsiteContactScraper
from lead_scraper.utils import extract_domain, extract_emails_from_text, extract_phones_from_text, normalize_url
from lead_scraper.verifier import DomainEmailVerifier, identify_mail_provider


def test_utils_email_and_phone_extraction() -> None:
    text = (
        "Reach us at hello@acme-corp.com or sales [at] acme-corp [dot] com. "
        "Ignore logo@2x.png and test@example.com. "
        "Call +1 (512) 555-0199 or 2025-11-29 or zip 78712 512-840."
    )
    emails = extract_emails_from_text(text)
    assert emails == ["hello@acme-corp.com", "sales@acme-corp.com"]

    phones = extract_phones_from_text(text)
    assert phones == ["+1 (512) 555-0199"]
    assert extract_domain("https://www.Acme-Corp.com/contact?ref=1") == "acme-corp.com"
    assert normalize_url("acme-corp.com") == "https://acme-corp.com/"


def test_website_scraper_crawls_contact_and_respects_robots(tmp_path: Path) -> None:
    pages = {
        "https://acme.test/robots.txt": (200, "text/plain", "User-agent: *\nDisallow: /private/\n"),
        "https://acme.test/": (
            200,
            "text/html",
            """
            <html>
              <head>
                <title>Acme Corp</title>
                <meta name="description" content="Widget engineering experts.">
                <script type="application/ld+json">
                  {"@type": "Organization", "name": "Acme Corp", "sameAs": ["https://www.linkedin.com/company/acme-corp"]}
                </script>
              </head>
              <body>
                <a href="/contact">Contact Us</a>
                <a href="/private/secret">Private</a>
              </body>
            </html>
            """,
        ),
        "https://acme.test/contact": (
            200,
            "text/html",
            """
            <html><body>
              <a href="mailto:jane.doe@acme.test">Email Jane</a>
              <a href="tel:+1-512-555-0142">Call</a>
              <a href="https://x.com/acmecorp">X</a>
            </body></html>
            """,
        ),
        "https://acme.test/private/secret": (
            200,
            "text/html",
            "<html><body>hidden@acme.test</body></html>",
        ),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        entry = pages.get(str(request.url))
        if entry is None:
            return httpx.Response(404, text="Not Found")
        status, ctype, body = entry
        return httpx.Response(status, headers={"content-type": ctype}, text=body)

    transport = httpx.MockTransport(handler)
    original_client = httpx.Client

    def mock_client_factory(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    scraper = WebsiteContactScraper(delay_seconds=0.0, max_pages=5)
    with patch("lead_scraper.scraper.httpx.Client", side_effect=mock_client_factory):
        res = scraper.scrape("acme.test")

    assert res.organization_name == "Acme Corp"
    assert res.description == "Widget engineering experts."
    assert res.emails == ["jane.doe@acme.test"]
    assert res.phones == ["+1-512-555-0142"]
    assert res.socials.get("linkedin") == ["https://www.linkedin.com/company/acme-corp"]
    assert res.socials.get("x") == ["https://x.com/acmecorp"]
    assert "https://acme.test/private/secret" not in res.pages_crawled


def test_verifier_dns_mx_spf_and_classification() -> None:
    verifier = DomainEmailVerifier()
    assert identify_mail_provider(["aspmx.l.google.com"]) == "Google Workspace"
    assert identify_mail_provider(["acme-com.mail.protection.outlook.com"]) == "Microsoft 365"

    def fake_resolve(domain: str, rtype: str):
        if domain == "validcorp.com":
            if rtype == "MX":
                return [SimpleNamespace(preference=10, exchange="aspmx.l.google.com.")]
            if rtype == "TXT":
                return [SimpleNamespace(strings=[b"v=spf1 include:_spf.google.com ~all"])]
        if domain == "mailinator.com" and rtype == "MX":
            return [SimpleNamespace(preference=10, exchange="mx.mailinator.com.")]
        raise __import__("dns.resolver").resolver.NXDOMAIN()

    verifier.resolver.resolve = MagicMock(side_effect=fake_resolve)

    valid_res = verifier.verify_email("alice@validcorp.com", company="Valid Corp")
    assert valid_res.status == "valid"
    assert valid_res.mail_provider == "Google Workspace"
    assert valid_res.has_spf is True

    role_res = verifier.verify_email("info@validcorp.com", company="Valid Corp")
    assert role_res.status == "risky"
    assert role_res.is_role_based is True

    disp_res = verifier.verify_email("bob@mailinator.com")
    assert disp_res.status == "risky"
    assert disp_res.is_disposable is True

    bad_syntax = verifier.verify_email("not-an-email")
    assert bad_syntax.status == "invalid"

    nx_res = verifier.verify_email("user@nonexistent-xyz.invalid")
    assert nx_res.status == "invalid"


def test_local_business_discovery_osm_parsing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "nominatim.openstreetmap.org" in url:
            return httpx.Response(
                200,
                json=[{"lat": "30.2672", "lon": "-97.7431", "boundingbox": ["30.1", "30.4", "-97.9", "-97.6"]}],
            )
        if "overpass" in url:
            return httpx.Response(
                200,
                json={
                    "elements": [
                        {
                            "type": "node",
                            "id": 12345,
                            "lat": 30.27,
                            "lon": -97.74,
                            "tags": {
                                "name": "Austin Bright Dental",
                                "amenity": "dentist",
                                "addr:housenumber": "100",
                                "addr:street": "Congress Ave",
                                "addr:city": "Austin",
                                "addr:postcode": "78701",
                                "phone": "+1 512 555 0100",
                                "website": "austindental.test",
                            },
                        }
                    ]
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    original_client = httpx.Client

    def mock_client_factory(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    discoverer = LocalBusinessDiscoverer()
    with patch("lead_scraper.discovery.httpx.Client", side_effect=mock_client_factory), patch("time.sleep"):
        results = discoverer.discover(category="dentist", location="Austin, TX", limit=10, provider="osm")

    assert len(results) == 1
    assert results[0].name == "Austin Bright Dental"
    assert results[0].website == "https://austindental.test/"
    assert results[0].phone == "+1 512 555 0100"
    assert "100 Congress Ave" in results[0].address


def test_end_to_end_pipeline_and_excel_export(tmp_path: Path) -> None:
    mock_discoverer = MagicMock()
    mock_discoverer.discover.return_value = [
        LocalBusiness(
            name="Austin Dental Studio",
            category="dentist",
            address="200 Main St, Austin, TX",
            city="Austin",
            phone="+1 512 555 0111",
            website="https://austindental.test/",
            source="openstreetmap",
            source_id="node/99",
        ),
        LocalBusiness(
            name="No Contact Place",
            category="dentist",
            address="202 Main St, Austin, TX",
            city="Austin",
            phone="",
            website="",
            source="openstreetmap",
            source_id="node/100",
        ),
    ]

    mock_scraper = MagicMock(
        user_agent="TestBot/1.0",
        timeout=5.0,
        delay_seconds=0.0,
        max_pages=5,
        respect_robots=True,
    )
    from lead_scraper.models import WebsiteContactResult

    mock_scraper.scrape.return_value = WebsiteContactResult(
        url="https://austindental.test/",
        domain="austindental.test",
        organization_name="Austin Dental Studio",
        emails=["dr.lee@austindental.test", "info@austindental.test"],
        phones=["+1 512 555 0111"],
        socials={"linkedin": ["https://linkedin.com/company/austin-dental"]},
        pages_crawled=["https://austindental.test/", "https://austindental.test/contact"],
    )

    verifier = DomainEmailVerifier()
    from lead_scraper.models import DomainVerification

    verifier._domain_cache["austindental.test"] = DomainVerification(
        domain="austindental.test",
        resolves=True,
        has_mx=True,
        mx_records=["aspmx.l.google.com"],
        mail_provider="Google Workspace",
        has_spf=True,
        spf_record="v=spf1 include:_spf.google.com ~all",
    )

    xlsx_out = tmp_path / "leads.xlsx"
    csv_out = tmp_path / "leads.csv"

    pipeline = LeadPipeline(scraper=mock_scraper, verifier=verifier, discoverer=mock_discoverer)
    with patch("lead_scraper.stages.stage2_validate_websites.WebsiteValidator.check_url", return_value=(True, "https://austindental.test/", 200)), patch(
        "lead_scraper.stages.stage3_crawl_sources.WebsiteSourceCrawler.crawl_site"
    ) as mock_crawl:
        from lead_scraper.stages.stage3_crawl_sources import CrawledPage, CrawledSiteBundle

        mock_crawl.return_value = CrawledSiteBundle(
            shop_name="Austin Dental Studio",
            website="https://austindental.test/",
            domain="austindental.test",
            city="Austin",
            address="200 Main St, Austin, TX",
            directory_phone="+1 512 555 0111",
            category="dentist",
            source="openstreetmap",
            pages=[
                CrawledPage(
                    url="https://austindental.test/contact",
                    html='<html><body><a href="mailto:dr.lee@austindental.test">Email</a><a href="https://linkedin.com/company/austin-dental">LI</a></body></html>',
                )
            ],
        )
        res = pipeline.run(
            category="dentist",
            location="Austin, TX",
            limit=5,
            output_xlsx=xlsx_out,
            output_csv=csv_out,
        )

    assert len(res.leads) == 1
    lead = res.leads[0]
    assert lead.primary_email == "dr.lee@austindental.test"
    assert lead.first_name == "Dr"
    assert lead.last_name == "Lee"
    assert lead.email_status == "valid"
    assert lead.mail_provider == "Google Workspace"
    assert xlsx_out.exists()
    assert csv_out.exists()

    wb = load_workbook(xlsx_out)
    assert wb.sheetnames == ["Leads", "Email Verification", "Domain Checks", "Local Businesses", "Summary"]
    assert wb["Leads"]["A2"].value == "Austin Dental Studio"
    assert wb["Leads"]["G2"].value == "dr.lee@austindental.test"
    assert wb["Email Verification"].max_row == 2  # header + 1 email
    assert wb["Summary"]["B5"].value == "=COUNTA(Leads!A2:A10000)"


def test_four_stage_helpers_cfemail_and_state_expansion() -> None:
    from lead_scraper.stages.stage4_extract_leads import decode_cfemail, infer_name_from_email
    from lead_scraper.stages.states import expand_location_queries

    fl_cities = expand_location_queries("Florida")
    assert "Miami, FL" in fl_cities
    assert "Orlando, FL" in fl_cities
    assert expand_location_queries("FL") == fl_cities
    assert expand_location_queries("Austin, TX") == ["Austin, TX"]

    # XOR key 0x10 encoding for "a@b.co"
    key = 0x10
    encoded = f"{key:02x}" + "".join(f"{ord(c) ^ key:02x}" for c in "a@b.co")
    assert decode_cfemail(encoded) == "a@b.co"
    assert infer_name_from_email("john.smith@shop.com") == ("John", "Smith")
    assert infer_name_from_email("info@shop.com") == ("", "")


def test_web_app_routes_and_download() -> None:
    from fastapi.testclient import TestClient

    from lead_scraper.web import app

    client = TestClient(app)
    res_home = client.get("/")
    assert res_home.status_code == 200
    assert "LeadForge" in res_home.text

    res_health = client.get("/api/health")
    assert res_health.status_code == 200
    assert res_health.json() == {"status": "ok"}

    res_list = client.get("/api/datasets")
    assert res_list.status_code == 200
    datasets = res_list.json()["datasets"]
    if datasets:
        first = datasets[0]["filename"]
        res_get = client.get(f"/api/datasets/{first}")
        assert res_get.status_code == 200
        assert "leads" in res_get.json()
        res_dl = client.get(f"/api/download/{first}")
        assert res_dl.status_code == 200
        assert len(res_dl.content) > 100

