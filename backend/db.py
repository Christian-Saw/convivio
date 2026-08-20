"""
Couche d'acces a la base de donnees (SQLAlchemy 2.0).

Fonctionne avec PostgreSQL (production) et SQLite (dev/test) sans
changement de code : les types sont choisis pour etre portables.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase, scoped_session

import config


class Base(DeclarativeBase):
    pass


# future=True + pool pre-ping pour la robustesse en production
engine = create_engine(
    config.DATABASE_URL,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = scoped_session(
    sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
)


def init_db():
    """Cree toutes les tables si elles n'existent pas."""
    import models  # noqa: F401  (enregistre les modeles sur Base)
    Base.metadata.create_all(bind=engine)


def get_session():
    """Retourne la session scoped (a fermer via remove() en fin de requete)."""
    return SessionLocal
