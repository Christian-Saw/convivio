"""Interrupteur de la galerie photo (N5 / SEC-04 / LEG-02). Idempotente.

Ajoute evenements.galerie_active : l'organisateur peut désactiver le dépôt
et la consultation des photos de son événement. True par défaut pour
conserver le comportement historique.

Revision ID: 0016_galerie_active
Revises: 0015_jeton_version
Create Date: 2026-07-09
"""
import sqlalchemy as sa
from alembic import op

revision = "0016_galerie_active"
down_revision = "0015_jeton_version"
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
    if "evenements" in inspector.get_table_names() and \
       "galerie_active" not in _colonnes(inspector, "evenements"):
        op.add_column("evenements", sa.Column("galerie_active", sa.Boolean(),
                                              nullable=True,
                                              server_default=sa.text("true")))


def downgrade():
    pass
