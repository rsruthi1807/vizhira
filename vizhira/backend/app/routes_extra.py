import csv, io, os, secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from .database import get_db
from .models import User, SosEvent, IncidentReport, LocationShare, LocationPoint, Notification, DeliveryLog, AiPrediction, Resource
from .routes import audit, stats, STATUSES
from .security import current_user, admin_only, staff_only, locked, fail
from . import ml

router = APIRouter(prefix="/api")
EMERGENCY_NUMBER = os.getenv("EMERGENCY_NUMBER", "112")   # set per deployment region

def aware(d):
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

def utcnow():
    return datetime.now(timezone.utc)

# ---------- live location sharing (opt-in, revocable, link = capability) ----------
class ShareIn(BaseModel):
    hours: int = Field(4, ge=1, le=24)

class PointIn(BaseModel):
    lat: float = Field(ge=-90, le=90); lng: float = Field(ge=-180, le=180)
    acc: Optional[float] = None; ts: int

def active_share(db, uid):
    s = db.query(LocationShare).filter_by(user_id=uid, active=True).first()
    return s if s and aware(s.expires_at) > utcnow() else None

@router.post("/location/share")
def share(b: ShareIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    db.query(LocationShare).filter_by(user_id=u.id, active=True).update({"active": False})
    s = LocationShare(user_id=u.id, token=secrets.token_urlsafe(24), expires_at=utcnow() + timedelta(hours=b.hours))
    db.add(s); audit(db, u.id, "share_start", f"{b.hours}h"); db.commit()
    return {"token": s.token, "expires_at": aware(s.expires_at).isoformat()}

@router.post("/location/update")
def update_loc(b: PointIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    s = active_share(db, u.id)
    if not s:
        raise HTTPException(404, "Not sharing")
    s.last_lat, s.last_lng, s.last_acc, s.last_ts = b.lat, b.lng, b.acc, b.ts
    db.add(LocationPoint(share_id=s.id, lat=b.lat, lng=b.lng, acc=b.acc, ts=b.ts)); db.commit()
    return {"ok": True}

@router.post("/location/stop")
def stop(u: User = Depends(current_user), db: Session = Depends(get_db)):
    db.query(LocationShare).filter_by(user_id=u.id, active=True).update({"active": False})
    audit(db, u.id, "share_stop"); db.commit(); return {"ok": True}

def by_token(db, token, request):
    key = "track|" + (request.client.host if request.client else "")
    if locked(key):
        raise HTTPException(429, "Too many attempts. Try again in a minute.")
    s = db.query(LocationShare).filter_by(token=token, active=True).first()
    if not s or aware(s.expires_at) <= utcnow():
        fail(key); raise HTTPException(404, "Sharing has ended or the link is invalid.")
    return s

@router.get("/track/{token}")
def track(token: str, request: Request, db: Session = Depends(get_db)):
    s = by_token(db, token, request)
    pts = db.query(LocationPoint).filter_by(share_id=s.id).order_by(LocationPoint.id.desc()).limit(30).all()
    name = (db.get(User, s.user_id).name or "Someone").split()[0]
    return {"name": name, "expires_at": aware(s.expires_at).isoformat(), "emergency_number": EMERGENCY_NUMBER,
            "last": {"lat": s.last_lat, "lng": s.last_lng, "acc": s.last_acc, "ts": s.last_ts} if s.last_lat is not None else None,
            "points": [{"lat": p.lat, "lng": p.lng, "ts": p.ts} for p in pts]}

class AckIn(BaseModel):
    name: str = Field("A contact", max_length=60)

@router.post("/track/{token}/ack")
def ack(token: str, b: AckIn, request: Request, db: Session = Depends(get_db)):
    s = by_token(db, token, request)
    db.add(Notification(user_id=s.user_id, kind="ack", text=f"{b.name.strip() or 'A contact'} saw your live location link")); db.commit()
    return {"ok": True}

@router.get("/notifications")
def notes(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"text": n.text, "t": aware(n.created_at).isoformat()} for n in db.query(Notification).filter_by(user_id=u.id).order_by(Notification.id.desc()).limit(10)]

# ---------- AI ----------
class TextIn(BaseModel):
    text: str = Field(min_length=10, max_length=2000)

def rows3(db):
    return db.query(IncidentReport.description, IncidentReport.category, IncidentReport.severity).all()

@router.post("/ai/classify-incident")
def classify(b: TextIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    r = ml.classify(b.text, rows3(db))
    db.add(AiPrediction(user_id=u.id, kind="classify", category=r.get("category"), confidence=r.get("confidence"))); db.commit()
    return r

@router.post("/ai/analyze-risk")
def analyze(_: User = Depends(staff_only), db: Session = Depends(get_db)):
    ev = [(e.ts, e.lat, e.lng) for e in db.query(SosEvent)]
    rp = [(r.ts, r.location) for r in db.query(IncidentReport)]
    return ml.analyze(ev, rp)

@router.get("/ai/predictions")
def predictions(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"category": p.category, "confidence": p.confidence, "t": aware(p.created_at).isoformat()}
            for p in db.query(AiPrediction).filter_by(user_id=u.id).order_by(AiPrediction.id.desc()).limit(20)]

# ---------- safety resources (admin edits, everyone reads, app caches offline) ----------
class ResIn(BaseModel):
    title: str = Field(min_length=1, max_length=120); body: str = Field(min_length=1, max_length=3000)

@router.get("/resources")
def resources(db: Session = Depends(get_db)):
    return [{"id": r.id, "title": r.title, "body": r.body} for r in db.query(Resource).order_by(Resource.id.desc())]

@router.post("/resources", status_code=201)
def add_res(b: ResIn, a: User = Depends(admin_only), db: Session = Depends(get_db)):
    db.add(Resource(title=b.title.strip(), body=b.body.strip())); audit(db, a.id, "resource_add", b.title); db.commit(); return {"ok": True}

@router.delete("/resources/{rid}")
def del_res(rid: int, a: User = Depends(admin_only), db: Session = Depends(get_db)):
    db.query(Resource).filter_by(id=rid).delete(); audit(db, a.id, "resource_delete", str(rid)); db.commit(); return {"ok": True}

# ---------- assignment ----------
class AssignIn(BaseModel):
    user_id: int

@router.put("/staff/incidents/{db_id}/assign")
def assign(db_id: int, b: AssignIn, s: User = Depends(staff_only), db: Session = Depends(get_db)):
    e, t = db.get(SosEvent, db_id), db.get(User, b.user_id)
    if not e: raise HTTPException(404, "Incident not found")
    if not t or t.role not in ("responder", "ngo", "admin"): raise HTTPException(400, "Assignee must be staff")
    e.assigned_to = t.id
    if (e.response_status or "Created") in ("Created", "Alert Sent", "Acknowledged"): e.response_status = "Response Assigned"
    audit(db, s.id, "assign", f"incident {db_id} -> {t.email}"); db.commit(); return {"ok": True}

# ---------- reports (admin): CSV and PDF, no names, coordinates rounded ----------
def safe(v):
    v = str(v or ""); return "'" + v if v[:1] in ("=", "+", "-", "@") else v

def r3(x):
    return "" if x is None else round(x, 3)

def iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M")

@router.get("/admin/report.csv")
def report_csv(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    o = io.StringIO(); w = csv.writer(o); w.writerow(["type", "date_utc", "category_or_status", "severity", "lat", "lng"])
    for e in db.query(SosEvent).order_by(SosEvent.ts): w.writerow(["sos", iso(e.ts), safe(e.response_status), "", r3(e.lat), r3(e.lng)])
    for r in db.query(IncidentReport).order_by(IncidentReport.ts):
        p = ml.parse_ll(r.location); w.writerow(["report", iso(r.ts), safe(r.category), safe(r.severity), r3(p[0]) if p else "", r3(p[1]) if p else ""])
    return Response(o.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=vizhira-report.csv"})

@router.get("/admin/report.pdf")
def report_pdf(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, Spacer
    s = stats(None, db); st = getSampleStyleSheet(); buf = io.BytesIO()
    el = [Paragraph("VIZHIRA - Safety platform report", st["Title"]), Paragraph("Generated " + utcnow().strftime("%Y-%m-%d %H:%M UTC"), st["Normal"]), Spacer(1, 12),
          Table([["Metric", "Value"]] + [[k.replace("_", " "), "-" if s[k] is None else str(s[k])] for k in ("users", "sos_events", "reports", "active", "pending", "resolved", "responders", "avg_resolution_minutes")], hAlign="LEFT")]
    for title, key in (("SOS events by month", "sos_by_month"), ("SOS by response status", "sos_by_status"), ("Reports by category", "reports_by_category"), ("Reports by severity", "reports_by_severity")):
        el += [Spacer(1, 12), Paragraph(title, st["Heading2"]), Table([[str(k), str(v)] for k, v in s[key].items()] or [["No data", ""]], hAlign="LEFT")]
    el += [Spacer(1, 12), Paragraph("Counts come from reports in the database. They do not show how safe or unsafe any area is.", st["Italic"])]
    SimpleDocTemplate(buf, pagesize=A4, title="VIZHIRA report").build(el)
    return Response(buf.getvalue(), media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=vizhira-report.pdf"})

@router.get("/admin/deliveries")
def deliveries(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    return [{"event_id": d.event_id, "contact": d.contact_name, "phone_tail": d.phone_tail, "status": d.status, "detail": d.detail, "t": aware(d.created_at).isoformat()}
            for d in db.query(DeliveryLog).order_by(DeliveryLog.id.desc()).limit(100)]
