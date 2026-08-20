"""Abonnement Agence (récurrent) sur le compte.

Ajoute comptes.abonnement_actif / stripe_customer_id / stripe_subscription_id. Idempotente.

Revision ID: 0008_abonnement
Revises: 0007_gabarit_perso
Create Date: 2026-06-09
"""
import sqlalchemy as sa
from alembic import op

revision = "0008_abonnement"
down_revision = "0007_gabarit_perso"
branch_labels = None
depends_on = None

COLONNES = [
    ("comptes", "abonnement_actif", sa.Boolean(), "false"),
    ("comptes", "stripe_customer_id", sa.String(64), "''"),
    ("comptes", "stripe_subscription_id", sa.String(64), "''"),
]


def _colonnes(inspector, table):
    try:
        return {c["name"] for c in inspector.get_columns(table)}
    except Exception:
        return set()


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    for table, colonne, type_, defaut in COLONNES:
        if table in tables and colonne not in _colonnes(inspector, table):
            op.add_column(table, sa.Column(colonne, type_, nullable=True,
                                           server_default=sa.text(defaut)))


def downgrade():
    pass
