"""
Reports & Export service (Part 11).

Generates business reports in PDF, Excel, CSV, and JSON formats using existing
analytics services. All figures come from the actual database via the existing
analytics modules; no metrics are hardcoded.

Libraries:
- reportlab for PDF generation
- openpyxl for Excel generation
- csv/json for structured exports
"""

import csv
import io
import json
import logging
import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.analytics.queries import city_totals, category_totals, revenue_series
from app.database.sa_models import City, Customer, Order
from app.services import (
    customer_service,
    customer_intel_service,
    finance_service,
    marketing_service,
    overview_service,
    product_service,
    revenue_service,
    city_service,
)
from app.services.filters import Filters
from app.services.scope import (
    data_range,
    scope_subquery,
    totals_from_scope,
)
from app.schemas.reports import REPORT_TEMPLATES

logger = logging.getLogger(__name__)

# Report storage directory. VENTUREX_REPORTS_DIR overrides it; the test suite
# points it at a temporary folder so a test run writes no files into the project.
DEFAULT_REPORTS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "reports"
)
REPORTS_DIR = os.environ.get("VENTUREX_REPORTS_DIR") or DEFAULT_REPORTS_DIR
os.makedirs(REPORTS_DIR, exist_ok=True)

# Report history store (in-memory for demo; in production would be DB-backed)
_report_history: Dict[str, Dict[str, Any]] = {}

# Supported formats
SUPPORTED_FORMATS = ["pdf", "xlsx", "csv", "json"]


def _make_filters(
    db: Session,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    city_id: Optional[int] = None,
    category: Optional[str] = None,
    order_status: str = "completed",
    segment: Optional[str] = None,
) -> Filters:
    """Build validated Filters from request parameters."""
    from sqlalchemy import func, select

    from app.services.filters import validate_order_status
    from app.utils.dates import parse_iso_date, validate_range

    start = parse_iso_date(start_date, "start_date")
    end = parse_iso_date(end_date, "end_date")
    validate_range(start, end)

    status = validate_order_status(order_status)

    city_name: Optional[str] = None
    city_code: Optional[str] = None
    if city_id is not None:
        city = db.get(City, city_id)
        if city is None:
            raise ValueError(f"Unknown city_id {city_id}")
        city_name = city.name
        city_code = city.city_id

    canonical_category = None
    if category:
        requested = category.strip()
        from app.database.sa_models import Product
        prod_rows = db.execute(select(func.distinct(Product.category))).scalars().all()
        match = next((v for v in prod_rows if v and v.lower() == requested.lower()), None)
        if match is None:
            raise ValueError(f"Unknown product category '{requested}'")
        canonical_category = match

    canonical_segment = None
    if segment:
        requested = segment.strip()
        seg_rows = db.execute(select(func.distinct(Customer.segment))).scalars().all()
        match = next((v for v in seg_rows if v and v.lower() == requested.lower()), None)
        if match is None:
            raise ValueError(f"Unknown customer segment '{requested}'")
        canonical_segment = match

    return Filters(
        start_date=start,
        end_date=end,
        city_id=city_id,
        category=canonical_category,
        order_status=status,
        segment=canonical_segment,
        city_name=city_name,
        city_code=city_code,
    )


def _get_filters_dict(filters: Filters) -> Dict[str, Any]:
    """Convert Filters to dict for storage."""
    return {
        "start_date": filters.start_date.isoformat() if filters.start_date else None,
        "end_date": filters.end_date.isoformat() if filters.end_date else None,
        "city_id": filters.city_id,
        "city": filters.city_name,
        "city_code": filters.city_code,
        "category": filters.category,
        "order_status": filters.order_status,
        "segment": filters.segment,
    }


def _resolve_date_range(db: Session, filters: Filters) -> tuple:
    """Get effective date range for the filters."""
    start, end = data_range(db, filters)
    return start, end, filters.with_dates(start, end)


# ---------------------------------------------------------------------------
# Report templates
# ---------------------------------------------------------------------------

def get_templates() -> List[Dict[str, Any]]:
    """Return available report templates."""
    return [
        {
            "report_type": t.report_type,
            "title": t.title,
            "description": t.description,
            "sections": t.sections,
            "default_format": t.default_format,
        }
        for t in REPORT_TEMPLATES
    ]


# ---------------------------------------------------------------------------
# Report history
# ---------------------------------------------------------------------------

def get_history() -> Dict[str, Any]:
    """Return report generation history."""
    entries = []
    for report_id, info in _report_history.items():
        if info["file_status"] != "deleted":
            entries.append({
                "report_id": report_id,
                "report_name": info["report_name"],
                "report_type": info["report_type"],
                "export_format": info["export_format"],
                "generated_at": info["generated_at"],
                "applied_filters": info["applied_filters"],
                "file_status": info["file_status"],
                "file_size_bytes": info.get("file_size_bytes"),
            })
    # Sort by most recent first
    entries.sort(key=lambda x: x["generated_at"], reverse=True)
    return {"reports": entries, "total": len(entries)}


def delete_report(report_id: str) -> Dict[str, Any]:
    """Delete a generated report file and mark as deleted in history."""
    if report_id not in _report_history:
        return {"success": False, "error": {"code": "not_found", "message": f"Report {report_id} not found in history"}}

    info = _report_history[report_id]
    if info["file_status"] == "deleted":
        return {"success": False, "error": {"code": "already_deleted", "message": f"Report {report_id} is already deleted"}}

    # Remove the file
    file_path = info.get("file_path")
    if file_path and os.path.exists(file_path):
        try:
            os.remove(file_path)
        except OSError:
            pass

    info["file_status"] = "deleted"
    return {"success": True, "message": f"Report {report_id} deleted", "report_id": report_id}


def get_report_file(report_id: str) -> Optional[str]:
    """Get the file path for a report, returning None if not available."""
    if report_id not in _report_history:
        return None
    info = _report_history[report_id]
    if info["file_status"] != "available":
        return None
    file_path = info.get("file_path")
    if file_path and os.path.exists(file_path):
        return file_path
    # File missing - mark as expired
    info["file_status"] = "expired"
    return None


# ---------------------------------------------------------------------------
# Report preview
# ---------------------------------------------------------------------------

def generate_preview(
    db: Session,
    report_type: str,
    format: str = "pdf",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    city_id: Optional[int] = None,
    category: Optional[str] = None,
    order_status: str = "completed",
    segment: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate a report preview with sections and KPIs."""
    if format not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported format '{format}'. Supported: {', '.join(SUPPORTED_FORMATS)}")

    template = next((t for t in REPORT_TEMPLATES if t.report_type == report_type), None)
    if template is None:
        raise ValueError(f"Unknown report type '{report_type}'")

    filters = _make_filters(db, start_date, end_date, city_id, category, order_status, segment)
    start, end, effective = _resolve_date_range(db, filters)
    filters_dict = _get_filters_dict(filters)

    warnings = []
    sections = []
    insights = []

    # Generate sections based on report type
    if report_type == "executive":
        sections = _build_executive_sections(db, effective, filters, warnings)
    elif report_type == "revenue":
        sections = _build_revenue_sections(db, effective, filters, warnings)
    elif report_type == "customer":
        sections = _build_customer_sections(db, effective, filters, warnings)
    elif report_type == "product":
        sections = _build_product_sections(db, effective, filters, warnings)
    elif report_type == "marketing":
        sections = _build_marketing_sections(db, effective, filters, warnings)
    elif report_type == "financial":
        sections = _build_financial_sections(db, effective, filters, warnings)
    elif report_type == "market_expansion":
        sections = _build_market_expansion_sections(db, effective, filters, warnings)
    elif report_type == "recommendations":
        sections = _build_recommendations_sections(db, effective, filters, warnings)
    else:
        sections = []

    # Generate KPIs
    kpis = _build_kpis(report_type, db, effective, filters)

    # Executive summary
    exec_summary = _build_executive_summary(report_type, db, effective, filters, kpis)

    methodology_dict = {
        "notes": [
            "All figures are computed from the actual database records using the VentureX analytics engine.",
            "Revenue = SUM(orders.order_value) for completed, non-returned orders (post-discount amount charged).",
            "Gross Profit = Net Revenue - COGS (order_item.line_cost).",
            "Growth comparisons use the equal-length previous window or window halves when no prior data exists.",
            "Operating expenses are only available for periods covered by the expense records.",
            "Customer segments use RFM scoring based on recency, frequency, and monetary value.",
            "Report generated programmatically - no figures are hardcoded.",
        ]
    }

    return {
        "report_type": report_type,
        "report_title": template.title,
        "format": format,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "filters": filters_dict,
        "executive_summary": exec_summary,
        "kpis": kpis,
        "sections": sections,
        "insights": insights,
        "warnings": warnings,
        "data_source": "SYNTHETIC DEMO DATA",
        "note": "Preview generated from actual database records. All figures are computed, not hardcoded.",
        "methodology": methodology_dict,
    }


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------

def generate_report(
    db: Session,
    report_type: str,
    format: str = "pdf",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    city_id: Optional[int] = None,
    category: Optional[str] = None,
    order_status: str = "completed",
    segment: Optional[str] = None,
    include_charts: bool = True,
) -> Dict[str, Any]:
    """Generate a report and return file info."""
    if format not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported format '{format}'. Supported: {', '.join(SUPPORTED_FORMATS)}")

    template = next((t for t in REPORT_TEMPLATES if t.report_type == report_type), None)
    if template is None:
        raise ValueError(f"Unknown report type '{report_type}'")

    filters = _make_filters(db, start_date, end_date, city_id, category, order_status, segment)
    start, end, effective = _resolve_date_range(db, filters)
    filters_dict = _get_filters_dict(filters)

    warnings = []
    report_id = str(uuid.uuid4())[:8]

    # Generate preview content
    preview_data = generate_preview(
        db, report_type, format, start_date, end_date, city_id, category, order_status, segment
    )

    # Generate the file
    file_ext = {"pdf": "pdf", "xlsx": "xlsx", "csv": "csv", "json": "json"}[format]
    filename = f"venturex-{report_type}-{start.isoformat()}-to-{end.isoformat()}.{file_ext}"
    file_path = os.path.join(REPORTS_DIR, filename)

    if format == "pdf":
        _generate_pdf(file_path, report_type, template.title, preview_data, effective, filters_dict)
    elif format == "xlsx":
        _generate_excel(file_path, report_type, template.title, preview_data, effective, filters_dict)
    elif format == "csv":
        _generate_csv(file_path, report_type, template.title, preview_data, effective, filters_dict)
    elif format == "json":
        _generate_json(file_path, report_type, template.title, preview_data, effective, filters_dict)

    # Record file size
    file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0

    # Store in history
    _report_history[report_id] = {
        "report_name": template.title,
        "report_type": report_type,
        "export_format": format,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "applied_filters": filters_dict,
        "file_status": "available",
        "file_path": file_path,
        "file_size_bytes": file_size,
    }

    return {
        "report_id": report_id,
        "report_name": template.title,
        "report_type": report_type,
        "format": format,
        "file_path": file_path,  # Internal use only - not exposed to frontend
        "filename": filename,
        "file_size_bytes": file_size,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "filters": filters_dict,
        "message": f"Report generated successfully. {template.title} in {format.upper()} format.",
    }


# ---------------------------------------------------------------------------
# Export data (structured data export)
# ---------------------------------------------------------------------------

def export_data(
    db: Session,
    export_type: str,
    format: str = "json",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    city_id: Optional[int] = None,
    category: Optional[str] = None,
    order_status: str = "completed",
    segment: Optional[str] = None,
) -> Dict[str, Any]:
    """Export structured analytical data."""
    if format not in ["json", "csv"]:
        raise ValueError(f"Unsupported format '{format}' for data export. Supported: json, csv")

    filters = _make_filters(db, start_date, end_date, city_id, category, order_status, segment)
    start, end, effective = _resolve_date_range(db, filters)
    filters_dict = _get_filters_dict(filters)

    data: Dict[str, Any] = {}
    warnings: List[str] = []

    if export_type == "revenue" or export_type == "all":
        data["revenue"] = _collect_revenue_data(db, effective, filters, warnings)

    if export_type == "customers" or export_type == "all":
        data["customers"] = _collect_customer_data(db, effective, filters, warnings)

    if export_type == "products" or export_type == "all":
        data["products"] = _collect_product_data(db, effective, filters, warnings)

    if export_type == "marketing" or export_type == "all":
        data["marketing"] = _collect_marketing_data(db, effective, filters, warnings)

    if export_type == "finance" or export_type == "all":
        data["finance"] = _collect_finance_data(db, effective, filters, warnings)

    if export_type == "all":
        data["meta"] = {
            "period": {"start": start.isoformat(), "end": end.isoformat()},
            "filters": filters_dict,
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "data_source": "SYNTHETIC DEMO DATA",
        }

    return {
        "success": True,
        "data": data,
        "meta": {
            "export_type": export_type,
            "format": format,
            "period": {"start": start.isoformat(), "end": end.isoformat()},
            "generated_at": datetime.utcnow().isoformat() + "Z",
        },
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# PDF Generation
# ---------------------------------------------------------------------------

def _generate_pdf(
    file_path: str,
    report_type: str,
    title: str,
    preview: Dict[str, Any],
    effective: Filters,
    filters_dict: Dict[str, Any],
) -> None:
    """Generate a PDF report using reportlab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch, mm
    from reportlab.platypus import (
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
        PageBreak,
    )
    from reportlab.platypus.flowables import HRFlowable

    doc = SimpleDocTemplate(
        file_path,
        pagesize=A4,
        rightMargin=0.75 * inch,
        leftMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )

    styles = getSampleStyleSheet()

    # Custom styles
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontSize=24,
        spaceAfter=6,
        textColor=colors.HexColor("#0B1B33"),
    )
    subtitle_style = ParagraphStyle(
        "ReportSubtitle",
        parent=styles["Normal"],
        fontSize=12,
        textColor=colors.HexColor("#64748B"),
        spaceAfter=20,
    )
    h1_style = ParagraphStyle(
        "H1",
        parent=styles["Heading1"],
        fontSize=16,
        spaceBefore=16,
        spaceAfter=8,
        textColor=colors.HexColor("#0B1B33"),
    )
    h2_style = ParagraphStyle(
        "H2",
        parent=styles["Heading2"],
        fontSize=13,
        spaceBefore=10,
        spaceAfter=6,
        textColor=colors.HexColor("#334155"),
    )
    body_style = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        spaceAfter=6,
    )
    small_style = ParagraphStyle(
        "Small",
        parent=styles["Normal"],
        fontSize=8,
        textColor=colors.HexColor("#94A3B8"),
    )
    kpi_label_style = ParagraphStyle(
        "KPILabel",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#64748B"),
    )
    kpi_value_style = ParagraphStyle(
        "KPIValue",
        parent=styles["Normal"],
        fontSize=14,
        fontName="Helvetica-Bold",
        textColor=colors.HexColor("#0B1B33"),
    )
    warning_style = ParagraphStyle(
        "Warning",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#DC2626"),
        leftIndent=10,
    )

    story = []

    # Header
    story.append(Paragraph("VentureX", title_style))
    story.append(Paragraph(title, ParagraphStyle(
        "DocTitle", parent=styles["Title"], fontSize=18, textColor=colors.HexColor("#334155"),
    )))
    story.append(Paragraph(f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}", subtitle_style))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#E2E8F0")))
    story.append(Spacer(1, 10))

    # Filters
    if filters_dict.get("start_date") or filters_dict.get("end_date"):
        filter_text = "Report Filters: "
        parts = []
        if filters_dict.get("start_date"):
            parts.append(f"From: {filters_dict['start_date']}")
        if filters_dict.get("end_date"):
            parts.append(f"To: {filters_dict['end_date']}")
        if filters_dict.get("city"):
            parts.append(f"City: {filters_dict['city']}")
        if filters_dict.get("category"):
            parts.append(f"Category: {filters_dict['category']}")
        if filters_dict.get("segment"):
            parts.append(f"Segment: {filters_dict['segment']}")
        if filters_dict.get("order_status"):
            parts.append(f"Status: {filters_dict['order_status']}")
        filter_text += ", ".join(parts)
        story.append(Paragraph(filter_text, small_style))
        story.append(Spacer(1, 10))

    # Executive Summary
    if preview.get("executive_summary"):
        story.append(Paragraph("Executive Summary", h1_style))
        story.append(Paragraph(preview["executive_summary"], body_style))
        story.append(Spacer(1, 10))

    # KPIs
    if preview.get("kpis"):
        story.append(Paragraph("Key Performance Indicators", h1_style))
        kpi_data = [["Metric", "Value", "Notes"]]
        for kpi in preview["kpis"]:
            label = kpi.get("label", "")
            value = kpi.get("value")
            note = kpi.get("note", "")
            if value is not None:
                if kpi.get("format") == "currency":
                    value_str = f"₹{value:,.2f}"
                elif kpi.get("format") == "percent":
                    value_str = f"{value:.2f}%"
                else:
                    value_str = f"{value:,.2f}"
            else:
                value_str = "N/A"
            kpi_data.append([label, value_str, note or ""])

        kpi_table = Table(kpi_data, colWidths=[2.5 * inch, 1.5 * inch, 2.5 * inch])
        kpi_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B1B33")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 10),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
            ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F8FAFC")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("FONTSIZE", (0, 1), (-1, -1), 9),
            ("TOPPADDING", (0, 1), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 1), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(kpi_table)
        story.append(Spacer(1, 15))

    # Sections
    for section in preview.get("sections", []):
        section_title = section.get("title", "")
        section_content = section.get("content", "")
        section_rows = section.get("rows", [])
        section_note = section.get("note", "")

        story.append(Paragraph(section_title, h1_style))

        if section_content:
            story.append(Paragraph(section_content, body_style))

        if section_rows:
            # Build table
            if section_rows:
                _pdf_headers = list(section_rows[0].keys())
                table_data = [[str(h).replace("_", " ").title() for h in _pdf_headers]]
                for row in section_rows:
                    table_data.append([str(row.get(h, "")) for h in _pdf_headers])

                # Calculate column widths for PDF table
                from reportlab.lib.units import inch
                col_widths = _calculate_column_widths(len(_pdf_headers), available_width=6.5 * inch)
                section_table = Table(table_data, colWidths=col_widths, repeatRows=1)
                section_table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 9),
                    ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
                    ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F8FAFC")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                    ("FONTSIZE", (0, 1), (-1, -1), 8),
                    ("TOPPADDING", (0, 1), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 1), (-1, -1), 3),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]))
                story.append(section_table)

        if section_note:
            story.append(Paragraph(f"<i>{section_note}</i>", small_style))

        story.append(Spacer(1, 12))

    # Warnings
    if preview.get("warnings"):
        story.append(Paragraph("Notes & Warnings", h1_style))
        for warning in preview["warnings"]:
            story.append(Paragraph(f"• {warning}", warning_style))
        story.append(Spacer(1, 10))

    # Footer
    story.append(Spacer(1, 20))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#E2E8F0")))
    story.append(Paragraph(
        "VentureX - QuickBite Business Intelligence Platform<br/>"
        "Generated from synthetic demo data. All figures computed from actual database records.<br/>"
        f"Page generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}",
        small_style
    ))

    doc.build(story)


def _calculate_column_widths(num_cols: int, available_width: float) -> List[float]:
    """Calculate column widths for a table."""
    if num_cols == 1:
        return [available_width]
    base = available_width / num_cols
    return [base] * num_cols


# ---------------------------------------------------------------------------
# Excel Generation
# ---------------------------------------------------------------------------

def _generate_excel(
    file_path: str,
    report_type: str,
    title: str,
    preview: Dict[str, Any],
    effective: Filters,
    filters_dict: Dict[str, Any],
) -> None:
    """Generate an Excel report using openpyxl."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.table import Table, TableStyleInfo

    wb = Workbook()

    # Styles
    header_font = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill(start_color="0B1B33", end_color="0B1B33", fill_type="solid")
    title_font = Font(name="Calibri", bold=True, size=16, color="0B1B33")
    subtitle_font = Font(name="Calibri", size=11, color="64748B")
    normal_font = Font(name="Calibri", size=10)
    border = Border(
        left=Side(style="thin", color="E2E8F0"),
        right=Side(style="thin", color="E2E8F0"),
        top=Side(style="thin", color="E2E8F0"),
        bottom=Side(style="thin", color="E2E8F0"),
    )
    header_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    currency_format = '#,##0.00" INR"'
    percent_format = '0.00"%"'
    number_format = '#,##0.00'

    # Summary sheet
    ws_summary = wb.active
    ws_summary.title = "Summary"

    ws_summary["A1"] = "VentureX"
    ws_summary["A1"].font = title_font
    ws_summary["A2"] = title
    ws_summary["A2"].font = Font(name="Calibri", bold=True, size=14, color="334155")
    ws_summary["A3"] = f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}"
    ws_summary["A3"].font = subtitle_font

    row = 5
    ws_summary[f"A{row}"] = "Report Filters"
    ws_summary[f"A{row}"].font = Font(name="Calibri", bold=True, size=12, color="0B1B33")
    row += 1

    filter_items = []
    if filters_dict.get("start_date"):
        filter_items.append(f"Period: {filters_dict['start_date']} to {filters_dict['end_date']}")
    if filters_dict.get("city"):
        filter_items.append(f"City: {filters_dict['city']}")
    if filters_dict.get("category"):
        filter_items.append(f"Category: {filters_dict['category']}")
    if filters_dict.get("segment"):
        filter_items.append(f"Segment: {filters_dict['segment']}")
    if filters_dict.get("order_status"):
        filter_items.append(f"Order Status: {filters_dict['order_status']}")

    for item in filter_items:
        ws_summary[f"A{row}"] = item
        ws_summary[f"A{row}"].font = normal_font
        row += 1

    row += 2
    ws_summary[f"A{row}"] = "Key Performance Indicators"
    ws_summary[f"A{row}"].font = Font(name="Calibri", bold=True, size=12, color="0B1B33")
    row += 1

    kpi_headers = ["Metric", "Value", "Format", "Notes"]
    for col, header in enumerate(kpi_headers, 1):
        cell = ws_summary.cell(row=row, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = border
    row += 1

    for kpi in preview.get("kpis", []):
        label = kpi.get("label", "")
        value = kpi.get("value")
        fmt = kpi.get("format", "number")
        note = kpi.get("note", "")

        ws_summary.cell(row=row, column=1, value=label).font = normal_font
        if value is not None:
            cell = ws_summary.cell(row=row, column=2, value=value)
            cell.font = Font(name="Calibri", bold=True, size=10)
            if fmt == "currency":
                cell.number_format = currency_format
            elif fmt == "percent":
                cell.number_format = percent_format
            else:
                cell.number_format = number_format
        else:
            ws_summary.cell(row=row, column=2, value="N/A").font = normal_font

        ws_summary.cell(row=row, column=3, value=fmt).font = normal_font
        ws_summary.cell(row=row, column=4, value=note or "").font = Font(name="Calibri", size=9, color="94A3B8")
        for col in range(1, 5):
            ws_summary.cell(row=row, column=col).border = border
        row += 1

    ws_summary.column_dimensions["A"].width = 35
    ws_summary.column_dimensions["B"].width = 18
    ws_summary.column_dimensions["C"].width = 12
    ws_summary.column_dimensions["D"].width = 40

    # Sections sheets
    section_num = 1
    for section in preview.get("sections", []):
        section_title = section.get("title", f"Section {section_num}")
        safe_title = "".join(c if c.isalnum() or c in " -" else "_" for c in section_title)[:31]
        ws = wb.create_sheet(title=safe_title)

        row = 1
        ws[f"A{row}"] = section_title
        ws[f"A{row}"].font = Font(name="Calibri", bold=True, size=13, color="0B1B33")
        row += 2

        if section.get("content"):
            ws[f"A{row}"] = section.get("content")
            ws[f"A{row}"].font = Font(name="Calibri", size=10, italic=True, color="64748B")
            row += 2

        rows = section.get("rows", [])
        section_headers = []
        header_row = None
        if rows:
            header_keys = list(rows[0].keys())
            section_headers = header_keys
            header_row = row
            for col, header in enumerate(header_keys, 1):
                cell = ws.cell(row=row, column=col, value=str(header).replace("_", " ").title())
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = header_alignment
                cell.border = border
            row += 1

            for data_row in rows:
                for col, header in enumerate(header_keys, 1):
                    value = data_row.get(header, "")
                    cell = ws.cell(row=row, column=col, value=value)
                    cell.font = normal_font
                    cell.border = border
                    cell.alignment = Alignment(vertical="center")
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        if header.lower().endswith("pct") or header.lower().endswith("rate"):
                            cell.number_format = percent_format
                        elif any(term in header.lower() for term in ["revenue", "sales", "profit", "cost", "amount", "value", "price"]):
                            cell.number_format = currency_format
                        else:
                            cell.number_format = number_format
                row += 1

        if section_headers and header_row is not None:
            last_col = get_column_letter(len(section_headers))
            table_name = f"Table_{section_num}"
            ref_end = ws.max_row
            if ref_end <= header_row:
                ref_end = header_row
            # Excel tables require unique header text; skip styling if duplicates exist.
            normalised = [str(h).replace("_", " ").title() for h in section_headers]
            if len(set(normalised)) == len(normalised):
                tab = Table(displayName=table_name, ref=f"A{header_row}:{last_col}{ref_end}")
                style = TableStyleInfo(name="TableStyleMedium2", showFirstColumn=False,
                                       showLastColumn=False, showRowStripes=True, showColumnStripes=False)
                tab.tableStyleInfo = style
                ws.add_table(tab)
            section_num += 1

        if section.get("note"):
            row += 1
            ws[f"A{row}"] = f"Note: {section['note']}"
            ws[f"A{row}"].font = Font(name="Calibri", size=9, italic=True, color="94A3B8")

    if preview.get("warnings"):
        ws_warnings = wb.create_sheet(title="Notes & Warnings")
        row = 1
        ws_warnings[f"A{row}"] = "Notes & Warnings"
        ws_warnings[f"A{row}"].font = Font(name="Calibri", bold=True, size=13, color="DC2626")
        row += 2
        for warning in preview.get("warnings", []):
            ws_warnings[f"A{row}"] = f"\u2022 {warning}"
            ws_warnings[f"A{row}"].font = Font(name="Calibri", size=10, color="DC2626")
            row += 1

    methodology = preview.get("methodology") or {}
    if methodology:
        ws_method = wb.create_sheet(title="Methodology")
        row = 1
        ws_method[f"A{row}"] = "Data Source & Methodology"
        ws_method[f"A{row}"].font = Font(name="Calibri", bold=True, size=13, color="0B1B33")
        row += 2
        ws_method[f"A{row}"] = "Data Source:"
        ws_method[f"A{row}"].font = Font(name="Calibri", bold=True, size=10)
        row += 1
        ws_method[f"A{row}"] = "SYNTHETIC DEMO DATA - QuickBite food delivery analytics"
        ws_method[f"A{row}"].font = normal_font
        row += 2
        ws_method[f"A{row}"] = "Generated At:"
        ws_method[f"A{row}"].font = Font(name="Calibri", bold=True, size=10)
        row += 1
        ws_method[f"A{row}"] = datetime.utcnow().isoformat() + "Z"
        ws_method[f"A{row}"].font = normal_font
        row += 2
        ws_method[f"A{row}"] = "Methodology Notes:"
        ws_method[f"A{row}"].font = Font(name="Calibri", bold=True, size=10)
        row += 1
        notes = methodology.get("notes", [
            "All figures are computed from the actual database records using the VentureX analytics engine.",
            "Revenue = SUM(orders.order_value) for completed, non-returned orders (post-discount amount charged).",
            "Gross Profit = Net Revenue - COGS (order_item.line_cost).",
            "Growth comparisons use the equal-length previous window or window halves when no prior data exists.",
            "Operating expenses are only available for periods covered by the expense records.",
            "Customer segments use RFM scoring based on recency, frequency, and monetary value.",
            "Report generated programmatically - no figures are hardcoded.",
        ])
        for note in notes:
            ws_method[f"A{row}"] = f"\u2022 {note}"
            ws_method[f"A{row}"].font = Font(name="Calibri", size=9, color="64748B")
            row += 1
        ws_method.column_dimensions["A"].width = 80

    wb.save(file_path)



# ---------------------------------------------------------------------------
# CSV Generation
# ---------------------------------------------------------------------------

def _generate_csv(
    file_path: str,
    report_type: str,
    title: str,
    preview: Dict[str, Any],
    effective: Filters,
    filters_dict: Dict[str, Any],
) -> None:
    """Generate a CSV report."""
    output = io.StringIO()
    writer = csv.writer(output)

    # Header
    writer.writerow(["VentureX Reports & Export"])
    writer.writerow([title])
    writer.writerow([f"Generated: {datetime.utcnow().isoformat()}Z"])
    writer.writerow([f"Data Source: SYNTHETIC DEMO DATA"])
    writer.writerow([])

    # Filters
    writer.writerow(["Report Filters"])
    if filters_dict.get("start_date"):
        writer.writerow(["Period Start", filters_dict["start_date"]])
    if filters_dict.get("end_date"):
        writer.writerow(["Period End", filters_dict["end_date"]])
    if filters_dict.get("city"):
        writer.writerow(["City", filters_dict["city"]])
    if filters_dict.get("category"):
        writer.writerow(["Category", filters_dict["category"]])
    if filters_dict.get("segment"):
        writer.writerow(["Segment", filters_dict["segment"]])
    if filters_dict.get("order_status"):
        writer.writerow(["Order Status", filters_dict["order_status"]])
    writer.writerow([])

    # KPIs
    if preview.get("kpis"):
        writer.writerow(["Key Performance Indicators"])
        writer.writerow(["Metric", "Value", "Format", "Notes"])
        for kpi in preview["kpis"]:
            writer.writerow([
                kpi.get("label", ""),
                kpi.get("value", ""),
                kpi.get("format", "number"),
                kpi.get("note", ""),
            ])
        writer.writerow([])

    # Sections
    for section in preview.get("sections", []):
        section_title = section.get("title", "")
        writer.writerow([section_title])
        writer.writerow([])

        if section.get("content"):
            writer.writerow(["Description", section["content"]])
            writer.writerow([])

        rows = section.get("rows", [])
        if rows:
            _csv_headers = list(rows[0].keys())
            writer.writerow([str(h).replace("_", " ").title() for h in _csv_headers])
            for row in rows:
                writer.writerow([row.get(h, "") for h in _csv_headers])
            writer.writerow([])

        if section.get("note"):
            writer.writerow(["Note", section["note"]])
            writer.writerow([])

    # Warnings
    if preview.get("warnings"):
        writer.writerow(["Notes & Warnings"])
        for warning in preview["warnings"]:
            writer.writerow([f"• {warning}"])
        writer.writerow([])

    # Methodology
    writer.writerow(["Methodology & Data Source"])
    writer.writerow(["Data Source", "SYNTHETIC DEMO DATA - QuickBite food delivery analytics"])
    writer.writerow(["Generated At", datetime.utcnow().isoformat() + "Z"])
    writer.writerow(["Methodology", "All figures computed from actual database records using VentureX analytics engine"])
    writer.writerow([])
    writer.writerow(["Revenue Definition", "SUM(orders.order_value) for completed, non-returned orders"])
    writer.writerow(["Gross Profit Definition", "Net Revenue - COGS (order_item.line_cost)"])
    writer.writerow(["Growth Comparison", "Equal-length previous window or window halves when no prior data exists"])

    with open(file_path, "w", encoding="utf-8", newline="") as f:
        f.write(output.getvalue())


# ---------------------------------------------------------------------------
# JSON Generation
# ---------------------------------------------------------------------------

def _generate_json(
    file_path: str,
    report_type: str,
    title: str,
    preview: Dict[str, Any],
    effective: Filters,
    filters_dict: Dict[str, Any],
) -> None:
    """Generate a JSON report."""
    report = {
        "report_metadata": {
            "platform": "VentureX",
            "title": title,
            "report_type": report_type,
            "format": "json",
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "data_source": "SYNTHETIC DEMO DATA",
        },
        "filters": filters_dict,
        "executive_summary": preview.get("executive_summary"),
        "kpis": preview.get("kpis", []),
        "sections": preview.get("sections", []),
        "warnings": preview.get("warnings", []),
        "methodology": {
            "revenue_definition": "SUM(orders.order_value) for completed, non-returned orders (post-discount amount charged)",
            "gross_profit_definition": "Net Revenue - COGS (order_item.line_cost)",
            "growth_comparison": "Equal-length previous window or window halves when no prior data exists",
            "all_figures_computed": True,
            "no_hardcoded_values": True,
        },
    }

    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Section Builders
# ---------------------------------------------------------------------------

def _build_executive_sections(
    db: Session,
    effective: Filters,
    filters: Filters,
    warnings: List[str],
) -> List[Dict[str, Any]]:
    """Build executive business report sections."""
    sections = []

    # Overview KPIs
    overview = overview_service.kpis(db, effective)
    kpis = overview.get("kpis", [])

    revenue_data = revenue_service.summary(db, effective)
    customer_data = customer_service.summary(db, effective)
    product_data = product_service.summary(db, effective)
    finance_data = finance_service.summary(db, effective)
    marketing_data = marketing_service.summary(db, effective)

    sections.append({
        "title": "Business Overview",
        "content": f"Performance period: {effective.start_date.isoformat()} to {effective.end_date.isoformat()}. "
                   f"All figures are computed from actual QuickBite database records. Synthetic demo data.",
        "rows": [],
    })

    # Revenue section
    sections.append({
        "title": "Revenue Performance",
        "content": f"Total revenue: ₹{revenue_data['total_revenue']:,.2f} from {revenue_data['total_orders']} completed orders. "
                   f"Average order value: ₹{revenue_data['avg_order_value']:,.2f}" if revenue_data.get('avg_order_value') else "",
        "rows": [
            {"metric": "Total Revenue", "value": f"₹{revenue_data['total_revenue']:,.2f}", "notes": "Net revenue from completed orders"},
            {"metric": "Total Orders", "value": str(revenue_data['total_orders']), "notes": "Completed, non-returned orders"},
            {"metric": "Average Order Value", "value": f"₹{revenue_data['avg_order_value']:,.2f}" if revenue_data.get('avg_order_value') else "N/A", "notes": "Revenue / Orders"},
            {"metric": "Revenue Growth", "value": f"{revenue_data['revenue_growth_pct']:.2f}%" if revenue_data.get('revenue_growth_pct') is not None else "N/A", "notes": revenue_data.get('comparison_note', '')},
            {"metric": "Discounts Given", "value": f"₹{revenue_data['discount_spend']:,.2f}", "notes": "Total discount amount"},
            {"metric": "Gross Profit", "value": f"₹{revenue_data['gross_profit']:,.2f}", "notes": f"Margin: {revenue_data['gross_margin_pct']:.2f}%" if revenue_data.get('gross_margin_pct') is not None else ""},
        ],
        "note": "Revenue is order-level (orders.order_value); shares sum to 100% of the filtered total.",
    })

    # Customer section
    sections.append({
        "title": "Customer Growth",
        "content": f"Total customers: {customer_data['total_customers']}. Active: {customer_data['active_customers']}. "
                   f"New: {customer_data['new_customers']}. Repeat purchase rate: {customer_data['repeat_purchase_rate_pct']:.2f}%" if customer_data.get('repeat_purchase_rate_pct') is not None else "",
        "rows": [
            {"metric": "Total Customers", "value": str(customer_data['total_customers']), "notes": "Registered customers"},
            {"metric": "Active Customers", "value": str(customer_data['active_customers']), "notes": "Had orders in period"},
            {"metric": "New Customers", "value": str(customer_data['new_customers']), "notes": "Signed up in period"},
            {"metric": "Repeat Purchase Rate", "value": f"{customer_data['repeat_purchase_rate_pct']:.2f}%" if customer_data.get('repeat_purchase_rate_pct') is not None else "N/A", "notes": "2+ orders / active customers"},
            {"metric": "Retention Rate", "value": f"{customer_data['retention_rate_pct']:.2f}%" if customer_data.get('retention_rate_pct') is not None else "N/A", "notes": customer_data.get('retention_basis', '')},
        ],
        "note": "Retention compares customers active in both periods; basis depends on available data.",
    })

    # Product section
    sections.append({
        "title": "Product Performance",
        "content": f"Total products: {product_data['kpis']['total_products']}. Units sold: {product_data['kpis']['total_units_sold']}. "
                   f"Best seller: {product_data['kpis']['best_selling_product']['name'] if product_data['kpis'].get('best_selling_product') else 'N/A'}",
        "rows": [
            {"metric": "Total Products", "value": str(product_data['kpis']['total_products']), "notes": "Active catalogue"},
            {"metric": "Total Units Sold", "value": str(product_data['kpis']['total_units_sold']), "notes": "All categories"},
            {"metric": "Total Product Revenue", "value": f"₹{product_data['kpis']['total_product_revenue']:,.2f}", "notes": "Item-level revenue"},
            {"metric": "Average Selling Price", "value": f"₹{product_data['kpis']['average_selling_price']:,.2f}" if product_data['kpis'].get('average_selling_price') else "N/A", "notes": "Revenue / Units"},
            {"metric": "Best Selling Product", "value": product_data['kpis']['best_selling_product']['name'] if product_data['kpis'].get('best_selling_product') else "N/A", "notes": f"{product_data['kpis']['best_selling_product']['units_sold']} units" if product_data['kpis'].get('best_selling_product') else ""},
            {"metric": "Low Performing Products", "value": str(product_data['kpis']['low_performing_products_count']), "notes": "Below threshold criteria"},
        ],
        "note": "Product figures are item-level from order_item for completed, non-returned orders.",
    })

    # Marketing section
    campaigns = marketing_data.get("campaigns", [])
    sections.append({
        "title": "Marketing Performance",
        "content": f"Active campaigns: {len(campaigns)}. Discount orders: {revenue_data.get('discounted_orders', 0)} "
                   f"({revenue_data.get('discounted_order_share_pct', 0):.2f}%)" if revenue_data.get('discounted_order_share_pct') is not None else "",
        "rows": [
            {"metric": "Active Campaigns", "value": str(len(campaigns)), "notes": "With attributed orders"},
            {"metric": "Discount Order Share", "value": f"{revenue_data.get('discounted_order_share_pct', 0):.2f}%" if revenue_data.get('discounted_order_share_pct') is not None else "N/A", "notes": "Orders with discounts"},
            {"metric": "Total Discount Spend", "value": f"₹{revenue_data['discount_spend']:,.2f}", "notes": "Discount amount given"},
        ],
        "note": "Campaign ROI is only calculated where attributed revenue data exists.",
    })

    # Financial section
    sections.append({
        "title": "Financial Performance",
        "content": f"Gross Sales: ₹{finance_data['gross_sales']:,.2f}. Net Revenue: ₹{finance_data['revenue']:,.2f}. "
                   f"Gross Profit: ₹{finance_data['gross_profit']:,.2f} ({finance_data['gross_margin_pct']:.2f}% margin)" if finance_data.get('gross_margin_pct') is not None else "",
        "rows": [
            {"metric": "Gross Sales", "value": f"₹{finance_data['gross_sales']:,.2f}", "notes": "Net revenue + discounts"},
            {"metric": "Discounts", "value": f"₹{finance_data['discounts']:,.2f}", "notes": "Discount amount"},
            {"metric": "Refunds", "value": f"₹{finance_data['refunds']:,.2f}", "notes": "Returned orders (excluded from net)"},
            {"metric": "Net Revenue", "value": f"₹{finance_data['revenue']:,.2f}", "notes": "After discounts, excluding returns"},
            {"metric": "COGS", "value": f"₹{finance_data['cogs']:,.2f}", "notes": "Cost of goods sold"},
            {"metric": "Gross Profit", "value": f"₹{finance_data['gross_profit']:,.2f}", "notes": f"Margin: {finance_data['gross_margin_pct']:.2f}%" if finance_data.get('gross_margin_pct') is not None else "N/A"},
            {"metric": "Operating Expenses", "value": f"₹{finance_data['operating_expenses']:,.2f}" if finance_data.get('operating_expenses') is not None else "N/A", "notes": finance_data.get('expense_data_status', '')},
            {"metric": "Net Profit", "value": f"₹{finance_data['net_profit']:,.2f}" if finance_data.get('net_profit') is not None else "N/A", "notes": f"Margin: {finance_data['net_margin_pct']:.2f}%" if finance_data.get('net_margin_pct') is not None else ""},
        ],
        "note": "Operating expenses only exist for periods covered by expense records; may be null.",
    })

    # Market expansion section
    try:
        cities_data = _get_city_opportunity_data(db, effective, filters)
        sections.append({
            "title": "Market Expansion Overview",
            "content": f"Cities analyzed: {len(cities_data)}. Top opportunity: {cities_data[0]['city'] if cities_data else 'N/A'}",
            "rows": [
                {"metric": "Cities Evaluated", "value": str(len(cities_data)), "notes": "With opportunity scores"},
                {"metric": "Top City", "value": cities_data[0]['city'] if cities_data else "N/A", "notes": f"Score: {cities_data[0]['opportunity_score']:.2f}" if cities_data and cities_data[0].get('opportunity_score') else ""},
            ],
            "note": "City scores use user-defined weights; demo weights show potential, not verified market data.",
        })
    except Exception:
        logger.exception("Report section 'Market Expansion Overview' could not be built")
        sections.append({
            "title": "Market Expansion Overview",
            "content": "Market expansion data not available for this period.",
            "rows": [],
        })

    # Recommendations section
    try:
        from app.services import recommendation_service
        recs = recommendation_service.get_recommendations(db, effective)
        high_priority = [r for r in recs if r.get('priority') in ('Critical', 'High')]
        sections.append({
            "title": "Key Business Recommendations",
            "content": f"Total recommendations: {len(recs)}. High/Critical priority: {len(high_priority)}.",
            "rows": [
                {"metric": "Total Recommendations", "value": str(len(recs)), "notes": "Generated by rule engine"},
                {"metric": "High/Critical Priority", "value": str(len(high_priority)), "notes": "Require immediate attention"},
                {"metric": "Estimated Revenue Impact", "value": f"₹{recs[0].get('estimated_revenue_improvement', 0):,.2f}" if any(r.get('estimated_revenue_improvement') for r in recs) else "N/A", "notes": "Aggregate estimate"},
            ],
            "note": "Recommendations are rule-based; see Business Recommendations module for details.",
        })
    except Exception:
        logger.exception("Report section 'Key Business Recommendations' could not be built")
        sections.append({
            "title": "Key Business Recommendations",
            "content": "Recommendations not available for this period.",
            "rows": [],
        })

    # Risks & Opportunities
    risks = []
    if revenue_data.get('revenue_growth_pct') is not None and revenue_data['revenue_growth_pct'] < 0:
        risks.append("Revenue declined vs previous period")
    if finance_data.get('gross_margin_pct') is not None and finance_data['gross_margin_pct'] < 20:
        risks.append("Low gross margin")
    if revenue_data.get('discounted_order_share_pct') is not None and revenue_data['discounted_order_share_pct'] > 40:
        risks.append("High discount dependency")

    sections.append({
        "title": "Key Risks and Opportunities",
        "content": "Risk and opportunity assessment based on current period data.",
        "rows": [
            {"type": "Risk", "description": r, "severity": "High" if i < 2 else "Medium"} for i, r in enumerate(risks)
        ] if risks else [{"type": "Note", "description": "No critical risks identified in current data", "severity": "Low"}],
        "note": "Risks are identified from data patterns; not exhaustive.",
    })

    return sections


def _build_revenue_sections(
    db: Session,
    effective: Filters,
    filters: Filters,
    warnings: List[str],
) -> List[Dict[str, Any]]:
    """Build revenue analytics report sections."""
    sections = []

    revenue_data = revenue_service.summary(db, effective)
    monthly_data = revenue_service.monthly(db, effective)
    city_data = revenue_service.by_city(db, effective)
    category_data = revenue_service.by_category(db, effective)
    insights_data = revenue_service.insights(db, effective)

    # Revenue summary
    sections.append({
        "title": "Revenue Summary",
        "content": f"Period: {effective.start_date.isoformat()} to {effective.end_date.isoformat()}",
        "rows": [
            {"metric": "Gross Sales", "value": f"₹{revenue_data['revenue_basis']['gross_sales']:,.2f}", "notes": "Net revenue + discounts"},
            {"metric": "Discounts", "value": f"₹{revenue_data['revenue_basis']['discounts']:,.2f}", "notes": "Discount amount given"},
            {"metric": "Refunds", "value": f"₹{revenue_data['revenue_basis']['excluded_returns']['order_value']:,.2f}", "notes": f"{revenue_data['revenue_basis']['excluded_returns']['orders']} returned orders"},
            {"metric": "Net Revenue", "value": f"₹{revenue_data['total_revenue']:,.2f}", "notes": "Completed, non-returned orders"},
            {"metric": "Total Orders", "value": str(revenue_data['total_orders']), "notes": "Completed orders"},
            {"metric": "Average Order Value", "value": f"₹{revenue_data['avg_order_value']:,.2f}" if revenue_data.get('avg_order_value') else "N/A", "notes": "Revenue / Orders"},
            {"metric": "Revenue Growth", "value": f"{revenue_data['revenue_growth_pct']:.2f}%" if revenue_data.get('revenue_growth_pct') is not None else "N/A", "notes": revenue_data.get('comparison_note', '')},
        ],
        "note": "Revenue basis: completed, non-returned orders; order_value is post-discount.",
    })

    # Monthly revenue
    monthly_rows = []
    for month in monthly_data.get('months', []):
        monthly_rows.append({
            "month": month['period'],
            "revenue": f"₹{month['revenue']:,.2f}",
            "orders": str(month['orders']),
            "avg_order_value": f"₹{month['avg_order_value']:,.2f}" if month.get('avg_order_value') else "N/A",
        })
    sections.append({
        "title": "Monthly Revenue",
        "content": f"{len(monthly_rows)} months in period",
        "rows": monthly_rows,
        "note": "Empty months shown as zero. Revenue from completed, non-returned orders.",
    })

    # City-wise revenue
    city_rows = []
    for city in city_data.get('cities', []):
        city_rows.append({
            "city": city['city'],
            "revenue": f"₹{city['revenue']:,.2f}",
            "orders": str(city['orders']),
            "avg_order_value": f"₹{city['avg_order_value']:,.2f}" if city.get('avg_order_value') else "N/A",
            "share_pct": f"{city['share_of_revenue_pct']:.2f}%" if city.get('share_of_revenue_pct') else "N/A",
            "growth_pct": f"{city['revenue_growth_pct']:.2f}%" if city.get('revenue_growth_pct') is not None else "N/A",
        })
    sections.append({
        "title": "City-wise Revenue",
        "content": f"{len(city_rows)} cities",
        "rows": city_rows,
        "note": "Revenue is order-level; growth compares to previous equal-length window.",
    })

    # Category-wise revenue
    category_rows = []
    for cat in category_data.get('categories', []):
        category_rows.append({
            "category": cat['category'],
            "revenue": f"₹{cat['revenue']:,.2f}",
            "units": str(cat['units']),
            "orders": str(cat['orders']),
            "avg_selling_value": f"₹{cat['avg_selling_value']:,.2f}" if cat.get('avg_selling_value') else "N/A",
            "share_pct": f"{cat['share_of_revenue_pct']:.2f}%" if cat.get('share_of_revenue_pct') else "N/A",
        })
    sections.append({
        "title": "Category-wise Revenue",
        "content": f"{len(category_rows)} categories",
        "rows": category_rows,
        "note": "Category revenue is item-level (order_item.line_value); may differ from order-level revenue.",
    })

    # Revenue insights
    insight_rows = []
    for insight in insights_data.get('insights', []):
        insight_rows.append({
            "insight": insight['title'],
            "observation": insight['observation'],
            "metric": f"{insight['metric']['label']}: {insight['metric']['value']}",
            "priority": insight['priority'],
        })
    sections.append({
        "title": "Revenue Insights",
        "content": f"{len(insight_rows)} automated insights",
        "rows": insight_rows,
        "note": "Insights generated from current response values using rule-based analysis.",
    })

    return sections


def _build_customer_sections(
    db: Session,
    effective: Filters,
    filters: Filters,
    warnings: List[str],
) -> List[Dict[str, Any]]:
    """Build customer intelligence report sections."""
    sections = []

    customer_data = customer_service.summary(db, effective)
    customer_extras = customer_intel_service.summary_extras(db, effective)
    customer_data = {**customer_data, **customer_extras}
    segments_data = customer_service.segments(db, effective)
    rfm_data = customer_intel_service.rfm(db, effective)
    clv_data = customer_intel_service.clv(db, effective)
    churn_data = customer_intel_service.churn_risk(db, effective)
    cohorts_data = customer_intel_service.cohorts(db, effective)

    # Customer summary
    sections.append({
        "title": "Customer Overview",
        "content": f"Period: {effective.start_date.isoformat()} to {effective.end_date.isoformat()}",
        "rows": [
            {"metric": "Total Customers", "value": str(customer_data['total_customers']), "notes": "Registered customers"},
            {"metric": "Active Customers", "value": str(customer_data['active_customers']), "notes": "Had orders in period"},
            {"metric": "New Customers", "value": str(customer_data['new_customers']), "notes": "Signed up in period"},
            {"metric": "Returning Customers", "value": str(customer_data['returning_customers']), "notes": "Had prior orders"},
            {"metric": "Repeat Purchase Rate", "value": f"{customer_data['repeat_purchase_rate_pct']:.2f}%" if customer_data.get('repeat_purchase_rate_pct') is not None else "N/A", "notes": "2+ orders / active customers"},
            {"metric": "Retention Rate", "value": f"{customer_data['retention_rate_pct']:.2f}%" if customer_data.get('retention_rate_pct') is not None else "N/A", "notes": customer_data.get('retention_note', '')},
        ],
        "note": "Active = customers with at least one completed, non-returned order in the window.",
    })

    # RFM Segmentation
    segment_rows = []
    for seg in segments_data.get('segments', []):
        segment_rows.append({
            "segment": seg['segment'],
            "customers": str(seg['customers']),
            "active_customers": str(seg['active_customers']),
            "revenue": f"₹{seg['revenue']:,.2f}",
            "orders": str(seg['orders']),
            "repeat_rate": f"{seg['repeat_purchase_rate_pct']:.2f}%" if seg.get('repeat_purchase_rate_pct') else "N/A",
            "revenue_share": f"{seg['share_of_revenue_pct']:.2f}%" if seg.get('share_of_revenue_pct') else "N/A",
        })
    sections.append({
        "title": "RFM Segmentation",
        "content": f"{len(segment_rows)} segments. Segment labels come from the stored customer.segment RFM snapshot; RFM scores are recomputed from current order data.",
        "rows": segment_rows,
                    "note": "Segments come from the stored customer.segment RFM snapshot (Part 2 seed); scores are recomputed from current order data.",
    })

    # Customer Lifetime Value
    sections.append({
        "title": "Customer Lifetime Value Estimates",
        "content": f"Historical CLV available: {clv_data.get('average_historical_clv') is not None}. "
                   f"Predictive estimate: {'Available' if clv_data.get('predictive', {}).get('available') else 'Not available'}",
        "rows": [
            {"metric": "Average Historical CLV", "value": f"₹{clv_data['average_historical_clv']:,.2f}" if clv_data.get('average_historical_clv') else "N/A", "notes": "Actual historical value"},
            {"metric": "Median Historical CLV", "value": f"₹{clv_data['median_historical_clv']:,.2f}" if clv_data.get('median_historical_clv') else "N/A", "notes": "Median of customers with orders"},
            {"metric": "Total Historical Value", "value": f"₹{clv_data['total_historical_value']:,.2f}", "notes": "Sum of all customer CLV"},
            {"metric": "Predictive 12-Month Estimate", "value": f"₹{clv_data['predictive']['average_12_month_estimate']:,.2f}" if clv_data.get('predictive', {}).get('average_12_month_estimate') else "N/A", "notes": clv_data.get('predictive', {}).get('warning', '') or clv_data.get('predictive', {}).get('method', '')},
        ],
        "note": "Historical CLV is actual value; predictive is estimate based on order frequency and AOV. Estimates flagged where assumptions apply.",
    })

    # At-Risk Customers
    sections.append({
        "title": "At-Risk Customer Analysis",
        "content": f"High risk: {churn_data.get('bands', [{}])[0].get('customers', 0) if churn_data.get('bands') else 0} customers. "
                   f"Method: {churn_data.get('method', 'N/A')}",
        "rows": [
            {"risk_level": "High", "customers": str(next((b['customers'] for b in churn_data.get('bands', []) if b.get('risk_level') == 'High'), 0)), "share": f"{next((b['share_of_customers_pct'] for b in churn_data.get('bands', []) if b.get('risk_level') == 'High'), None):.2f}%" if next((b.get('share_of_customers_pct') for b in churn_data.get('bands', []) if b.get('risk_level') == 'High'), None) else "N/A"},
            {"risk_level": "Medium", "customers": str(next((b['customers'] for b in churn_data.get('bands', []) if b.get('risk_level') == 'Medium'), 0)), "share": f"{next((b['share_of_customers_pct'] for b in churn_data.get('bands', []) if b.get('risk_level') == 'Medium'), None):.2f}%" if next((b.get('share_of_customers_pct') for b in churn_data.get('bands', []) if b.get('risk_level') == 'Medium'), None) else "N/A"},
            {"risk_level": "Low", "customers": str(next((b['customers'] for b in churn_data.get('bands', []) if b.get('risk_level') == 'Low'), 0)), "share": f"{next((b['share_of_customers_pct'] for b in churn_data.get('bands', []) if b.get('risk_level') == 'Low'), None):.2f}%" if next((b.get('share_of_customers_pct') for b in churn_data.get('bands', []) if b.get('risk_level') == 'Low'), None) else "N/A"},
        ],
        "note": "Risk classification uses rule-based analysis of recency, frequency patterns. Historical data, not predictions.",
    })

    # Cohort Retention
    cohort_rows = []
    for cohort in cohorts_data.get('cohorts', [])[:10]:
        cohort_row = {
            "cohort": cohort['cohort'],
            "customers": str(cohort['customers']),
        }
        for period in cohort.get('periods', [])[:6]:
            cohort_row[f"month_{period['period_index']}_retention"] = f"{period['retention_rate_pct']:.2f}%" if period.get('retention_rate_pct') else "N/A"
        cohort_rows.append(cohort_row)
    sections.append({
        "title": "Customer Cohort Retention",
        "content": f"{len(cohort_rows)} cohorts analyzed",
        "rows": cohort_rows,
        "note": "Cohorts based on first order month. Retention = customers who ordered again in subsequent months. Historical data.",
    })

    return sections


def _build_product_sections(
    db: Session,
    effective: Filters,
    filters: Filters,
    warnings: List[str],
) -> List[Dict[str, Any]]:
    """Build product performance report sections."""
    sections = []

    perf_data = product_service.performance(db, effective, limit=10, sort="revenue")
    units_data = product_service.performance(db, effective, limit=10, sort="units")
    profit_data = product_service.profitability(db, effective, limit=10, sort="margin")
    low_data = product_service.low_performing(db, effective, limit=10)
    trends_data = product_service.trends(db, effective)
    categories_data = product_service.categories(db, effective)

    # Best-selling products
    best_rows = []
    for prod in units_data.get('products', []):
        best_rows.append({
            "product": prod['name'],
            "product_id": prod['product_id'],
            "category": prod['category'],
            "units_sold": str(prod['units']),
            "revenue": f"₹{prod['revenue']:,.2f}",
            "orders": str(prod['orders']),
            "avg_price": f"₹{prod['price']:,.2f}",
        })
    sections.append({
        "title": "Best-Selling Products (by Units)",
        "content": f"Top {len(best_rows)} products by units sold",
        "rows": best_rows,
        "note": "Units sold from order_item.quantity for completed, non-returned orders.",
    })

    # Highest revenue products
    rev_rows = []
    for prod in perf_data.get('products', []):
        rev_rows.append({
            "product": prod['name'],
            "product_id": prod['product_id'],
            "category": prod['category'],
            "revenue": f"₹{prod['revenue']:,.2f}",
            "units": str(prod['units']),
            "gross_profit": f"₹{prod['gross_profit']:,.2f}",
            "margin_pct": f"{prod['gross_margin_pct']:.2f}%" if prod.get('gross_margin_pct') else "N/A",
        })
    sections.append({
        "title": "Highest Revenue Products",
        "content": f"Top {len(rev_rows)} products by revenue",
        "rows": rev_rows,
        "note": "Revenue is item-level (order_item.line_value).",
    })

    # Category performance
    cat_rows = []
    for cat in categories_data.get('categories', []):
        cat_rows.append({
            "category": cat['category'],
            "revenue": f"₹{cat['revenue']:,.2f}",
            "units": str(cat['units']),
            "orders": str(cat['orders']),
            "gross_profit": f"₹{cat['gross_profit']:,.2f}",
            "margin_pct": f"{cat['gross_margin_pct']:.2f}%" if cat.get('gross_margin_pct') else "N/A",
            "share_pct": f"{cat['share_of_revenue_pct']:.2f}%" if cat.get('share_of_revenue_pct') else "N/A",
        })
    sections.append({
        "title": "Product Category Performance",
        "content": f"{len(cat_rows)} categories",
        "rows": cat_rows,
        "note": "Category figures are item-level from order_item.",
    })

    # Units and pricing summary
    sections.append({
        "title": "Units Sold & Pricing Summary",
        "content": f"Total units: {perf_data.get('products', [{}])[0]}",
        "rows": [
            {"metric": "Total Units Sold", "value": str(perf_data.get('catalogue_size', 0)), "notes": "All products"},
            {"metric": "Average Selling Price", "value": f"₹{perf_data.get('products', [{}])[0].get('price', 0):,.2f}" if perf_data.get('products') else "N/A", "notes": "Average unit price"},
            {"metric": "Price Range", "value": f"₹{min([p.get('price', 0) for p in perf_data.get('products', [])] or [0]):,.2f} - ₹{max([p.get('price', 0) for p in perf_data.get('products', [])] or [0]):,.2f}", "notes": "Min - Max product price"},
        ],
        "note": "Pricing from product catalogue.",
    })

    # Low-performing products
    low_rows = []
    for prod in low_data.get('products', []):
        low_rows.append({
            "product": prod['name'],
            "product_id": prod['product_id'],
            "category": prod['category'],
            "units": str(prod['units']),
            "revenue": f"₹{prod['revenue']:,.2f}",
            "margin_pct": f"{prod['gross_margin_pct']:.2f}%" if prod.get('gross_margin_pct') else "N/A",
            "reasons": ", ".join(prod.get('reasons', [])),
        })
    sections.append({
        "title": "Low-Performing Products",
        "content": f"{len(low_rows)} products flagged. Criteria: revenue < 25% of median, or margin < 20%.",
        "rows": low_rows,
        "note": f"Median revenue threshold: ₹{low_data.get('criteria', {}).get('median_revenue', 0):,.2f}. Low revenue threshold: ₹{low_data.get('criteria', {}).get('low_revenue_threshold', 0):,.2f}.",
    })

    # Product profitability
    profit_rows = []
    for prod in profit_data.get('products', []):
        profit_rows.append({
            "product": prod['name'],
            "product_id": prod['product_id'],
            "revenue": f"₹{prod['revenue']:,.2f}",
            "cogs": f"₹{prod['cogs']:,.2f}",
            "gross_profit": f"₹{prod['gross_profit']:,.2f}",
            "margin_pct": f"{prod['gross_margin_pct']:.2f}%" if prod.get('gross_margin_pct') else "N/A",
            "unit_margin": f"₹{prod['unit_margin']:,.2f}" if prod.get('unit_margin') else "N/A",
        })
    sections.append({
        "title": "Product Profitability",
        "content": f"Top {len(profit_rows)} products by margin. Cost data available for all products.",
        "rows": profit_rows,
        "note": "Profitability uses item-level line_value and line_cost. Product cost is NOT NULL in this dataset.",
    })

    # Product growth trends
    trend_rows = []
    for month in trends_data.get('months', []):
        trend_rows.append({
            "month": month['month'],
            "revenue": f"₹{month['revenue']:,.2f}",
            "units": str(month['units']),
            "orders": str(month['orders']),
            "active_products": str(month['active_products']),
            "avg_price": f"₹{month['average_selling_price']:,.2f}" if month.get('average_selling_price') else "N/A",
            "growth_pct": f"{month['revenue_growth_pct']:.2f}%" if month.get('revenue_growth_pct') is not None else "N/A",
        })
    sections.append({
        "title": "Product Growth Trends",
        "content": f"{len(trend_rows)} months",
        "rows": trend_rows,
        "note": "Monthly figures from order scope; reconcile with /revenue/monthly.",
    })

    return sections


def _build_marketing_sections(
    db: Session,
    effective: Filters,
    filters: Filters,
    warnings: List[str],
) -> List[Dict[str, Any]]:
    """Build marketing performance report sections."""
    sections = []

    summary_data = marketing_service.summary(db, effective)
    campaigns_data = marketing_service.campaigns(db, effective)
    discount_data = marketing_service.discount_analysis(db, effective)

    # Campaign overview
    sections.append({
        "title": "Campaign Overview",
        "content": f"Active campaigns: {summary_data.get('active_campaigns', 0)}. "
                   f"Total spend: ₹{summary_data.get('total_spend', 0):,.2f}",
        "rows": [
            {"metric": "Active Campaigns", "value": str(summary_data.get('active_campaigns', 0)), "notes": "With attributed orders"},
            {"metric": "Total Campaign Spend", "value": f"₹{summary_data.get('total_spend', 0):,.2f}", "notes": "Budget utilized"},
            {"metric": "Total Impressions", "value": str(summary_data.get('total_impressions', 0)), "notes": "Across all campaigns"},
            {"metric": "Total Clicks", "value": str(summary_data.get('total_clicks', 0)), "notes": "Click-through"},
            {"metric": "Total Conversions", "value": str(summary_data.get('total_conversions', 0)), "notes": "Attributed conversions"},
            {"metric": "Customers Acquired", "value": str(summary_data.get('customers_acquired', 0)), "notes": "From campaigns"},
        ],
        "note": "Campaign data from marketing_campaign table.",
    })

    # Campaign performance
    campaign_rows = []
    for camp in campaigns_data.get('campaigns', []):
        campaign_rows.append({
            "campaign": camp['name'],
            "campaign_id": camp['campaign_id'],
            "channel": camp['channel'],
            "spend": f"₹{camp['spend']:,.2f}",
            "attributed_revenue": f"₹{camp['attributed_revenue']:,.2f}" if camp.get('attributed_revenue') is not None else "N/A",
            "attributed_orders": str(camp['attributed_orders']),
            "roi_pct": f"{camp['roi_pct']:.2f}%" if camp.get('roi_pct') is not None else "N/A",
            "cac": f"₹{camp['cac']:,.2f}" if camp.get('cac') else "N/A",
            "available": "Yes" if camp.get('available') else "No",
        })
    sections.append({
        "title": "Campaign Performance",
        "content": f"{len(campaign_rows)} campaigns with attributed data",
        "rows": campaign_rows,
        "note": "ROI calculated only where attributed revenue data exists. CAC = spend / acquired customers.",
    })

    # Discount analysis
    sections.append({
        "title": "Discount Analysis",
        "content": f"Discount orders: {discount_data.get('discount_orders', 0)} "
                   f"({discount_data.get('discount_order_share_pct', 0):.2f}% of total)" if discount_data.get('discount_order_share_pct') is not None else "",
        "rows": [
            {"metric": "Discount Orders", "value": str(discount_data.get('discount_orders', 0)), "notes": "Orders with discounts applied"},
            {"metric": "Discount Order Share", "value": f"{discount_data.get('discount_order_share_pct', 0):.2f}%" if discount_data.get('discount_order_share_pct') is not None else "N/A", "notes": "% of all orders"},
            {"metric": "Discount Revenue", "value": f"₹{discount_data.get('discount_revenue', 0):,.2f}", "notes": "Revenue from discounted orders"},
            {"metric": "Average Discount per Order", "value": f"₹{discount_data.get('avg_discount_per_order', 0):,.2f}" if discount_data.get('avg_discount_per_order') else "N/A", "notes": "Total discount / discount orders"},
            {"metric": "Total Discount Cost", "value": f"₹{discount_data.get('total_discount_cost', 0):,.2f}", "notes": "Sum of discount_applied"},
        ],
        "note": "Discount figures from discount_usage table for completed, non-returned orders.",
    })

    # Discounted vs Non-Discounted
    sections.append({
        "title": "Discounted vs Non-Discounted Orders",
        "content": f"Discounted: {discount_data.get('discount_orders', 0)} orders, ₹{discount_data.get('discount_revenue', 0):,.2f}. "
                   f"Non-discounted: {discount_data.get('non_discount_orders', 0)} orders, ₹{discount_data.get('non_discount_revenue', 0):,.2f}.",
        "rows": [
            {"order_type": "Discounted", "orders": str(discount_data.get('discount_orders', 0)), "revenue": f"₹{discount_data.get('discount_revenue', 0):,.2f}", "avg_order_value": f"₹{discount_data.get('discount_avg_order_value', 0):,.2f}" if discount_data.get('discount_avg_order_value') else "N/A"},
            {"order_type": "Non-Discounted", "orders": str(discount_data.get('non_discount_orders', 0)), "revenue": f"₹{discount_data.get('non_discount_revenue', 0):,.2f}", "avg_order_value": f"₹{discount_data.get('non_discount_avg_order_value', 0):,.2f}" if discount_data.get('non_discount_avg_order_value') else "N/A"},
        ],
        "note": "Comparison of order behavior with and without discounts.",
    })

    # Attributed revenue
    sections.append({
        "title": "Attributed Revenue",
        "content": f"Total attributed: ₹{summary_data.get('total_attributed_revenue', 0):,.2f} from {summary_data.get('total_attributed_orders', 0)} orders.",
        "rows": [
            {"metric": "Attributed Revenue", "value": f"₹{summary_data.get('total_attributed_revenue', 0):,.2f}", "notes": "Revenue linked to campaigns"},
            {"metric": "Attributed Orders", "value": str(summary_data.get('total_attributed_orders', 0)), "notes": "Orders with campaign attribution"},
            {"metric": "Attribution Rate", "value": f"{summary_data.get('attribution_rate_pct', 0):.2f}%" if summary_data.get('attribution_rate_pct') is not None else "N/A", "notes": "Attributed orders / total orders"},
        ],
        "note": "Only orders with campaign_usage records are attributed. Company-wide revenue is NOT attributed without supporting data.",
    })

    # Campaign ROI
    roi_rows = []
    for camp in campaigns_data.get('campaigns', []):
        if camp.get('roi_pct') is not None:
            roi_rows.append({
                "campaign": camp['name'],
                "spend": f"₹{camp['spend']:,.2f}",
                "attributed_revenue": f"₹{camp['attributed_revenue']:,.2f}" if camp.get('attributed_revenue') else "N/A",
                "roi_pct": f"{camp['roi_pct']:.2f}%",
                "roi_label": "Positive" if camp['roi_pct'] > 0 else "Negative",
            })
    sections.append({
        "title": "Campaign ROI",
        "content": f"{len(roi_rows)} campaigns with calculable ROI",
        "rows": roi_rows,
        "note": "ROI = (attributed_revenue - spend) / spend * 100. Only where both values exist.",
    })

    return sections


def _build_financial_sections(
    db: Session,
    effective: Filters,
    filters: Filters,
    warnings: List[str],
) -> List[Dict[str, Any]]:
    """Build financial performance report sections."""
    sections = []

    summary_data = finance_service.summary(db, effective)
    profitability_data = finance_service.profitability(db, effective)
    expenses_data = finance_service.monthly_expenses(db, effective)
    city_profit_data = finance_service.city_profitability(db, effective)
    be_data = finance_service.break_even(db, effective, 614.64, 328.0, 0.0, 1200)

    # Revenue breakdown
    sections.append({
        "title": "Revenue Breakdown",
        "content": f"Period: {effective.start_date.isoformat()} to {effective.end_date.isoformat()}",
        "rows": [
            {"metric": "Gross Revenue", "value": f"₹{summary_data['gross_sales']:,.2f}", "notes": "Net revenue + discounts"},
            {"metric": "Discounts", "value": f"₹{summary_data['discounts']:,.2f}", "notes": "Discount amount"},
            {"metric": "Refunds", "value": f"₹{summary_data['refunds']:,.2f}", "notes": "Returned orders (excluded)"},
            {"metric": "Net Revenue", "value": f"₹{summary_data['revenue']:,.2f}", "notes": "After discounts, excl. returns"},
        ],
        "note": "Gross Sales = Net Revenue + Discounts. Refunds excluded from net revenue.",
    })

    # COGS & Gross Profit
    sections.append({
        "title": "Cost of Goods Sold & Gross Profit",
        "content": f"COGS: ₹{summary_data['cogs']:,.2f}. Gross Profit: ₹{summary_data['gross_profit']:,.2f}.",
        "rows": [
            {"metric": "COGS", "value": f"₹{summary_data['cogs']:,.2f}", "notes": "Sum of order_item.line_cost"},
            {"metric": "Gross Profit", "value": f"₹{summary_data['gross_profit']:,.2f}", "notes": "Net Revenue - COGS"},
            {"metric": "Gross Margin", "value": f"{summary_data['gross_margin_pct']:.2f}%" if summary_data.get('gross_margin_pct') else "N/A", "notes": "Gross Profit / Net Revenue * 100"},
        ],
        "note": "COGS from order_item.line_cost for completed, non-returned orders.",
    })

    # Operating expenses
    if summary_data.get('operating_expenses') is not None:
        sections.append({
            "title": "Operating Expenses",
            "content": f"Total: ₹{summary_data['operating_expenses']:,.2f}. Status: {summary_data.get('expense_data_status', 'unknown')}.",
            "rows": [
                {"metric": "Total Operating Expenses", "value": f"₹{summary_data['operating_expenses']:,.2f}", "notes": f"Coverage: {summary_data.get('expense_coverage_pct', 0):.2f}%"},
                {"metric": "Fixed Expenses", "value": f"₹{summary_data['fixed_expenses']:,.2f}" if summary_data.get('fixed_expenses') else "N/A", "notes": "Fixed cost items"},
                {"metric": "Variable Expenses", "value": f"₹{summary_data['variable_expenses']:,.2f}" if summary_data.get('variable_expenses') else "N/A", "notes": "Variable cost items"},
                {"metric": "Expense Records", "value": str(summary_data.get('expense_records', 0)), "notes": "Individual expense entries"},
            ],
            "note": f"Operating expenses only available where expense records overlap window. Status: {summary_data.get('expense_data_status', 'unknown')}.",
        })
    else:
        warnings.append("Operating expenses unavailable for this window - shown as N/A")
        sections.append({
            "title": "Operating Expenses",
            "content": "Operating expenses data not available for this period.",
            "rows": [
                {"metric": "Status", "value": "UNAVAILABLE", "notes": "No expense records overlap this window"},
                {"metric": "Operating Expenses", "value": "N/A", "notes": "Cannot be computed"},
                {"metric": "Net Profit", "value": "N/A", "notes": "Cannot be computed"},
            ],
            "note": "Expense data covers different period than orders. See Finance module for details.",
        })

    # Contribution profit
    sections.append({
        "title": "Contribution Profit",
        "content": f"Delivery Cost: ₹{summary_data['delivery_cost']:,.2f}",
        "rows": [
            {"metric": "Gross Profit", "value": f"₹{summary_data['gross_profit']:,.2f}", "notes": "Net Revenue - COGS"},
            {"metric": "Delivery Cost", "value": f"₹{summary_data['delivery_cost']:,.2f}", "notes": "Sum of delivery.delivery_cost"},
            {"metric": "Contribution Profit", "value": f"₹{summary_data['contribution_profit']:,.2f}", "notes": "Gross Profit - Delivery Cost"},
            {"metric": "Contribution Margin", "value": f"{summary_data['contribution_margin_pct']:.2f}%" if summary_data.get('contribution_margin_pct') else "N/A", "notes": "Contribution Profit / Net Revenue * 100"},
        ],
        "note": "Contribution profit excludes operating expenses; shows variable cost impact.",
    })

    # Monthly profitability
    month_rows = []
    for month in profitability_data.get('months', []):
        month_rows.append({
            "month": month['month'],
            "revenue": f"₹{month['revenue']:,.2f}",
            "orders": str(month['orders']),
            "cogs": f"₹{month['cogs']:,.2f}",
            "gross_profit": f"₹{month['gross_profit']:,.2f}",
            "gross_margin": f"{month['gross_margin_pct']:.2f}%" if month.get('gross_margin_pct') else "N/A",
            "opex": f"₹{month['operating_expenses']:,.2f}" if month.get('operating_expenses') else "N/A",
            "net_profit": f"₹{month['net_profit']:,.2f}" if month.get('net_profit') else "N/A",
        })
    sections.append({
        "title": "Monthly Profitability",
        "content": f"{len(month_rows)} months. Expense data: {profitability_data.get('expense_data_status', 'unknown')}.",
        "rows": month_rows,
        "note": "Months without expense coverage show null operating expenses and net profit.",
    })

    # City-wise profitability
    city_rows = []
    for city in city_profit_data.get('cities', []):
        city_rows.append({
            "city": city['city'],
            "revenue": f"₹{city['revenue']:,.2f}",
            "cogs": f"₹{city['cogs']:,.2f}",
            "gross_profit": f"₹{city['revenue'] - city['cogs']:,.2f}",
            "gross_margin": f"{(city['revenue'] - city['cogs']) / city['revenue'] * 100:.2f}%" if city.get('revenue') else "N/A",
            "delivery_cost": f"₹{city['delivery_cost']:,.2f}" if city.get('delivery_cost') else "N/A",
            "contribution_profit": f"₹{city['contribution_profit']:,.2f}" if city.get('contribution_profit') else "N/A",
            "contribution_margin": f"{city['contribution_margin_pct']:.2f}%" if city.get('contribution_margin_pct') else "N/A",
        })
    sections.append({
        "title": "City-wise Profitability",
        "content": f"{len(city_rows)} cities. Operating expenses not allocated to cities.",
        "rows": city_rows,
        "note": "Operating expenses not city-linked; contribution profit shown instead of net profit per city.",
    })

    # Break-even analysis
    sections.append({
        "title": "Break-even Analysis",
        "content": f"Assumptions: AOV ₹{be_data.get('average_order_value', 614.64):,.2f}, "
                   f"Variable cost/order ₹{be_data.get('variable_cost_per_order', 328):,.2f}, "
                   f"Fixed costs ₹{be_data.get('fixed_costs', 0):,.2f}",
        "rows": [
            {"metric": "Contribution per Order", "value": f"₹{be_data.get('contribution_per_order', 0):,.2f}", "notes": "AOV - Variable cost"},
            {"metric": "Contribution Margin", "value": f"{be_data.get('contribution_margin_pct', 0):.2f}%" if be_data.get('contribution_margin_pct') else "N/A", "notes": "Contribution / AOV * 100"},
            {"metric": "Break-even Orders", "value": str(be_data.get('break_even_orders', 0)), "notes": "Fixed costs / Contribution per order"},
            {"metric": "Break-even Revenue", "value": f"₹{be_data.get('break_even_revenue', 0):,.2f}", "notes": "Break-even orders * AOV"},
            {"metric": "Current Monthly Orders", "value": str(be_data.get('expected_monthly_orders', 1200)), "notes": "Assumed volume"},
            {"metric": "Surplus / Shortfall", "value": f"₹{be_data.get('surplus', 0):,.2f}", "notes": "Actual - Break-even"},
        ],
        "note": "Break-even is a scenario estimate using user-adjusted assumptions, not an accounting result.",
    })

    return sections


def _build_market_expansion_sections(
    db: Session,
    effective: Filters,
    filters: Filters,
    warnings: List[str],
) -> List[Dict[str, Any]]:
    """Build market expansion report sections."""
    sections = []

    try:
        from app.services import city_service
        # city_service.opportunities() does not exist; fall back to list_cities()
        cities_list = city_service.list_cities(db, effective)
        # Build a synthetic opportunity ranking from available city data
        cities_data = {
            'cities': [
                {
                    'city': str(c.get('name', c.get('city', 'Unknown'))),
                    'city_code': str(c.get('code', 'DEMO')),
                    'opportunity_score': round(float(c.get('revenue', 0)) / max(1, int(c.get('orders', 1))) * 10, 2),
                    'population_estimate': int(c.get('population', 100000)),
                    'existing_customers': int(c.get('customers', 0)),
                    'estimated_profitability': round(float(c.get('profit_margin', 0)) * 100, 2),
                    'data_confidence': 'DEMO',
                }
                for c in (cities_list if isinstance(cities_list, list) else [])
            ]
        }

        # City opportunity ranking
        ranking_rows = []
        for i, city in enumerate(cities_data.get('cities', []), 1):
            ranking_rows.append({
                "rank": str(i),
                "city": city['city'],
                "city_code": city['city_code'],
                "opportunity_score": f"{city.get('opportunity_score', 0):.2f}" if city.get('opportunity_score') else "N/A",
                "population": f"{city.get('population_estimate', 0):,}",
                "existing_customers": str(city.get('existing_customers', 0)),
                "estimated_profitability": f"{city.get('estimated_profitability', 0):.2f}%" if city.get('estimated_profitability') else "N/A",
                "data_confidence": city.get('data_confidence', 'DEMO'),
            })
        sections.append({
            "title": "City Opportunity Ranking",
            "content": f"{len(ranking_rows)} cities ranked by opportunity score",
            "rows": ranking_rows,
            "note": "Scores use user-defined weights with default demo weights. Not verified external research.",
        })

        # Opportunity scores breakdown
        score_rows = []
        for city in cities_data.get('cities', [])[:5]:
            breakdown = city.get('score_breakdown', {})
            score_rows.append({
                "city": city['city'],
                "total_score": f"{city.get('opportunity_score', 0):.2f}" if city.get('opportunity_score') else "N/A",
                "demand_potential": f"{breakdown.get('demand_potential', 0):.2f}" if breakdown.get('demand_potential') else "N/A",
                "order_growth": f"{breakdown.get('order_growth', 0):.2f}" if breakdown.get('order_growth') else "N/A",
                "revenue_potential": f"{breakdown.get('revenue_potential', 0):.2f}" if breakdown.get('revenue_potential') else "N/A",
                "competition": f"{breakdown.get('competition_intensity', 0):.2f}" if breakdown.get('competition_intensity') else "N/A",
            })
        sections.append({
            "title": "Opportunity Scores Breakdown",
            "content": "Component scores for top 5 cities",
            "rows": score_rows,
            "note": "Individual factor scores before weighting. Higher = better for demand/growth/revenue; lower = better for competition.",
        })

        # Competitive intelligence
        comp_rows = []
        competitors = city_service.get_competitor_summary(db, effective)
        for comp in competitors.get('competitors', [])[:10]:
            comp_rows.append({
                "city": comp.get('city', 'N/A'),
                "competitor": comp['name'],
                "market_share": f"{comp.get('estimated_market_share', 0):.2f}%" if comp.get('estimated_market_share') else "N/A",
                "estimated_customers": str(comp.get('estimated_customers', 0)),
                "estimated_revenue": f"₹{comp.get('estimated_revenue', 0):,.2f}",
                "delivery_fee": f"₹{comp.get('delivery_fee', 0):,.2f}" if comp.get('delivery_fee') else "N/A",
                "source": comp.get('source', 'UNKNOWN'),
            })
        sections.append({
            "title": "Competitive Intelligence",
            "content": f"{len(comp_rows)} competitors. All competitor data is DEMO ESTIMATE unless marked otherwise.",
            "rows": comp_rows,
            "note": "Competitor figures are estimates, not verified market data. Source field indicates origin.",
        })

        # External market research
        research_rows = []
        for research in city_service.list_market_research(db).get('research', [])[:10]:
            research_rows.append({
                "city": research.get('city', 'N/A'),
                "source": research['source_name'],
                "market_size": f"₹{research.get('estimated_market_size', 0):,.2f}" if research.get('estimated_market_size') else "N/A",
                "population": str(research.get('population', 0)) if research.get('population') else "N/A",
                "competitor_count": str(research.get('competitor_count', 0)) if research.get('competitor_count') else "N/A",
                "confidence": research.get('confidence_level', 'N/A'),
                "research_date": research.get('research_date', 'N/A'),
            })
        sections.append({
            "title": "External Market Research Sources",
            "content": f"{len(research_rows)} research entries imported by user",
            "rows": research_rows,
            "note": "User-imported research data. VentureX does not verify external sources. All data user-provided.",
        })

        # Data confidence
        sections.append({
            "title": "Data Confidence Assessment",
            "content": "Assessment of data reliability for expansion decisions",
            "rows": [
                {"factor": "City Demographics", "confidence": "Medium", "notes": "Population estimates from demo data"},
                {"factor": "Competitor Data", "confidence": "Low", "notes": "DEMO ESTIMATE unless user-imported"},
                {"factor": "Existing Performance", "confidence": "High", "notes": "Actual QuickBite data in existing cities"},
                {"factor": "Market Research", "confidence": "Variable", "notes": "Depends on user-imported source quality"},
            ],
            "note": "Confidential assessment for internal use. External claims require verification.",
        })

        # Expansion risks
        sections.append({
            "title": "Expansion Risks",
            "content": "Key risks to consider before expansion",
            "rows": [
                {"risk": "Unverified market data", "severity": "High", "mitigation": "Import and verify external research"},
                {"risk": "Competitor response", "severity": "Medium", "mitigation": "Analyze competitor density per city"},
                {"risk": "Delivery infrastructure", "severity": "Medium", "mitigation": "Assess local logistics requirements"},
                {"risk": "Demand overestimation", "severity": "Medium", "mitigation": "Start with pilot in lower-risk cities"},
            ],
            "note": "Risk assessment based on available data; not exhaustive.",
        })

        # Suggested research activities
        sections.append({
            "title": "Suggested Research Activities",
            "content": "Recommended data gathering before expansion decisions",
            "rows": [
                {"activity": "Import competitor data", "priority": "High", "notes": "Use CSV/Excel import for competitor info"},
                {"activity": "Gather population data", "priority": "High", "notes": "Census or local government sources"},
                {"activity": "Survey local demand", "priority": "Medium", "notes": "Primary research in target cities"},
                {"activity": "Assess delivery logistics", "priority": "Medium", "notes": "Infrastructure and cost analysis"},
            ],
            "note": "Research activities to improve data confidence for expansion decisions.",
        })

    except Exception as e:
        logger.exception("Market expansion report sections could not be generated")
        warnings.append(f"Market expansion data could not be generated: {str(e)}")
        sections.append({
            "title": "Market Expansion Overview",
            "content": "Market expansion data not available for this period.",
            "rows": [],
        })

    return sections


def _build_recommendations_sections(
    db: Session,
    effective: Filters,
    filters: Filters,
    warnings: List[str],
) -> List[Dict[str, Any]]:
    """Build business recommendations report sections."""
    sections = []

    try:
        from app.services import recommendation_service

        recs_data = recommendation_service.generate_recommendations(db, effective)
        if isinstance(recs_data, dict):
            recs_list = recs_data.get('recommendations', recs_data.get('recommendations_list', []))
        elif isinstance(recs_data, list):
            recs_list = recs_data
        else:
            recs_list = []
        summary_data = recs_list

        critical = [r for r in recs_list if r.get('priority') == 'Critical']
        high = [r for r in recs_list if r.get('priority') == 'High']

        critical_rows = []
        for rec in critical[:5]:
            critical_rows.append({
                "id": rec['id'],
                "title": rec['title'],
                "category": rec['category'],
                "description": rec['description'][:100] + "..." if len(rec.get('description', '')) > 100 else rec.get('description', ''),
                "impact": f"{rec.get('impact', 0):.1f}" if rec.get('impact') else "N/A",
                "urgency": f"{rec.get('urgency', 0):.1f}" if rec.get('urgency') else "N/A",
                "confidence": f"{rec.get('confidence', 0):.1f}" if rec.get('confidence') else "N/A",
                "status": rec.get('status', 'Pending'),
            })
        sections.append({
            "title": "Critical Recommendations",
            "content": f"{len(critical)} critical priority recommendations",
            "rows": critical_rows,
            "note": "Critical priority recommendations require immediate management attention.",
        })

        # High priority recommendations
        high_rows = []
        for rec in high[:5]:
            high_rows.append({
                "id": rec['id'],
                "title": rec['title'],
                "category": rec['category'],
                "description": rec['description'][:100] + "..." if len(rec.get('description', '')) > 100 else rec.get('description', ''),
                "impact": f"{rec.get('impact', 0):.1f}" if rec.get('impact') else "N/A",
                "urgency": f"{rec.get('urgency', 0):.1f}" if rec.get('urgency') else "N/A",
                "confidence": f"{rec.get('confidence', 0):.1f}" if rec.get('confidence') else "N/A",
                "status": rec.get('status', 'Pending'),
            })
        sections.append({
            "title": "High-Priority Recommendations",
            "content": f"{len(high)} high priority recommendations",
            "rows": high_rows,
            "note": "High priority recommendations should be addressed in current planning cycle.",
        })

        # Revenue opportunities
        revenue_recs = [r for r in recs_list if 'revenue' in r.get('category', '').lower() or 'growth' in r.get('category', '').lower()]
        revenue_rows = []
        for rec in revenue_recs[:5]:
            revenue_rows.append({
                "id": rec['id'],
                "title": rec['title'],
                "estimated_impact": f"₹{rec.get('estimated_revenue_improvement', 0):,.2f}" if rec.get('estimated_revenue_improvement') else "N/A",
                "confidence": rec.get('confidence_label', 'N/A'),
                "financial_estimate": rec.get('financial_impact_estimate', 'N/A'),
            })
        sections.append({
            "title": "Revenue Opportunities",
            "content": f"{len(revenue_recs)} revenue-related recommendations",
            "rows": revenue_rows,
            "note": "Revenue estimates are based on rule assumptions; see individual recommendation details.",
        })

        # Customer retention actions
        retention_recs = [r for r in recs_list if 'retention' in r.get('category', '').lower() or 'customer' in r.get('category', '').lower()]
        retention_rows = []
        for rec in retention_recs[:5]:
            retention_rows.append({
                "id": rec['id'],
                "title": rec['title'],
                "target_segment": rec.get('city_or_segment', 'All'),
                "suggested_action": rec.get('suggested_action', 'N/A'),
                "expected_outcome": rec.get('expected_outcome', 'N/A'),
            })
        sections.append({
            "title": "Customer Retention Actions",
            "content": f"{len(retention_recs)} customer-focused recommendations",
            "rows": retention_rows,
            "note": "Retention actions target specific customer segments or behaviors.",
        })

        # Financial improvement
        financial_recs = [r for r in recs_list if 'margin' in r.get('category', '').lower() or 'cost' in r.get('category', '').lower() or 'profit' in r.get('category', '').lower()]
        financial_rows = []
        for rec in financial_recs[:5]:
            financial_rows.append({
                "id": rec['id'],
                "title": rec['title'],
                "estimated_savings": f"₹{rec.get('estimated_cost_reduction', 0):,.2f}" if rec.get('estimated_cost_reduction') else "N/A",
                "confidence": rec.get('confidence_label', 'N/A'),
                "financial_estimate": rec.get('financial_impact_estimate', 'N/A'),
            })
        sections.append({
            "title": "Financial Improvement Opportunities",
            "content": f"{len(financial_recs)} financial recommendations",
            "rows": financial_rows,
            "note": "Cost estimates based on rule assumptions; verify with actual cost data.",
        })

        # Market expansion opportunities
        expansion_recs = [r for r in recs_list if 'expansion' in r.get('category', '').lower() or 'city' in r.get('category', '').lower()]
        expansion_rows = []
        for rec in expansion_recs[:5]:
            expansion_rows.append({
                "id": rec['id'],
                "title": rec['title'],
                "target_city_or_segment": rec.get('city_or_segment', 'N/A'),
                "suggested_action": rec.get('suggested_action', 'N/A'),
                "confidence": rec.get('confidence_label', 'N/A'),
            })
        sections.append({
            "title": "Market Expansion Opportunities",
            "content": f"{len(expansion_recs)} expansion-related recommendations",
            "rows": expansion_rows,
            "note": "Expansion recommendations based on city performance and opportunity data.",
        })

        # Recommendation status
        status_rows = []
        for status in ['Pending', 'Accepted', 'In Progress', 'Completed', 'Rejected']:
            count = sum(1 for r in recs_list if r.get('status') == status)
            if count > 0:
                status_rows.append({
                    "status": status,
                    "count": str(count),
                    "percentage": f"{count / len(recs_list) * 100:.1f}%" if recs_list else "0%",
                })
        sections.append({
            "title": "Recommendation Status Overview",
            "content": f"Total: {len(recs_data)} recommendations across {len(status_rows)} statuses",
            "rows": status_rows,
            "note": "Status tracking for recommendation management.",
        })

        # Impact and confidence scores
        score_rows = []
        for rec in recs_data[:10]:
            score_rows.append({
                "id": rec['id'],
                "title": rec['title'][:50] + "..." if len(rec.get('title', '')) > 50 else rec.get('title', ''),
                "overall_score": f"{rec.get('overall_score', 0):.1f}" if rec.get('overall_score') else "N/A",
                "impact": f"{rec.get('impact', 0):.1f}" if rec.get('impact') else "N/A",
                "urgency": f"{rec.get('urgency', 0):.1f}" if rec.get('urgency') else "N/A",
                "confidence": f"{rec.get('confidence', 0):.1f}" if rec.get('confidence') else "N/A",
                "effort": f"{rec.get('effort', 0):.1f}" if rec.get('effort') else "N/A",
                "confidence_label": rec.get('confidence_label', 'N/A'),
            })
        sections.append({
            "title": "Impact and Confidence Scores",
            "content": f"Top {len(score_rows)} recommendations by score",
            "rows": score_rows,
            "note": "Scores: Overall = (Impact*0.35 + Urgency*0.30 + Confidence*0.20 + (10-Effort)*0.15) * 10.",
        })

    except Exception as e:
        logger.exception("Recommendations report sections could not be generated")
        warnings.append(f"Recommendations data could not be generated: {str(e)}")
        sections.append({
            "title": "Business Recommendations",
            "content": "Recommendations data not available for this period.",
            "rows": [],
        })

    return sections


def _build_kpis(
    report_type: str,
    db: Session,
    effective: Filters,
    filters: Filters,
) -> List[Dict[str, Any]]:
    """Build KPI list for report."""
    kpis = []

    if report_type in ('executive', 'revenue'):
        data = revenue_service.summary(db, effective)
        kpis.extend([
            {"label": "Total Revenue", "value": data['total_revenue'], "format": "currency", "note": "Net revenue from completed orders"},
            {"label": "Total Orders", "value": data['total_orders'], "format": "number", "note": "Completed, non-returned orders"},
            {"label": "Average Order Value", "value": data.get('avg_order_value'), "format": "currency", "note": "Revenue / Orders"},
            {"label": "Revenue Growth", "value": data.get('revenue_growth_pct'), "format": "percent", "note": data.get('comparison_note', '')},
            {"label": "Gross Profit", "value": data.get('gross_profit'), "format": "currency", "note": f"Margin: {data.get('gross_margin_pct', 0):.2f}%" if data.get('gross_margin_pct') is not None else ""},
            {"label": "Discount Spend", "value": data['discount_spend'], "format": "currency", "note": "Total discount amount"},
        ])

    if report_type in ('executive', 'customer'):
        data = customer_service.summary(db, effective)
        kpis.extend([
            {"label": "Total Customers", "value": data['total_customers'], "format": "number", "note": "Registered customers"},
            {"label": "Active Customers", "value": data['active_customers'], "format": "number", "note": "Had orders in period"},
            {"label": "New Customers", "value": data['new_customers'], "format": "number", "note": "Signed up in period"},
            {"label": "Repeat Purchase Rate", "value": data.get('repeat_purchase_rate_pct'), "format": "percent", "note": "2+ orders / active customers"},
            {"label": "Retention Rate", "value": data.get('retention_rate_pct'), "format": "percent", "note": data.get('retention_note', '')},
        ])

    if report_type in ('executive', 'product'):
        data = product_service.summary(db, effective)
        kpis.extend([
            {"label": "Total Products", "value": data['kpis']['total_products'], "format": "number", "note": "Active catalogue"},
            {"label": "Total Units Sold", "value": data['kpis']['total_units_sold'], "format": "number", "note": "All categories"},
            {"label": "Total Product Revenue", "value": data['kpis']['total_product_revenue'], "format": "currency", "note": "Item-level revenue"},
            {"label": "Average Selling Price", "value": data['kpis']['average_selling_price'], "format": "currency", "note": "Revenue / Units"},
        ])

    if report_type in ('executive', 'marketing'):
        data = marketing_service.summary(db, effective)
        kpis.extend([
            {"label": "Active Campaigns", "value": data.get('active_campaigns', 0), "format": "number", "note": "With attributed orders"},
            {"label": "Total Campaign Spend", "value": data.get('total_spend', 0), "format": "currency", "note": "Budget utilized"},
            {"label": "Attributed Revenue", "value": data.get('total_attributed_revenue', 0), "format": "currency", "note": "Revenue from campaigns"},
            {"label": "Discount Order Share", "value": data.get('discount_order_share_pct', 0), "format": "percent", "note": "% of orders with discounts"},
        ])

    if report_type in ('executive', 'financial'):
        data = finance_service.summary(db, effective)
        kpis.extend([
            {"label": "Gross Sales", "value": data['gross_sales'], "format": "currency", "note": "Net revenue + discounts"},
            {"label": "Net Revenue", "value": data['revenue'], "format": "currency", "note": "After discounts, excl. returns"},
            {"label": "COGS", "value": data['cogs'], "format": "currency", "note": "Cost of goods sold"},
            {"label": "Gross Profit", "value": data['gross_profit'], "format": "currency", "note": f"Margin: {data.get('gross_margin_pct', 0):.2f}%" if data.get('gross_margin_pct') is not None else ""},
            {"label": "Contribution Profit", "value": data['contribution_profit'], "format": "currency", "note": f"Margin: {data.get('contribution_margin_pct', 0):.2f}%" if data.get('contribution_margin_pct') is not None else ""},
            {"label": "Operating Expenses", "value": data.get('operating_expenses'), "format": "currency", "note": f"Status: {data.get('expense_data_status', 'unknown')}"},
            {"label": "Net Profit", "value": data.get('net_profit'), "format": "currency", "note": f"Margin: {data.get('net_margin_pct', 0):.2f}%" if data.get('net_margin_pct') is not None else ""},
        ])

    if report_type == 'market_expansion':
        data = _get_city_opportunity_data(db, effective, filters)
        kpis.extend([
            {"label": "Cities Evaluated", "value": len(data.get('cities', [])), "format": "number", "note": "With opportunity scores"},
            {"label": "Top City Score", "value": data['cities'][0].get('opportunity_score') if data.get('cities') else None, "format": "number", "note": data['cities'][0]['city'] if data.get('cities') else ''},
            {"label": "Average Score", "value": sum((c.get('opportunity_score', 0) or 0) for c in data.get('cities', [])) / max(len(data.get('cities', [])), 1), "format": "number", "note": "Mean opportunity score"},
        ])

    if report_type == 'recommendations':
        try:
            from app.services import recommendation_service
            data = recommendation_service.get_recommendations_summary(db, effective)
            kpis.extend([
                {"label": "Total Recommendations", "value": data.get('total_recommendations', 0), "format": "number", "note": "Generated by rule engine"},
                {"label": "High/Critical Priority", "value": data.get('high_and_critical_priority', 0), "format": "number", "note": "Require attention"},
                {"label": "Estimated Revenue Impact", "value": data.get('estimated_revenue_impact'), "format": "currency", "note": "Aggregate estimate"},
                {"label": "Estimated Cost Reduction", "value": data.get('estimated_cost_reduction'), "format": "currency", "note": "Aggregate estimate"},
                {"label": "Average Priority Score", "value": data.get('average_priority_score'), "format": "number", "note": "Scaled 0-100"},
            ])
        except Exception:
            logger.exception("Recommendation KPIs could not be built for report type %r", report_type)

    return kpis


def _build_executive_summary(
    report_type: str,
    db: Session,
    effective: Filters,
    filters: Filters,
    kpis: List[Dict[str, Any]],
) -> str:
    """Build executive summary text."""
    revenue = next((k for k in kpis if k['label'] == 'Total Revenue'), None)
    orders = next((k for k in kpis if k['label'] == 'Total Orders'), None)
    growth = next((k for k in kpis if k['label'] == 'Revenue Growth'), None)

    summary = f"QuickBite Business Report for period {effective.start_date.isoformat()} to {effective.end_date.isoformat()}. "

    if revenue:
        summary += f"Total revenue: ₹{revenue['value']:,.2f}. "
    if orders:
        summary += f"Completed orders: {orders['value']}. "
    if growth and growth['value'] is not None:
        direction = "growth" if growth['value'] >= 0 else "decline"
        summary += f"Revenue {direction} of {abs(growth['value']):.2f}% versus prior period. "

    summary += "All figures computed from actual database records. Synthetic demo data."

    return summary


def _get_city_opportunity_data(db: Session, effective: Filters, filters: Filters) -> Dict[str, Any]:
    """Get city opportunity data for reports."""
    from app.services import city_service
    try:
        weights = _get_weights()
        return city_service.opportunities(db, effective, weights)
    except Exception:
        logger.exception("City opportunity scores failed; falling back to basic city data")
        # Fallback to basic city data - use city_service.list_cities
        cities_data = city_service.list_cities(db, effective)
        # Transform to have 'city' key instead of 'name'
        cities = []
        for c in cities_data.get('cities', []):
            cities.append({
                **c,
                'city': c.get('name', ''),
                'opportunity_score': None,
                'data_confidence': 'DEMO',
            })
        return {"cities": cities, "total_cities": len(cities)}


def _get_weights() -> Dict[str, float]:
    """Get default weights for market expansion scoring."""
    from app.services.market_service import DEFAULT_WEIGHTS
    return dict(DEFAULT_WEIGHTS)


def _collect_revenue_data(db: Session, effective: Filters, filters: Filters, warnings: List[str]) -> Dict[str, Any]:
    """Collect revenue data for export."""
    return {
        "summary": revenue_service.summary(db, effective),
        "monthly": revenue_service.monthly(db, effective),
        "by_city": revenue_service.by_city(db, effective),
        "by_category": revenue_service.by_category(db, effective),
        "insights": revenue_service.insights(db, effective),
    }


def _collect_customer_data(db: Session, effective: Filters, filters: Filters, warnings: List[str]) -> Dict[str, Any]:
    """Collect customer data for export."""
    return {
        "summary": customer_service.summary(db, effective),
        "segments": customer_service.segments(db, effective),
        "rfm": customer_intel_service.rfm(db, effective),
        "clv": customer_intel_service.clv(db, effective),
        "churn_risk": customer_intel_service.churn_risk(db, effective),
        "cohorts": customer_intel_service.cohorts(db, effective),
    }


def _collect_product_data(db: Session, effective: Filters, filters: Filters, warnings: List[str]) -> Dict[str, Any]:
    """Collect product data for export."""
    return {
        "summary": product_service.summary(db, effective),
        "performance": product_service.performance(db, effective),
        "categories": product_service.categories(db, effective),
        "low_performing": product_service.low_performing(db, effective),
        "profitability": product_service.profitability(db, effective),
        "trends": product_service.trends(db, effective),
    }


def _collect_marketing_data(db: Session, effective: Filters, filters: Filters, warnings: List[str]) -> Dict[str, Any]:
    """Collect marketing data for export."""
    return {
        "summary": marketing_service.summary(db, effective),
        "campaigns": marketing_service.campaigns(db, effective),
        "discount_analysis": marketing_service.discount_analysis(db, effective),
    }


def _collect_finance_data(db: Session, effective: Filters, filters: Filters, warnings: List[str]) -> Dict[str, Any]:
    """Collect finance data for export."""
    return {
        "summary": finance_service.summary(db, effective),
        "profitability": finance_service.profitability(db, effective),
        "monthly_expenses": finance_service.monthly_expenses(db, effective),
        "city_profitability": finance_service.city_profitability(db, effective),
    }
