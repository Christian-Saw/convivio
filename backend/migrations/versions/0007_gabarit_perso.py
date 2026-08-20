"""Gabarit personnel importé (recto/verso + placement QR/nom).

Ajoute evenements.gabarit_config (JSON texte). Idempotente.

Revision ID: 0007_gabarit_perso
Revises: 0006_devise_evenement
Create Date: 2026-06-08
"""
import sqlalchemy as sa
from alembic import op

revision = "0007_gabarit_perso"
down_revision = "0006_devise_evenement"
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
       "gabarit_config" not in _colonnes(inspector, "evenements"):
        op.add_column("evenements", sa.Column("gabarit_config", sa.Text(),
                                              nullable=True, server_default="''"))


def downgrade():
    pass
