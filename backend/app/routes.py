import json, os
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session
from .database import get_db
from .models import User, Contact, SosEvent, IncidentReport, AuditLog
from .schemas import *
from .security import hash_pw, check_pw, make_token, current_user, admin_only, locked, fail, ok

router = APIRouter(prefix="/api")
PROFILE_KEYS = {"num", "name", "shake", "sens", "bg", "med"}
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()

def audit(db, uid, action, detail=""):
    db.add(AuditLog(user_id=uid, action=action, detail=detail[:200]))

def user_out(u):
    return {"id": u.id, "name": u.name, "email": u.email, "phone": u.phone, "role": u.role}

def ev_out(e):
    return {"id": e.client_id, "t": e.ts, "kind": "sos", "status": e.status or "Saved on server",
            "loc": {"lat": e.lat, "lng": e.lng, "acc": e.acc or 0, "t": e.ts} if e.lat is not None else None,
            "sync": "Synced to server"}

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
    for m in (Contact, SosEvent, IncidentReport):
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
    ev_ok, rp_ok = [], []
    for e in b.events:            # idempotent: same client_id is stored once
        if not db.query(SosEvent).filter_by(user_id=u.id, client_id=e.client_id).first():
            db.add(SosEvent(user_id=u.id, client_id=e.client_id, ts=e.ts, lat=e.lat, lng=e.lng, acc=e.acc,
                            status="Saved on server – contacts not auto-notified"))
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
    return {"events": ev_ok, "reports": rp_ok}

@router.get("/sync/pull")
def pull(u: User = Depends(current_user), db: Session = Depends(get_db)):
    cs = db.query(Contact).filter_by(user_id=u.id).order_by(Contact.position).all()
    return {"profile": json.loads(u.profile_json or "{}"),
            "contacts": [{"name": c.name, "phone": c.phone, "rel": c.rel, "primary": c.is_primary} for c in cs],
            "events": [ev_out(e) for e in db.query(SosEvent).filter_by(user_id=u.id).order_by(SosEvent.ts.desc())],
            "reports": [rep_out(r) for r in db.query(IncidentReport).filter_by(user_id=u.id).order_by(IncidentReport.ts.desc())]}

@router.get("/emergency/history")
def history(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [ev_out(e) for e in db.query(SosEvent).filter_by(user_id=u.id).order_by(SosEvent.ts.desc())]

@router.get("/incidents")
def incidents(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [rep_out(r) for r in db.query(IncidentReport).filter_by(user_id=u.id).order_by(IncidentReport.ts.desc())]

@router.delete("/incidents/{client_id}")
def del_incident(client_id: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.query(IncidentReport).filter_by(user_id=u.id, client_id=client_id).delete()
    db.commit(); return {"deleted": n}

# ---------- admin (real database counts) ----------
@router.get("/admin/stats")
def stats(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    cats = dict(db.query(IncidentReport.category, func.count()).group_by(IncidentReport.category).all())
    sev = dict(db.query(IncidentReport.severity, func.count()).group_by(IncidentReport.severity).all())
    return {"users": db.query(User).count(), "sos_events": db.query(SosEvent).count(),
            "reports": db.query(IncidentReport).count(), "reports_by_category": cats, "reports_by_severity": sev}

@router.get("/admin/users")
def users(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    return [{**user_out(u), "created_at": u.created_at.isoformat() if u.created_at else None} for u in db.query(User).order_by(User.id)]
