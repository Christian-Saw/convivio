"""Fuseau horaire de l'événement. Idempotente.

Le manque, nommé par l'idée du 2026-07-28 (« Le battement »)
------------------------------------------------------------
`Evenement.date_ceremonie` et `heure_ceremonie` sont des chaînes nues, sans
fuseau, alors qu'`Arrivee.horodatage` est en UTC. Une veille jour J qui ignore
si « 19h » est celui de Ouagadougou (UTC+0) ou de Montréal (UTC−4) sonnerait
**quatre heures trop tôt**.

Le déduire de `devise` serait un bricolage qui casserait le jour où un couple
burkinabè paie en CAD. D'où cette colonne : un pré-requis, pas un détail.

Elle sert aussi au pass vivant (E8) et à l'hygiène de porte, qui prennent
aujourd'hui des marges approximatives de ±14 h et +36 h faute de mieux.

Valeur vide = comportement historique inchangé (marges larges). On ne devine
jamais un fuseau pour un événement existant : mieux vaut une marge assumée
qu'une supposition invisible.

Revision ID: 0025_fuseau
Revises: 0024_cle_porte
Create Date: 2026-07-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0025_fuseau"
down_revision = "0024_cle_porte"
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
       "fuseau" not in _colonnes(inspector, "evenements"):
        # Nom IANA (« America/Toronto », « Africa/Ouagadougou »). Chaîne et non
        # décalage numérique : un décalage ne connaît pas l'heure d'été.
        op.add_column("evenements", sa.Column("fuseau", sa.String(64),
                                              nullable=False, server_default=""))


def downgrade():
    pass
