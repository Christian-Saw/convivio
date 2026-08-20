"""Consentement impression du livre photo (LEG / E5). Idempotente.

Ajoute print_orders.consentement_impression_le : horodatage de l'attestation
« droit à l'image » de l'organisateur au moment de commander le livre —
trace de conformité (RGPD art. 5(2), accountability).

Sans effet tant que MUR_SOUVENIRS_ACTIF=0.

Revision ID: 0021_consentement_impression
Revises: 0020_interactions
Create Date: 2026-07-21
"""
import sqlalchemy as sa
from alembic import op

revision = "0021_consentement_impression"
down_revision = "0020_interactions"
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
    if "print_orders" in inspector.get_table_names() and \
       "consentement_impression_le" not in _colonnes(inspector, "print_orders"):
        op.add_column("print_orders", sa.Column("consentement_impression_le",
                                               sa.DateTime(timezone=True), nullable=True))


def downgrade():
    pass
