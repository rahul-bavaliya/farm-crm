from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints

import auth
import db
from auth import User

router = APIRouter(prefix="/api")
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
Optional = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class Contact(BaseModel):
    farm_id: UUID | None = None
    name: Text
    relationship: Optional | None = None
    phone: Optional | None = None
    email: Optional | None = None


class Activity(BaseModel):
    farm_id: UUID | None = None
    kind: Literal["note", "visit", "call"]
    body: Long
    happened_on: date


class Task(BaseModel):
    farm_id: UUID | None = None
    kind: Literal["task", "follow-up"]
    title: Text
    due_on: date | None = None
    assigned_to: UUID | None = None


class TaskDone(BaseModel):
    done: bool


TABLES = {"contacts": "x.name", "activities": "x.happened_on DESC, x.created_at DESC",
          "tasks": "x.done_at IS NOT NULL, x.due_on NULLS LAST, x.created_at"}


def _list(user: dict, table: str, farm_id: UUID | None) -> list[dict]:
    """Rows in the user's scope. Rows tied to a farm the user can no longer see stay hidden."""
    cond, params = auth.farm_filter(user)
    extra = ", a.name AS assigned_name" if table == "tasks" else ""
    join = " LEFT JOIN users a ON a.id=x.assigned_to" if table == "tasks" else ""
    sql = (f"SELECT x.*, f.name AS farm_name, u.name AS created_name{extra} FROM {table} x "
           f"LEFT JOIN farms f ON f.id=x.farm_id LEFT JOIN users u ON u.id=x.created_by{join} "
           f"WHERE x.scope=%s AND (x.farm_id IS NULL OR {cond})")
    args = [auth.scope_of(user), *params]
    if farm_id:
        sql, args = sql + " AND x.farm_id=%s", [*args, farm_id]
    return db.all_rows(f"{sql} ORDER BY {TABLES[table]} LIMIT 1000", args)


def _add(user: dict, table: str, body: BaseModel) -> dict:
    values = body.model_dump()
    if values["farm_id"]:
        auth.get_farm(user, values["farm_id"])
    values |= {"scope": auth.scope_of(user), "created_by": user["id"]}
    return db.one(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join(['%s'] * len(values))}) RETURNING id",
                  list(values.values()))


@router.get("/contacts")
def contacts(user: User, farm_id: UUID | None = None):
    return _list(user, "contacts", farm_id)


@router.post("/contacts")
def add_contact(body: Contact, user: User):
    return _add(user, "contacts", body)


@router.get("/activities")
def activities(user: User, farm_id: UUID | None = None):
    return _list(user, "activities", farm_id)


@router.post("/activities")
def add_activity(body: Activity, user: User):
    return _add(user, "activities", body)


@router.get("/tasks")
def tasks(user: User, farm_id: UUID | None = None):
    return _list(user, "tasks", farm_id)


@router.post("/tasks")
def add_task(body: Task, user: User):
    if body.assigned_to and body.assigned_to != user["id"]:
        if not auth.is_staff(user) or not db.one(
                "SELECT 1 AS x FROM users WHERE id=%s AND active AND role<>'farmer'", (body.assigned_to,)):
            raise HTTPException(422, "Tasks can only be given to staff")
    return _add(user, "tasks", body)


@router.patch("/tasks/{task_id}")
def finish_task(task_id: UUID, body: TaskDone, user: User):
    stamp = "now()" if body.done else "NULL"
    if not db.run(f"UPDATE tasks SET done_at={stamp} WHERE id=%s AND scope=%s", (task_id, auth.scope_of(user))):
        raise HTTPException(404, "Task not found")
    return {"ok": True}


@router.delete("/{table}/{row_id}")
def delete_row(table: Literal["contacts", "activities", "tasks"], row_id: UUID, user: User):
    if not db.run(f"DELETE FROM {table} WHERE id=%s AND scope=%s", (row_id, auth.scope_of(user))):
        raise HTTPException(404, "Not found")
    return {"ok": True}
