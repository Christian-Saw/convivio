"""Signalement d'une photo par les invités. Idempotente.

Pourquoi une table et pas un `type` de plus dans `interactions`
---------------------------------------------------------------
Un like et un commentaire sont faits pour être VUS. Un signalement ne doit
l'être par personne, sauf l'organisateur. Rangé dans `interactions`, il aurait
fallu penser à l'exclure du listage public, du compteur du « pouls » live — qui
fait vibrer la galerie à chaque nouvelle ligne — et de tout affichage futur.
Chaque oubli aurait produit la scène qu'on cherche précisément à éviter : un
invité qui apprend qu'une photo a été signalée, ou son auteur, en pleine
réception.

Une table séparée rend la fuite impossible plutôt qu'improbable.

`medias.statut` accueille une troisième valeur : 'signale', distincte de
'rejete'. Les deux causes de retrait n'appellent pas le même arbitrage — un
rejet automatique est souvent un faux positif (tenue traditionnelle, photo de
plage), un signalement humain beaucoup moins.

Revision ID: 0031_signalements
Revises: 0030_adresse_livraison
Create Date: 2026-08-05
"""
import sqlalchemy as sa
from alembic import op

revision = "0031_signalements"
down_revision = "0030_adresse_livraison"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "signalements" in inspector.get_table_names():
        return
    op.create_table(
        "signalements",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("media_id", sa.String(32),
                  sa.ForeignKey("medias.id", ondelete="CASCADE"), nullable=False),
        sa.Column("evenement_id", sa.String(32),
                  sa.ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("empreinte", sa.String(40), nullable=False, server_default=""),
        sa.Column("motif", sa.String(40), nullable=False, server_default=""),
        sa.Column("cree_le", sa.DateTime(timezone=True),
                  nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_signalements_media", "signalements", ["media_id"])
    op.create_index("ix_signalements_evenement", "signalements", ["evenement_id"])
    op.create_index("ix_signalements_empreinte", "signalements", ["empreinte"])


def downgrade():
    pass
