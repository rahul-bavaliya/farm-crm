"""Crop planning, crop records, sales, the deals board, and what the site holds about a person."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, StringConstraints

import auth
import db
import facts
import planning
from auth import User
from routes.crm import Optional, Text

router = APIRouter(prefix="/api")
Crop = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=60)]
Amount = Annotated[float, Field(gt=0, lt=1e9, allow_inf_nan=False)]


# --- planning ------------------------------------------------------------------------------------------

def _plan(place: dict) -> dict:
    place = facts.ensure_county(place)
    with ThreadPoolExecutor(3) as pool:
        climate, near, crops = (pool.submit(f, place, *a) for f, *a in ((facts.climate,), (facts.nearby,), (facts.get, "crops")))
        return planning.plan(climate.result(), place, near.result(), crops.result(), date.today())


def _lifecycle(place: dict, crop: str, seeded: date | None) -> dict:
    if seeded and not date(2015, 1, 1) <= seeded <= date(date.today().year + 2, 12, 31):
        raise HTTPException(422, "Choose a seeding date in the last ten years or the next two")
    place = facts.ensure_county(place)
    climate = facts.climate(place)
    if seeded and seeded < date.fromisoformat(climate["start"]):
        raise HTTPException(422, "The weather history here does not go back that far")
    return planning.lifecycle(climate, place, crop, seeded, date.today())


@router.get("/public/{layer}/{feature_id}/plan")
def public_plan(layer: str, feature_id: str, _: User):
    return _plan(facts.public_place(layer, feature_id))


@router.get("/farms/{farm_id}/plan")
def farm_plan(farm_id: UUID, user: User):
    return _plan(auth.get_farm(user, farm_id))


@router.get("/public/{layer}/{feature_id}/lifecycle")
def public_lifecycle(layer: str, feature_id: str, crop: Crop, _: User, seeded: date | None = None):
    return _lifecycle(facts.public_place(layer, feature_id), crop, seeded)


@router.get("/farms/{farm_id}/lifecycle")
def farm_lifecycle(farm_id: UUID, crop: Crop, user: User, seeded: date | None = None):
    return _lifecycle(auth.get_farm(user, farm_id), crop, seeded)


@router.get("/public/{layer}/{feature_id}/prices")
def public_prices(layer: str, feature_id: str, _: User):
    return facts.prices(facts.public_place(layer, feature_id))


@router.get("/farms/{farm_id}/prices")
def farm_prices(farm_id: UUID, user: User):
    return facts.prices(auth.get_farm(user, farm_id))


# --- what is really in the ground, and what it sold for ------------------------------------------------------

class CropPlan(BaseModel):
    year: int = Field(ge=2000, le=2100)
    crop: Crop
    area: Amount | None = None
    area_unit: Literal["ac", "ha"] | None = None
    seeded_on: date | None = None
    harvested_on: date | None = None
    note: Optional | None = None


class CropDates(BaseModel):
    seeded_on: date | None = None
    harvested_on: date | None = None


class Sale(BaseModel):
    crop: Crop
    sold_on: date
    quantity: Amount
    unit: Literal["bu", "t", "lb", "cwt", "bale"]
    price: Amount
    currency: Literal["USD", "CAD"]
    buyer: Optional | None = None


def _check_dates(seeded: date | None, harvested: date | None) -> None:
    if harvested and (not seeded or harvested < seeded):
        raise HTTPException(422, "Harvest must come after a seeding date")


def _own(user: dict) -> str:
    return "true" if user["role"] == "admin" else "entered_by_staff" if auth.is_staff(user) else "NOT entered_by_staff"


@router.get("/farms/{farm_id}/crop-plans")
def crop_plans(farm_id: UUID, user: User):
    farm = auth.get_farm(user, farm_id)
    return db.all_rows(f"SELECT * FROM crop_plans WHERE farm_id=%s AND {auth.records_filter(user, farm)} "
                       "ORDER BY year DESC, crop", (farm_id,))


@router.post("/farms/{farm_id}/crop-plans")
def add_crop_plan(farm_id: UUID, body: CropPlan, user: User):
    auth.get_farm(user, farm_id)
    _check_dates(body.seeded_on, body.harvested_on)
    v = body.model_dump() | {"farm_id": farm_id, "entered_by": user["id"], "entered_by_staff": auth.is_staff(user)}
    return db.one(f"INSERT INTO crop_plans ({', '.join(v)}) VALUES ({', '.join(['%s'] * len(v))}) RETURNING id", list(v.values()))


@router.patch("/farms/{farm_id}/crop-plans/{plan_id}")
def edit_crop_plan(farm_id: UUID, plan_id: UUID, body: CropDates, user: User):
    auth.get_farm(user, farm_id)
    _check_dates(body.seeded_on, body.harvested_on)
    if not db.run(f"UPDATE crop_plans SET seeded_on=%s, harvested_on=%s WHERE id=%s AND farm_id=%s AND {_own(user)}",
                  (body.seeded_on, body.harvested_on, plan_id, farm_id)):
        raise HTTPException(404, "Crop not found")
    return {"ok": True}


@router.delete("/farms/{farm_id}/crop-plans/{plan_id}")
def delete_crop_plan(farm_id: UUID, plan_id: UUID, user: User):
    auth.get_farm(user, farm_id)
    if not db.run(f"DELETE FROM crop_plans WHERE id=%s AND farm_id=%s AND {_own(user)}", (plan_id, farm_id)):
        raise HTTPException(404, "Crop not found")
    return {"ok": True}


@router.get("/farms/{farm_id}/sales")
def sales(farm_id: UUID, user: User):
    auth.get_farm(user, farm_id)
    return db.all_rows("SELECT * FROM crop_sales WHERE farm_id=%s AND scope=%s ORDER BY sold_on DESC, created_at DESC",
                       (farm_id, auth.scope_of(user)))


@router.post("/farms/{farm_id}/sales")
def add_sale(farm_id: UUID, body: Sale, user: User):
    auth.get_farm(user, farm_id)
    v = body.model_dump() | {"farm_id": farm_id, "scope": auth.scope_of(user), "created_by": user["id"]}
    return db.one(f"INSERT INTO crop_sales ({', '.join(v)}) VALUES ({', '.join(['%s'] * len(v))}) RETURNING id", list(v.values()))


@router.delete("/farms/{farm_id}/sales/{sale_id}")
def delete_sale(farm_id: UUID, sale_id: UUID, user: User):
    auth.get_farm(user, farm_id)
    if not db.run("DELETE FROM crop_sales WHERE id=%s AND farm_id=%s AND scope=%s", (sale_id, farm_id, auth.scope_of(user))):
        raise HTTPException(404, "Sale not found")
    return {"ok": True}


# --- profit plans ---------------------------------------------------------------------------------------------

CostName = Literal["seed", "fertilizer", "protection", "fuel", "machinery", "labour", "rent", "insurance", "drying", "interest", "other"]


class Budget(BaseModel):
    year: int = Field(ge=2000, le=2100)
    crop: Crop
    area: Amount
    area_unit: Literal["ac", "ha"]
    yield_value: Amount
    unit: Literal["bu", "t", "lb", "cwt"]
    price: Amount
    currency: Literal["USD", "CAD"]
    costs: dict[CostName, Annotated[float, Field(ge=0, lt=1e7, allow_inf_nan=False)]] = Field(min_length=1)


@router.get("/farms/{farm_id}/budgets")
def budgets(farm_id: UUID, user: User):
    auth.get_farm(user, farm_id)
    return db.all_rows("SELECT * FROM budgets WHERE farm_id=%s AND scope=%s ORDER BY year DESC, crop", (farm_id, auth.scope_of(user)))


@router.put("/farms/{farm_id}/budgets")
def save_budget(farm_id: UUID, body: Budget, user: User):
    """One plan per crop and year: saving again replaces it."""
    auth.get_farm(user, farm_id)
    v = body.model_dump() | {"costs": Jsonb(body.costs), "farm_id": farm_id, "scope": auth.scope_of(user), "created_by": user["id"]}
    changed = ", ".join(f"{k}=EXCLUDED.{k}" for k in ("area", "area_unit", "yield_value", "unit", "price", "currency", "costs"))
    return db.one(f"INSERT INTO budgets ({', '.join(v)}) VALUES ({', '.join(['%s'] * len(v))}) "
                  f"ON CONFLICT (farm_id, scope, year, crop) DO UPDATE SET {changed}, updated_at=now() RETURNING id", list(v.values()))


@router.delete("/farms/{farm_id}/budgets/{budget_id}")
def delete_budget(farm_id: UUID, budget_id: UUID, user: User):
    auth.get_farm(user, farm_id)
    if not db.run("DELETE FROM budgets WHERE id=%s AND farm_id=%s AND scope=%s", (budget_id, farm_id, auth.scope_of(user))):
        raise HTTPException(404, "Plan not found")
    return {"ok": True}


# --- deals (staff) ---------------------------------------------------------------------------------------

Stage = Literal["new", "talking", "quoted", "won", "lost"]


class Deal(BaseModel):
    title: Text
    farm_id: UUID | None = None
    stage: Stage = "new"
    value: Amount | None = None
    currency: Literal["USD", "CAD"] = "USD"
    close_on: date | None = None
    owner_id: UUID | None = None


class DealMove(BaseModel):
    stage: Stage


def staff_only(user: dict) -> None:
    if not auth.is_staff(user):
        raise HTTPException(403, "Staff only")


@router.get("/deals")
def deals(user: User):
    staff_only(user)
    cond, params = auth.farm_filter(user)
    return db.all_rows("SELECT d.*, f.name AS farm_name, o.name AS owner_name FROM deals d LEFT JOIN farms f ON f.id=d.farm_id "
                       f"LEFT JOIN users o ON o.id=d.owner_id WHERE d.farm_id IS NULL OR {cond} "
                       "ORDER BY d.close_on NULLS LAST, d.created_at LIMIT 1000", params)


@router.post("/deals")
def add_deal(body: Deal, user: User):
    staff_only(user)
    if body.farm_id:
        auth.get_farm(user, body.farm_id)
    if body.owner_id and not db.one("SELECT 1 AS x FROM users WHERE id=%s AND active AND role<>'farmer'", (body.owner_id,)):
        raise HTTPException(422, "Deals can only be given to staff")
    v = body.model_dump() | {"created_by": user["id"]}
    return db.one(f"INSERT INTO deals ({', '.join(v)}) VALUES ({', '.join(['%s'] * len(v))}) RETURNING id", list(v.values()))


def _visible_deal(user: dict, deal_id: UUID) -> None:
    staff_only(user)
    deal = db.one("SELECT farm_id FROM deals WHERE id=%s", (deal_id,))
    if not deal:
        raise HTTPException(404, "Deal not found")
    if deal["farm_id"]:
        auth.get_farm(user, deal["farm_id"])


@router.patch("/deals/{deal_id}")
def move_deal(deal_id: UUID, body: DealMove, user: User):
    _visible_deal(user, deal_id)
    db.run("UPDATE deals SET stage=%s, moved_at=now() WHERE id=%s", (body.stage, deal_id))
    return {"ok": True}


@router.delete("/deals/{deal_id}")
def delete_deal(deal_id: UUID, user: User):
    _visible_deal(user, deal_id)
    db.run("DELETE FROM deals WHERE id=%s", (deal_id,))
    return {"ok": True}


# --- trust -------------------------------------------------------------------------------------------------

@router.get("/source-status")
def source_status():
    """When each kind of official data last arrived. Public, and says nothing about whose field it was."""
    rows = db.all_rows("SELECT kind, max(fetched_at) AS at FROM (SELECT kind, fetched_at FROM facts UNION ALL "
                       "SELECT kind, fetched_at FROM public_facts UNION ALL "
                       "SELECT split_part(key, ':', 1), fetched_at FROM shared_facts) x GROUP BY kind")
    return {r["kind"]: r["at"] for r in rows}


@router.get("/my-data")
def my_data(user: User):
    """Everything this person entered or that is tied to their account."""
    if user.get("preview"):
        raise HTTPException(403, "Only the person themselves can download their data")
    mine, scope = (user["id"],), (str(user["id"]),)
    farms = db.all_rows("SELECT * FROM farms WHERE farmer_id=%s OR created_by=%s", (user["id"], user["id"]))
    linked = "farm_id IN (SELECT id FROM farms WHERE farmer_id=%s)"
    out = {"account": db.one("SELECT email, name, role, created_at FROM users WHERE id=%s", mine), "farms": farms}
    for table in ("yield_records", "soil_tests", "crop_plans"):
        out[table] = db.all_rows(f"SELECT * FROM {table} WHERE entered_by=%s OR {linked}", (user["id"], user["id"]))
    for table in ("contacts", "activities", "tasks", "crop_sales", "budgets"):
        out[table] = db.all_rows(f"SELECT * FROM {table} WHERE scope=%s OR created_by=%s", (*scope, user["id"]))
    return out
