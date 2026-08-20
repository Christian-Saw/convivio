"""Livre photo : l'adresse de livraison, collectée avant le paiement. Idempotente.

Le défaut réparé
----------------
`print_provider.GelatoPrintProvider.creer_commande` envoyait un destinataire
réduit à un nom, avec un commentaire « adresse à collecter au checkout — champ
à compléter au branchement réel ». Tant qu'aucune clé Gelato n'existait, le
verrou de `get_print_provider()` rendait ce trou inoffensif : le checkout
refusait en 503 avant tout paiement.

L'arrivée de la clé a levé ce verrou et exposé le chemin incomplet : le client
payait, la commande partait sans adresse, l'imprimeur la refusait, l'exception
était avalée par un `except Exception` et le statut restait « payé ». Argent
encaissé, rien d'imprimé, aucune alerte. Aucune commande n'a été affectée — la
table était vide au moment de la découverte.

Ce que cette migration ajoute
------------------------------
  - `dest_*` : la destination, demandée AVANT le paiement. C'est ce qui permet
    d'obtenir un devis d'expédition réel pour ce pays et de refuser proprement
    une destination non desservie, au lieu de débiter puis d'échouer.
  - `expedition_*` : la méthode et le coût figés au devis. Le prix sur lequel
    la marge a été calculée doit être celui qui sera facturé, pas un autre
    obtenu plus tard.
  - `echec_partenaire` : la raison d'un échec APRÈS encaissement. Elle existe
    pour qu'un tel incident soit visible en base, et pas seulement dans un
    fichier de log que personne ne relit.

Lignes existantes
-----------------
Chaînes vides partout, et c'est exact : aucune commande n'a jamais été passée.
La colonne ne ment pas rétroactivement.

Données personnelles : une adresse postale relève du RGPD / de la Loi 25. Elle
disparaît avec l'événement (CASCADE) et suit la purge photos à 13 mois — même
horizon que les images qu'elle sert à imprimer.

Revision ID: 0030_adresse_livraison
Revises: 0029_frais_cagnotte
Create Date: 2026-08-04
"""
import sqlalchemy as sa
from alembic import op

revision = "0030_adresse_livraison"
down_revision = "0029_frais_cagnotte"
branch_labels = None
depends_on = None


COLONNES = [
    ("dest_nom", sa.String(120), "''"),
    ("dest_ligne1", sa.String(160), "''"),
    ("dest_ligne2", sa.String(160), "''"),
    ("dest_ville", sa.String(80), "''"),
    ("dest_region", sa.String(80), "''"),
    ("dest_code_postal", sa.String(20), "''"),
    ("dest_pays", sa.String(2), "''"),
    ("dest_email", sa.String(160), "''"),
    ("dest_telephone", sa.String(40), "''"),
    ("expedition_uid", sa.String(120), "''"),
    ("expedition_nom", sa.String(80), "''"),
    ("expedition_cout", sa.Numeric(12, 2), "0"),
    ("echec_partenaire", sa.Text(), "''"),
]


def _colonnes(inspector, table):
    try:
        return {c["name"] for c in inspector.get_columns(table)}
    except Exception:
        return set()


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "print_orders" not in inspector.get_table_names():
        return
    existantes = _colonnes(inspector, "print_orders")
    for nom, type_, defaut in COLONNES:
        if nom not in existantes:
            op.add_column("print_orders", sa.Column(
                nom, type_, nullable=False, server_default=defaut))


def downgrade():
    pass
