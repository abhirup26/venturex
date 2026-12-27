"""phase 14 scheduler history and retry fields

Revision ID: c8f3a1d6e2b4
Revises: b7c2e9a4d1f0
Create Date: 2026-12-26 12:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = "c8f3a1d6e2b4"
down_revision = "b7c2e9a4d1f0"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    if "report_schedule" in existing_tables:
        columns = {column["name"] for column in inspector.get_columns("report_schedule")}
        if "last_attempt_at" not in columns:
            op.add_column("report_schedule", sa.Column("last_attempt_at", sa.String(), nullable=True))
        if "failure_count" not in columns:
            op.add_column(
                "report_schedule",
                sa.Column("failure_count", sa.Integer(), nullable=False, server_default="0"),
            )
    if "report_schedule_run" not in existing_tables:
        op.create_table(
            "report_schedule_run",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("schedule_id", sa.Integer(), nullable=False),
            sa.Column("trigger", sa.String(), nullable=False, server_default="schedule"),
            sa.Column("status", sa.String(), nullable=False),
            sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("report_id", sa.String(), nullable=True),
            sa.Column("error", sa.String(), nullable=True),
            sa.Column("started_at", sa.String(), nullable=False),
            sa.Column("finished_at", sa.String(), nullable=True),
        )
    indexes = {index["name"] for index in inspector.get_indexes("report_schedule_run")}
    if "ix_report_schedule_run_schedule_id" not in indexes:
        op.create_index(
            "ix_report_schedule_run_schedule_id",
            "report_schedule_run",
            ["schedule_id"],
            unique=False,
        )


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    if "report_schedule_run" in existing_tables:
        op.drop_table("report_schedule_run")
    if "report_schedule" in existing_tables:
        columns = {column["name"] for column in inspector.get_columns("report_schedule")}
        with op.batch_alter_table("report_schedule") as batch:
            if "failure_count" in columns:
                batch.drop_column("failure_count")
            if "last_attempt_at" in columns:
                batch.drop_column("last_attempt_at")
