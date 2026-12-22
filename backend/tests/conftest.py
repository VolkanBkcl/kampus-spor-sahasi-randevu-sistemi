"""Testler gerçek bir PostgreSQL veritabanına karşı çalışır (partial unique index
ve satır kilitleri SQLite ile test edilemez).

    TEST_DATABASE_URL=postgresql+psycopg://saha:saha_pass@localhost:5432/saha_test pytest

UYARI: Test veritabanındaki tüm tablolar silinip yeniden oluşturulur.
"""
import os

import pytest

TEST_DB = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://saha:saha_pass@localhost:5432/saha_test"
)
os.environ.update(
    DATABASE_URL=TEST_DB,
    DEMO_MODE="true",
    SEED_ON_STARTUP="true",
    JWT_SECRET="test-secret-" + "x" * 32,
)

from fastapi.testclient import TestClient  # noqa: E402

from app import ratelimit  # noqa: E402
from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:  # lifespan: şema + seed
        yield c
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    ratelimit._failures.clear()
    yield
    ratelimit._failures.clear()


def login(client, email, password):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin(client):
    return login(client, "sks@firat.edu.tr", "Admin123!")


@pytest.fixture(scope="session")
def students(client):
    return {
        name: login(client, f"{name}@firat.edu.tr", "Ogrenci123!")
        for name in ("ahmet.yilmaz", "zeynep.kaya", "mehmet.demir")
    }


@pytest.fixture(scope="session")
def fields(client):
    return client.get("/api/fields").json()


@pytest.fixture(scope="session")
def fid(fields):
    """Saha adından id: fid("Tenis Kortu 1")"""
    by_name = {f["name"]: f["id"] for f in fields}
    return lambda name: by_name[name]
