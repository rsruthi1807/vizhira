from typing import Optional, List
from pydantic import BaseModel, Field

EMAIL = r"^\S+@\S+\.\S+$"

class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(pattern=EMAIL, max_length=255)
    phone: str = Field("", max_length=30)
    password: str = Field(min_length=8, max_length=128)
    question: str = Field(max_length=120)
    answer: str = Field(min_length=2, max_length=100)

class LoginIn(BaseModel):
    email: str = Field(pattern=EMAIL, max_length=255)
    password: str = Field(max_length=128)

class ResetIn(BaseModel):
    email: str = Field(pattern=EMAIL, max_length=255)
    answer: str = Field(max_length=100)
    new_password: str = Field(min_length=8, max_length=128)

class MeUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    phone: Optional[str] = Field(None, max_length=30)

class ContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    phone: str = Field(min_length=5, max_length=30)
    rel: str = Field("Contact", max_length=50)
    primary: bool = False

class EventIn(BaseModel):
    client_id: str = Field(min_length=3, max_length=40)
    ts: int
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lng: Optional[float] = Field(None, ge=-180, le=180)
    acc: Optional[float] = None
    status: str = Field("", max_length=80)

class ReportIn(BaseModel):
    client_id: str = Field(min_length=3, max_length=40)
    ts: int
    category: str = Field(max_length=60)
    severity: str = Field(max_length=20)
    description: str = Field(min_length=3, max_length=4000)
    location: str = Field("", max_length=200)
    anonymous: bool = False
    image: Optional[str] = Field(None, max_length=400000, pattern=r"^data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+$")

class PushIn(BaseModel):
    contacts: Optional[List[ContactIn]] = Field(None, max_length=50)
    profile: Optional[dict] = None
    events: List[EventIn] = Field(default_factory=list, max_length=500)
    reports: List[ReportIn] = Field(default_factory=list, max_length=500)
    deleted_reports: List[str] = Field(default_factory=list, max_length=500)

class StatusIn(BaseModel):
    status: str = Field(max_length=30)
    note: str = Field("", max_length=300)

class RoleIn(BaseModel):
    role: str = Field(max_length=20)
