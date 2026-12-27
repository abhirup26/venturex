"""recommendation_feedback and recommendation_outcome tables

Revision ID: e5f6a7b8c9d0
Revises: d4e7b2c9a1f3
Creates the feedback and outcome tables used for recommendation evaluation.
Neither table trains or modifies a model.
"""

from alembic import op
import sqlalchemy as sa

revision = "e5f6a7b8c9d0"
down_revision = "d4e7b2c9a1f3"
branch_labels = None
depends_on = None


def _table_exists(bind, name: str) -> bool:
    return name in set(sa.inspect(bind).get_table_names())


def upgrade() -> None:
    bind = op.get_bind()
    # Application startup also calls create_all, so the tables may already
    # exist on a database initialised outside Alembic. Check before creating.
    if not _table_exists(bind, "recommendation_feedback"):
        op.create_table(
            "recommendation_feedback",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("recommendation_id", sa.String(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("rating", sa.Integer(), nullable=True),
            sa.Column("useful", sa.Integer(), nullable=False, default=0),
            sa.Column("irrelevant", sa.Integer(), nullable=False, default=0),
            sa.Column("comment", sa.Text(), nullable=True),
            sa.Column("implemented", sa.Integer(), nullable=False, default=0),
            sa.Column("actual_outcome", sa.Text(), nullable=True),
            sa.Column("outcome_value", sa.Float(), nullable=True),
            sa.Column("outcome_currency", sa.String(), nullable=True),
            sa.Column("outcome_recorded_at", sa.String(), nullable=True),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.Column("updated_at", sa.String(), nullable=False),
        )
        op.create_index(
            "ix_recommendation_feedback_recommendation",
            "recommendation_feedback",
            ["recommendation_id"],
        )
        op.create_index(
            "ix_recommendation_feedback_created",
            "recommendation_feedback",
            ["created_at"],
        )

    if not _table_exists(bind, "recommendation_outcome"):
        op.create_table(
            "recommendation_outcome",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("recommendation_id", sa.String(), nullable=False),
            sa.Column("metric_name", sa.String(), nullable=False),
            sa.Column("baseline_value", sa.Float(), nullable=True),
            sa.Column("actual_value", sa.Float(), nullable=True),
            sa.Column("unit", sa.String(), nullable=True),
            sa.Column("measured_at", sa.String(), nullable=False),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("recorded_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.String(), nullable=False),
        )
        op.create_index(
            "ix_recommendation_outcome_recommendation",
            "recommendation_outcome",
            ["recommendation_id"],
        )
        op.create_index(
            "ix_recommendation_outcome_recorded",
            "recommendation_outcome",
            ["measured_at"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    if _table_exists(bind, "recommendation_outcome"):
        op.drop_index("ix_recommendation_outcome_recorded", table_name="recommendation_outcome")
        op.drop_index("ix_recommendation_outcome_recommendation", table_name="recommendation_outcome")
        op.drop_table("recommendation_outcome")
    if _table_exists(bind, "recommendation_feedback"):
        op.drop_index("ix_recommendation_feedback_created", table_name="recommendation_feedback")
        op.drop_index("ix_recommendation_feedback_recommendation", table_name="recommendation_feedback")
        op.drop_table("recommendation_feedback")