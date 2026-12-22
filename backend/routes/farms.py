from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, StringConstraints

import analysis
import auth
import db
import facts
import geo
import imports
from auth import User
from sources.canada import PROVINCES
from sources.parcels import public_layers, read_feature

router = APIRouter(prefix="/api")
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Kind = Literal["crops", "yields", "soil", "weather", "water", "drought"]


class FromSource(BaseModel):
    layer: str
    feature_id: Text
    name: Text


class Drawn(BaseModel):
    name: Text
    country: Literal["US", "CA"]
    region: str = ""
    geometry: dict
    method: Literal["drawn", "uploaded"]


class FarmPatch(BaseModel):
    name: Text | None = None
    share_records: bool | None = None


class OwnerEntry(BaseModel):
    owner_name: Text
    owner_address: str | None = None
    source: Text


class FarmerLink(BaseModel):
    farmer_id: UUID | None


class Csv(BaseModel):
    csv: Annotated[str, StringConstraints(max_length=1_000_000)]
    save: bool = False


@router.get("/layers")
def layers(_: User):
    return public_layers()


@router.get("/public/{layer}/{feature_id}")
def public_field(layer: str, feature_id: str, user: User):
    place = facts.public_place(layer, feature_id)
    cond, params = auth.farm_filter(user)
    saved = db.one(f"SELECT f.id FROM farms f WHERE f.boundary_ref=%s AND {cond} LIMIT 1", [place["ref"], *params])
    if not auth.is_staff(user):
        place = {**place, "owner_name": None, "owner_address": None}
    return {**place, "saved_id": saved and saved["id"]}


@router.get("/public/{layer}/{feature_id}/facts/{kind}")
def public_facts(layer: str, feature_id: str, kind: Kind, _: User):
    return facts.get(facts.public_place(layer, feature_id), kind)


@router.get("/public/{layer}/{feature_id}/analysis/{name}")
def public_analysis(layer: str, feature_id: str, name: Literal["rotation", "drought"], _: User):
    place = facts.public_place(layer, feature_id)
    if name == "rotation":
        return analysis.rotation(facts.get(place, "crops"))
    return analysis.drought_summary(facts.get(place, "drought"))


@router.get("/farms")
def list_farms(user: User):
    cond, params = auth.farm_filter(user)
    return db.all_rows(
        "SELECT f.id, f.name, f.country, f.region, f.county_name, f.area_ha, f.owner_name, f.boundary_source, "
        f"f.geometry, f.lat, f.lon, f.created_at FROM farms f WHERE {cond} ORDER BY f.name", params)


def _insert(user: dict, values: dict) -> dict:
    geom = geo.parse_boundary(values["geometry"])
    point = geom.representative_point()
    row = {**values, "geometry": Jsonb(geo.as_geojson(geom)), "lat": point.y, "lon": point.x,
           "area_ha": geo.hectares(geom), "created_by": user["id"], "created_by_staff": auth.is_staff(user),
           "farmer_id": None if auth.is_staff(user) else user["id"]}
    farm = db.one(f"INSERT INTO farms ({', '.join(row)}) VALUES ({', '.join(['%s'] * len(row))}) RETURNING *",
                  list(row.values()))
    facts.ensure_county(farm)
    return {"id": farm["id"]}


@router.post("/farms/from-source")
def add_from_source(body: FromSource, user: User):
    cond, params = auth.farm_filter(user)
    existing = db.one("SELECT f.id FROM farms f WHERE f.boundary_ref=%s AND " + cond,
                      [f"{body.layer}:{body.feature_id}", *params])
    if existing:
        raise HTTPException(409, "This boundary is already saved as a farm")
    found = read_feature(body.layer, body.feature_id)
    layer, now = found["layer"], datetime.now(timezone.utc)
    values = {"name": body.name, "country": layer["country"], "region": layer["region"] or "", "geometry": found["geometry"],
              "boundary_source": layer["source"], "boundary_url": layer["info"], "boundary_as_of": found["as_of"],
              "boundary_ref": f"{body.layer}:{body.feature_id}"}
    # A farmer picks a parcel by clicking it, which does not prove it is theirs, so no owner details go with it.
    if found["owner_name"] and auth.is_staff(user):
        values |= {"owner_name": found["owner_name"], "owner_address": found["owner_address"],
                   "owner_source": layer["source"], "owner_url": layer["info"], "owner_as_of": found["as_of"],
                   "owner_retrieved_at": now}
    return _insert(user, values)


@router.post("/farms/drawn")
def add_drawn(body: Drawn, user: User):
    if body.country == "CA" and body.region not in PROVINCES:
        raise HTTPException(422, "Choose the province or territory")
    verb = "Drawn on the map" if body.method == "drawn" else "Uploaded file"
    return _insert(user, {"name": body.name, "country": body.country,
                          "region": body.region if body.country == "CA" else "", "geometry": body.geometry,
                          "boundary_source": f"{verb} by {user['name']}",
                          "boundary_as_of": datetime.now(timezone.utc).date().isoformat()})


@router.get("/farms/{farm_id}")
def one_farm(farm_id: UUID, user: User):
    farm = auth.get_farm(user, farm_id)
    farmer = farm["farmer_id"] and db.one("SELECT id, name, email FROM users WHERE id=%s", (farm["farmer_id"],))
    hidden = 0
    if auth.records_filter(user, farm) != "true":
        hidden = db.one("SELECT (SELECT count(*) FROM yield_records WHERE farm_id=%s AND NOT entered_by_staff) + "
                        "(SELECT count(*) FROM soil_tests WHERE farm_id=%s AND NOT entered_by_staff) AS n",
                        (farm_id, farm_id))["n"]
    return {**farm, "farmer": farmer, "private_records": hidden,
            "can_edit": user["role"] == "admin" or farm["created_by"] == user["id"] or farm["farmer_id"] == user["id"],
            "can_share": farm["farmer_id"] == user["id"]}


@router.patch("/farms/{farm_id}")
def edit_farm(farm_id: UUID, body: FarmPatch, user: User):
    farm = auth.get_farm(user, farm_id)
    changes = body.model_dump(exclude_none=True)
    if "share_records" in changes and farm["farmer_id"] != user["id"]:
        raise HTTPException(403, "Only the farmer can change what they share")
    if not changes:
        raise HTTPException(422, "Nothing to change")
    db.run(f"UPDATE farms SET {', '.join(f'{k}=%s' for k in changes)} WHERE id=%s", [*changes.values(), farm_id])
    return {"ok": True}


@router.put("/farms/{farm_id}/owner")
def set_owner(farm_id: UUID, body: OwnerEntry, user: User):
    auth.get_farm(user, farm_id)
    db.run("UPDATE farms SET owner_name=%s, owner_address=%s, owner_source=%s, owner_url=NULL, owner_as_of=%s, "
           "owner_retrieved_at=now() WHERE id=%s",
           (body.owner_name, (body.owner_address or "").strip() or None, f"{body.source} (entered by {user['name']})",
            datetime.now(timezone.utc).date().isoformat(), farm_id))
    return {"ok": True}


@router.put("/farms/{farm_id}/farmer")
def link_farmer(farm_id: UUID, body: FarmerLink, _: auth.Admin):
    if body.farmer_id and not db.one("SELECT 1 AS x FROM users WHERE id=%s AND role='farmer'", (body.farmer_id,)):
        raise HTTPException(422, "That account is not a farmer")
    if not db.run("UPDATE farms SET farmer_id=%s, share_records=false WHERE id=%s", (body.farmer_id, farm_id)):
        raise HTTPException(404, "Farm not found")
    return {"ok": True}


@router.delete("/farms/{farm_id}")
def delete_farm(farm_id: UUID, user: User):
    farm = auth.get_farm(user, farm_id)
    if user["role"] != "admin" and farm["created_by"] != user["id"]:
        raise HTTPException(403, "Only an admin or the person who added this farm can delete it")
    db.run("DELETE FROM farms WHERE id=%s", (farm_id,))
    return {"ok": True}


@router.get("/farms/{farm_id}/facts/{kind}")
def farm_facts(farm_id: UUID, kind: Kind, user: User, refresh: bool = False):
    return facts.get(auth.get_farm(user, farm_id), kind, refresh)


@router.get("/farms/{farm_id}/analysis/{name}")
def farm_analysis(farm_id: UUID, name: Literal["rotation", "drought", "yield"], user: User):
    farm = auth.get_farm(user, farm_id)
    if name == "rotation":
        return analysis.rotation(facts.get(farm, "crops"))
    if name == "drought":
        return analysis.drought_summary(facts.get(farm, "drought"))
    records = _records(user, farm, "yield_records", "year DESC, crop")
    return analysis.yield_vs_area(records, facts.get(farm, "yields") if records else [])


def _records(user: dict, farm: dict, table: str, order: str) -> list[dict]:
    return db.all_rows(f"SELECT * FROM {table} WHERE farm_id=%s AND {auth.records_filter(user, farm)} ORDER BY {order}",
                       (farm["id"],))


@router.get("/farms/{farm_id}/yields")
def list_yields(farm_id: UUID, user: User):
    return _records(user, auth.get_farm(user, farm_id), "yield_records", "year DESC, crop")


@router.get("/farms/{farm_id}/soil-tests")
def list_soil(farm_id: UUID, user: User):
    return _records(user, auth.get_farm(user, farm_id), "soil_tests", "sampled_on DESC")


def _import(farm_id: UUID, user: dict, body: Csv, table: str, columns: list[str], check) -> dict:
    farm = auth.get_farm(user, farm_id)
    result = imports.parse(body.csv, columns, check)
    if body.save and not result["errors"]:
        with db.connect() as conn, conn.cursor() as cur:
            rows = [{**r, "farm_id": farm["id"], "entered_by": user["id"], "entered_by_staff": auth.is_staff(user)}
                    for r in result["rows"]]
            cur.executemany(f"INSERT INTO {table} ({', '.join(rows[0])}) VALUES ({', '.join(['%s'] * len(rows[0]))})",
                            [list(r.values()) for r in rows])
        result["saved"] = len(rows)
    return result


@router.post("/farms/{farm_id}/yields")
def import_yields(farm_id: UUID, body: Csv, user: User):
    return _import(farm_id, user, body, "yield_records", imports.YIELD_COLUMNS, imports.yield_row)


@router.post("/farms/{farm_id}/soil-tests")
def import_soil(farm_id: UUID, body: Csv, user: User):
    return _import(farm_id, user, body, "soil_tests", imports.SOIL_COLUMNS, imports.soil_row)


@router.delete("/farms/{farm_id}/{table}/{record_id}")
def delete_record(farm_id: UUID, table: Literal["yields", "soil-tests"], record_id: UUID, user: User):
    farm = auth.get_farm(user, farm_id)
    name = "yield_records" if table == "yields" else "soil_tests"
    # Staff cannot delete what a farmer entered, and a farmer cannot delete staff entries. An admin can do both.
    own = "true" if user["role"] == "admin" else "entered_by_staff" if auth.is_staff(user) else "NOT entered_by_staff"
    if not db.run(f"DELETE FROM {name} WHERE id=%s AND farm_id=%s AND {own}", (record_id, farm["id"])):
        raise HTTPException(404, "Record not found")
    return {"ok": True}
