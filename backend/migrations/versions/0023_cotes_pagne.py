"""Aux couleurs des tiens : identité visuelle par groupe (aso-ebi). Idempotente.

Ajoute :
  - `evenements.cotes_config`  : JSON {cote: {couleur, pagne, limite}} —
    la couleur et le tissu de chaque groupe, plus la date limite « avant la
    couturière ».
  - `invites.pagne_confirme`   : l'invité a-t-il dit avoir son pagne ? C'est
    ce qui alimente la jauge « 40 pagnes confirmés / 55 » et met fin à la
    relance manuelle sur WhatsApp.

Aucune donnée personnelle nouvelle : une couleur de tissu n'en est pas une, et
`pagne_confirme` est un booléen déclaratif de plus sur une fiche qui en porte
déjà (RSVP, accompagnants). Il part avec la purge des invités.

Rechaînée à la fusion (2026-07-30) : elle pointait vers
`0021_consentement_impression` tant que la branche `idee/couleurs-des-tiens`
vivait à côté de `main`. Les branches ayant été fusionnées dans l'ordre
0022 → 0023 → 0024, elle suit désormais `0022_benediction`. Une seule tête.

Revision ID: 0023_cotes_pagne
Revises: 0022_benediction
Create Date: 2026-07-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0023_cotes_pagne"
down_revision = "0022_benediction"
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

    if "evenements" in tables and "cotes_config" not in _colonnes(inspector, "evenements"):
        op.add_column("evenements", sa.Column("cotes_config", sa.Text(),
                                              nullable=False, server_default=""))
    if "invites" in tables and "pagne_confirme" not in _colonnes(inspector, "invites"):
        op.add_column("invites", sa.Column("pagne_confirme", sa.Boolean(),
                                           nullable=False, server_default=sa.false()))


def downgrade():
    pass
