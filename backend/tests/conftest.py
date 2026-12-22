import os

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL")
if TEST_DB:
    os.environ["DATABASE_URL"] = TEST_DB
os.environ["SETUP_KEY"] = "test-setup-key"
os.environ.pop("NASS_API_KEY", None)

SQUARE = {"type": "Polygon", "coordinates": [[[-93.60, 42.00], [-93.59, 42.00], [-93.59, 42.01], [-93.60, 42.01], [-93.60, 42.00]]]}


@pytest.fixture
def clean_db():
    if not TEST_DB:
        pytest.skip("TEST_DATABASE_URL is not set")
    import db
    db.run("TRUNCATE users, farms, login_failures, public_places, shared_facts, deals CASCADE")


@pytest.fixture
def no_network(monkeypatch):
    from sources import base

    def refuse(method, url, **kw):
        raise base.SourceError("network is off in tests")
    for name in ("us", "canada", "weather", "parcels", "markets"):
        module = __import__(f"sources.{name}", fromlist=["x"])
        monkeypatch.setattr(module, "fetch", refuse)
    monkeypatch.setattr(__import__("sources.markets", fromlist=["x"]), "fetch_text", lambda url: refuse("GET", url))


@pytest.fixture(scope="session", autouse=True)
def close_pool():
    yield
    import db
    db.close()


@pytest.fixture
def client_for(clean_db, no_network):
    from fastapi.testclient import TestClient
    from main import app

    root = TestClient(app)
    r = root.post("/api/setup", json={"setup_key": "test-setup-key", "email": "admin@example.com", "name": "Admin",
                                      "password": "long-enough-1"})
    assert r.status_code == 200, r.text

    def make(role: str, email: str | None = None):
        if role == "admin":
            return root
        email = email or f"{role}@example.com"
        assert root.post("/api/users", json={"email": email, "name": role.title(), "password": "long-enough-1",
                                             "role": role}).status_code == 200
        c = TestClient(app)
        assert c.post("/api/login", json={"email": email, "password": "long-enough-1"}).status_code == 200
        return c
    return make
