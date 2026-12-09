"""SMS alerts. Delivery is only ever reported as 'accepted by provider' or 'failed', never as 'delivered'."""
import os, re
import httpx
from .models import Contact, DeliveryLog, LocationShare, User

SID, TOKEN, FROM = os.getenv("TWILIO_ACCOUNT_SID"), os.getenv("TWILIO_AUTH_TOKEN"), os.getenv("TWILIO_FROM")
PUBLIC = os.getenv("PUBLIC_URL", "").rstrip("/")

def configured():
    return bool(SID and TOKEN and FROM)

def send_sms(to, body):
    if not configured():
        return "not_configured", "No SMS provider configured"
    n = re.sub(r"[\s\-()]", "", to or "")
    if not re.fullmatch(r"\+\d{8,15}", n):
        return "failed", "Number must be like +91XXXXXXXXXX"
    try:
        r = httpx.post(f"https://api.twilio.com/2010-04-01/Accounts/{SID}/Messages.json", data={"To": n, "From": FROM, "Body": body}, auth=(SID, TOKEN), timeout=8)
        return ("accepted", "Accepted by provider") if r.status_code in (200, 201) else ("failed", f"Provider error {r.status_code}")
    except Exception:
        return "failed", "Network error"

def dlv_text(sts):
    if not sts:
        return ""
    if all(s == "not_configured" for s in sts):
        return "SMS is not configured on the server, so no contact was alerted."
    a = sts.count("accepted")
    return f"SMS: {a} accepted by provider, {len(sts) - a} failed. Acceptance is not proof of delivery."

def attach(db, evs):
    ids = [e.id for e in evs]
    m = {}
    if ids:
        for eid, st in db.query(DeliveryLog.event_id, DeliveryLog.status).filter(DeliveryLog.event_id.in_(ids)):
            m.setdefault(eid, []).append(st)
    names = {u.id: u.name for u in db.query(User).filter(User.id.in_([e.assigned_to for e in evs if e.assigned_to]))} if any(e.assigned_to for e in evs) else {}
    for e in evs:
        e.dlv = dlv_text(m.get(e.id, [])); e.assigned_name = names.get(e.assigned_to, "")
    return evs

def alert_contacts(db, u, e):
    share = db.query(LocationShare).filter_by(user_id=u.id, active=True).first()
    loc = f"https://maps.google.com/?q={e.lat},{e.lng}" if e.lat is not None else "location unavailable"
    link = f" Live: {PUBLIC}/#track={share.token}" if share and PUBLIC else ""
    body = f"EMERGENCY: {u.name} may need help. Location: {loc}.{link}"[:300]
    sts = []
    for c in db.query(Contact).filter_by(user_id=u.id).all():
        st, dt = send_sms(c.phone, body); sts.append(st)
        db.add(DeliveryLog(event_id=e.id, user_id=u.id, contact_name=c.name, phone_tail=(c.phone or "")[-4:], channel="sms", status=st, detail=dt))
    if "accepted" in sts:
        e.status = "Saved on server – SMS accepted by provider"
    return dlv_text(sts)
