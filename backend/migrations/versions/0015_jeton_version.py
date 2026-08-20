"""Révocation des jetons d'authentification (SEC-01). Idempotente.

Ajoute comptes.jeton_version : incrémenter ce compteur invalide tous les
jetons émis avant (déconnexion globale, réinitialisation de mot de passe).

Revision ID: 0015_jeton_version
Revises: 0014_langue
Create Date: 2026-07-02
"""
import sqlalchemy as sa
from alembic import op

revision = "0015_jeton_version"
down_revision = "0014_langue"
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
    if "comptes" in inspector.get_table_names() and \
       "jeton_version" not in _colonnes(inspector, "comptes"):
        op.add_column("comptes", sa.Column("jeton_version", sa.Integer(),
                                           nullable=False, server_default="0"))


def downgrade():
    pass
