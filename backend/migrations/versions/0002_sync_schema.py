"""Réconciliation de schéma — ajoute les colonnes apparues depuis la baseline.

Contexte : la migration 0001 crée les tables via create_all. Sur une base
déjà existante, create_all n'altère pas les tables : les colonnes ajoutées
au modèle après coup (RSVP, plan, textes personnalisés, recadrage photo…)
manquaient donc en base, provoquant des erreurs « column ... does not exist ».

Cette migration est IDEMPOTENTE : elle inspecte le schéma réel et n'ajoute
que les colonnes absentes. Elle peut donc tourner sans risque sur une base
à jour (elle ne fait alors rien) comme sur une base ancienne.

À partir d'ici, toute évolution du schéma passe par une vraie migration
incrémentale (`alembic revision --autogenerate` puis relecture).

Revision ID: 0002_sync_schema
Revises: 0001_initial
Create Date: 2026-06-03
"""
import sqlalchemy as sa
from alembic import op

revision = "0002_sync_schema"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


# Colonnes attendues, ajoutées depuis la baseline. (table, colonne, type, défaut serveur)
COLONNES = [
    ("comptes", "type", sa.String(20), "'particulier'"),
    ("evenements", "type", sa.String(30), "'mariage'"),
    ("evenements", "titre", sa.String(160), "''"),
    ("evenements", "sous_titre", sa.String(200), "''"),
    ("evenements", "texte_intro", sa.String(200), "''"),
    ("evenements", "texte_familles", sa.String(200), "''"),
    ("evenements", "message_verso", sa.Text(), "''"),
    ("evenements", "photo_offset", sa.Numeric(5, 1), "0"),
    ("evenements", "photo_zoom", sa.Numeric(4, 2), "1"),
    ("evenements", "plan", sa.String(20), "'gratuit'"),
    ("invites", "telephone", sa.String(40), "''"),
    ("invites", "rsvp_reponse", sa.String(10), "''"),
    ("invites", "rsvp_nb", sa.Integer(), "0"),
    ("invites", "rsvp_message", sa.Text(), "''"),
    ("invites", "rsvp_le", sa.DateTime(timezone=True), None),
    ("paiements", "plan", sa.String(20), "''"),
]


def _colonnes_existantes(inspector, table):
    try:
        return {c["name"] for c in inspector.get_columns(table)}
    except Exception:
        return set()  # table absente : create_all (0001) la créera complète


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    for table, colonne, type_, defaut in COLONNES:
        if table not in tables:
            continue
        if colonne in _colonnes_existantes(inspector, table):
            continue
        kwargs = {"server_default": sa.text(defaut)} if defaut is not None else {}
        op.add_column(table, sa.Column(colonne, type_, nullable=True, **kwargs))

    # Élargit paiements.moyen (20 -> 30) si nécessaire — PostgreSQL uniquement.
    if bind.dialect.name == "postgresql" and "paiements" in tables:
        op.alter_column(
            "paiements", "moyen",
            type_=sa.String(30), existing_type=sa.String(20), existing_nullable=True,
        )


def downgrade():
    # Réconciliation non réversible (on ne supprime pas de colonnes de données).
    pass
