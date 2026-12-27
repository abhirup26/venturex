"""phase 12 indexes

Revision ID: b7c2e9a4d1f0
Revises: a61cab2f0741
Create Date: 2026-12-25 23:40:00.000000
"""
from alembic import op

revision = "b7c2e9a4d1f0"
down_revision = "a61cab2f0741"
branch_labels = None
depends_on = None

INDEXES = [
    ("ix_user_session_user_id", "user_session", ["user_id"]),
    ("ix_user_session_expires_at", "user_session", ["expires_at"]),
    ("ix_audit_log_created_at", "audit_log", ["created_at"]),
    ("ix_audit_log_action", "audit_log", ["action"]),
    ("ix_product_cost_product_id", "product_cost", ["product_id"]),
    ("ix_password_reset_user_id", "password_reset_token", ["user_id"]),
    ("ix_rate_limit_bucket_created", "rate_limit_event", ["bucket_key", "created_at"]),
]


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        # Older SQLite databases were seeded before these indexes existed.
        existing_tables = {
            row[0]
            for row in bind.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        for name, table, columns in INDEXES:
            if table not in existing_tables:
                continue
            cols = ", ".join(f'"{column}"' for column in columns)
            bind.exec_driver_sql(
                f'CREATE INDEX IF NOT EXISTS "{name}" ON "{table}" ({cols})'
            )
        return
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns, unique=False, if_not_exists=True)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        for name, _table, _columns in reversed(INDEXES):
            bind.exec_driver_sql(f'DROP INDEX IF EXISTS "{name}"')
        return
    for name, table, _columns in reversed(INDEXES):
        op.drop_index(name, table_name=table, if_exists=True)
