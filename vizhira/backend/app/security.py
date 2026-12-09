import os, time, bcrypt, jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from .database import get_db
from .models import User

SECRET = os.getenv("SECRET_KEY", "dev-only-change-me-use-a-long-random-key-in-production")
bearer = HTTPBearer(auto_error=False)
_fails = {}

def hash_pw(p: str) -> str:
    return bcrypt.hashpw(p.encode()[:72], bcrypt.gensalt()).decode()

def check_pw(p: str, h: str) -> bool:
    try:
        return bcrypt.checkpw(p.encode()[:72], h.encode())
    except ValueError:
        return False

def make_token(uid: int) -> str:
    return jwt.encode({"sub": str(uid), "exp": int(time.time()) + 7 * 86400}, SECRET, algorithm="HS256")

def current_user(c: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not c:
        raise HTTPException(401, "Not authenticated")
    try:
        uid = int(jwt.decode(c.credentials, SECRET, algorithms=["HS256"])["sub"])
    except Exception:
        raise HTTPException(401, "Invalid or expired token")
    u = db.get(User, uid)
    if not u:
        raise HTTPException(401, "User not found")
    return u

def admin_only(u: User = Depends(current_user)) -> User:
    if u.role != "admin":
        raise HTTPException(403, "Admin only")
    return u

def locked(key: str) -> bool:
    n, until = _fails.get(key, (0, 0))
    return n >= 5 and time.time() < until

def fail(key: str):
    n, _ = _fails.get(key, (0, 0))
    _fails[key] = (n + 1, time.time() + 60)

def ok(key: str):
    _fails.pop(key, None)

STAFF = ("responder", "ngo", "admin")

def staff_only(u: User = Depends(current_user)) -> User:
    if u.role not in STAFF:
        raise HTTPException(403, "Staff only")
    return u
