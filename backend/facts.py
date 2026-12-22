"""Public information for a farm, cached so a page view does not hit every agency again."""
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from psycopg.types.json import Jsonb

import db
from geo import as_geojson, hectares, parse_boundary
from sources import canada, markets, us, weather
from sources.base import SourceError
from sources.parcels import read_feature

MAX_AGE = {"crops": timedelta(days=30), "yields": timedelta(days=30), "soil": timedelta(days=90),
           "weather": timedelta(hours=12), "water": timedelta(days=30), "drought": timedelta(days=3)}


def _save_place(place: dict) -> None:
    db.run("INSERT INTO public_places (ref, place) VALUES (%s,%s) ON CONFLICT (ref) DO UPDATE "
           "SET place=excluded.place, fetched_at=now()", (place["ref"], Jsonb(place)))


def public_place(layer_id: str, feature_id: str) -> dict:
    """A public field or parcel in the shape of a farm row, so every source and analysis works on it unsaved."""
    ref = f"{layer_id}:{feature_id}"
    row = db.one("SELECT place FROM public_places WHERE ref=%s AND fetched_at > now() - interval '90 days'", (ref,))
    if row:
        return ensure_county(row["place"])
    found = read_feature(layer_id, feature_id)
    geom = parse_boundary(found["geometry"])
    point, layer = geom.representative_point(), found["layer"]
    place = {"ref": ref, "name": found["label"], "country": layer["country"], "region": layer["region"] or "",
             "county_name": None, "county_fips": None, "geometry": as_geojson(geom), "lat": point.y, "lon": point.x,
             "area_ha": hectares(geom), "boundary_source": layer["source"], "boundary_url": layer["info"],
             "boundary_as_of": found["as_of"], "boundary_retrieved_at": datetime.now(timezone.utc).isoformat(),
             "boundary_note": layer["note"], "owner_name": found["owner_name"], "owner_address": found["owner_address"]}
    _save_place(place)
    return ensure_county(place)


def ensure_county(farm: dict) -> dict:
    """US yields and drought are published by county. If the lookup fails, it is tried again next time."""
    if farm["country"] == "US" and not farm["county_fips"]:
        try:
            hit = us.county_of(farm["lat"], farm["lon"])
        except (SourceError, KeyError):
            return farm
        if hit:
            farm = {**farm, "county_fips": hit["fips"], "county_name": hit["name"], "region": hit["state"]}
            if "ref" in farm:
                if farm["ref"].startswith("us-fields:"):
                    farm["name"] = f"Field in {hit['name']}, {hit['state']}"  # USDA only numbers its fields.
                _save_place(farm)
                return farm
            db.run("UPDATE farms SET county_fips=%s, county_name=%s, region=%s WHERE id=%s",
                   (hit["fips"], hit["name"], hit["state"], farm["id"]))
    return farm


def _collect(farm: dict, kind: str) -> list[dict]:
    source = us if farm["country"] == "US" else canada
    if kind == "weather":
        return [source.local_weather(farm), weather.monthly(farm)]
    return getattr(source, kind)(farm, parse_boundary(farm["geometry"]))


def get(farm: dict, kind: str, refresh: bool = False) -> list[dict]:
    table, column = ("public_facts", "ref") if "ref" in farm else ("facts", "farm_id")
    key = farm["ref"] if "ref" in farm else farm["id"]
    row = db.one(f"SELECT sections, fetched_at FROM {table} WHERE {column}=%s AND kind=%s", (key, kind))
    age = row and datetime.now(timezone.utc) - row["fetched_at"]
    if row and age < (timedelta(minutes=5) if refresh else MAX_AGE[kind]):
        return row["sections"]
    if kind in ("yields", "drought"):
        farm = ensure_county(farm)
    fresh = _collect(farm, kind)
    old = {s["id"]: s for s in row["sections"]} if row else {}
    # An outage keeps the last good values, which still show their own retrieval date.
    merged = [old[s["id"]] if s["status"] == "error" and old.get(s["id"], {}).get("status") == "ok" else s
              for s in fresh]
    if all(s["status"] in ("ok", "not_available") and not s.get("partial") for s in fresh):
        db.run(f"INSERT INTO {table} ({column}, kind, sections) VALUES (%s,%s,%s) ON CONFLICT ({column}, kind) "
               "DO UPDATE SET sections=excluded.sections, fetched_at=now()", (key, kind, Jsonb(merged)))
    return merged


def shared(key: str, max_age: timedelta, build: Callable[[], dict]) -> dict:
    """An answer many fields share. When the source is down, the last good answer is used."""
    row = db.one("SELECT data, fetched_at FROM shared_facts WHERE key=%s", (key,))
    if row and datetime.now(timezone.utc) - row["fetched_at"] < max_age:
        return {**row["data"], "retrieved_at": row["fetched_at"].isoformat()}
    try:
        data = build()
    except (SourceError, KeyError, IndexError, TypeError, ValueError) as exc:
        if row:
            return {**row["data"], "retrieved_at": row["fetched_at"].isoformat()}
        raise HTTPException(502, "The official source could not be reached. Try again later.") from exc
    db.run("INSERT INTO shared_facts (key, data) VALUES (%s,%s) ON CONFLICT (key) DO UPDATE "
           "SET data=excluded.data, fetched_at=now()", (key, Jsonb(data)))
    return {**data, "retrieved_at": datetime.now(timezone.utc).isoformat()}


def climate(farm: dict) -> dict:
    lat, lon = round(farm["lat"] * 2) / 2, round(farm["lon"] / 0.625) * 0.625  # the weather model's own grid
    return shared(f"climate:{lat}:{lon}", timedelta(days=1), lambda: markets.climate(lat, lon))


def nearby(farm: dict) -> dict | None:
    lat, lon = round(farm["lat"], 2), round(farm["lon"], 2)
    try:
        return shared(f"near:{farm['country']}:{lat}:{lon}", timedelta(days=90),
                      lambda: markets.nearby(farm["country"], lat, lon))
    except HTTPException:
        return None


def prices(farm: dict) -> dict:
    """Latest official farm prices for this state or province, with the national figure where the state has none."""
    if farm["country"] == "US":
        found = shared("prices:US", timedelta(days=1), markets.prices_us)
        place = next((n for n, code in markets.US_NAMES.items() if code == ensure_county(farm)["region"]), "")
    else:
        found = shared(f"prices:{farm['region']}", timedelta(days=1), lambda: markets.prices_ca(farm["region"]))
        place = markets.PROVINCES.get(farm["region"], "")
    out = {}
    for crop, t in found["tables"].items():
        for name in (place, "United States"):
            if t["states"].get(name):
                out[crop] = {"unit": t["unit"], "place": name, "points": t["states"][name]}
                break
    return {"prices": out, **{k: found[k] for k in ("source", "url", "retrieved_at")}}
