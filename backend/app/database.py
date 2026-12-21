"""Database setup (SQLite, SQLAlchemy 2.0 style).

The app runs locally with no setup: a single SQLite file is created next to
the backend on first run. DATABASE_URL can point somewhere else.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from . import config

connect_args = {"check_same_thread": False} if config.DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(config.DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
    """FastAPI dependency: one session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
