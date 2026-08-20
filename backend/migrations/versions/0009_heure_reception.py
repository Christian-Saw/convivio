"""Heure de réception (en plus de l'heure de cérémonie). Idempotente.

Revision ID: 0009_heure_reception
Revises: 0008_abonnement
Create Date: 2026-06-10
"""
import sqlalchemy as sa
from alembic import op

revision = "0009_heure_reception"
down_revision = "0008_abonnement"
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
       "heure_reception" not in _colonnes(inspector, "evenements"):
        op.add_column("evenements", sa.Column("heure_reception", sa.String(10),
                                              nullable=True, server_default="''"))


def downgrade():
    pass
