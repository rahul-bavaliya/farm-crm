"""Asks every public source about real places and prints what came back. Needs no database.

    uv run python scripts/check_sources.py
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from shapely.geometry import box  # noqa: E402

from sources import canada, us, weather  # noqa: E402
from sources.base import SourceError, fetch  # noqa: E402
from sources.parcels import LAYERS  # noqa: E402

PLACES = [
    {"name": "Story County, Iowa", "country": "US", "region": "IA", "lat": 42.02, "lon": -93.55},
    {"name": "Near Regina, Saskatchewan", "country": "CA", "region": "SK", "lat": 50.60, "lon": -104.40},
    {"name": "Fraser Valley, British Columbia", "country": "CA", "region": "BC", "lat": 49.08, "lon": -122.20},
]
# A small window of farmland inside each layer's area.
WINDOWS = {"us-fields": (-93.56, 42.01, -93.54, 42.03), "mt-parcels": (-111.30, 47.60, -111.20, 47.70),
           "wi-parcels": (-89.30, 43.20, -89.27, 43.23), "bc-parcels": (-122.21, 49.07, -122.19, 49.09)}


def check_place(p: dict) -> list[tuple]:
    farm = {**p, "id": None, "county_fips": None, "county_name": None}
    if p["country"] == "US":
        county = us.county_of(p["lat"], p["lon"])
        farm |= {"county_fips": county["fips"], "county_name": county["name"]}
    geom = box(p["lon"] - .006, p["lat"] - .004, p["lon"] + .006, p["lat"] + .004)
    src = us if p["country"] == "US" else canada
    jobs = [lambda k=k: getattr(src, k)(farm, geom) for k in ("crops", "yields", "soil", "water", "drought")]
    jobs += [lambda: [src.local_weather(farm)], lambda: [weather.monthly(farm)]]
    with ThreadPoolExecutor(8) as pool:
        return [(p["name"], s) for out in pool.map(lambda j: j(), jobs) for s in out]


def check_layer(item) -> str:
    key, window = item
    layer = LAYERS[key]
    try:
        found = fetch("GET", layer["url"] + "/query", params={
            "where": layer["where"], "geometry": ",".join(map(str, window)), "geometryType": "esriGeometryEnvelope",
            "inSR": 4326, "outSR": 4326, "outFields": "*", "returnGeometry": "true", "resultRecordCount": 50,
            "f": "geojson"})["features"]
    except (SourceError, KeyError) as exc:
        return f"FAIL  {key}: {exc!r}"
    props = found[0]["properties"] if found else {}
    named = sum(any(f["properties"].get(o) for o in layer.get("owner", [])) for f in found)
    return f"{'ok  ' if found else 'EMPTY'}  {key}: {len(found)} shapes, {named} with an owner, id {props.get(layer['id_field'])!r}"


with ThreadPoolExecutor() as pool:
    for line in pool.map(check_layer, WINDOWS.items()):
        print(line)
    for results in pool.map(check_place, PLACES):
        print()
        for name, s in results:
            print(f"{s['status']:<14}{name}: {s['title']} ({len(s['rows'])} rows, as of {s['as_of']}) {s.get('reason') or ''}")
            for r in s["rows"][:2]:
                print("              ", r)
