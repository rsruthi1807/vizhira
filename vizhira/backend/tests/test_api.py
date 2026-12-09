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
    assert r1.json()["events"] == r2.json()["events"] == ["VZ-1"] and r2.json()["notify"] == {}          # duplicate sync is safe
    d = c.get("/api/sync/pull", headers=H(a["token"])).json()
    assert len(d["events"]) == 1 and len(d["reports"]) == 1 and d["contacts"][0]["name"] == "Mom" and d["profile"] == {"bg": "O+"}
    assert c.get("/api/sync/pull", headers=H(b["token"])).json()["events"] == []   # users cannot see each other's data
    assert c.get("/api/sync/pull").status_code == 401
    assert c.get("/api/admin/stats", headers=H(a["token"])).status_code == 403
    s = c.get("/api/admin/stats", headers=H(adm["token"])).json()
    assert s["users"] == 3 and s["sos_events"] == 1 and s["reports"] == 1
    # roles: admin makes b a responder; responder updates status; owner sees it; normal user is blocked
    assert c.get("/api/staff/incidents", headers=H(b["token"])).status_code == 403
    assert c.put(f"/api/admin/users/{b['user']['id']}/role", json={"role": "responder"}, headers=H(a["token"])).status_code == 403
    assert c.put(f"/api/admin/users/{b['user']['id']}/role", json={"role": "responder"}, headers=H(adm["token"])).status_code == 200
    inc = c.get("/api/staff/incidents", headers=H(b["token"])).json()["events"]
    assert len(inc) == 1 and inc[0]["user"]["name"] == "Asha"
    assert c.put(f"/api/staff/incidents/{inc[0]['db_id']}/status", json={"status": "Resolved", "note": "ok"}, headers=H(b["token"])).status_code == 200
    assert c.put(f"/api/staff/incidents/{inc[0]['db_id']}/status", json={"status": "Bogus"}, headers=H(b["token"])).status_code == 400
    assert c.get("/api/sync/pull", headers=H(a["token"])).json()["events"][0]["resp"] == "Resolved"
    s2 = c.get("/api/admin/stats", headers=H(adm["token"])).json()
    assert s2["resolved"] == 1 and s2["active"] == 0 and s2["users_by_role"]["responder"] == 1
    assert len(c.get("/api/admin/audit", headers=H(adm["token"])).json()) > 0
    assert c.post("/api/auth/reset", json={"email": "a@x.com", "answer": "blue", "new_password": "newpass99"}).status_code == 200
    assert c.post("/api/auth/login", json={"email": "a@x.com", "password": "newpass99"}).status_code == 200

def test_phases():
    a = reg("p1@x.com"); H2 = H(a["token"])
    adm = c.post("/api/auth/login", json={"email": "admin@x.com", "password": "password1"}).json()
    # 12 SOS events around two places, spread over 24 days
    evs = [{"client_id": f"E-{i}", "ts": 1_700_000_000_000 + i * 2 * 86400_000, "lat": 13.0 + (i % 2) * 0.5 + i * 1e-4, "lng": 80.2, "acc": 5, "status": "x"} for i in range(12)]
    r = c.post("/api/sync/push", headers=H2, json={"contacts": [{"name": "Mom", "phone": "+919999999999", "rel": "m", "primary": True}], "events": evs})
    assert r.status_code == 200 and "not configured" in list(r.json()["notify"].values())[0]      # no fake delivery
    assert "not configured" in c.get("/api/sync/pull", headers=H2).json()["events"][0]["dlv"]
    # live location: opt-in, token link, stop revokes
    t = c.post("/api/location/share", json={"hours": 2}, headers=H2).json()["token"]
    assert c.post("/api/location/update", json={"lat": 13.1, "lng": 80.2, "acc": 4, "ts": 5}, headers=H2).status_code == 200
    tr = c.get(f"/api/track/{t}").json(); assert tr["name"] == "Asha" and tr["last"]["lat"] == 13.1 and "phone" not in str(tr)
    assert c.get("/api/track/wrong-token").status_code == 404
    assert c.post(f"/api/track/{t}/ack", json={"name": "Mom"}).status_code == 200
    assert "Mom" in c.get("/api/notifications", headers=H2).json()[0]["text"]
    c.post("/api/location/stop", headers=H2); assert c.get(f"/api/track/{t}").status_code == 404
    # AI
    k = c.post("/api/ai/classify-incident", json={"text": "a man has been following me home every evening for a week"}, headers=H2).json()
    assert k["category"] == "Stalking" and 0 < k["confidence"] <= 1 and k["disclaimer"]
    assert c.post("/api/ai/classify-incident", json={"text": "qqqq zzzz xxxx wwww"}, headers=H2).json()["insufficient"]
    assert c.post("/api/ai/analyze-risk", headers=H2).status_code == 403
    ar = c.post("/api/ai/analyze-risk", headers=H(adm["token"])).json()
    assert ar["hotspots"]["ok"] and ar["anomalies"]["ok"] and "ok" in ar["trend"]
    from app import ml
    tiny = ml.analyze([(1_700_000_000_000, 13.0, 80.2)], [])      # too little data must say so
    assert not tiny["hotspots"]["ok"] and tiny["hotspots"]["message"] == "Insufficient data for reliable analysis." and not tiny["trend"]["ok"]
    # resources, assignment, reports
    assert c.post("/api/resources", json={"title": "T", "body": "B"}, headers=H2).status_code == 403
    assert c.post("/api/resources", json={"title": "Helpline", "body": "Info"}, headers=H(adm["token"])).status_code == 201
    assert c.get("/api/resources").json()[0]["title"] == "Helpline"
    inc = c.get("/api/staff/incidents", headers=H(adm["token"])).json()
    assert c.put(f"/api/staff/incidents/{inc['events'][0]['db_id']}/assign", json={"user_id": adm["user"]["id"]}, headers=H(adm["token"])).status_code == 200
    assert c.get("/api/admin/report.csv", headers=H(adm["token"])).text.startswith("type,date_utc")
    assert c.get("/api/admin/report.pdf", headers=H(adm["token"])).content[:4] == b"%PDF"
    assert c.get("/api/admin/report.pdf", headers=H2).status_code == 403
    assert c.delete("/api/users/me/data", headers=H2).status_code == 200
