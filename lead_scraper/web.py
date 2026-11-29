"""FastAPI web server and REST API for the Lead Discovery & Scraper UI."""

from __future__ import annotations

import re
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from openpyxl import load_workbook
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .pipeline import LeadPipeline

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
OUTPUT_DIR = Path("output").resolve()

load_dotenv()

app = FastAPI(title="LeadForge — Lead Discovery & Contact Scraper", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class RunPipelineRequest(BaseModel):
    """Payload to trigger a discovery, scraping, or verification job."""

    mode: str = Field(default="pipeline", pattern="^(pipeline|discover|scrape|verify)$")
    category: str = ""
    location: str = ""
    limit: int = Field(default=15, ge=1, le=100)
    provider: str = Field(default="auto", pattern="^(auto|osm|google)$")
    urls: list[str] = Field(default_factory=list)
    emails: list[str] = Field(default_factory=list)
    scrape_discovered: bool = True
    smtp_verify: bool = False
    require_contact: bool = True
    output_name: str = ""


def _safe_slug(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_").lower()
    if not cleaned:
        cleaned = f"leads_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    return cleaned[:64]


def _resolve_output_file(filename: str) -> Path:
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    target = (OUTPUT_DIR / filename).resolve()
    if target.parent != OUTPUT_DIR or not target.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return target


def _read_xlsx_dataset(path: Path) -> dict[str, Any]:
    wb = load_workbook(path, data_only=True)
    leads: list[dict[str, Any]] = []
    if "Leads" in wb.sheetnames:
        ws = wb["Leads"]
        rows = list(ws.iter_rows(min_row=1, values_only=True))
        if len(rows) > 1:
            headers = [str(h or "").strip().lower() for h in rows[0]]
            col_idx = {name: i for i, name in enumerate(headers)}

            def _cell(row: tuple[Any, ...], *names: str, default: str = "") -> str:
                for n in names:
                    idx = col_idx.get(n.lower())
                    if idx is not None and idx < len(row) and row[idx] is not None:
                        return str(row[idx])
                return default

            for r in rows[1:]:
                if not any(r):
                    continue
                leads.append(
                    {
                        "company_name": _cell(r, "shop / company name", "company name"),
                        "category": _cell(r, "category"),
                        "website": _cell(r, "website"),
                        "domain": _cell(r, "domain"),
                        "first_name": _cell(r, "first name"),
                        "last_name": _cell(r, "last name"),
                        "primary_email": _cell(r, "primary email"),
                        "email_status": _cell(r, "email status", default="unverified"),
                        "email_type": _cell(r, "email type"),
                        "mail_provider": _cell(r, "mail provider"),
                        "all_emails": [x.strip() for x in _cell(r, "all emails").split(";") if x.strip()],
                        "phones": [x.strip() for x in _cell(r, "phone numbers").split(";") if x.strip()],
                        "address": _cell(r, "address"),
                        "city": _cell(r, "city"),
                        "linkedin": _cell(r, "linkedin"),
                        "other_socials": [x.strip() for x in _cell(r, "other socials").split(";") if x.strip()],
                        "description": _cell(r, "description"),
                        "source": _cell(r, "source"),
                        "notes": _cell(r, "notes"),
                        "discovered_at": _cell(r, "discovered at"),
                    }
                )

    email_verifications: list[dict[str, Any]] = []
    if "Email Verification" in wb.sheetnames:
        ws = wb["Email Verification"]
        rows = list(ws.iter_rows(min_row=1, values_only=True))
        if len(rows) > 1:
            for r in rows[1:]:
                if not any(r):
                    continue
                email_verifications.append(
                    {
                        "email": r[0] or "",
                        "domain": r[1] or "",
                        "company": r[2] or "",
                        "status": r[3] or "unknown",
                        "reason": r[4] or "",
                        "syntax_valid": r[5] == "Yes",
                        "domain_has_mx": r[6] == "Yes",
                        "mail_provider": r[7] or "",
                        "mx_records": [x.strip() for x in str(r[8] or "").split(",") if x.strip()],
                        "has_spf": r[9] == "Yes",
                        "is_role_based": r[10] == "Yes",
                        "is_disposable": r[11] == "Yes",
                        "smtp_status": r[12] or "skipped",
                    }
                )

    domain_verifications: list[dict[str, Any]] = []
    if "Domain Checks" in wb.sheetnames:
        ws = wb["Domain Checks"]
        rows = list(ws.iter_rows(min_row=1, values_only=True))
        if len(rows) > 1:
            for r in rows[1:]:
                if not any(r):
                    continue
                domain_verifications.append(
                    {
                        "domain": r[0] or "",
                        "resolves": r[1] == "Yes",
                        "has_mx": r[2] == "Yes",
                        "mail_provider": r[3] or "",
                        "mx_records": [x.strip() for x in str(r[4] or "").split(",") if x.strip()],
                        "has_spf": r[5] == "Yes",
                        "spf_record": r[6] or "",
                        "error": r[7] or "",
                    }
                )

    csv_candidate = path.with_suffix(".csv")
    return {
        "xlsx_filename": path.name,
        "csv_filename": csv_candidate.name if csv_candidate.exists() else None,
        "leads": leads,
        "email_verifications": email_verifications,
        "domain_verifications": domain_verifications,
    }


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html_path = STATIC_DIR / "index.html"
    return HTMLResponse(content=html_path.read_text(encoding="utf-8"))


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/datasets")
def list_datasets() -> dict[str, list[dict[str, Any]]]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    files = sorted(OUTPUT_DIR.glob("*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)
    datasets = [
        {
            "filename": f.name,
            "size_bytes": f.stat().st_size,
            "modified_at": datetime.fromtimestamp(f.stat().st_mtime, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "has_csv": f.with_suffix(".csv").exists(),
        }
        for f in files
    ]
    return {"datasets": datasets}


@app.get("/api/datasets/{filename}")
def get_dataset(filename: str) -> dict[str, Any]:
    path = _resolve_output_file(filename)
    if path.suffix.lower() != ".xlsx":
        raise HTTPException(status_code=400, detail="Only .xlsx datasets can be inspected")
    return _read_xlsx_dataset(path)


@app.post("/api/run")
async def run_job(req: RunPipelineRequest) -> dict[str, Any]:
    if req.mode in ("pipeline", "discover") and not (req.category.strip() and req.location.strip()) and not req.urls:
        raise HTTPException(status_code=400, detail="Provide both category and location (or website URLs).")
    if req.mode == "scrape" and not req.urls:
        raise HTTPException(status_code=400, detail="Provide at least one website URL or domain.")
    if req.mode == "verify" and not req.emails and not req.urls:
        raise HTTPException(status_code=400, detail="Provide at least one email or domain to verify.")

    slug = _safe_slug(req.output_name or f"{req.category}_{req.location}" or req.mode)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    xlsx_out = OUTPUT_DIR / f"{slug}.xlsx"
    csv_out = OUTPUT_DIR / f"{slug}.csv"

    def _execute() -> dict[str, Any]:
        pipeline = LeadPipeline()
        res = pipeline.run(
            urls=req.urls,
            emails=req.emails,
            category=req.category.strip() if req.mode in ("pipeline", "discover") else "",
            location=req.location.strip() if req.mode in ("pipeline", "discover") else "",
            limit=req.limit,
            provider=req.provider,
            scrape_discovered=(req.mode == "pipeline" and req.scrape_discovered) or (req.mode == "discover" and req.scrape_discovered),
            smtp_verify=req.smtp_verify,
            require_contact=(req.require_contact if req.mode != "verify" else False),
            output_xlsx=xlsx_out,
            output_csv=csv_out,
        )
        return {
            "xlsx_filename": xlsx_out.name,
            "csv_filename": csv_out.name,
            "leads": [asdict(item) for item in res.leads],
            "email_verifications": [asdict(item) for item in res.email_verifications],
            "domain_verifications": [asdict(item) for item in res.domain_verifications],
            "local_businesses_count": len(res.local_businesses),
            "stage_stats": {
                "stage1_discovered": res.stage1_count,
                "stage2_working_websites": res.stage2_count,
                "stage3_pages_crawled": res.stage3_pages_count,
                "stage4_final_leads": len(res.leads),
            },
        }

    return await run_in_threadpool(_execute)


@app.get("/api/download/{filename}")
def download_file(filename: str) -> FileResponse:
    path = _resolve_output_file(filename)
    media_type = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        if path.suffix.lower() == ".xlsx"
        else "text/csv"
    )
    return FileResponse(path=str(path), filename=path.name, media_type=media_type)
