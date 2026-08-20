"""Choix de police pour la carte d'invitation. Idempotente.

Revision ID: 0010_police
Revises: 0009_heure_reception
Create Date: 2026-06-10
"""
import sqlalchemy as sa
from alembic import op

revision = "0010_police"
down_revision = "0009_heure_reception"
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
       "police" not in _colonnes(inspector, "evenements"):
        op.add_column("evenements", sa.Column("police", sa.String(20),
                                              nullable=True, server_default="'serif'"))


def downgrade():
    pass
