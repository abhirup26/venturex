"""
Reports & Export API endpoints (Part 11).

Provides report templates, preview, generation, download, history, and data export.
All figures computed from actual database records using existing analytics services.
"""

from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.core.errors import AppError
from app.database.sa_models import City
from app.services import reports_service
from app.services.filters import Filters, validate_order_status
from app.utils.dates import parse_iso_date, validate_range

router = APIRouter(prefix="/reports", tags=["reports & export"])


# ------------------------------------------------------------------- templates

@router.get(
    "/templates",
    summary="Report templates",
    description="List of available standard report templates with their sections and default formats.",
)
def get_templates() -> Dict[str, Any]:
    """Return available report templates."""
    templates = reports_service.get_templates()
    return {
        "success": True,
        "data": {"templates": templates},
        "meta": {"count": len(templates)},
    }


# ------------------------------------------------------------------- preview

@router.post(
    "/preview",
    summary="Report preview",
    description="Generate a preview of a report with sections, KPIs, and content without creating a downloadable file.",
    response_model_exclude_unset=True,
)
def preview_report(
    report_type: str = Query(..., description="Report type: executive, revenue, customer, product, marketing, financial, market_expansion, recommendations"),
    format: str = Query("pdf", description="Export format: pdf, xlsx, csv, json"),
    start_date: str = Query(None, description="Start date YYYY-MM-DD"),
    end_date: str = Query(None, description="End date YYYY-MM-DD"),
    city_id: int = Query(None, ge=1, description="City ID filter"),
    category: str = Query(None, description="Product category filter"),
    order_status: str = Query("completed", description="Order status"),
    segment: str = Query(None, description="Customer segment filter"),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Generate a report preview."""
    try:
        preview = reports_service.generate_preview(
            db=db,
            report_type=report_type,
            format=format,
            start_date=start_date,
            end_date=end_date,
            city_id=city_id,
            category=category,
            order_status=order_status,
            segment=segment,
        )

        return {
            "success": True,
            "data": preview,
            "filters": preview.get("filters", {}),
            "meta": {
                "generated_at": preview.get("generated_at", ""),
                "data_source": preview.get("data_source", "SYNTHETIC DEMO DATA"),
            },
        }
    except HTTPException:
        raise
    except AppError:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Preview generation failed: {str(e)}")


# ------------------------------------------------------------------- generate

@router.post(
    "/generate",
    summary="Generate report",
    description="Generate a downloadable report in the specified format (PDF, Excel, CSV, JSON) with applied filters.",
    response_model_exclude_unset=True,
)
def generate_report(
    body: Dict[str, Any] = Body(..., description="Report generation request"),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Generate a report and return file info."""
    try:
        report_type = body.get("report_type")
        format = body.get("format", "pdf")
        start_date = body.get("start_date")
        end_date = body.get("end_date")
        city_id = body.get("city_id")
        category = body.get("category")
        order_status = body.get("order_status", "completed")
        segment = body.get("segment")
        include_charts = body.get("include_charts", True)
        custom_sections = body.get("custom_sections")

        if not report_type:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="'report_type' is required")

        if format not in reports_service.SUPPORTED_FORMATS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported format '{format}'. Supported: {', '.join(reports_service.SUPPORTED_FORMATS)}"
            )

        result = reports_service.generate_report(
            db=db,
            report_type=report_type,
            format=format,
            start_date=start_date,
            end_date=end_date,
            city_id=city_id,
            category=category,
            order_status=order_status,
            segment=segment,
            include_charts=include_charts,
            custom_sections=custom_sections,
        )

        return {
            "success": True,
            "data": {
                "report_id": result["report_id"],
                "report_name": result["report_name"],
                "report_type": result["report_type"],
                "format": result["format"],
                "filename": result["filename"],
                "file_size_bytes": result["file_size_bytes"],
                "generated_at": result["generated_at"],
                "message": result["message"],
            },
            "filters": result.get("filters", {}),
            "meta": {
                "generated_at": result["generated_at"],
                "download_available": True,
            },
        }

    except HTTPException:
        raise
    except AppError:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Report generation failed: {str(e)}")


# ------------------------------------------------------------------- download

@router.get(
    "/download/{report_id}",
    summary="Download report",
    description="Download a previously generated report file by ID.",
)
def download_report(
    report_id: str,
    db: Session = Depends(get_db),
) -> Response:
    """Download a generated report file."""
    file_path = reports_service.get_report_file(report_id)

    if file_path is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report {report_id} not found or file no longer available"
        )

    # Determine content type
    ext = file_path.split('.')[-1].lower()
    content_types = {
        "pdf": "application/pdf",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "csv": "text/csv; charset=utf-8",
        "json": "application/json",
    }
    content_type = content_types.get(ext, "application/octet-stream")

    # Get filename from history
    history = reports_service._report_history.get(report_id, {})
    filename = history.get("report_name", report_id)
    # Create a proper filename
    filename = f"venturex-{report_id}.{ext}"

    with open(file_path, "rb") as f:
        content = f.read()

    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Content-Type": content_type,
    }

    return Response(content=content, headers=headers, media_type=content_type)


# ------------------------------------------------------------------- history

@router.get(
    "/history",
    summary="Report history",
    description="List of previously generated reports with their status and filters.",
)
def get_history() -> Dict[str, Any]:
    """Return report generation history."""
    result = reports_service.get_history()
    return {
        "success": True,
        "data": result,
        "meta": {"total": result["total"]},
    }


# ------------------------------------------------------------------- delete

@router.delete(
    "/{report_id}",
    summary="Delete report",
    description="Delete a generated report file and remove it from history.",
)
def delete_report(
    report_id: str,
    _user=Depends(require_permission("reports.delete")),
) -> Dict[str, Any]:
    """Delete a report and its file."""
    try:
        result = reports_service.delete_report(report_id)

        if not result["success"]:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=result.get("error", {}).get("message", "Report not found")
            )

        return {
            "success": True,
            "data": {
                "report_id": result["report_id"],
                "message": result["message"],
            },
            "meta": {},
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Report deletion failed: {str(e)}")


# ------------------------------------------------------------------- export data

@router.post(
    "/export-data",
    summary="Export analytical data",
    description="Export structured analytical data in JSON or CSV format for technical users.",
    response_model_exclude_unset=True,
)
def export_data(
    body: Dict[str, Any] = Body(..., description="Export data request"),
    db: Session = Depends(get_db),
) -> Response:
    """Export structured data."""
    try:
        export_type = body.get("export_type", "all")
        format = body.get("format", "json")
        start_date = body.get("start_date")
        end_date = body.get("end_date")
        city_id = body.get("city_id")
        category = body.get("category")
        order_status = body.get("order_status", "completed")
        segment = body.get("segment")

        if format not in ["json", "csv"]:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Format must be 'json' or 'csv'")

        result = reports_service.export_data(
            db=db,
            export_type=export_type,
            format=format,
            start_date=start_date,
            end_date=end_date,
            city_id=city_id,
            category=category,
            order_status=order_status,
            segment=segment,
        )

        if format == "json":
            return {
                "success": True,
                "data": result["data"],
                "meta": result["meta"],
                "warnings": result.get("warnings", []),
            }
        else:
            # CSV format - generate CSV content
            import io
            import csv

            output = io.StringIO()
            writer = csv.writer(output)

            # Write header
            writer.writerow(["VentureX Export Data"])
            writer.writerow([f"Export Type: {export_type}"])
            writer.writerow([f"Format: {format.upper()}"])
            writer.writerow([f"Generated: {result['meta']['generated_at']}"])
            writer.writerow([])

            # Write data sections
            for section_name, section_data in result["data"].items():
                if isinstance(section_data, dict):
                    writer.writerow([f"=== {section_name.upper()} ==="])
                    writer.writerow([])

                    # Flatten the data
                    for key, value in section_data.items():
                        if isinstance(value, list):
                            if value:
                                writer.writerow([f"Section: {key}"])
                                writer.writerow(list(value[0].keys()))
                                for item in value[:100]:  # Limit to 100 rows
                                    writer.writerow(list(item.values()))
                                if len(value) > 100:
                                    writer.writerow([f"... ({len(value) - 100} more rows)"])
                                writer.writerow([])
                        elif isinstance(value, dict):
                            writer.writerow([f"Subsection: {key}"])
                            for sk, sv in value.items():
                                writer.writerow([sk, sv])
                            writer.writerow([])

            content = output.getvalue()
            filename = f"venturex-export-{export_type}-{start_date or 'all'}-to-{end_date or 'all'}.csv"

            return Response(
                content=content,
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            )

    except HTTPException:
        raise
    except AppError:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Data export failed: {str(e)}")
