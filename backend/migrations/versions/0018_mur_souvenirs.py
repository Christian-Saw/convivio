"""Mur de Souvenirs — Phase 1 (ADR-003). Idempotente.

Ajoute :
  - table "medias" : une ligne par photo de galerie (dHash, groupe de rafale,
    netteté, dimensions) — fondation du dédoublonnage et des phases suivantes.
  - evenements.relance_anniversaire_le : idempotence de la relance J+365.

Sans effet tant que MUR_SOUVENIRS_ACTIF=0 (feature flag).

Revision ID: 0018_mur_souvenirs
Revises: 0017_purge_rgpd
Create Date: 2026-07-20
"""
import sqlalchemy as sa
from alembic import op

revision = "0018_mur_souvenirs"
down_revision = "0017_purge_rgpd"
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
       "relance_anniversaire_le" not in _colonnes(inspector, "evenements"):
        op.add_column("evenements", sa.Column("relance_anniversaire_le",
                                              sa.DateTime(timezone=True), nullable=True))

    if "medias" not in tables:
        op.create_table(
            "medias",
            sa.Column("id", sa.String(32), primary_key=True),
            sa.Column("evenement_id", sa.String(32),
                      sa.ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False),
            sa.Column("nom_fichier", sa.String(80), nullable=False),
            sa.Column("auteur_nom", sa.String(120), nullable=True, server_default="''"),
            sa.Column("dhash", sa.String(16), nullable=True, server_default="''"),
            sa.Column("groupe_rafale", sa.String(32), nullable=True, server_default="''"),
            sa.Column("meilleure", sa.Boolean(), nullable=True, server_default=sa.text("true")),
            sa.Column("nettete", sa.Numeric(12, 2), nullable=True, server_default="0"),
            sa.Column("largeur", sa.Integer(), nullable=True, server_default="0"),
            sa.Column("hauteur", sa.Integer(), nullable=True, server_default="0"),
            sa.Column("statut", sa.String(15), nullable=True, server_default="'publie'"),
            sa.Column("cree_le", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_medias_evenement", "medias", ["evenement_id"])
        op.create_index("ix_medias_dhash", "medias", ["dhash"])
        op.create_index("ix_medias_cree_le", "medias", ["cree_le"])
        op.create_unique_constraint("uq_media_event_fichier", "medias",
                                    ["evenement_id", "nom_fichier"])


def downgrade():
    pass
