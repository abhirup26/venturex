"""dataset versions, dataset records, processing jobs and data quality reports

Revision ID: e5f6a7b8c9d1
Revises: e5f6a7b8c9d0
Creates the Phase 1 dataset registry. All tables are additive and guarded so
re-running this migration, or running it against a database that already has
the tables (the app also calls create_all at startup), does not fail.

No existing table or row is changed. ImportedCompetitor gains two nullable
source columns; existing rows keep NULL and remain readable.
"""

from alembic import op
import sqlalchemy as sa

revision = "e5f6a7b8c9d1"
down_revision = "e5f6a7b8c9d0"
branch_labels = None
depends_on = None


def _table_exists(bind, name: str) -> bool:
    return name in set(sa.inspect(bind).get_table_names())


def upgrade() -> None:
    bind = op.get_bind()

    # --- datasets ------------------------------------------------------
    if not _table_exists(bind, "datasets"):
        op.create_table(
            "datasets",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("org_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("category", sa.String(), nullable=False),
            sa.Column("data_type", sa.String(), nullable=False, default="csv"),
            sa.Column("format", sa.String(), nullable=False, default="csv"),
            sa.Column("storage_key", sa.String(), nullable=True),
            sa.Column("source_dataset_id", sa.Integer(), nullable=True),
            sa.Column("source_version", sa.String(), nullable=True),
            sa.Column("source_name", sa.String(), nullable=True),
            sa.Column("licence", sa.String(), nullable=True),
            sa.Column("source_url", sa.String(), nullable=True),
            sa.Column("owner_type", sa.String(), nullable=False, default="customer"),
            sa.Column("status", sa.String(), nullable=False, default="uploaded"),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.Column("updated_at", sa.String(), nullable=True),
            sa.UniqueConstraint("org_id", "name", name="uq_datasets_org_name"),
        )
        op.create_index("ix_datasets_org_id", "datasets", ["org_id"])

    if not _table_exists(bind, "dataset_versions"):
        op.create_table(
            "dataset_versions",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("dataset_id", sa.Integer(), nullable=False),
            sa.Column("version", sa.String(), nullable=False),
            sa.Column("status", sa.String(), nullable=False, default="processing"),
            sa.Column("row_count", sa.Integer(), nullable=True),
            sa.Column("column_count", sa.Integer(), nullable=True),
            sa.Column("file_name", sa.String(), nullable=True),
            sa.Column("checksum", sa.String(), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.UniqueConstraint("dataset_id", "version", name="uq_dataset_versions"),
        )
        op.create_index("ix_dataset_versions_dataset", "dataset_versions", ["dataset_id"])

    if not _table_exists(bind, "dataset_schemas"):
        op.create_table(
            "dataset_schemas",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("dataset_version_id", sa.Integer(), nullable=False),
            sa.Column("column_index", sa.Integer(), nullable=False),
            sa.Column("source_column", sa.String(), nullable=False),
            sa.Column("mapped_to", sa.String(), nullable=True),
            sa.Column("data_type", sa.String(), nullable=True),
            sa.Column("null_count", sa.Integer(), nullable=True),
            sa.Column("distinct_count", sa.Integer(), nullable=True),
            sa.Column("is_required", sa.Integer(), nullable=False, default=0),
            sa.Column("sample_values", sa.Text(), nullable=True),
        )
        op.create_index("ix_dataset_schemas_version", "dataset_schemas", ["dataset_version_id"])

    if not _table_exists(bind, "processing_jobs"):
        op.create_table(
            "processing_jobs",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("dataset_id", sa.Integer(), nullable=True),
            sa.Column("dataset_version_id", sa.Integer(), nullable=True),
            sa.Column("job_type", sa.String(), nullable=False),
            sa.Column("status", sa.String(), nullable=False, default="queued"),
            sa.Column("requested_by", sa.Integer(), nullable=True),
            sa.Column("started_at", sa.String(), nullable=True),
            sa.Column("finished_at", sa.String(), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("result", sa.Text(), nullable=True),
            sa.Column("created_at", sa.String(), nullable=False),
        )
        op.create_index("ix_processing_jobs_dataset", "processing_jobs", ["dataset_id"])
        op.create_index("ix_processing_jobs_status", "processing_jobs", ["status"])

    if not _table_exists(bind, "data_quality_reports"):
        op.create_table(
            "data_quality_reports",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("dataset_id", sa.Integer(), nullable=True),
            sa.Column("dataset_version_id", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(), nullable=False, default="completed"),
            sa.Column("score", sa.Integer(), nullable=True),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("created_at", sa.String(), nullable=False),
        )
        op.create_index("ix_data_quality_reports_dataset", "data_quality_reports", ["dataset_id"])

    if not _table_exists(bind, "processing_errors"):
        op.create_table(
            "processing_errors",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("dataset_version_id", sa.Integer(), nullable=True),
            sa.Column("processing_job_id", sa.Integer(), nullable=True),
            sa.Column("row_number", sa.Integer(), nullable=True),
            sa.Column("column_name", sa.String(), nullable=True),
            sa.Column("error_code", sa.String(), nullable=True),
            sa.Column("message", sa.Text(), nullable=True),
            sa.Column("raw_value", sa.Text(), nullable=True),
            sa.Column("created_at", sa.String(), nullable=False),
        )
        op.create_index(
            "ix_processing_errors_version", "processing_errors", ["dataset_version_id"]
        )

    # --- traceability on imported competitor rows (additive, nullable) ---
    if _table_exists(bind, "imported_competitor"):
        columns = {c["name"] for c in sa.inspect(bind).get_columns("imported_competitor")}
        if "source_dataset_id" not in columns:
            op.add_column(
                "imported_competitor",
                sa.Column("source_dataset_id", sa.Integer(), nullable=True),
            )
        if "source_version" not in columns:
            op.add_column(
                "imported_competitor",
                sa.Column("source_version", sa.String(), nullable=True),
            )


def downgrade() -> None:
    bind = op.get_bind()
    for table in (
        "processing_errors",
        "data_quality_reports",
        "processing_jobs",
        "dataset_schemas",
        "dataset_versions",
        "datasets",
    ):
        if _table_exists(bind, table):
            op.drop_table(table)
    if _table_exists(bind, "imported_competitor"):
        columns = {c["name"] for c in sa.inspect(bind).get_columns("imported_competitor")}
        if "source_version" in columns:
            op.drop_column("imported_competitor", "source_version")
        if "source_dataset_id" in columns:
            op.drop_column("imported_competitor", "source_dataset_id")