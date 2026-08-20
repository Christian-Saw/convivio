"""Mur de Souvenirs — Phase 3 (ADR-003). Idempotente.

Ajoute la table "interactions" : likes et commentaires des invités sur les
photos de la galerie (empreinte anonyme, cascade avec médias et événements).

Sans effet tant que MUR_SOUVENIRS_ACTIF=0.

Revision ID: 0020_interactions
Revises: 0019_livre_photo
Create Date: 2026-07-20
"""
import sqlalchemy as sa
from alembic import op

revision = "0020_interactions"
down_revision = "0019_livre_photo"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "interactions" in inspector.get_table_names():
        return
    op.create_table(
        "interactions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("media_id", sa.String(32),
                  sa.ForeignKey("medias.id", ondelete="CASCADE"), nullable=False),
        sa.Column("evenement_id", sa.String(32),
                  sa.ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("type", sa.String(15), nullable=True, server_default="'like'"),
        sa.Column("auteur_nom", sa.String(60), nullable=True, server_default="''"),
        sa.Column("texte", sa.Text(), nullable=True, server_default="''"),
        sa.Column("empreinte", sa.String(40), nullable=True, server_default="''"),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_interactions_media", "interactions", ["media_id"])
    op.create_index("ix_interactions_evenement", "interactions", ["evenement_id"])
    op.create_index("ix_interactions_empreinte", "interactions", ["empreinte"])


def downgrade():
    pass
