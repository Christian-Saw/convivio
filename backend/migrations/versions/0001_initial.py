"""Schema initial (multi-tenant) — baseline.

Cree toutes les tables a partir des modeles SQLAlchemy. Les migrations
suivantes seront generees par `alembic revision --autogenerate`.

Revision ID: 0001_initial
Revises:
Create Date: 2026-06-01
"""
from alembic import op  # noqa: F401

from db import Base
import models  # noqa: F401  (enregistre les tables)

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind())


def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())
