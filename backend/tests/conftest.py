"""Test setup: a fresh in-memory database per test, with the real HTTP app.

The app's lifespan (which seeds demo analysts and, unless disabled,
sample data) still runs against a throwaway test.db file — tests never
touch the real claims.db.
"""

import os

os.environ["DATABASE_URL"] = "sqlite:///./test.db"
os.environ["ERISA_AUTO_SEED_SAMPLE"] = "0"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["LLM_BASE_URL"] = ""
os.environ["LLM_MODEL"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import security  # noqa: E402
from app.database import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Analyst, Base  # noqa: E402


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def analyst(client, db_session):
    """One signed-in analyst; returns (headers, analyst_id)."""
    db_session.add(Analyst(
        username="ana", name="Ana Nguyen",
        password_hash=security.hash_password("demo1234"),
    ))
    db_session.commit()
    response = client.post(
        "/api/auth/login", json={"username": "ana", "password": "demo1234"}
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def import_csv(client, headers, **files):
    """Upload CSV text (one file per kwarg) and return the report JSON."""
    multipart = {
        name: (f"{name}.csv", content.encode(), "text/csv")
        for name, content in files.items()
    }
    response = client.post("/api/import", files=multipart, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


ACCOUNTS_CSV = """account_id,hospital_name,city,state
H01,Prairie View Medical Center,Plano,TX
H02,Cedar Ridge Regional Hospital,Tyler,TX
"""
