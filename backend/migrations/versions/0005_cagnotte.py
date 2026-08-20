"""Cagnotte : réglages sur l'événement + table des contributions.

Ajoute :
  - colonnes evenements.cagnotte_active / cagnotte_titre / cagnotte_message / cagnotte_objectif
  - table "contributions" (dons des invités via mobile money)

Idempotente.

Revision ID: 0005_cagnotte
Revises: 0004_plan_de_table
Create Date: 2026-06-03
"""
import sqlalchemy as sa
from alembic import op

revision = "0005_cagnotte"
down_revision = "0004_plan_de_table"
branch_labels = None
depends_on = None

COLONNES = [
    ("evenements", "cagnotte_active", sa.Boolean(), "false"),
    ("evenements", "cagnotte_titre", sa.String(120), "''"),
    ("evenements", "cagnotte_message", sa.Text(), "''"),
    ("evenements", "cagnotte_objectif", sa.Numeric(12, 2), "0"),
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

    if "contributions" not in tables:
        op.create_table(
            "contributions",
            sa.Column("id", sa.String(32), primary_key=True),
            sa.Column("evenement_id", sa.String(32),
                      sa.ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False),
            sa.Column("donateur", sa.String(120), nullable=True, server_default="''"),
            sa.Column("message", sa.Text(), nullable=True, server_default="''"),
            sa.Column("montant", sa.Numeric(12, 2), nullable=True, server_default="0"),
            sa.Column("devise", sa.String(10), nullable=True, server_default="'XOF'"),
            sa.Column("ref_externe", sa.String(120), nullable=True, server_default="''"),
            sa.Column("statut", sa.String(20), nullable=True, server_default="'en_attente'"),
            sa.Column("cree_le", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_contributions_evenement", "contributions", ["evenement_id"])
        op.create_index("ix_contributions_ref", "contributions", ["ref_externe"])


def downgrade():
    pass
