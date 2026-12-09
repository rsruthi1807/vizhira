import json, os
from collections import Counter
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session
from .database import get_db
from .models import User, Contact, SosEvent, IncidentReport, AuditLog, LocationShare, LocationPoint, Notification, DeliveryLog, AiPrediction
from .notify import attach, alert_contacts
from .schemas import *
from .security import hash_pw, check_pw, make_token, current_user, admin_only, staff_only, locked, fail, ok

router = APIRouter(prefix="/api")
ROLES = ("user", "responder", "ngo", "admin")
STATUSES = ("Created", "Alert Sent", "Acknowledged", "Response Assigned", "In Progress", "Resolved", "Cancelled")
PROFILE_KEYS = {"num", "name", "shake", "sens", "bg", "med"}
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()

def audit(db, uid, action, detail=""):
    db.add(AuditLog(user_id=uid, action=action, detail=detail[:200]))

def user_out(u):
    return {"id": u.id, "name": u.name, "email": u.email, "phone": u.phone, "role": u.role}

def ev_out(e):
    return {"id": e.client_id, "t": e.ts, "kind": "sos", "status": e.status or "Saved on server",
            "loc": {"lat": e.lat, "lng": e.lng, "acc": e.acc or 0, "t": e.ts} if e.lat is not None else None,
            "sync": "Synced to server", "resp": e.response_status or "Created", "note": e.resp_note or "",
            "dlv": getattr(e, "dlv", ""), "assigned_to": e.assigned_to, "assigned_name": getattr(e, "assigned_name", "")}

def rep_out(r):
    return {"id": r.client_id, "t": r.ts, "cat": r.category, "sev": r.severity, "desc": r.description,
            "loc": r.location, "anon": r.anonymous, "img": r.image, "sync": "Synced to server"}

@router.get("/health")
def health():
    return {"status": "ok"}

# ---------- auth ----------
@router.post("/auth/register", status_code=201)
def register(b: RegisterIn, db: Session = Depends(get_db)):
    email = b.email.lower()
    if db.query(User).filter_by(email=email).first():
        raise HTTPException(409, "This email is already registered. Please log in.")
    u = User(email=email, name=b.name.strip(), phone=b.phone.strip(), pw_hash=hash_pw(b.password),
             question=b.question, answer_hash=hash_pw(b.answer.strip().lower()),
             role="admin" if ADMIN_EMAIL and email == ADMIN_EMAIL else "user")
    db.add(u); db.flush(); audit(db, u.id, "register"); db.commit()
    return {"token": make_token(u.id), "user": user_out(u)}

@router.post("/auth/login")
def login(b: LoginIn, request: Request, db: Session = Depends(get_db)):
    key = b.email.lower() + "|" + (request.client.host if request.client else "")
    if locked(key):
        raise HTTPException(429, "Too many attempts. Try again in a minute.")
    u = db.query(User).filter_by(email=b.email.lower()).first()
    if not u or not check_pw(b.password, u.pw_hash):
        fail(key); raise HTTPException(401, "Incorrect email or password.")
    ok(key); audit(db, u.id, "login"); db.commit()
    return {"token": make_token(u.id), "user": user_out(u)}

@router.get("/auth/question")
def question(email: str, db: Session = Depends(get_db)):
    u = db.query(User).filter_by(email=email.lower()).first()
    return {"question": u.question if u else ""}

@router.post("/auth/reset")
def reset(b: ResetIn, request: Request, db: Session = Depends(get_db)):
    key = "reset|" + b.email.lower() + "|" + (request.client.host if request.client else "")
    if locked(key):
        raise HTTPException(429, "Too many attempts. Try again in a minute.")
    u = db.query(User).filter_by(email=b.email.lower()).first()
    if not u or not check_pw(b.answer.strip().lower(), u.answer_hash):
        fail(key); raise HTTPException(400, "Email or answer is incorrect.")
    ok(key); u.pw_hash = hash_pw(b.new_password); audit(db, u.id, "password_reset"); db.commit()
    return {"ok": True}

# ---------- user ----------
@router.get("/users/me")
def me(u: User = Depends(current_user)):
    return user_out(u)

@router.put("/users/me")
def update_me(b: MeUpdate, u: User = Depends(current_user), db: Session = Depends(get_db)):
    if b.name is not None: u.name = b.name.strip()
    if b.phone is not None: u.phone = b.phone.strip()
    db.commit(); return user_out(u)

@router.delete("/users/me/data")
def wipe(u: User = Depends(current_user), db: Session = Depends(get_db)):
    sids = [s.id for s in db.query(LocationShare).filter_by(user_id=u.id)]
    if sids:
        db.query(LocationPoint).filter(LocationPoint.share_id.in_(sids)).delete(synchronize_session=False)
    for m in (DeliveryLog, Contact, SosEvent, IncidentReport, LocationShare, Notification, AiPrediction):
        db.query(m).filter_by(user_id=u.id).delete()
    u.profile_json = "{}"; audit(db, u.id, "wipe_data"); db.commit()
    return {"ok": True}

# ---------- sync (offline queue upload + download) ----------
@router.post("/sync/push")
def push(b: PushIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    if b.contacts is not None:
        db.query(Contact).filter_by(user_id=u.id).delete()
        for i, c in enumerate(b.contacts):
            db.add(Contact(user_id=u.id, position=i, name=c.name, phone=c.phone, rel=c.rel, is_primary=c.primary))
    if b.profile is not None:
        p = {k: v for k, v in b.profile.items() if k in PROFILE_KEYS}
        s = json.dumps(p)
        if len(s) > 4000: raise HTTPException(413, "Profile too large")
        u.profile_json = s
    db.flush()
    ev_ok, rp_ok, notify = [], [], {}
    for e in b.events:            # idempotent: same client_id is stored once, SMS is sent once
        if not db.query(SosEvent).filter_by(user_id=u.id, client_id=e.client_id).first():
            ev = SosEvent(user_id=u.id, client_id=e.client_id, ts=e.ts, lat=e.lat, lng=e.lng, acc=e.acc,
                          status="Saved on server – contacts not auto-notified")
            db.add(ev); db.flush(); notify[e.client_id] = alert_contacts(db, u, ev)
        ev_ok.append(e.client_id)
    for r in b.reports:
        if not db.query(IncidentReport).filter_by(user_id=u.id, client_id=r.client_id).first():
            db.add(IncidentReport(user_id=u.id, client_id=r.client_id, ts=r.ts, category=r.category, severity=r.severity,
                                  description=r.description, location=r.location, anonymous=r.anonymous, image=r.image))
        rp_ok.append(r.client_id)
    if b.deleted_reports:
        db.query(IncidentReport).filter(IncidentReport.user_id == u.id,
                                        IncidentReport.client_id.in_(b.deleted_reports)).delete(synchronize_session=False)
    audit(db, u.id, "sync_push", f"{len(ev_ok)} events, {len(rp_ok)} reports"); db.commit()
    return {"events": ev_ok, "reports": rp_ok, "notify": notify}

@router.get("/sync/pull")
def pull(u: User = Depends(current_user), db: Session = Depends(get_db)):
    cs = db.query(Contact).filter_by(user_id=u.id).order_by(Contact.position).all()
    return {"profile": json.loads(u.profile_json or "{}"),
            "contacts": [{"name": c.name, "phone": c.phone, "rel": c.rel, "primary": c.is_primary} for c in cs],
            "events": [ev_out(e) for e in attach(db, db.query(SosEvent).filter_by(user_id=u.id).order_by(SosEvent.ts.desc()).all())],
            "reports": [rep_out(r) for r in db.query(IncidentReport).filter_by(user_id=u.id).order_by(IncidentReport.ts.desc())]}

@router.get("/emergency/history")
def history(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [ev_out(e) for e in attach(db, db.query(SosEvent).filter_by(user_id=u.id).order_by(SosEvent.ts.desc()).all())]

@router.get("/incidents")
def incidents(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [rep_out(r) for r in db.query(IncidentReport).filter_by(user_id=u.id).order_by(IncidentReport.ts.desc())]

@router.delete("/incidents/{client_id}")
def del_incident(client_id: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.query(IncidentReport).filter_by(user_id=u.id, client_id=client_id).delete()
    db.commit(); return {"deleted": n}

# ---------- staff console (responders, NGOs, admins) ----------
def tz(d):
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)

@router.get("/staff/incidents")
def staff_incidents(status: str = "", s: User = Depends(staff_only), db: Session = Depends(get_db)):
    q = db.query(SosEvent, User).join(User, User.id == SosEvent.user_id)
    if status in STATUSES:
        q = q.filter(SosEvent.response_status == status)
    rows = q.order_by(SosEvent.ts.desc()).limit(200).all(); attach(db, [e for e, _ in rows])
    team = [{"id": x.id, "name": x.name, "role": x.role} for x in db.query(User).filter(User.role.in_(("responder", "ngo", "admin")))]
    ev = [{**ev_out(e), "db_id": e.id, "user": {"name": u.name, "phone": u.phone}} for e, u in rows]
    rp = [{**rep_out(r), "user": None if r.anonymous else {"name": u.name, "phone": u.phone}}
          for r, u in db.query(IncidentReport, User).join(User, User.id == IncidentReport.user_id).order_by(IncidentReport.ts.desc()).limit(100)]
    audit(db, s.id, "staff_view_incidents"); db.commit()
    return {"events": ev, "reports": rp, "statuses": STATUSES, "team": team}

@router.put("/staff/incidents/{db_id}/status")
def set_status(db_id: int, b: StatusIn, s: User = Depends(staff_only), db: Session = Depends(get_db)):
    if b.status not in STATUSES:
        raise HTTPException(400, "Invalid status")
    e = db.get(SosEvent, db_id)
    if not e:
        raise HTTPException(404, "Incident not found")
    e.response_status, e.resp_note, e.resp_by = b.status, b.note.strip(), s.id
    audit(db, s.id, "set_status", f"incident {db_id} -> {b.status}"); db.commit()
    return {"ok": True, "status": b.status}

# ---------- admin (real database numbers) ----------
def month(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m")

@router.get("/admin/stats")
def stats(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    evs = db.query(SosEvent).all(); users_ = db.query(User).all()
    by = Counter(e.response_status or "Created" for e in evs)
    mins = [(tz(e.updated_at) - datetime.fromtimestamp(e.ts / 1000, timezone.utc)).total_seconds() / 60
            for e in evs if e.response_status == "Resolved" and e.updated_at]
    cats = dict(db.query(IncidentReport.category, func.count()).group_by(IncidentReport.category).all())
    sev = dict(db.query(IncidentReport.severity, func.count()).group_by(IncidentReport.severity).all())
    return {"users": len(users_), "users_by_role": dict(Counter(u.role for u in users_)),
            "sos_events": len(evs), "reports": db.query(IncidentReport).count(),
            "active": sum(v for k, v in by.items() if k not in ("Resolved", "Cancelled")),
            "resolved": by.get("Resolved", 0), "pending": by.get("Created", 0),
            "responders": sum(1 for u in users_ if u.role in ("responder", "ngo")),
            "avg_resolution_minutes": round(sum(mins) / len(mins), 1) if mins else None,
            "sos_by_status": dict(by), "sos_by_month": dict(sorted(Counter(month(e.ts) for e in evs).items())),
            "registrations_by_month": dict(sorted(Counter(u.created_at.strftime("%Y-%m") for u in users_ if u.created_at).items())),
            "reports_by_category": cats, "reports_by_severity": sev}

@router.get("/admin/users")
def users(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    return [{**user_out(u), "created_at": u.created_at.isoformat() if u.created_at else None} for u in db.query(User).order_by(User.id)]

@router.put("/admin/users/{uid}/role")
def set_role(uid: int, b: RoleIn, a: User = Depends(admin_only), db: Session = Depends(get_db)):
    if b.role not in ROLES:
        raise HTTPException(400, "Invalid role")
    if uid == a.id:
        raise HTTPException(400, "You cannot change your own role")
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    u.role = b.role; audit(db, a.id, "set_role", f"{u.email} -> {b.role}"); db.commit()
    return user_out(u)

@router.get("/admin/audit")
def audit_log(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    rows = db.query(AuditLog, User.email).outerjoin(User, User.id == AuditLog.user_id).order_by(AuditLog.id.desc()).limit(60).all()
    return [{"t": a.created_at.isoformat() if a.created_at else "", "user": em or "-", "action": a.action, "detail": a.detail} for a, em in rows]
