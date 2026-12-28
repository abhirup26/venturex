# Phase 1 – Data Intelligence Foundation

This document records what Phase 1 adds. No existing feature was removed.
PostgreSQL remains the target database; SQLite remains the local default.

## Architecture changes

- New package `backend/app/datasets/`:
  - `catalogue.py`: six business categories (sales, finance, customers,
    inventory, marketing, operations), dataset-to-category mapping, and public
    dataset provenance with a mandatory licence.
  - `processing.py`: read, detect, clean, validate and score an upload without
    writing; `persist_upload` performs the write. Invalid rows are reported
    with spreadsheet row numbers and raw values; duplicates are reported
    separately. Quality score = completeness 30%, validity 35%, uniqueness
    20%, consistency 15%.
  - `ownership.py`: organisation scoping helpers (`default_org_id`,
    `current_org_id`, `assert_same_org`). Phase 1 uses one seeded organisation.
- New router `backend/app/routes/datasets.py` mounted at `/api/datasets`.
- Legacy `/api/data/upload` now uses the same processing pipeline and returns
  valid/invalid/duplicate counts plus rejected row details.
- New permission `data.import` (analysts and above).
- Competitor uploads use `ingest_competitors` and store
  `source_dataset_id` / `source_version`.
- New frontend page `/data-intelligence` (Data Intelligence) with dataset
  creation, upload, quality score and rejected-row details.

## Schema changes

Migration `backend/alembic/versions/e5f6a7b8c9d1_dataset_registry.py`:

- New tables: `datasets`, `dataset_versions`, `dataset_schemas`,
  `processing_jobs`, `data_quality_reports`, `processing_errors`.
- New nullable columns on `imported_competitor`: `source_dataset_id`,
  `source_version`.
- Existing rows are untouched. Downgrade drops only what the upgrade added.

Apply with `alembic upgrade head` (SQLite default) or against the configured
PostgreSQL URL.

## APIs

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/datasets/catalogue` | Categories, dataset specs, formats, max file size |
| GET | `/api/datasets` | Datasets for the current organisation |
| POST | `/api/datasets` | Create a dataset record (category required, licence required for public) |
| GET | `/api/datasets/{id}` | Dataset detail, latest version, recent jobs, latest quality |
| GET | `/api/datasets/{id}/versions` | Version list |
| GET | `/api/datasets/{id}/quality` | Latest quality report |
| GET | `/api/datasets/{id}/jobs` | Processing jobs |
| POST | `/api/datasets/{id}/upload` | Validate and import a CSV/TSV/XLSX file |
| POST | `/api/data/upload?dataset=` | Legacy single-file upload (same pipeline) |

A dataset id outside the caller's organisation returns 404. A file that is
missing required columns returns 422. A file with zero valid rows records a
version and job with zero inserted rows and lists the rejected rows. An
unknown reference (for example an unknown city id) inserts nothing and reports
the reason.

## Environment variables

No new environment variables were added. Configurable limits that already
exist are unchanged. The upload size limit is `DEFAULT_MAX_FILE_BYTES`
(25 MB).

## Limitations

- Legacy `.xls` files are rejected with a message to save as `.xlsx`.
- Only the first worksheet of an Excel workbook is read.
- Multi-tenant per-user organisations are not implemented. One seeded
  organisation (`app_setting.default_org_id`) is used and every dataset row
  carries `org_id`; all queries filter by it.
- Raw uploaded files are not yet copied to object storage. The upload bytes are
  validated and imported in one request and the SHA-256 checksum is stored on
  the version.
- The quality score uses fixed documented rules, not a trained model.
- Production TLS, secrets and the E2E script were not run in this environment.

## First upload

1. Backend: `cd backend && .venv/bin/python -m app.database.init_db init`
   (first time) then `alembic upgrade head`.
2. Start API and frontend (`./dev.sh` or `uvicorn app.main:app` and
   `npm run dev` in `frontend`).
3. Sign in as an analyst or admin, open **Data Intelligence**.
4. Create a dataset (name, category, type), choose a `.csv` or `.xlsx` file
   with the required columns shown on the card, and press Upload.
5. Review the quality score, valid/invalid/duplicate counts and the rejected
   row list.

## Tests

- `tests/test_dataset_registry.py`: 24 tests (catalogue, mapping, processing
  without writes, invalid rows with row numbers, duplicates, size and format
  limits, XLSX reading, dataset lifecycle, failed and all-invalid imports,
  idempotent re-upload, competitor source tracking, org scoping, quality
  storage, job records).
- Full backend suite: 511 passed, 1 pre-existing failure
  (`tests/test_revenue_part5.py::test_weekly_totals_reconcile_and_are_monday_start`,
  a date-dependent week-count assertion present before Phase 1).
- Frontend: `tsc --noEmit` and `npm run build` pass. The new page was not
  opened in a browser during this session.
