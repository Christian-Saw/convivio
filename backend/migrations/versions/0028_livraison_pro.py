"""Livraison professionnelle : le lien confié au photographe. Idempotente.

Crée `livraisons_pro`. Une ligne = un professionnel, sur un événement, avec
son lien signé. Même patron que `cles_porte` (nom + version + révocation) :
c'est la troisième fois qu'on tend un lien signé à quelqu'un qui n'a pas de
compte, et la mécanique ne change pas d'un iota.

Le compteur `photos_deposees` vit ici et NON dans le plafond global de la
galerie : un dépôt professionnel a son propre chemin borné. Relever
`GALERIE_MAX_PHOTOS` rouvrirait SEC-04 pour tous les endpoints publics.

Revision ID: 0028_livraison_pro
Revises: 0027_carton_honneur
Create Date: 2026-07-31
"""
import sqlalchemy as sa
from alembic import op

revision = "0028_livraison_pro"
down_revision = "0027_carton_honneur"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "livraisons_pro" in inspector.get_table_names():
        return

    op.create_table(
        "livraisons_pro",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("evenement_id", sa.String(32),
                  sa.ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False),
        # « Ali Ouédraogo — photographe ». Donnée personnelle d'un tiers qui
        # n'est ni le responsable de traitement ni notre sous-traitant : sa
        # position s'écrit AVANT le premier dépôt (docs/POSITION_PRESTATAIRE.md).
        # Finalité : créditer son travail. Rien d'autre.
        sa.Column("nom", sa.String(120), nullable=False, server_default=""),
        # Patron de révocation déjà livré deux fois (SEC-01, cles_porte).
        sa.Column("jeton_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("revoquee_le", sa.DateTime(timezone=True), nullable=True),
        sa.Column("premier_depot_le", sa.DateTime(timezone=True), nullable=True),
        # Plafond porté par la livraison, pas par la galerie : le coût marginal
        # d'un dépôt pro doit rester lisible ligne par ligne.
        sa.Column("photos_deposees", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_livraisons_evenement", "livraisons_pro", ["evenement_id"])


def downgrade():
    pass
