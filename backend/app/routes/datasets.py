"""Dataset registry API.

Endpoints:
  GET  /api/datasets                 list datasets for the current organisation
  POST /api/datasets                 create an empty dataset record
  GET  /api/datasets/{id}            one dataset with its versions
  GET  /api/datasets/{id}/versions   version list
  GET  /api/datasets/{id}/quality    latest data quality report
  GET  /api/datasets/catalogue       category and dataset catalogue for the UI

Every row is scoped to the organisation. A dataset id that does not belong to
the caller returns 404, never 403, so existence is not leaked.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, require_permission
from app.database.sa_models import (
    AppSetting,
    DataQualityReport,
    Dataset,
    DatasetVersion,
    ProcessingJob,
    User,
)
from app.datasets.catalogue import CATEGORIES
from app.datasets.ownership import assert_same_org, current_org_id, default_org_id, require_org
from app.datasets.processing import (
    DEFAULT_MAX_FILE_BYTES,
    describe_dataset_options,
    process_upload,
    persist_upload,
)
from app.services.ingestion_service import DATASETS, IngestionError

router = APIRouter(prefix="/datasets", tags=["datasets"])


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _get_dataset_or_404(db: Session, dataset_id: int, org_id: int) -> Dataset:
    dataset = db.execute(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.org_id == org_id)
    ).scalar_one_or_none()
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return dataset


def _get_version_or_404(
    db: Session, dataset_id: int, version_id: int, org_id: int
) -> DatasetVersion:
    version = db.execute(
        select(DatasetVersion)
        .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
        .where(
            DatasetVersion.id == version_id,
            DatasetVersion.dataset_id == dataset_id,
            Dataset.org_id == org_id,
        )
    ).scalar_one_or_none()
    if version is None:
        raise HTTPException(status_code=404, detail="Dataset version not found.")
    return version


def _dataset_payload(dataset: Dataset, db: Session) -> Dict[str, Any]:
    versions = list(
        db.execute(
            select(DatasetVersion)
            .where(DatasetVersion.dataset_id == dataset.id)
            .order_by(DatasetVersion.id.desc())
        )
        .scalars()
    )
    jobs = list(
        db.execute(
            select(ProcessingJob)
            .where(ProcessingJob.dataset_id == dataset.id)
            .order_by(ProcessingJob.id.desc())
            .limit(20)
        )
        .scalars()
    )
    reports = list(
        db.execute(
            select(DataQualityReport)
            .where(DataQualityReport.dataset_id == dataset.id)
            .order_by(DataQualityReport.id.desc())
            .limit(5)
        )
        .scalars()
    )
    return {
        "id": dataset.id,
        "name": dataset.name,
        "category": dataset.category,
        "data_type": dataset.data_type,
        "format": dataset.format,
        "status": dataset.status,
        "owner_type": dataset.owner_type,
        "source_name": dataset.source_name,
        "licence": dataset.licence,
        "source_dataset_id": dataset.source_dataset_id,
        "source_version": dataset.source_version,
        "created_at": dataset.created_at,
        "updated_at": dataset.updated_at,
        "version_count": len(versions),
        "latest_version": {
            "id": versions[0].id,
            "version": versions[0].version,
            "status": versions[0].status,
            "row_count": versions[0].row_count,
            "created_at": versions[0].created_at,
        }
        if versions
        else None,
        "recent_jobs": [
            {
                "id": job.id,
                "job_type": job.job_type,
                "status": job.status,
                "created_at": job.created_at,
                "finished_at": job.finished_at,
                "error": job.error,
            }
            for job in jobs
        ],
        "latest_quality": {
            "id": reports[0].id,
            "score": reports[0].score,
            "status": reports[0].status,
            "created_at": reports[0].created_at,
        }
        if reports
        else None,
    }


class DatasetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    category: str = Field(..., description="One of the business data categories")
    data_type: str = Field("csv", description="Logical type of the data")
    licence: Optional[str] = Field(None, description="Licence, required for public data")
    source_name: Optional[str] = None
    source_url: Optional[str] = None
    source_dataset_id: Optional[int] = None
    source_version: Optional[str] = None
    owner_type: str = Field("customer", description="customer or public")


@router.get("/catalogue")
def catalogue(db: Session = Depends(get_db)):
    """Return the dataset categories, formats and upload limits for the UI."""
    from app.datasets.processing import describe_dataset_options

    return envelope(
        {
            "categories": [
                {
                    "key": key,
                    "label": CATEGORIES[key].label,
                    "description": CATEGORIES[key].description,
                }
                for key in CATEGORIES
            ],
            "datasets": describe_dataset_options()["datasets"],
            "formats": describe_dataset_options()["formats"],
            "max_file_bytes": DEFAULT_MAX_FILE_BYTES,
        }
    )


@router.get("")
def list_datasets(
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("data.import")),
):
    """List the datasets of the current organisation."""
    org_id = current_org_id(db, _user)
    rows = list(
        db.execute(
            select(Dataset)
            .where(Dataset.org_id == org_id)
            .order_by(Dataset.id.desc())
        )
        .scalars()
    )
    return envelope(
        {
            "org_id": org_id,
            "datasets": [_dataset_payload(row, db) for row in rows],
        }
    )


@router.post("")
def create_dataset(
    payload: DatasetCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("data.import")),
):
    """Create a dataset record before a file is uploaded."""
    if payload.category not in CATEGORIES:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown category '{payload.category}'. Supported: {', '.join(CATEGORIES)}.",
        )
    if payload.owner_type == "public" and not (payload.licence or "").strip():
        raise HTTPException(
            status_code=422,
            detail="A public dataset needs a licence before it can be recorded.",
        )
    org_id = default_org_id(db)
    existing = db.execute(
        select(Dataset).where(
            Dataset.org_id == org_id, Dataset.name == payload.name.strip()
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="A dataset with this name already exists.")
    dataset = Dataset(
        org_id=org_id,
        name=payload.name.strip(),
        category=payload.category,
        data_type=payload.data_type,
        format="csv",
        owner_type=payload.owner_type,
        source_name=payload.source_name,
        licence=payload.licence,
        source_url=payload.source_url,
        source_dataset_id=payload.source_dataset_id,
        source_version=payload.source_version,
        status="empty",
        created_by=_user.id,
        created_at=_now(),
        updated_at=_now(),
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    return envelope(_dataset_payload(dataset, db))


@router.get("/{dataset_id}")
def get_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("data.import")),
):
    """Return one dataset with its latest version and recent jobs."""
    org_id = current_org_id(db, _user)
    dataset = _get_dataset_or_404(db, dataset_id, org_id)
    return envelope(_dataset_payload(dataset, db))


@router.get("/{dataset_id}/versions")
def list_versions(
    dataset_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("data.import")),
):
    """List the versions of a dataset."""
    org_id = current_org_id(db, _user)
    dataset = _get_dataset_or_404(db, dataset_id, org_id)
    versions = list(
        db.execute(
            select(DatasetVersion)
            .where(DatasetVersion.dataset_id == dataset.id)
            .order_by(DatasetVersion.id.desc())
        )
        .scalars()
    )
    return envelope(
        {
            "dataset_id": dataset.id,
            "versions": [
                {
                    "id": version.id,
                    "version": version.version,
                    "status": version.status,
                    "row_count": version.row_count,
                    "column_count": version.column_count,
                    "file_name": version.file_name,
                    "checksum": version.checksum,
                    "created_at": version.created_at,
                }
                for version in versions
            ],
        }
    )


@router.get("/{dataset_id}/quality")
def latest_quality(
    dataset_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("data.import")),
):
    """Return the latest data quality report for a dataset."""
    org_id = current_org_id(db, _user)
    _get_dataset_or_404(db, dataset_id, org_id)
    report = db.execute(
        select(DataQualityReport)
        .where(DataQualityReport.dataset_id == dataset_id)
        .order_by(DataQualityReport.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=404, detail="No quality report for this dataset.")
    return envelope(
        {
            "id": report.id,
            "dataset_id": report.dataset_id,
            "dataset_version_id": report.dataset_version_id,
            "status": report.status,
            "score": report.score,
            "summary": report.summary,
            "created_at": report.created_at,
        }
    )


@router.get("/{dataset_id}/jobs")
def list_jobs(
    dataset_id: int,
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("data.import")),
):
    """List the processing jobs for a dataset, newest first."""
    org_id = current_org_id(db, _user)
    _get_dataset_or_404(db, dataset_id, org_id)
    jobs = list(
        db.execute(
            select(ProcessingJob)
            .where(ProcessingJob.dataset_id == dataset_id)
            .order_by(ProcessingJob.id.desc())
            .limit(limit)
        )
        .scalars()
    )
    return envelope(
        {
            "jobs": [
                {
                    "id": job.id,
                    "dataset_id": job.dataset_id,
                    "dataset_version_id": job.dataset_version_id,
                    "job_type": job.job_type,
                    "status": job.status,
                    "error": job.error,
                    "started_at": job.started_at,
                    "finished_at": job.finished_at,
                    "created_at": job.created_at,
                }
                for job in jobs
            ]
        }
    )


@router.post("/{dataset_id}/upload")
def upload_dataset_file(
    dataset_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("data.import")),
):
    """Validate a file, record a version and job, then import it.

    The file bytes are validated first and written only when at least one row
    is valid. A failed import keeps its job row with status failed and the
    error, so the user can retry without losing the attempt history.
    """
    org_id = current_org_id(db, _user)
    dataset = _get_dataset_or_404(db, dataset_id, org_id)

    contents = file.file.read() if hasattr(file.file, "read") else b""
    if not contents:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    filename = file.filename or "upload.csv"

    job = ProcessingJob(
        dataset_id=dataset.id,
        job_type="upload",
        status="running",
        requested_by=_user.id,
        started_at=_now(),
        created_at=_now(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        result = process_upload(filename, contents, _dataset_key(dataset))
        report = persist_upload(
            filename,
            contents,
            result,
            db,
            dataset_record_id=dataset.id,
            job_id=job.id,
        )
        db.commit()
    except IngestionError as exc:
        db.rollback()
        job.status = "failed"
        job.error = exc.message
        job.finished_at = _now()
        db.commit()
        status = 422 if exc.code in {
            "missing_columns",
            "no_valid_rows",
            "unknown_reference",
            "schema_mismatch",
        } else 400
        return envelope(
            {
                "status": "failed",
                "job_id": job.id,
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
            meta={"http_status": status},
        )
    except Exception as exc:  # noqa: BLE001 - log and return a safe message
        import logging

        logging.getLogger("app.datasets").exception("Dataset upload failed")
        db.rollback()
        job.status = "failed"
        job.error = str(exc)[:500]
        job.finished_at = _now()
        db.commit()
        return envelope(
            {
                "status": "failed",
                "job_id": job.id,
                "code": "import_failed",
                "message": "The dataset could not be imported.",
            },
            meta={"http_status": 500},
        )

    version = DatasetVersion(
        dataset_id=dataset.id,
        version=str(job.id),
        status="validated",
        row_count=int(result.rows_valid),
        column_count=len(result.schema["detected_columns"]),
        file_name=filename,
        checksum=result.sha256,
        created_by=_user.id,
        created_at=_now(),
    )
    db.add(version)
    db.flush()
    job.dataset_version_id = version.id
    job.status = "succeeded"
    job.finished_at = _now()
    job.result = (
        f"Inserted {report['inserted']} row(s); "
        f"{result.rows_invalid} invalid and {result.rows_duplicate} duplicate row(s) reported."
    )
    db.add(
        DataQualityReport(
            dataset_id=dataset.id,
            dataset_version_id=version.id,
            status="completed",
            score=int(round(float(result.quality.get("score") or 0))),
            summary=(
                f"{result.rows_total} rows read, {result.rows_valid} valid, "
                f"{result.rows_invalid} invalid, {result.rows_duplicate} duplicates. "
                f"Grade {result.quality.get('grade')}."
            ),
            created_at=_now(),
        )
    )
    dataset.status = "active"
    dataset.updated_at = _now()
    db.commit()

    return envelope(
        {
            "status": "ingested",
            "job_id": job.id,
            "dataset_version_id": version.id,
            "dataset": dataset.name,
            "table": result.table,
            "category": result.category,
            "quality": {
                "score": result.quality.get("score"),
                "grade": result.quality.get("grade"),
                "components": result.quality.get("components"),
            },
            "rows": {
                "rows_read": result.rows_total,
                "rows_valid": result.rows_valid,
                "rows_invalid": result.rows_invalid,
                "rows_duplicate": result.rows_duplicate,
                "rejected": result.errors[:50],
            },
            "inserted": report["inserted"],
            "skipped": report["skipped"],
            "detected_columns": result.schema["detected_columns"],
            "column_mapping": result.schema["mapping"],
            "unknown_columns_ignored": result.schema["unknown_columns"],
            "limitations": result.limitations,
        },
        meta={"dataset_id": dataset.id, "job_id": job.id},
    )


def _dataset_key(dataset: Dataset) -> str:
    """Resolve a dataset record to the ingestion key it was created for.

    The UI creates a dataset with a known type. When the name matches a known
    ingestion dataset key, that key is used so the file lands in the right
    table. Otherwise the caller must use the single-file endpoint.
    """
    for key in DATASETS:
        if key.lower() == dataset.name.strip().lower():
            return key
    # A category with exactly one dataset (for example operations ->
    # competitors) identifies the target without guessing.
    from app.datasets.catalogue import DATASET_CATEGORY

    in_category = [
        key for key, category in DATASET_CATEGORY.items()
        if category == dataset.category and key in DATASETS
    ]
    if len(in_category) == 1:
        return in_category[0]
    # Fall back to the data type name when it matches a dataset key.
    if dataset.data_type in DATASETS:
        return dataset.data_type
    raise IngestionError(
        f"Dataset '{dataset.name}' is not a supported upload target: {', '.join(DATASETS)}.",
        code="unknown_dataset",
    )