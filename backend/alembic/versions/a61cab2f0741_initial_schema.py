"""initial schema

Revision ID: a61cab2f0741
Revises:
Create Date: 2026-12-18 02:12:05.438275
"""
from alembic import op
from app.database.sa_models import Base

revision = 'a61cab2f0741'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade():
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
