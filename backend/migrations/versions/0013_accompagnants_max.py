"""Allocation d'accompagnants par invité (modèle A). Idempotente.

Revision ID: 0013_accompagnants_max
Revises: 0012_arrivee_unique
Create Date: 2026-06-15
"""
import sqlalchemy as sa
from alembic import op

revision = "0013_accompagnants_max"
down_revision = "0012_arrivee_unique"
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
    if "invites" in inspector.get_table_names() and \
       "accompagnants_max" not in _colonnes(inspector, "invites"):
        op.add_column("invites", sa.Column("accompagnants_max", sa.Integer(),
                                           nullable=True, server_default="0"))


def downgrade():
    pass
