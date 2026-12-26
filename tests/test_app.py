import pytest
from fastapi.testclient import TestClient
from app.main import app
from app import fraud

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("ADMIN_PASSWORD", "admin-test-pass")
    with TestClient(app) as c:
        yield c

def auth(c, name, pw="password123"):
    c.post("/register", json={"username": name, "password": pw})
    token = c.post("/login", json={"username": name, "password": pw}).json()["token"]
    return {"Authorization": f"Bearer {token}"}

def test_transfer_moves_money(client):
    a, b = auth(client, "asha"), auth(client, "ravi")
    assert client.post("/transfer", json={"to": "ravi", "amount": 500}, headers=a).status_code == 200
    assert client.get("/me", headers=a).json()["balance"] == 99500
    assert client.get("/me", headers=b).json()["balance"] == 100500

def test_cannot_overspend(client):
    a = auth(client, "asha"); auth(client, "ravi")
    assert client.post("/transfer", json={"to": "ravi", "amount": 200000}, headers=a).status_code == 400

def test_login_required_and_admin_only(client):
    assert client.get("/me").status_code == 401
    assert client.get("/admin/dashboard", headers=auth(client, "asha")).status_code == 403
    admin = auth(client, "admin", "admin-test-pass")
    assert client.get("/admin/dashboard", headers=admin).status_code == 200

def test_delete_account(client):
    a = auth(client, "asha")
    assert client.delete("/me", headers=a).status_code == 200
    assert client.get("/me", headers=a).status_code == 401

def test_model_ranks_risky_higher():
    assert fraud.score(90000, 2, 1, 6) > 0.5 > fraud.score(200, 14, 0, 0)
