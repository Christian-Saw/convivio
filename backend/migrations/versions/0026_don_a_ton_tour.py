"""« À ton tour » : le cadeau des mariés, et son attribution. Idempotente.

Crée `dons` : un don = un premier événement offert par un couple à un proche
qui organisera bientôt le sien. Chaque ligne porte l'événement SOURCE et, une
fois réclamé, le compte et l'événement FILLEUL — c'est ce chaînage qui permet
enfin de *mesurer* la viralité au lieu de l'espérer.

Ajoute aussi `comptes.don_recu_id` : le don réclamé à l'inscription, en attente
d'être posé sur le premier événement du filleul.

Aucune donnée personnelle nouvelle : un don relie deux comptes qui existent
déjà. Pas d'export de carnet d'adresses — l'invité choisit en cliquant SON
lien, ce qui était une exigence de conception, pas un raffinement.

Revision ID: 0026_don_a_ton_tour
Revises: 0025_fuseau
Create Date: 2026-07-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0026_don_a_ton_tour"
down_revision = "0025_fuseau"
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

    if "dons" not in tables:
        op.create_table(
            "dons",
            sa.Column("id", sa.String(32), primary_key=True),
            # L'événement qui offre. Cascade : si la fête disparaît, ses dons
            # non réclamés aussi.
            sa.Column("evenement_source_id", sa.String(32),
                      sa.ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False),
            # Le prénom du proche à qui l'on tend le don, tel que les mariés
            # l'écrivent. Facultatif — sert à personnaliser la page et à s'y
            # retrouver dans le tableau. Part avec l'événement source.
            sa.Column("pour", sa.String(80), nullable=False, server_default=""),
            # Attribution : qui a réclamé, quand, et quel événement en est né.
            # Pas de ForeignKey sur le filleul : un don doit survivre à la
            # suppression de l'événement qu'il a semé — sinon on perd la trace
            # de la viralité au moment où elle devient intéressante.
            sa.Column("reclame_par", sa.String(32), nullable=False, server_default=""),
            sa.Column("reclame_le", sa.DateTime(timezone=True), nullable=True),
            sa.Column("evenement_filleul_id", sa.String(32),
                      nullable=False, server_default=""),
            sa.Column("cree_le", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_dons_source", "dons", ["evenement_source_id"])

    if "comptes" in tables and "don_recu_id" not in _colonnes(inspector, "comptes"):
        op.add_column("comptes", sa.Column("don_recu_id", sa.String(32),
                                           nullable=False, server_default=""))


def downgrade():
    pass
