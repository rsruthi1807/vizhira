from datetime import datetime, timezone
from sqlalchemy import Column, Integer, BigInteger, String, Text, Float, Boolean, DateTime, ForeignKey, UniqueConstraint
from .database import Base

def now():
    return datetime.now(timezone.utc)

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    name = Column(String(100), nullable=False)
    phone = Column(String(30), default="")
    role = Column(String(20), default="user")          # user | admin
    pw_hash = Column(String(100), nullable=False)
    question = Column(String(120), default="")
    answer_hash = Column(String(100), default="")
    profile_json = Column(Text, default="{}")           # emergency number, blood group, notes...
    created_at = Column(DateTime(timezone=True), default=now)

class Contact(Base):
    __tablename__ = "trusted_contacts"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name = Column(String(100), nullable=False)
    phone = Column(String(30), nullable=False)
    rel = Column(String(50), default="Contact")
    is_primary = Column(Boolean, default=False)
    position = Column(Integer, default=0)

class SosEvent(Base):
    __tablename__ = "emergency_incidents"
    __table_args__ = (UniqueConstraint("user_id", "client_id", name="uq_sos_user_client"),)
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    client_id = Column(String(40), nullable=False)      # idempotency key created on the device
    ts = Column(BigInteger, nullable=False)             # device time (ms)
    lat = Column(Float); lng = Column(Float); acc = Column(Float)
    status = Column(String(80), default="")
    response_status = Column(String(30), default="Created")   # Created, Alert Sent, Acknowledged, Response Assigned, In Progress, Resolved, Cancelled
    resp_note = Column(String(300), default="")
    resp_by = Column(Integer)
    assigned_to = Column(Integer)
    updated_at = Column(DateTime(timezone=True), onupdate=now)
    created_at = Column(DateTime(timezone=True), default=now)

class IncidentReport(Base):
    __tablename__ = "incident_reports"
    __table_args__ = (UniqueConstraint("user_id", "client_id", name="uq_rep_user_client"),)
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    client_id = Column(String(40), nullable=False)
    ts = Column(BigInteger, nullable=False)
    category = Column(String(60)); severity = Column(String(20))
    description = Column(Text, nullable=False)
    location = Column(String(200), default="")
    anonymous = Column(Boolean, default=False)
    image = Column(Text)                                # small base64 JPEG
    created_at = Column(DateTime(timezone=True), default=now)

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True)
    action = Column(String(60))
    detail = Column(String(200), default="")
    created_at = Column(DateTime(timezone=True), default=now)

class LocationShare(Base):
    __tablename__ = "location_shares"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    token = Column(String(64), unique=True, index=True, nullable=False)   # unguessable link secret
    active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=now)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    last_lat = Column(Float); last_lng = Column(Float); last_acc = Column(Float); last_ts = Column(BigInteger)

class LocationPoint(Base):
    __tablename__ = "incident_locations"
    id = Column(Integer, primary_key=True)
    share_id = Column(Integer, ForeignKey("location_shares.id", ondelete="CASCADE"), index=True, nullable=False)
    lat = Column(Float); lng = Column(Float); acc = Column(Float); ts = Column(BigInteger)

class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True, nullable=False)
    kind = Column(String(20)); text = Column(String(200))
    created_at = Column(DateTime(timezone=True), default=now)

class DeliveryLog(Base):
    __tablename__ = "notification_delivery_logs"
    id = Column(Integer, primary_key=True)
    event_id = Column(Integer, ForeignKey("emergency_incidents.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id = Column(Integer, index=True)
    contact_name = Column(String(100)); phone_tail = Column(String(8)); channel = Column(String(10))
    status = Column(String(20))          # accepted | failed | not_configured
    detail = Column(String(200), default="")
    created_at = Column(DateTime(timezone=True), default=now)

class AiPrediction(Base):
    __tablename__ = "ai_predictions"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True)
    kind = Column(String(20)); category = Column(String(60)); confidence = Column(Float)
    created_at = Column(DateTime(timezone=True), default=now)

class Resource(Base):
    __tablename__ = "safety_resources"
    id = Column(Integer, primary_key=True)
    title = Column(String(120), nullable=False); body = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=now)
