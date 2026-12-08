import os, tempfile
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "t.db")
os.environ["ADMIN_EMAIL"] = "admin@x.com"
from fastapi.testclient import TestClient
from app.main import app

c = TestClient(app)
def reg(email):
    return c.post("/api/auth/register", json={"name": "Asha", "email": email, "phone": "+911", "password": "password1",
                                              "question": "Q", "answer": "blue"}).json()
def H(t): return {"Authorization": "Bearer " + t}

def test_flow():
    a = reg("a@x.com"); b = reg("b@x.com"); adm = reg("admin@x.com")
    assert c.post("/api/auth/register", json={"name": "A", "email": "a@x.com", "password": "password1", "question": "Q", "answer": "bb"}).status_code == 409
    assert c.post("/api/auth/login", json={"email": "a@x.com", "password": "wrong-pass"}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "a@x.com", "password": "password1"}).status_code == 200
    ev = {"client_id": "VZ-1", "ts": 1, "lat": 13.0, "lng": 80.2, "acc": 5, "status": "x"}
    body = {"contacts": [{"name": "Mom", "phone": "+91999", "rel": "Mother", "primary": True}], "profile": {"bg": "O+", "evil": 1},
            "events": [ev], "reports": [{"client_id": "R-1", "ts": 2, "category": "Stalking", "severity": "High", "description": "followed me"}]}
    r1 = c.post("/api/sync/push", json=body, headers=H(a["token"])); r2 = c.post("/api/sync/push", json=body, headers=H(a["token"]))
    assert r1.json() == r2.json() and r1.json()["events"] == ["VZ-1"]          # duplicate sync is safe
    d = c.get("/api/sync/pull", headers=H(a["token"])).json()
    assert len(d["events"]) == 1 and len(d["reports"]) == 1 and d["contacts"][0]["name"] == "Mom" and d["profile"] == {"bg": "O+"}
    assert c.get("/api/sync/pull", headers=H(b["token"])).json()["events"] == []   # users cannot see each other's data
    assert c.get("/api/sync/pull").status_code == 401
    assert c.get("/api/admin/stats", headers=H(a["token"])).status_code == 403
    s = c.get("/api/admin/stats", headers=H(adm["token"])).json()
    assert s["users"] == 3 and s["sos_events"] == 1 and s["reports"] == 1
    assert c.post("/api/auth/reset", json={"email": "a@x.com", "answer": "blue", "new_password": "newpass99"}).status_code == 200
    assert c.post("/api/auth/login", json={"email": "a@x.com", "password": "newpass99"}).status_code == 200
