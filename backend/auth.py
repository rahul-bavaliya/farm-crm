"""Password sign-in with server-side sessions, and the rules for who sees what."""
import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request, Response

import db

COOKIE = "farmcrm_session"
SESSION_DAYS = 14
_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored: str | None, password: str) -> bool:
    """Takes as long for an unknown email as for a known one."""
    try:
        _hasher.verify(stored or _DUMMY_HASH, password)
        return stored is not None
    except (VerificationError, InvalidHashError):
        return False


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(request: Request, response: Response, user_id: UUID) -> None:
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
    db.run("DELETE FROM sessions WHERE expires_at < now()")
    db.run("INSERT INTO sessions VALUES (%s,%s,%s)", (_digest(token), user_id, expires))
    secure = bool(os.environ.get("VERCEL")) or request.url.scheme == "https"
    response.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True,
                        secure=secure, samesite="lax", path="/")


def end_session(request: Request, response: Response) -> None:
    if token := request.cookies.get(COOKIE):
        db.run("DELETE FROM sessions WHERE token_hash=%s", (_digest(token),))
    response.delete_cookie(COOKIE, path="/")


def same_origin(request: Request) -> None:
    """Refuse writes that a page on another site triggered."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    origin = request.headers.get("origin")
    if origin:
        host = request.headers.get("x-forwarded-host") or request.headers.get("host")
        if urlsplit(origin).netloc != host:
            raise HTTPException(403, "Request came from another site")


def signed_in_user(request: Request) -> dict:
    token = request.cookies.get(COOKIE)
    user = token and db.one(
        "SELECT u.id, u.email, u.name, u.role FROM sessions s JOIN users u ON u.id=s.user_id "
        "WHERE s.token_hash=%s AND s.expires_at>now() AND u.active", (_digest(token),))
    if not user:
        raise HTTPException(401, "Please sign in")
    return user


VIEW_HEADER = "x-view-as"
NOBODY = UUID(int=0)


def viewed_user(target: str) -> dict:
    """Who an admin is looking at the site as: a role with no account behind it, or one active person."""
    if target in ("sales", "farmer"):
        return {"id": NOBODY, "email": "", "name": f"Any {target} user", "role": target, "preview": True}
    try:
        user = db.one("SELECT id, email, name, role FROM users WHERE id=%s AND active AND role<>'admin'", (UUID(target),))
    except ValueError:
        user = None
    if not user:
        raise HTTPException(409, "That person's view is no longer available")
    return {**user, "preview": True}


def current_user(request: Request) -> dict:
    user = signed_in_user(request)
    target = request.headers.get(VIEW_HEADER)
    if not target:
        return user
    if user["role"] != "admin":
        raise HTTPException(403, "Only an admin can see another person's view")
    if request.method not in ("GET", "HEAD"):
        raise HTTPException(403, "You are only looking at this view. Go back to the admin view to make changes")
    return viewed_user(target)


User = Annotated[dict, Depends(current_user)]


def admin_only(user: User) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Only an admin can do this")
    return user


Admin = Annotated[dict, Depends(admin_only)]


def is_staff(user: dict) -> bool:
    return user["role"] in ("admin", "sales")


def scope_of(user: dict) -> str:
    """Staff share one CRM. A farmer's notes, contacts and tasks are private to that farmer."""
    if user.get("preview") and not is_staff(user):
        return "hidden"  # An admin looking at a farmer's view does not get to read that farmer's private notes.
    return "staff" if is_staff(user) else str(user["id"])


def farm_filter(user: dict) -> tuple[str, list]:
    """SQL condition on farms `f` for the farms this user may see."""
    if user["role"] == "admin":
        return "true", []
    if user["role"] == "sales":
        return "(f.created_by_staff OR f.share_records)", []
    return "f.farmer_id = %s", [user["id"]]


def get_farm(user: dict, farm_id: UUID) -> dict:
    cond, params = farm_filter(user)
    farm = db.one(f"SELECT f.* FROM farms f WHERE f.id=%s AND {cond}", [farm_id, *params])
    if not farm:
        raise HTTPException(404, "Farm not found")
    return farm


def records_filter(user: dict, farm: dict) -> str:
    """Sales see what a farmer entered only after that farmer turns sharing on."""
    if user["role"] == "sales" and not farm["share_records"]:
        return "entered_by_staff"
    return "true"
