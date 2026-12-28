"""Reusable data processing for imported business datasets.

Steps, in order:
1. Read the file (CSV/TSV/Excel) into a DataFrame and keep the raw bytes.
2. Detect columns, map them to the dataset schema and score data quality.
3. Validate and clean each row. Rows that fail are reported with the exact
   row number, column and raw value, never dropped silently.
4. Build a preview of the accepted rows plus a separate error list.
5. Optionally write the cleaned data to the real table.

The processed data is separate from the raw data: the raw file stays
untouched, the cleaned rows live in a DataFrame and (when imported) in the
analytics tables.
"""

from __future__ import annotations

import hashlib
import io
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import pandas as pd
from sqlalchemy.orm import Session

from app.datasets.catalogue import category_for_dataset
from app.services.ingestion_service import (
    DATASETS,
    SUPPORTED_FORMATS,
    IngestionError,
    _optional_default,
    _to_date,
    _to_enum,
    _to_int,
    build_cleaned_rows,
    detect_schema,
    ingest_dataset,
)

# Default limits. They live in settings when the deployment sets them; the
# numbers here are safe defaults so the service works before configuration.
DEFAULT_MAX_FILE_BYTES = 25 * 1024 * 1024  # 25 MB
MAX_ROWS_FOR_PREVIEW = 1000

CLEANING_STEPS = [
    "Trim whitespace from text values.",
    "Convert empty strings and common null markers to null.",
    "Parse dates from several layouts without changing the source file.",
    "Parse numbers, removing thousands separators and currency symbols.",
    "Validate required fields and reject rows with invalid values.",
    "Keep duplicate business keys in the report and skip them on insert.",
    "Record per-column null, distinct and outlier counts.",
]

SCORE_WEIGHTS = {
    "completeness": 0.30,
    "validity": 0.35,
    "uniqueness": 0.20,
    "consistency": 0.15,
}


@dataclass
class UploadResult:
    """Outcome of reading and validating an upload, before any write."""

    filename: str
    format: str
    bytes: int
    sha256: str
    dataset: str
    table: str
    category: str
    preview: List[Dict[str, Any]]
    schema: Dict[str, Any]
    quality: Dict[str, Any]
    errors: List[Dict[str, Any]]
    rows_total: int
    rows_valid: int
    rows_invalid: int
    rows_duplicate: int
    duplicate_rows: List[Dict[str, Any]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)


@dataclass
class ProcessingJob:
    """A saved import attempt, created before the rows are written."""

    id: int
    dataset_id: Optional[int]
    dataset_version_id: Optional[int]
    job_type: str
    status: str
    result: Optional[str] = None
    error: Optional[str] = None
    started_at: Optional[str] = None
    finished_at: Optional[str] = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _sha256(contents: bytes) -> str:
    return hashlib.sha256(contents).hexdigest()


def _safe_read(filename: str, contents: bytes) -> Tuple[pd.DataFrame, str]:
    """Read an upload without writing it anywhere first."""
    lower = filename.lower()
    if not any(lower.endswith(ext) for ext in SUPPORTED_FORMATS):
        raise IngestionError(
            "Unsupported file type. Upload a .csv, .tsv or .xlsx file.",
            code="unsupported_format",
        )
    try:
        if lower.endswith((".csv", ".tsv")):
            text = None
            for encoding in ("utf-8-sig", "utf-8", "latin-1"):
                try:
                    text = contents.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue
            if text is None:  # pragma: no cover - latin-1 never fails
                text = contents.decode("utf-8", errors="replace")
            separator = "\t" if lower.endswith(".tsv") else ","
            frame = pd.read_csv(io.StringIO(text), sep=separator)
        else:
            # Only .xlsx is read here. A legacy .xls needs xlrd, which this
            # deployment does not install, so it is rejected with a clear
            # message instead of being misread.
            if lower.endswith(".xls"):
                raise IngestionError(
                    "Legacy .xls files are not supported. Save the workbook as "
                    ".xlsx and upload that.",
                    code="unsupported_format",
                )
            frame = pd.read_excel(io.BytesIO(contents), sheet_name=0)
    except IngestionError:
        raise
    except Exception as exc:  # noqa: BLE001 - surfaced as a safe message
        raise IngestionError(
            f"Could not read the file: {exc}", code="parse_error"
        ) from exc
    if frame.empty:
        raise IngestionError("The uploaded file has no data rows.", code="empty_dataset")
    return frame, "excel" if lower.endswith(".xlsx") else ("tsv" if lower.endswith(".tsv") else "csv")


def _clean_string(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    text = str(value).strip()
    return text or None


def _to_number(value: Any) -> Tuple[Optional[float], bool]:
    if value is None:
        return None, True
    if isinstance(value, float) and math.isnan(value):
        return None, True
    if isinstance(value, bool):
        return float(value), True
    if isinstance(value, (int, float)):
        return float(value), True
    text = str(value).strip().replace(",", "").replace("₹", "").replace("$", "").replace(" ", "")
    if text == "" or text.lower() in {"nan", "none", "null", "na", "n/a", "-"}:
        return None, True
    pct = text.endswith("%")
    if pct:
        text = text[:-1]
    try:
        number = float(text)
    except ValueError:
        return None, False
    if pct:
        number /= 100.0
    if not math.isfinite(number):
        return None, False
    return number, True


def _null_text(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return str(value).strip().lower() in {"", "nan", "none", "null", "na", "n/a", "-"}


def _outlier_flags(series: pd.Series) -> List[bool]:
    """True for values beyond 3 standard deviations on a numeric column."""
    numeric = pd.to_numeric(series, errors="coerce").dropna()
    if len(numeric) < 8:
        return [False] * len(series)
    mean = float(numeric.mean())
    sd = float(numeric.std(ddof=0))
    if sd == 0:
        return [False] * len(series)
    return [
        bool(pd.notna(value) and abs(float(value) - mean) > 3 * sd) for value in series
    ]


def score_quality(
    frame: pd.DataFrame,
    errors: Sequence[Mapping[str, Any]],
    duplicate_rows: int,
    null_share: Mapping[str, float],
) -> Dict[str, Any]:
    """Score data quality 0-100 from completeness, validity, uniqueness and
    consistency. The four components are reported separately so a low score
    can always be traced to a cause."""
    total = max(len(frame), 1)
    completeness = 1.0 - sum(null_share.values()) / max(len(null_share), 1)
    validity = 1.0 - (len(errors) / total)
    uniqueness = 1.0 - (duplicate_rows / total)
    # Consistency: share of columns whose values have no control characters.
    consistent_columns = 0
    for column in frame.columns:
        values = frame[column]
        bad = sum(
            1
            for value in values
            if isinstance(value, str) and re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", value)
        )
        consistent_columns += 1 if bad == 0 else 0
    consistency = consistent_columns / max(len(frame.columns), 1)

    components = {
        "completeness": round(max(0.0, min(1.0, completeness)) * 100, 1),
        "validity": round(max(0.0, min(1.0, validity)) * 100, 1),
        "uniqueness": round(max(0.0, min(1.0, uniqueness)) * 100, 1),
        "consistency": round(max(0.0, min(1.0, consistency)) * 100, 1),
    }
    score = sum(components[name] * SCORE_WEIGHTS[name] for name in SCORE_WEIGHTS)
    if score >= 90:
        grade = "A"
    elif score >= 75:
        grade = "B"
    elif score >= 60:
        grade = "C"
    else:
        grade = "D"
    return {
        "score": round(score, 1),
        "grade": grade,
        "components": components,
        "rows_total": total,
        "rows_invalid": len(errors),
        "rows_duplicate": duplicate_rows,
        "null_share_by_column": {k: round(v, 4) for k, v in null_share.items()},
    }


def _column_profile(
    column: str, series: pd.Series, spec_type: Optional[str] = None
) -> Dict[str, Any]:
    nulls = int(series.isna().sum())
    profile: Dict[str, Any] = {
        "column": column,
        "non_null": int(len(series) - nulls),
        "null_count": nulls,
        "null_share": round(nulls / max(len(series), 1), 4),
        "distinct_count": int(series.nunique(dropna=True)),
    }
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().any():
        profile["min"] = round(float(numeric.min()), 2)
        profile["max"] = round(float(numeric.max()), 2)
        outliers = _outlier_flags(series)
        profile["outlier_count"] = int(sum(outliers))
    profile["sample_values"] = [
        _clean_string(value) for value in series.head(5).tolist() if not _null_text(value)
    ][:5]
    return profile


def _classify_rows(
    frame: pd.DataFrame,
    spec: Any,
    mapping: Mapping[str, str],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Return duplicate rows and rows with invalid values.

    Uses the same parsers as the cleaner. Row numbers are spreadsheet numbers
    (the header is row 1) and each entry carries the raw cells, so a user can
    find the row in their file.
    """
    raw = {
        target: frame[source] if source in frame.columns else pd.Series([None] * len(frame))
        for target, source in mapping.items()
    }
    seen = set()
    duplicates: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    def label(field_name: str) -> str:
        source = mapping.get(field_name)
        if source and str(source) != field_name:
            return f"{source} ({field_name})"
        return field_name

    for position in range(len(frame)):
        record: Dict[str, Any] = {}
        invalid: List[str] = []
        for col in spec.columns:
            value = raw.get(col.name)
            cell = value.iloc[position] if value is not None else None
            if col.kind == "id":
                text = _clean_string(cell)
                record[col.name] = text
                if text is None and col.required:
                    invalid.append(col.name)
            elif col.kind == "text":
                record[col.name] = _clean_string(cell)
            elif col.kind == "number":
                number, ok = _to_number(cell)
                if not ok:
                    invalid.append(col.name)
                record[col.name] = number
            elif col.kind == "int":
                number, ok = _to_int(cell)
                if not ok:
                    invalid.append(col.name)
                record[col.name] = number
            elif col.kind == "date":
                iso, ok = _to_date(cell)
                if not ok:
                    invalid.append(col.name)
                record[col.name] = iso
            elif col.kind == "enum":
                text, ok = _to_enum(cell, col.enum_values)
                if not ok:
                    invalid.append(col.name)
                record[col.name] = text
            else:  # pragma: no cover - defensive
                record[col.name] = _clean_string(cell)

        if spec.key == "orders":
            if record.get("status") in (None, ""):
                record["status"] = "completed"
            if record.get("is_return") in (None, ""):
                record["is_return"] = 0
        elif col_default := _optional_default(spec, record):
            record.update(col_default)

        if invalid:
            errors.append(
                {
                    "row": position + 2,
                    "fields": invalid,
                    "message": "Invalid value in: " + ", ".join(label(f) for f in invalid),
                    "raw_value": _raw_row_text(frame.iloc[position]),
                }
            )
            continue
        missing_required = [
            c.name for c in spec.columns if c.required and record.get(c.name) in (None, "")
        ]
        if missing_required:
            errors.append(
                {
                    "row": position + 2,
                    "fields": missing_required,
                    "message": "Missing required value in: "
                    + ", ".join(label(f) for f in missing_required),
                    "raw_value": _raw_row_text(frame.iloc[position]),
                }
            )
            continue

        key = tuple(str(record.get(c.name)) for c in spec.columns if c.kind == "id")
        if key in seen:
            duplicates.append(
                {
                    "row": position + 2,
                    "fields": [],
                    "message": "Duplicate business key; the first row was kept.",
                    "duplicate": True,
                    "raw_value": _raw_row_text(frame.iloc[position]),
                }
            )
            continue
        seen.add(key)

    return duplicates, errors


def _raw_row_text(row: pd.Series) -> str:
    """Return a compact string of the raw cells, for error reports."""
    parts = [f"{index}={value!r}" for index, value in row.items()]
    return "; ".join(parts)[:500]


def preview_frame(frame: pd.DataFrame, limit: int = MAX_ROWS_FOR_PREVIEW) -> List[Dict[str, Any]]:
    """Return a small, JSON-safe preview of the first rows."""
    sample = frame.head(limit).fillna("")
    records: List[Dict[str, Any]] = []
    for record in sample.to_dict(orient="records"):
        clean: Dict[str, Any] = {}
        for key, value in record.items():
            if isinstance(value, float) and math.isnan(value):
                clean[str(key)] = None
            elif isinstance(value, datetime):
                clean[str(key)] = value.isoformat()
            elif value is None:
                clean[str(key)] = None
            else:
                clean[str(key)] = str(value) if not isinstance(value, (int, float, bool)) else value
        records.append(clean)
    return records


def process_upload(
    filename: str,
    contents: bytes,
    dataset: str,
    *,
    max_bytes: int = DEFAULT_MAX_FILE_BYTES,
    db: Optional[Session] = None,
) -> UploadResult:
    """Read, detect, validate and score an upload without writing it.

    Raises IngestionError for an unsupported format, an empty file, an unknown
    dataset or a file over the size limit.
    """
    spec = DATASETS.get(dataset)
    if spec is None:
        raise IngestionError(
            f"Unknown dataset '{dataset}'. Supported: {', '.join(DATASETS)}.",
            code="unknown_dataset",
        )
    if len(contents) > max_bytes:
        raise IngestionError(
            f"File is {len(contents)} bytes; the limit is {max_bytes} bytes.",
            code="file_too_large",
            details={"limit_bytes": max_bytes, "received_bytes": len(contents)},
        )
    if not contents:
        raise IngestionError("The uploaded file is empty.", code="empty_file")

    frame, file_format = _safe_read(filename, contents)
    schema = detect_schema(frame.columns, spec)
    if not schema["complete"]:
        raise IngestionError(
            "The file is missing required column(s): "
            + ", ".join(schema["missing_required_columns"]),
            code="missing_columns",
            details=schema,
        )

    # The cleaner keeps the rows it accepted with their spreadsheet row
    # numbers (header is row 1) and counts what it dropped. A second pass
    # re-reads the raw cells with the same parsers so dropped rows are listed
    # with exact row numbers and raw values.
    rows, counters, notes = build_cleaned_rows(frame, spec, schema["mapping"])
    kept_numbers = {row.get("_row_number") for row in rows}
    kept_frame = frame.iloc[0:0]
    if kept_numbers:
        positions = [
            number - 2
            for number in sorted(kept_numbers)
            if isinstance(number, int) and 2 <= number <= len(frame) + 1
        ]
        kept_frame = frame.iloc[positions].reset_index(drop=True)

    duplicate_rows, validation_errors = _classify_rows(frame, spec, schema["mapping"])
    # The cleaner is authoritative on what it kept and what it dropped. The
    # second pass only adds detail for rows that are really absent from the
    # accepted set.
    dropped_numbers = set(range(2, len(frame) + 2)) - kept_numbers
    errors = [entry for entry in validation_errors if entry.get("row") in dropped_numbers]
    duplicate_rows = [entry for entry in duplicate_rows if entry.get("row") in dropped_numbers]

    duplicate_count = len(duplicate_rows) or int(counters.get("duplicates_removed") or 0)
    if len(rows) + len(errors) + duplicate_count != len(frame):
        # The cleaner dropped rows for another reason. Report the difference
        # so the row counts always add up to the rows in the file.
        missing = len(frame) - len(rows) - len(errors) - duplicate_count
        if missing > 0:
            errors.append(
                {
                    "row": None,
                    "fields": [],
                    "message": f"{missing} row(s) were dropped before validation.",
                    "approximate": True,
                }
            )

    null_share: Dict[str, float] = {}
    for column in frame.columns:
        null_share[str(column)] = round(float(frame[column].isna().mean()), 4)

    quality = score_quality(frame, errors, duplicate_count, null_share)

    profiles = [
        _column_profile(str(column), frame[column])
        for column in frame.columns[:40]
    ]

    return UploadResult(
        filename=filename,
        format=file_format,
        bytes=len(contents),
        sha256=_sha256(contents),
        dataset=spec.key,
        table=spec.table,
        category=category_for_dataset(spec.key) or "",
        preview=preview_frame(kept_frame),
        schema=schema,
        quality={**quality, "columns": profiles},
        errors=errors[:500],
        duplicate_rows=duplicate_rows[:500],
        rows_total=int(len(frame)),
        rows_valid=int(len(rows)),
        rows_invalid=len(errors),
        rows_duplicate=duplicate_count,
        notes=notes[:20],
        warnings=[],
        assumptions=[
            "Rows are validated against the dataset schema; no statistical imputation is used.",
            "Duplicate business keys are counted and skipped on insert, not merged.",
            "The raw file is never modified.",
        ],
        limitations=[
            "Only the first worksheet of an Excel workbook is read.",
            "Data quality scoring uses the rules documented in the API response, not a trained model.",
        ],
    )


def _empty_ingest_report(
    dataset: str,
    res: UploadResult,
    counters: Mapping[str, Any],
    extra_note: Optional[str] = None,
) -> Dict[str, Any]:
    """Build an ingest report for an upload where zero rows were written."""
    spec = DATASETS[dataset]
    notes = list(res.notes)
    if extra_note:
        notes.append(extra_note)
    return {
        "dataset": spec.key,
        "rejected_rows_detail": list(counters.get("rejected_rows_detail", [])),
        "duplicate_rows_detail": list(counters.get("duplicate_rows_detail", [])),
        "table": spec.table,
        "detected_columns": res.schema["detected_columns"],
        "column_mapping": res.schema["mapping"],
        "unknown_columns_ignored": res.schema["unknown_columns"],
        "rows": dict(counters),
        "inserted": 0,
        "skipped": 0,
        "notes": notes[:50],
        "assumptions": list(res.assumptions),
        "limitations": list(res.limitations),
    }


def persist_upload(
    filename: str,
    contents: bytes,
    result: UploadResult,
    db: Session,
    *,
    dataset_record_id: Optional[int] = None,
    dataset_version_id: Optional[int] = None,
    job_id: Optional[int] = None,
    raw_storage_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Write a validated upload to the real analytics table.

    The file is read again from the bytes the caller already has in memory, so
    the same file that was validated is the file that is written. The caller
    owns the transaction: it commits on success and rolls back on failure.

    A file with zero valid rows writes nothing and returns a report with
    ``inserted: 0``. An unknown reference (for example a city id that does not
    exist) is also reported with ``inserted: 0`` instead of raising, so the
    upload record shows what happened.
    """
    spec = DATASETS[result.dataset]
    frame, _ = _safe_read(filename, contents)
    schema = detect_schema(frame.columns, spec)
    rows, counters, _ = build_cleaned_rows(frame, spec, schema["mapping"])

    extra_note: Optional[str] = None
    if not rows:
        report = _empty_ingest_report(
            result.dataset,
            result,
            counters,
            extra_note="No rows could be accepted. Nothing was written.",
        )
    else:
        try:
            report = ingest_dataset(
                db,
                result.dataset,
                frame,
                source_dataset_id=dataset_record_id,
                source_version=str(dataset_version_id or job_id) if (dataset_version_id or job_id) else None,
            )
        except IngestionError as exc:
            if exc.code not in {"unknown_reference", "invalid_value"}:
                raise
            db.rollback()
            detail = dict(counters)
            detail["rejected_rows_detail"] = [
                {
                    "row": None,
                    "fields": [str(exc.details.get("field") or "")],
                    "message": exc.message,
                    "approximate": True,
                }
            ]
            report = _empty_ingest_report(
                result.dataset,
                result,
                detail,
                extra_note=f"Nothing was written: {exc.message}",
            )

    report["dataset_record_id"] = dataset_record_id
    report["dataset_version_id"] = dataset_version_id
    report["processing_job_id"] = job_id
    report["raw_storage_key"] = raw_storage_key
    report["bytes"] = len(contents)
    report["sha256"] = _sha256(contents)
    report["rows_total"] = int(len(frame))
    report["rows_valid"] = result.rows_valid
    report["rows_invalid"] = result.rows_invalid
    report["rows_duplicate"] = result.rows_duplicate
    report["quality_score"] = result.quality.get("score")
    return report


def describe_dataset_options() -> Dict[str, Any]:
    """Return the dataset catalogue the API and UI expose."""
    options: Dict[str, Any] = {}
    for key, spec in DATASETS.items():
        options[key] = {
            "table": spec.table,
            "category": category_for_dataset(key) or "",
            "description": spec.description,
            "required_columns": [c.name for c in spec.columns if c.required],
            "optional_columns": [c.name for c in spec.columns if not c.required],
        }
    return {"datasets": options, "formats": sorted(SUPPORTED_FORMATS)}


__all__ = [
    "CLEANING_STEPS",
    "DEFAULT_MAX_FILE_BYTES",
    "MAX_ROWS_FOR_PREVIEW",
    "ProcessingJob",
    "UploadResult",
    "describe_dataset_options",
    "persist_upload",
    "process_upload",
    "preview_frame",
    "score_quality",
]
