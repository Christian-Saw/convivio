"""Purge RGPD post-événement (LEG-01 / N4). Idempotente.

Ajoute sur evenements :
  - purge_avertie_le  : envoi de l'e-mail d'avertissement J-14
  - purge_invites_le  : purge effective des données invités (liste, RSVP, pointage)
  - purge_photos_le   : purge effective des photos de galerie
  - stats_archive     : statistiques agrégées figées avant purge (JSON, sans PII)

Revision ID: 0017_purge_rgpd
Revises: 0016_galerie_active
Create Date: 2026-07-09
"""
import sqlalchemy as sa
from alembic import op

revision = "0017_purge_rgpd"
down_revision = "0016_galerie_active"
branch_labels = None
depends_on = None

COLONNES = [
    ("evenements", "purge_avertie_le", sa.DateTime(timezone=True), None),
    ("evenements", "purge_invites_le", sa.DateTime(timezone=True), None),
    ("evenements", "purge_photos_le", sa.DateTime(timezone=True), None),
    ("evenements", "stats_archive", sa.Text(), "''"),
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
            kwargs = {"nullable": True}
            if defaut is not None:
                kwargs["server_default"] = sa.text(defaut)
            op.add_column(table, sa.Column(colonne, type_, **kwargs))


def downgrade():
    pass
