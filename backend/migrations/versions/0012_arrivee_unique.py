"""Unicité de l'arrivée par invité (anti double-pointage + index). Idempotente.

Revision ID: 0012_arrivee_unique
Revises: 0011_nb_presents
Create Date: 2026-06-10
"""
import sqlalchemy as sa
from alembic import op

revision = "0012_arrivee_unique"
down_revision = "0011_nb_presents"
branch_labels = None
depends_on = None

INDEX = "uq_arrivee_invite"


def _index_existe(inspector, table, nom):
    try:
        return any(i["name"] == nom for i in inspector.get_indexes(table))
    except Exception:
        return False


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "arrivees" not in inspector.get_table_names():
        return
    if _index_existe(inspector, "arrivees", INDEX):
        return
    # Dédoublonnage défensif : on garde la première arrivée par invité, on supprime le reste.
    # (Évite l'échec de création de l'index unique si des doublons existaient déjà.)
    bind.execute(sa.text(
        "DELETE FROM arrivees WHERE id NOT IN "
        "(SELECT min_id FROM (SELECT MIN(id) AS min_id FROM arrivees GROUP BY invite_id) t)"
    ))
    op.create_index(INDEX, "arrivees", ["invite_id"], unique=True)


def downgrade():
    pass
