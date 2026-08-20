"""Le carton d'honneur : commande de cartons nominatifs imprimés. Idempotente.

Crée `commandes_carton`. Sépare volontairement du livre photo (`print_orders`)
alors que la chaîne technique est la même : le livre encaisse APRÈS la fête, le
carton AVANT — et un carton livré en retard abîme une noce, là où un livre en
retard est un agacement. Deux cycles de vie, deux tables.

⚠ L'adresse postale est une donnée personnelle que nous ne collectons pas
aujourd'hui. Elle entre ici avec :
  - sa base légale : exécution du contrat de vente (RGPD art. 6(1)(b)) ;
  - sa durée : supprimée à la livraison + 90 jours (délai de réclamation
    transporteur), et au plus tard avec la purge des invités — voir
    `purge_rgpd.py`, qui est modifié en conséquence ;
  - sa finalité : expédier ce colis. Rien d'autre.

Revision ID: 0027_carton_honneur
Revises: 0026_don_a_ton_tour
Create Date: 2026-07-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0027_carton_honneur"
down_revision = "0026_don_a_ton_tour"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "commandes_carton" in inspector.get_table_names():
        return

    op.create_table(
        "commandes_carton",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("evenement_id", sa.String(32),
                  sa.ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False),
        # brouillon -> paye -> envoye_partenaire. Même vocabulaire que
        # print_orders : un seul mot par état dans tout le produit.
        sa.Column("statut", sa.String(20), nullable=False, server_default="brouillon"),
        # Les invités retenus (codes). Le nominatif est TOUT le produit : ce
        # n'est pas « 20 fois une carte », c'est 20 cartes différentes.
        sa.Column("codes", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("montant", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("devise", sa.String(10), nullable=False, server_default="CAD"),
        # --- Adresse postale : la seule vraie donnée nouvelle du produit ---
        sa.Column("dest_nom", sa.String(120), nullable=False, server_default=""),
        sa.Column("dest_ligne1", sa.String(200), nullable=False, server_default=""),
        sa.Column("dest_ligne2", sa.String(200), nullable=False, server_default=""),
        sa.Column("dest_ville", sa.String(120), nullable=False, server_default=""),
        sa.Column("dest_code_postal", sa.String(20), nullable=False, server_default=""),
        sa.Column("dest_pays", sa.String(2), nullable=False, server_default=""),
        # Horodatage de la suppression de l'adresse (livraison + 90 j).
        sa.Column("adresse_purgee_le", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ref_paiement", sa.String(120), nullable=False, server_default=""),
        sa.Column("ref_partenaire", sa.String(120), nullable=False, server_default=""),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=True),
        sa.Column("maj_le", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_cartons_evenement", "commandes_carton", ["evenement_id"])
    op.create_index("ix_cartons_ref", "commandes_carton", ["ref_paiement"])


def downgrade():
    pass
