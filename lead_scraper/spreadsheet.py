"""Organized Excel (.xlsx) and CSV spreadsheet exporter for lead data."""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from .models import DomainVerification, EmailVerification, LeadRecord, LocalBusiness

HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Calibri", size=10, color="1F2937")
TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="1F4E78")
SUBTITLE_FONT = Font(name="Calibri", size=10, italic=True, color="4B5563")
ZEBRA_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

STATUS_FILLS = {
    "valid": PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid"),
    "risky": PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid"),
    "invalid": PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid"),
    "unknown": PatternFill(start_color="EDEDED", end_color="EDEDED", fill_type="solid"),
    "unverified": PatternFill(start_color="EDEDED", end_color="EDEDED", fill_type="solid"),
}

THIN_BORDER = Border(
    left=Side(style="thin", color="D1D5DB"),
    right=Side(style="thin", color="D1D5DB"),
    top=Side(style="thin", color="D1D5DB"),
    bottom=Side(style="thin", color="D1D5DB"),
)


def _style_table_sheet(
    ws: Worksheet,
    headers: list[str],
    rows: list[list[object]],
    status_col_indices: set[int] | None = None,
    max_col_width: int = 44,
) -> None:
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[1].height = 26

    for row_idx, row_values in enumerate(rows, start=2):
        ws.append(row_values)
        for col_idx, value in enumerate(row_values, start=1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
            if status_col_indices and col_idx in status_col_indices:
                status_key = str(value).strip().lower()
                if status_key in STATUS_FILLS:
                    cell.fill = STATUS_FILLS[status_key]
            elif row_idx % 2 == 0:
                cell.fill = ZEBRA_FILL

    ws.freeze_panes = "A2"
    if rows:
        last_col = get_column_letter(len(headers))
        ws.auto_filter.ref = f"A1:{last_col}{len(rows) + 1}"

    # Auto-fit column widths
    for col_idx, header in enumerate(headers, start=1):
        max_len = len(header)
        for row_values in rows[:200]:
            val_str = str(row_values[col_idx - 1]) if col_idx - 1 < len(row_values) else ""
            longest_line = max((len(line) for line in val_str.splitlines()), default=0)
            if longest_line > max_len:
                max_len = longest_line
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 4, 12), max_col_width)


def export_spreadsheet(
    output_xlsx: str | Path,
    leads: list[LeadRecord],
    email_verifications: list[EmailVerification],
    domain_verifications: list[DomainVerification] | None = None,
    local_businesses: list[LocalBusiness] | None = None,
    output_csv: str | Path | None = None,
) -> tuple[Path, Path | None]:
    """Write organized multi-sheet Excel (.xlsx) workbook and optional CSV."""
    xlsx_path = Path(output_xlsx)
    xlsx_path.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    domain_verifications = domain_verifications or []
    local_businesses = local_businesses or []

    # 1. Master Leads Sheet
    ws_leads = wb.active
    ws_leads.title = "Leads"
    leads_headers = [
        "Shop / Company Name",
        "Category",
        "Website",
        "Domain",
        "First Name",
        "Last Name",
        "Primary Email",
        "Email Status",
        "Email Type",
        "Mail Provider",
        "All Emails",
        "Phone Numbers",
        "Address",
        "City",
        "LinkedIn",
        "Other Socials",
        "Description",
        "Source",
        "Notes",
        "Discovered At",
    ]
    leads_rows = [
        [
            lead.company_name,
            lead.category,
            lead.website,
            lead.domain,
            lead.first_name,
            lead.last_name,
            lead.primary_email,
            lead.email_status,
            lead.email_type,
            lead.mail_provider,
            "; ".join(lead.all_emails),
            "; ".join(lead.phones),
            lead.address,
            lead.city,
            lead.linkedin,
            "; ".join(lead.other_socials),
            lead.description,
            lead.source,
            lead.notes,
            lead.discovered_at,
        ]
        for lead in leads
    ]
    _style_table_sheet(ws_leads, leads_headers, leads_rows, status_col_indices={8})

    # 2. Email & Domain Verification Sheet
    ws_emails = wb.create_sheet(title="Email Verification")
    email_headers = [
        "Email",
        "Domain",
        "Company",
        "Status",
        "Reason",
        "Syntax Valid",
        "Domain Has MX",
        "Mail Provider",
        "MX Records",
        "Has SPF",
        "Role-Based",
        "Disposable",
        "SMTP Check",
    ]
    email_rows = [
        [
            ev.email,
            ev.domain,
            ev.company,
            ev.status,
            ev.reason,
            "Yes" if ev.syntax_valid else "No",
            "Yes" if ev.domain_has_mx else "No",
            ev.mail_provider,
            ", ".join(ev.mx_records),
            "Yes" if ev.has_spf else "No",
            "Yes" if ev.is_role_based else "No",
            "Yes" if ev.is_disposable else "No",
            ev.smtp_status,
        ]
        for ev in email_verifications
    ]
    _style_table_sheet(ws_emails, email_headers, email_rows, status_col_indices={4})

    # 3. Domain DNS Health Sheet
    ws_domains = wb.create_sheet(title="Domain Checks")
    domain_headers = [
        "Domain",
        "Resolves",
        "Has MX",
        "Mail Provider",
        "MX Records",
        "Has SPF",
        "SPF Record",
        "Error",
    ]
    domain_rows = [
        [
            dv.domain,
            "Yes" if dv.resolves else "No",
            "Yes" if dv.has_mx else "No",
            dv.mail_provider,
            ", ".join(dv.mx_records),
            "Yes" if dv.has_spf else "No",
            dv.spf_record,
            dv.error,
        ]
        for dv in domain_verifications
    ]
    _style_table_sheet(ws_domains, domain_headers, domain_rows)

    # 4. Local Businesses Discovery Sheet
    ws_local = wb.create_sheet(title="Local Businesses")
    local_headers = [
        "Business Name",
        "Category",
        "Phone",
        "Website",
        "Email (Directory)",
        "Address",
        "City",
        "Postcode",
        "Country",
        "Opening Hours",
        "Latitude",
        "Longitude",
        "Source",
        "Source ID",
    ]
    local_rows = [
        [
            biz.name,
            biz.category,
            biz.phone,
            biz.website,
            biz.email,
            biz.address,
            biz.city,
            biz.postcode,
            biz.country,
            biz.opening_hours,
            biz.latitude if biz.latitude is not None else "",
            biz.longitude if biz.longitude is not None else "",
            biz.source,
            biz.source_id,
        ]
        for biz in local_businesses
    ]
    _style_table_sheet(ws_local, local_headers, local_rows)

    # 5. Summary Sheet with dynamic Excel formulas
    ws_summary = wb.create_sheet(title="Summary")
    ws_summary["A1"] = "Lead Scraper & Enrichment Report"
    ws_summary["A1"].font = TITLE_FONT
    ws_summary["A2"] = "Live summary formulas calculated from the Leads, Email Verification, Domain Checks, and Local Businesses tabs."
    ws_summary["A2"].font = SUBTITLE_FONT

    summary_rows = [
        ("Metric", "Count"),
        ("Total Unique Leads", '=COUNTA(Leads!A2:A10000)'),
        ("Leads with Website", '=COUNTIF(Leads!C2:C10000,"?*")'),
        ("Leads with Primary Email", '=COUNTIF(Leads!G2:G10000,"?*")'),
        ("Leads with Phone Number", '=COUNTIF(Leads!L2:L10000,"?*")'),
        ("Leads with LinkedIn", '=COUNTIF(Leads!O2:O10000,"?*")'),
        ("Total Emails Audited", "=COUNTA('Email Verification'!A2:A10000)"),
        ("Valid Emails", '=COUNTIF(\'Email Verification\'!D2:D10000,"valid")'),
        ("Risky Emails (Role/Disposable)", '=COUNTIF(\'Email Verification\'!D2:D10000,"risky")'),
        ("Invalid Emails", '=COUNTIF(\'Email Verification\'!D2:D10000,"invalid")'),
        ("Domains Checked", "=COUNTA('Domain Checks'!A2:A10000)"),
        ("Domains with Active MX", '=COUNTIF(\'Domain Checks\'!C2:C10000,"Yes")'),
        ("Local Businesses Discovered", "=COUNTA('Local Businesses'!A2:A10000)"),
    ]

    for idx, (metric, formula) in enumerate(summary_rows, start=4):
        c1 = ws_summary.cell(row=idx, column=1, value=metric)
        c2 = ws_summary.cell(row=idx, column=2, value=formula)
        c1.border = THIN_BORDER
        c2.border = THIN_BORDER
        if idx == 4:
            c1.fill = HEADER_FILL
            c2.fill = HEADER_FILL
            c1.font = HEADER_FONT
            c2.font = HEADER_FONT
        else:
            c1.font = BODY_FONT
            c2.font = Font(name="Calibri", size=10, bold=True, color="111827")
            c2.alignment = Alignment(horizontal="right")

    ws_summary.column_dimensions["A"].width = 36
    ws_summary.column_dimensions["B"].width = 16

    wb.save(xlsx_path)

    csv_path: Path | None = None
    if output_csv is not None:
        csv_path = Path(output_csv)
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(leads_headers)
            writer.writerows(leads_rows)

    return xlsx_path, csv_path
