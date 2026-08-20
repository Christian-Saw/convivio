"""Questions RSVP personnalisées + réponses extra des invités.

Ajoute :
  - evenements.questions_rsvp (JSON texte) : questions définies par l'organisateur.
  - invites.rsvp_extra (JSON texte)        : réponses de l'invité à ces questions.

Idempotente (vérifie l'existence avant d'ajouter), comme 0002.

Revision ID: 0003_rsvp_questions
Revises: 0002_sync_schema
Create Date: 2026-06-03
"""
import sqlalchemy as sa
from alembic import op

revision = "0003_rsvp_questions"
down_revision = "0002_sync_schema"
branch_labels = None
depends_on = None

COLONNES = [
    ("evenements", "questions_rsvp", sa.Text(), "'[]'"),
    ("invites", "rsvp_extra", sa.Text(), "'{}'"),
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
            op.add_column(table, sa.Column(colonne, type_, nullable=True,
                                           server_default=sa.text(defaut)))


def downgrade():
    pass
