"""Frais de cagnotte : qui les paie, et combien. Idempotente.

Ajoute :
  - `evenements.cagnotte_frais_donateur` : la politique choisie par
    l'organisateur. `True` par défaut — le donateur couvre les frais et les
    mariés reçoivent le compte rond (modèle Leetchi / GoFundMe).
  - `contributions.frais` : ce que le fournisseur a prélevé sur CETTE
    contribution. Sans cette colonne, impossible de rapprocher un versement
    d'un relevé Stripe.
  - `contributions.frais_donateur` : la politique EN VIGUEUR au moment du don.
    On ne la déduit pas de l'événement : elle peut changer entre deux
    contributions, et une trace comptable ne se recalcule pas après coup.

Lignes existantes
-----------------
`frais = 0` pour tout l'historique, et c'est **exact** : jusqu'ici la
plateforme absorbait les frais et reversait le brut. Les mariés ont donc bien
reçu `montant`. La colonne dit la vérité rétroactivement, sans réécriture.

Revision ID: 0029_frais_cagnotte
Revises: 0028_livraison_pro
Create Date: 2026-08-01
"""
import sqlalchemy as sa
from alembic import op

revision = "0029_frais_cagnotte"
down_revision = "0028_livraison_pro"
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
    tables = inspector.get_table_names()

    if "evenements" in tables and \
            "cagnotte_frais_donateur" not in _colonnes(inspector, "evenements"):
        op.add_column("evenements", sa.Column(
            "cagnotte_frais_donateur", sa.Boolean(),
            nullable=False, server_default=sa.true()))

    if "contributions" in tables:
        existantes = _colonnes(inspector, "contributions")
        if "frais" not in existantes:
            op.add_column("contributions", sa.Column(
                "frais", sa.Numeric(12, 2), nullable=False, server_default="0"))
        if "frais_donateur" not in existantes:
            # False pour l'historique : c'est la plateforme qui absorbait.
            op.add_column("contributions", sa.Column(
                "frais_donateur", sa.Boolean(),
                nullable=False, server_default=sa.false()))


def downgrade():
    pass
