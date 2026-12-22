"""Rotation, drought and yield-versus-area analysis. Pure functions over values already sourced or
entered; when an input is missing, the result says so instead of estimating."""
import re

KG_HA_PER = {"kg/ha": 1.0, "t/ha": 1000.0, "lb/ac": 1.12085116, "ton/ac": 2241.70231, "cwt/ac": 112.085116}

_UNITS = {
    "bu/ac": ["bu / acre", "bushels per acre", "bu/acre", "bu/ac"],
    "kg/ha": ["kilograms per hectare", "kg/ha"],
    "t/ha": ["tonnes per hectare", "t/ha"],
    "lb/ac": ["lb / acre", "pounds per acre", "lb/acre", "lb/ac"],
    "ton/ac": ["tons / acre", "ton/ac", "tons/ac"],
    "cwt/ac": ["cwt / acre", "cwt/ac"],
}

# Order matters: the first match wins, so the specific kinds of wheat come before plain wheat.
_CROPS = [
    ("durum wheat", r"durum(?!\))"), ("winter wheat", r"winter ?wheat|wheat, winter"),
    ("spring wheat", r"spring ?wheat|wheat, spring"), ("wheat", r"^wheat(, all)?$"),
    ("silage corn", r"corn.*silage|silage"), ("sweet corn", r"sweet corn"), ("corn", r"^corn(,? ?(for )?grain)?$"),
    ("soybeans", r"soy ?beans?"), ("canola", r"canola"), ("barley", r"^barley(, all)?$"), ("oats", r"^oats?$"),
    ("flax", r"flax"), ("lentils", r"lentil"), ("chickpeas", r"chick ?pea"), ("peas", r"^(dry |field )?peas?(, dry.*)?$"),
    ("sorghum", r"^sorghum(, grain)?$"), ("cotton", r"^cotton(, upland)?$"), ("rice", r"^rice$"), ("rye", r"^(fall )?rye(, all)?$"),
    ("mustard", r"mustard"), ("sunflower", r"^sunflowers?( seed)?$"), ("dry beans", r"dry beans|beans, dry"),
    ("alfalfa", r"alfalfa"), ("potatoes", r"^potatoes$"), ("sugarbeets", r"sugar ?beets?"),
]


def crop_key(name: str) -> str | None:
    n = " ".join(name.lower().split())
    if n.startswith("wheat, spring, (excl durum"):
        return "spring wheat"
    return next((key for key, pattern in _CROPS if re.search(pattern, n)), None)


def unit_key(unit: str) -> str | None:
    u = " ".join(unit.lower().split())
    return next((k for k, names in _UNITS.items() if u in names), None)


def convert(value: float, src: str, dst: str) -> float | None:
    """Exact mass-per-area conversions only. A bushel's weight depends on the crop, so bushels are not converted."""
    if src == dst:
        return value
    if src in KG_HA_PER and dst in KG_HA_PER:
        return value * KG_HA_PER[src] / KG_HA_PER[dst]
    return None


def rotation(sections: list[dict]) -> dict:
    history = [h for s in sections if s["status"] == "ok" for h in (s["data"] or {}).get("history", [])]
    if not history:
        return {"status": "not_available", "reason": "No crop history is available for this farm."}
    years = {}
    for s in sections:
        for h in (s["data"] or {}).get("history", []) if s["status"] == "ok" else []:
            if h["is_crop"]:
                best = years.get(h["year"])
                if not best or h["share"] > best["share"]:
                    years[h["year"]] = {"year": h["year"], "crop": h["crop"], "share": h["share"], "source": s["source"]}
    seq = [years[y] for y in sorted(years)]
    if not seq:
        return {"status": "not_available", "reason": "The crop maps show no crop on this land."}
    repeats = [b["year"] for a, b in zip(seq, seq[1:]) if b["year"] == a["year"] + 1 and a["crop"] == b["crop"]]
    longest = run = 1
    for a, b in zip(seq, seq[1:]):
        run = run + 1 if b["year"] == a["year"] + 1 and a["crop"] == b["crop"] else 1
        longest = max(longest, run)
    return {"status": "ok", "sequence": seq, "different_crops": len({s["crop"] for s in seq}),
            "repeat_years": repeats, "longest_run": longest,
            "method": "Uses the crop covering the largest share of the farm each year. Where a farm has several "
                      "fields, a change of main crop can be fields taking turns.",
            "sources": sorted({s["source"] for s in seq})}


def drought_summary(sections: list[dict]) -> dict:
    s = next((s for s in sections if s["id"] == "drought"), None)
    if not s or s["status"] != "ok":
        return {"status": "not_available", "reason": (s or {}).get("reason", "No drought data.")}
    county = s["data"]["basis"] == "county"
    years: dict[str, dict] = {}
    for p in s["data"]["periods"]:
        if not county and p["level"] == 5:
            continue  # the source did not analyse drought there that month
        y = years.setdefault(p["date"][:4], {"periods": 0, "moderate": 0, "severe": 0})
        y["periods"] += 1
        if county:
            y["moderate"] += p["d1"] >= 50
            y["severe"] += p["d2"] >= 50
        else:
            y["moderate"] += p["level"] in (1, 2, 3, 4)
            y["severe"] += p["level"] in (2, 3, 4)
    return {"status": "ok", "period": "weeks" if county else "months",
            "years": [{"year": int(y), **v} for y, v in sorted(years.items())],
            "method": "Counts weeks when at least half the county was in moderate drought (D1) or worse, and severe "
                      "(D2) or worse." if county else
                      "Counts months when the map class at the farm's centre was moderate drought (D1) or worse, and "
                      "severe (D2) or worse.",
            "sources": [s["source"]], "as_of": s["as_of"]}


def yield_vs_area(records: list[dict], sections: list[dict]) -> dict:
    if not records:
        return {"status": "not_available", "reason": "No yield records have been added for this farm."}
    s = next((s for s in sections if s["id"] == "area-yield"), None)
    if not s or s["status"] != "ok":
        return {"status": "not_available", "reason": (s or {}).get("reason", "No official averages are available.")}
    rows, unmatched = [], []
    for r in records:
        key, unit = crop_key(r["crop"]), unit_key(r["yield_unit"])
        match = None
        for o in s["data"]["yields"] if key and unit else []:
            ou = unit_key(o["unit"])
            if o["year"] == r["year"] and ou and crop_key(o["crop"]) == key:
                area = convert(o["value"], ou, unit)
                if area is not None and (match is None or ou == unit):
                    match = {"year": r["year"], "crop": r["crop"], "official_crop": o["crop"], "unit": unit,
                             "farm": r["yield_value"], "area": round(area, 2),
                             "difference": round(r["yield_value"] / area - 1, 4) if area else None}
        if match:
            rows.append(match)
        else:
            unmatched.append(f"{r['year']} {r['crop']}")
    if not rows:
        return {"status": "not_available",
                "reason": "No official average matches the crop, year and unit of this farm's records."}
    return {"status": "ok", "rows": rows, "unmatched": unmatched, "area_label": s["title"], "note": s["note"],
            "sources": ["This farm's records", s["source"]], "as_of": s["as_of"]}
