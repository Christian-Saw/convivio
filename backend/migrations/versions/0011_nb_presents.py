"""Nombre de personnes réellement présentes au pointage. Idempotente.

Revision ID: 0011_nb_presents
Revises: 0010_police
Create Date: 2026-06-10
"""
import sqlalchemy as sa
from alembic import op

revision = "0011_nb_presents"
down_revision = "0010_police"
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
    if "arrivees" in inspector.get_table_names() and \
       "nb_presents" not in _colonnes(inspector, "arrivees"):
        op.add_column("arrivees", sa.Column("nb_presents", sa.Integer(),
                                            nullable=True, server_default="1"))


def downgrade():
    pass
