import os

os.environ["DATABASE_URL"] = "sqlite:///./test_energy.db"
os.environ["ADMIN_EMAIL"] = "admin@test.io"
os.environ["ADMIN_PASSWORD"] = "AdminPass123"

import pytest
from fastapi.testclient import TestClient

from app import services
from app.db import Base, SessionLocal, engine
from app.main import app, seed_admin
from app.models import Device, utcnow
from datetime import timedelta


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    seed_admin()
    with TestClient(app) as c:
        yield c


def signup(client, email="ali@test.io", password="password123"):
    r = client.post("/api/auth/register", json={"email": email, "password": password})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def add_device(client, h, name="Test load"):
    r = client.post("/api/devices", json={"name": name}, headers=h)
    assert r.status_code == 201
    return r.json()


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_register_login_and_me(client):
    signup(client)
    assert client.post("/api/auth/register", json={"email": "ali@test.io", "password": "password123"}).status_code == 409
    r = client.post("/api/auth/login", json={"email": "ali@test.io", "password": "password123"})
    assert r.status_code == 200
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.json()["email"] == "ali@test.io" and me.json()["role"] == "user"


def test_bad_login_and_validation(client):
    signup(client)
    assert client.post("/api/auth/login", json={"email": "ali@test.io", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/register", json={"email": "bad", "password": "password123"}).status_code == 422
    assert client.post("/api/auth/register", json={"email": "a@b.co", "password": "short"}).status_code == 422


def test_protected_routes_require_token(client):
    assert client.get("/api/devices").status_code == 401
    assert client.get("/api/settings").status_code == 401
    assert client.get("/api/devices", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_ingest_requires_valid_device_key(client):
    assert client.post("/api/readings", json={"voltage": 12, "current": 1}).status_code == 401
    assert client.post("/api/readings", json={"voltage": 12, "current": 1}, headers={"X-API-Key": "nope"}).status_code == 401


def test_ingest_computes_power_and_validates(client):
    h = signup(client)
    dev = add_device(client, h)
    k = {"X-API-Key": dev["api_key"]}
    r = client.post("/api/readings", json={"voltage": 12.0, "current": 0.5}, headers=k)
    assert r.status_code == 201 and r.json()["power"] == 6.0
    assert client.post("/api/readings", json={"voltage": -1, "current": 0.5}, headers=k).status_code == 422
    assert client.post("/api/readings", json={"voltage": 12}, headers=k).status_code == 422


def test_energy_integration_over_time(client):
    h = signup(client)
    dev = add_device(client, h)
    k = {"X-API-Key": dev["api_key"]}
    client.post("/api/readings", json={"voltage": 10, "current": 1}, headers=k)
    with SessionLocal() as db:  # pretend the previous reading was 30 s ago
        d = db.get(Device, dev["id"])
        d.last_seen = utcnow() - timedelta(seconds=30)
        db.commit()
    r = client.post("/api/readings", json={"voltage": 10, "current": 1}, headers=k)
    # 10 W for 30 s = 0.0833 Wh
    assert r.json()["energy_wh"] == pytest.approx(10 * 30 / 3600, rel=0.05)


def test_latest_cost_uses_tariff(client):
    h = signup(client)
    dev = add_device(client, h)
    client.put("/api/settings", json={"tariff_per_kwh": 50, "currency": "PKR"}, headers=h)
    with SessionLocal() as db:
        d = db.get(Device, dev["id"])
        d.total_energy_wh = 2000.0
        d.last_seen = utcnow()
        db.commit()
    data = client.get(f"/api/devices/{dev['id']}/latest", headers=h).json()
    assert data["cost_total"] == pytest.approx(100.0)  # 2 kWh x 50
    assert data["device"]["online"] is True


def test_power_threshold_dismissal_lasts_until_next_utc_day(client):
    h = signup(client)
    dev = add_device(client, h)
    k = {"X-API-Key": dev["api_key"]}
    client.put("/api/settings", json={"tariff_per_kwh": 0, "currency": "PKR", "power_limit_w": 10}, headers=h)
    assert client.post("/api/readings", json={"voltage": 12, "current": 0.5}, headers=k).json()["alerts_raised"] == []
    assert client.post("/api/readings", json={"voltage": 12, "current": 1.5}, headers=k).json()["alerts_raised"] == ["power"]
    assert client.post("/api/readings", json={"voltage": 12, "current": 1.6}, headers=k).json()["alerts_raised"] == []
    alerts = client.get("/api/alerts", headers=h).json()
    assert len(alerts) == 1 and alerts[0]["kind"] == "power"
    client.post(f"/api/alerts/{alerts[0]['id']}/ack", headers=h)
    assert client.post("/api/readings", json={"voltage": 12, "current": 1.7}, headers=k).json()["alerts_raised"] == []
    assert client.get("/api/alerts", headers=h).json()[0]["acknowledged"]


def test_energy_threshold_alert(client):
    h = signup(client)
    dev = add_device(client, h)
    k = {"X-API-Key": dev["api_key"]}
    client.put("/api/settings", json={"tariff_per_kwh": 0, "currency": "PKR", "energy_limit_wh": 5}, headers=h)
    with SessionLocal() as db:
        d = db.get(Device, dev["id"])
        d.total_energy_wh = 6.0
        d.last_seen = utcnow()
        db.commit()
    assert "energy" in client.post("/api/readings", json={"voltage": 5, "current": 0.1}, headers=k).json()["alerts_raised"]


def test_users_cannot_see_each_others_devices(client):
    a, b = signup(client, "a@test.io"), signup(client, "b@test.io")
    dev = add_device(client, a)
    assert client.get("/api/devices", headers=b).json() == []
    assert client.get(f"/api/devices/{dev['id']}/latest", headers=b).status_code == 404
    assert client.delete(f"/api/devices/{dev['id']}", headers=b).status_code == 404


def test_admin_authorization(client):
    user = signup(client)
    assert client.get("/api/admin/users", headers=user).status_code == 403
    r = client.post("/api/auth/login", json={"email": "admin@test.io", "password": "AdminPass123"})
    admin = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert r.json()["role"] == "admin"
    users = client.get("/api/admin/users", headers=admin).json()
    assert len(users) == 2
    uid = next(u["id"] for u in users if u["email"] == "ali@test.io")
    assert client.put(f"/api/admin/users/{uid}/role", json={"role": "admin"}, headers=admin).json()["role"] == "admin"
    assert client.delete(f"/api/admin/users/{uid}", headers=admin).status_code == 204
    assert client.get("/api/admin/stats", headers=admin).json()["users"] == 1


def test_history_range_and_thinning(client):
    h = signup(client)
    dev = add_device(client, h)
    k = {"X-API-Key": dev["api_key"]}
    for _ in range(25):
        client.post("/api/readings", json={"voltage": 12, "current": 1}, headers=k)
    rows = client.get(f"/api/devices/{dev['id']}/readings", headers=h).json()
    assert len(rows) == 25
    thin = client.get(f"/api/devices/{dev['id']}/readings?max_points=10", headers=h).json()
    assert len(thin) == 10
    assert thin[0] == rows[0] and thin[-1] == rows[-1]
    assert rows[0]["ts"].endswith("Z")

def test_daily_history_and_rule_changes(client):
    from app.models import Reading

    h = signup(client)
    dev = add_device(client, h)
    with SessionLocal() as db:
        for i in range(35):
            db.add(Reading(device_id=dev["id"], ts=utcnow() - timedelta(days=34-i),
                           voltage=10, current=2, power=20, energy_wh=(i+1)*100))
        db.commit()
    rules = dict(currency="PKR", tariff_per_kwh=50, cost_limit=4)
    assert client.put("/api/settings", headers=h, json=rules).status_code == 200
    history = client.get("/api/alerts", headers=h).json()
    assert len(history) == 30 and len({a["ts"][:10] for a in history}) == 30
    assert all(a["kind"] == "cost" and a["value"] == 5 for a in history)
    rules.update(tariff_per_kwh=20, power_limit_w=15, energy_limit_wh=90)
    client.put("/api/settings", headers=h, json=rules)
    history = client.get("/api/alerts", headers=h).json()
    assert {a["kind"] for a in history} == {"power", "energy"}
    rules.update(power_limit_w=None, energy_limit_wh=None)
    client.put("/api/settings", headers=h, json=rules)
    assert client.get("/api/alerts", headers=h).json() == []
