"""Langue de l'événement (carte + e-mails). Idempotente.

Revision ID: 0014_langue
Revises: 0013_accompagnants_max
Create Date: 2026-06-29
"""
import sqlalchemy as sa
from alembic import op

revision = "0014_langue"
down_revision = "0013_accompagnants_max"
branch_labels = None
depends_on = None


def _colonnes(inspector, table):
    try:
        return {c["name"] for c in inspector.get_columns(table)}
    except Exception:
        return set()


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "evenements" in inspector.get_table_names() and \
       "langue" not in _colonnes(inspector, "evenements"):
        op.add_column("evenements", sa.Column("langue", sa.String(length=5),
                                              nullable=True, server_default="fr"))


def downgrade():
    pass
