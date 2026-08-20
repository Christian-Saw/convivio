"""Devise par événement (multi-processeur Stripe/CinetPay).

Ajoute evenements.devise (XOF par défaut). Idempotente.

Revision ID: 0006_devise_evenement
Revises: 0005_cagnotte
Create Date: 2026-06-04
"""
import sqlalchemy as sa
from alembic import op

revision = "0006_devise_evenement"
down_revision = "0005_cagnotte"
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
    tables = set(inspector.get_table_names())
    if "evenements" in tables and "devise" not in _colonnes(inspector, "evenements"):
        op.add_column("evenements", sa.Column("devise", sa.String(10), nullable=True,
                                              server_default="'XOF'"))


def downgrade():
    pass
