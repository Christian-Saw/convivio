"""La parole des absents : bénédiction laissée à l'instant du refus. Idempotente.

Ajoute deux colonnes à `invites` :
  - `benediction`         : le vœu laissé par celui qui ne pourra pas venir.
  - `benediction_masquee` : les mariés peuvent retirer un mot déplacé de la
                            page publique sans l'effacer (même geste que la
                            modération de la galerie).

Ces colonnes vivent sur `invites` À DESSEIN : elles partent donc avec la purge
RGPD des invités (6 mois, `purge_rgpd.py`), comme le reste des réponses RSVP.
Conserver les bénédictions au-delà serait un changement de finalité — il lui
faudrait sa base légale, sa mention dans la politique de confidentialité et
son propre consentement. Ce n'est pas cette migration.

Revision ID: 0022_benediction
Revises: 0021_consentement_impression
Create Date: 2026-07-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0022_benediction"
down_revision = "0021_consentement_impression"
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
    if "invites" not in inspector.get_table_names():
        return
    existantes = _colonnes(inspector, "invites")
    if "benediction" not in existantes:
        op.add_column("invites", sa.Column("benediction", sa.Text(),
                                           nullable=False, server_default=""))
    if "benediction_masquee" not in existantes:
        op.add_column("invites", sa.Column("benediction_masquee", sa.Boolean(),
                                           nullable=False, server_default=sa.false()))


def downgrade():
    pass
