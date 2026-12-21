"""Seeding: demo analyst accounts and the sample hospital files.

Run standalone to (re)seed:  python -m app.seed
from the backend/ directory. Safe to run twice — analysts and imported
rows are only created when they do not already exist.
"""

import os

from sqlalchemy.orm import Session

from . import security, services
from .database import SessionLocal, engine
from .models import Analyst, Base, Claim

# Demo analyst accounts. Passwords are hashed, never stored in plain text.
# These are demo credentials for a take-home project — change them (and
# SECRET_KEY) before running this anywhere real.
DEMO_ANALYSTS = [
    ("ana", "Ana Nguyen", "demo1234"),
    ("ben", "Ben Carter", "demo1234"),
    ("carla", "Carla Ortiz", "demo1234"),
]

SAMPLE_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


def ensure_demo_analysts(db: Session | None = None) -> None:
    own_session = db is None
    db = db or SessionLocal()
    try:
        for username, name, password in DEMO_ANALYSTS:
            if db.query(Analyst).filter_by(username=username).first() is None:
                db.add(Analyst(
                    username=username,
                    name=name,
                    password_hash=security.hash_password(password),
                ))
        db.commit()
    finally:
        if own_session:
            db.close()


def import_sample_data_if_empty(db: Session | None = None) -> None:
    """Import data/*.csv the first time the database has no claims."""
    own_session = db is None
    db = db or SessionLocal()
    try:
        if db.query(Claim).count() > 0:
            return
        files: dict[str, bytes | None] = {}
        for name in ("accounts", "claims", "payments", "activities"):
            path = os.path.join(SAMPLE_DATA_DIR, f"{name}.csv")
            if os.path.exists(path):
                with open(path, "rb") as fh:
                    files[name] = fh.read()
        if files:
            report = services.import_files(db, files)
            dumped = report.model_dump()
            print("Sample data imported:", {
                k: {"created": v["created"], "updated": v["updated"], "skipped": v["skipped"]}
                for k, v in dumped.items()
            })
            for section in dumped.values():
                for problem in section["problems"]:
                    print("  import note:", problem)
    finally:
        if own_session:
            db.close()


if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    ensure_demo_analysts()
    import_sample_data_if_empty()
    print("Seed complete.")
