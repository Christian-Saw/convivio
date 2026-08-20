"""Plan de table : table des tables + affectation des invités.

Ajoute :
  - table "tables" (nom, capacité, ordre) rattachée à un événement.
  - colonne invites.table_id (FK vers tables, ON DELETE SET NULL).

Idempotente : ne crée/altère que ce qui manque.

Revision ID: 0004_plan_de_table
Revises: 0003_rsvp_questions
Create Date: 2026-06-03
"""
import sqlalchemy as sa
from alembic import op

revision = "0004_plan_de_table"
down_revision = "0003_rsvp_questions"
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
    tables = set(inspector.get_table_names())

    if "tables" not in tables:
        op.create_table(
            "tables",
            sa.Column("id", sa.String(32), primary_key=True),
            sa.Column("evenement_id", sa.String(32),
                      sa.ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False),
            sa.Column("nom", sa.String(80), nullable=False),
            sa.Column("capacite", sa.Integer(), nullable=True, server_default="8"),
            sa.Column("ordre", sa.Integer(), nullable=True, server_default="0"),
            sa.Column("cree_le", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_tables_evenement", "tables", ["evenement_id"])

    if "invites" in tables and "table_id" not in _colonnes(inspector, "invites"):
        op.add_column("invites", sa.Column("table_id", sa.String(32), nullable=True))
        op.create_index("ix_invites_table_id", "invites", ["table_id"])
        # FK ajoutée uniquement sur PostgreSQL (SQLite ne supporte pas l'ALTER FK).
        if bind.dialect.name == "postgresql":
            op.create_foreign_key(
                "fk_invites_table", "invites", "tables",
                ["table_id"], ["id"], ondelete="SET NULL",
            )


def downgrade():
    pass
