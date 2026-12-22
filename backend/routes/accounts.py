import hmac
import os
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, StringConstraints

import auth
import db
from auth import Admin, User

router = APIRouter(prefix="/api")

Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=200,
                                         pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Password = Annotated[str, StringConstraints(min_length=10, max_length=200)]
Role = Literal["admin", "sales", "farmer"]


class Login(BaseModel):
    email: Email
    password: str


class Register(BaseModel):
    email: Email
    name: Name
    password: Password


class Setup(Register):
    setup_key: str


class NewUser(Register):
    role: Role


class UserPatch(BaseModel):
    active: bool | None = None
    role: Role | None = None
    password: Password | None = None


def signup_open() -> bool:
    return os.environ.get("ALLOW_FARMER_SIGNUP", "true").lower() != "false"


def create_user(body: Register, role: str) -> dict:
    try:
        return db.one("INSERT INTO users (email, name, password_hash, role) VALUES (%s,%s,%s,%s) "
                      "RETURNING id, email, name, role", (body.email, body.name, auth.hash_password(body.password), role))
    except UniqueViolation:
        raise HTTPException(409, "An account with this email already exists") from None


@router.get("/session")
def session(request: Request):
    needs_setup = not db.one("SELECT 1 AS x FROM users LIMIT 1")
    try:
        user = auth.signed_in_user(request)
    except HTTPException:
        user = None
    views = viewing = None
    if user and user["role"] == "admin":
        views = db.all_rows("SELECT id, name, role FROM users WHERE active AND role<>'admin' ORDER BY role, name")
        if target := request.headers.get(auth.VIEW_HEADER):
            try:
                user, viewing = auth.viewed_user(target), target
            except HTTPException:
                pass  # The person was removed or blocked, so fall back to the admin's own view.
    return {"user": user, "views": views, "viewing": viewing, "needs_setup": needs_setup, "signup_open": signup_open()}


@router.post("/setup")
def setup(body: Setup, request: Request, response: Response):
    key = os.environ.get("SETUP_KEY")
    if not key:
        raise HTTPException(503, "Set SETUP_KEY in the server's environment first")
    if not hmac.compare_digest(key.encode(), body.setup_key.encode()):
        raise HTTPException(403, "The setup key is wrong")
    if db.one("SELECT 1 AS x FROM users LIMIT 1"):
        raise HTTPException(409, "Setup is already done. Please sign in")
    user = create_user(body, "admin")
    auth.start_session(request, response, user["id"])
    return user


@router.post("/register")
def register(body: Register, request: Request, response: Response):
    if not signup_open():
        raise HTTPException(403, "Ask an admin for an account")
    if not db.one("SELECT 1 AS x FROM users LIMIT 1"):
        raise HTTPException(409, "An admin has to finish setup first")
    user = create_user(body, "farmer")
    auth.start_session(request, response, user["id"])
    return user


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    db.run("DELETE FROM login_failures WHERE at < now() - interval '1 day'")
    recent = db.one("SELECT count(*) AS n FROM login_failures WHERE email=%s AND at > now() - interval '15 minutes'",
                    (body.email,))["n"]
    if recent >= 10:
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes")
    row = db.one("SELECT id, password_hash FROM users WHERE email=%s AND active", (body.email,))
    if not auth.verify_password(row and row["password_hash"], body.password):
        db.run("INSERT INTO login_failures (email) VALUES (%s)", (body.email,))
        raise HTTPException(401, "Wrong email or password")
    auth.start_session(request, response, row["id"])
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response):
    auth.end_session(request, response)
    return {"ok": True}


@router.get("/users")
def users(_: Admin):
    return db.all_rows("SELECT id, email, name, role, active, created_at FROM users ORDER BY created_at")


@router.get("/staff")
def staff(user: User):
    if not auth.is_staff(user):
        raise HTTPException(403, "Staff only")
    return db.all_rows("SELECT id, name, role FROM users WHERE active AND role<>'farmer' ORDER BY name")


@router.post("/users")
def add_user(body: NewUser, _: Admin):
    return create_user(body, body.role)


@router.patch("/users/{user_id}")
def edit_user(user_id: UUID, body: UserPatch, me: Admin):
    if user_id == me["id"] and (body.active is False or body.role not in (None, "admin")):
        raise HTTPException(422, "You cannot remove your own admin access")
    changes = body.model_dump(exclude_none=True)
    if "password" in changes:
        changes["password_hash"] = auth.hash_password(changes.pop("password"))
    if not changes:
        raise HTTPException(422, "Nothing to change")
    sets = ", ".join(f"{k}=%s" for k in changes)
    if not db.run(f"UPDATE users SET {sets} WHERE id=%s", [*changes.values(), user_id]):
        raise HTTPException(404, "User not found")
    # A new password, role or blocked account takes effect at once, on every device.
    db.run("DELETE FROM sessions WHERE user_id=%s AND user_id<>%s", (user_id, me["id"]))
    return {"ok": True}
