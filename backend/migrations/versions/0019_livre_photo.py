"""Mur de Souvenirs — Phase 2 (E5 / ADR-003). Idempotente.

Ajoute :
  - table "print_orders" : commandes de livre photo (brouillon → paye →
    envoye_partenaire), liées au flux de paiement existant par ref_paiement.
  - evenements.conservation_etendue : coffre opt-in — consentement explicite
    de l'organisateur à conserver les photos au-delà des 13 mois (LEG-01).

Sans effet tant que MUR_SOUVENIRS_ACTIF=0.

Revision ID: 0019_livre_photo
Revises: 0018_mur_souvenirs
Create Date: 2026-07-20
"""
import sqlalchemy as sa
from alembic import op

revision = "0019_livre_photo"
down_revision = "0018_mur_souvenirs"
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

    if "evenements" in tables and \
       "conservation_etendue" not in _colonnes(inspector, "evenements"):
        op.add_column("evenements", sa.Column("conservation_etendue", sa.Boolean(),
                                              nullable=True, server_default=sa.text("false")))

    if "print_orders" not in tables:
        op.create_table(
            "print_orders",
            sa.Column("id", sa.String(32), primary_key=True),
            sa.Column("evenement_id", sa.String(32),
                      sa.ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False),
            sa.Column("statut", sa.String(20), nullable=True, server_default="'brouillon'"),
            sa.Column("media_noms", sa.Text(), nullable=True, server_default="'[]'"),
            sa.Column("pdf_cle", sa.String(120), nullable=True, server_default="''"),
            sa.Column("montant", sa.Numeric(12, 2), nullable=True, server_default="0"),
            sa.Column("devise", sa.String(10), nullable=True, server_default="'CAD'"),
            sa.Column("partenaire", sa.String(20), nullable=True, server_default="''"),
            sa.Column("ref_partenaire", sa.String(120), nullable=True, server_default="''"),
            sa.Column("ref_paiement", sa.String(120), nullable=True, server_default="''"),
            sa.Column("cree_le", sa.DateTime(timezone=True), nullable=True),
            sa.Column("maj_le", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_print_orders_evenement", "print_orders", ["evenement_id"])
        op.create_index("ix_print_orders_ref", "print_orders", ["ref_paiement"])


def downgrade():
    pass
