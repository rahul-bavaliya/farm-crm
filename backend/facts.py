"""Public information for a farm, cached so a page view does not hit every agency again."""
from datetime import datetime, timedelta, timezone

from psycopg.types.json import Jsonb

import db
from geo import parse_boundary
from sources import canada, us, weather
from sources.base import SourceError

MAX_AGE = {"crops": timedelta(days=30), "yields": timedelta(days=30), "soil": timedelta(days=90),
           "weather": timedelta(hours=12), "water": timedelta(days=30), "drought": timedelta(days=3)}


def ensure_county(farm: dict) -> dict:
    """US yields and drought are published by county. If the lookup fails, it is tried again next time."""
    if farm["country"] == "US" and not farm["county_fips"]:
        try:
            hit = us.county_of(farm["lat"], farm["lon"])
        except (SourceError, KeyError):
            return farm
        if hit:
            farm = {**farm, "county_fips": hit["fips"], "county_name": hit["name"], "region": hit["state"]}
            db.run("UPDATE farms SET county_fips=%s, county_name=%s, region=%s WHERE id=%s",
                   (hit["fips"], hit["name"], hit["state"], farm["id"]))
    return farm


def _collect(farm: dict, kind: str) -> list[dict]:
    source = us if farm["country"] == "US" else canada
    if kind == "weather":
        return [source.local_weather(farm), weather.monthly(farm)]
    return getattr(source, kind)(farm, parse_boundary(farm["geometry"]))


def get(farm: dict, kind: str, refresh: bool = False) -> list[dict]:
    row = db.one("SELECT sections, fetched_at FROM facts WHERE farm_id=%s AND kind=%s", (farm["id"], kind))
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
        db.run("INSERT INTO facts (farm_id, kind, sections) VALUES (%s,%s,%s) ON CONFLICT (farm_id, kind) "
               "DO UPDATE SET sections=excluded.sections, fetched_at=now()", (farm["id"], kind, Jsonb(merged)))
    return merged
