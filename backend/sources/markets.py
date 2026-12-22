"""Climate, nearby crops and farm prices: answers many fields share, so they are kept once per place."""
import math
import re
from datetime import date, timedelta

from shapely.geometry import Point, Polygon

from analysis import crop_key
from geo import esri_polygon
from planning import NEARBY_KM, YEARS
from sources.base import SourceError, compact_json, fetch, fetch_text
from sources.canada import ACI_INFO, ACI_URL, PROVINCES, STATCAN
from sources.codes import ACI, CDL, is_crop
from sources.us import CSB
from sources.weather import POWER

NASS_REPORT = "https://release.nass.usda.gov/reports/agpr{:%m%y}.txt"
STATCAN_PRICES = 32100077
US_NAMES = {
    "Alabama": "AL", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO", "Connecticut": "CT",
    "Delaware": "DE", "Florida": "FL", "Georgia": "GA", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN",
    "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD",
    "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO",
    "Montana": "MT", "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ",
    "New Mexico": "NM", "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH",
    "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC",
    "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA",
    "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY"}


def climate(lat: float, lon: float) -> dict:
    end = date.today() - timedelta(days=1)
    start = date(end.year - YEARS, 1, 1)
    reply = fetch("GET", POWER, params={
        "parameters": "T2M_MAX,T2M_MIN,TSOIL1", "community": "AG", "latitude": lat, "longitude": lon,
        "start": f"{start:%Y%m%d}", "end": f"{end:%Y%m%d}", "format": "JSON"})
    fill, p = reply["header"]["fill_value"], reply["properties"]["parameter"]
    days = sorted(p["T2M_MAX"])
    while days and p["T2M_MAX"][days[-1]] == fill:
        days.pop()  # the newest days arrive late
    if len(days) < 365 * 5:
        raise SourceError("too little weather history")

    def tenths(name):
        return [None if p[name][d] == fill else round(p[name][d] * 10) for d in days]
    return {"start": start.isoformat(), "hi": tenths("T2M_MAX"), "lo": tenths("T2M_MIN"), "soil": tenths("TSOIL1")}


def nearby(country: str, lat: float, lon: float) -> dict:
    """Share of local cropland per crop in the newest national crop map."""
    if country == "US":
        dy = NEARBY_KM / 111.2
        box = Point(lon, lat).buffer(dy).envelope.bounds
        found = fetch("GET", CSB["url"] + "/query", params={
            "where": "1=1", "geometry": ",".join(map(str, box)), "geometryType": "esriGeometryEnvelope", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects", "groupByFieldsForStatistics": "cdl2025", "f": "json",
            "outStatistics": compact_json([{"statisticType": "sum", "onStatisticField": "csbacres", "outStatisticFieldName": "acres"}])})
        amounts = {int(f["attributes"]["cdl2025"]): f["attributes"]["acres"] or 0 for f in found["features"]}
        names, source, url = CDL, CSB["source"], CSB["info"]
    else:
        circle = Point(0, 0).buffer(1, 16).exterior.coords
        dy = NEARBY_KM / 111.2
        ring = [(lon + x * dy / math.cos(math.radians(lat)), lat + y * dy) for x, y in circle]
        h = fetch("POST", ACI_URL.format(year=2025) + "/computeHistograms", data={
            "geometry": compact_json(esri_polygon(Polygon(ring))), "geometryType": "esriGeometryPolygon", "f": "json"})["histograms"][0]
        step = (h["max"] - h["min"]) / h["size"]
        amounts = {round(h["min"] + step * (i + 0.5)): n for i, n in enumerate(h["counts"]) if n}
        names, source, url = ACI, "AAFC Annual Crop Inventory", ACI_INFO
    crops = {names.get(k, f"Class {k}"): v for k, v in amounts.items() if is_crop(country, k)}
    total = sum(crops.values())
    return {"shares": {k: round(v / total, 4) for k, v in sorted(crops.items(), key=lambda kv: -kv[1])} if total else {},
            "source": source, "url": url, "as_of": "2025 growing season"}


# --- prices ----------------------------------------------------------------------------------------------

_US_TABLES = {"all wheat": "wheat", "winter wheat": "winter wheat", "durum wheat": "durum wheat", "spring wheat": "spring wheat",
              "oats": "oats", "all barley": "barley", "corn": "corn", "sorghum grain": "sorghum", "soybeans": "soybeans",
              "dry edible beans": "dry beans", "dry edible peas": "peas", "lentils": "lentils", "all chickpeas": "chickpeas",
              "canola": "canola", "flaxseed": "flax", "sunflower": "sunflower"}
_MONTH = re.compile(r"(January|February|March|April|May|June|July|August|September|October|November|December) (\d{4})")
_NAMES = "January February March April May June July August September October November December".split()


def parse_nass(text: str) -> dict:
    """{crop: {"unit", "states": {name: [[YYYY-MM, price], ...]}}} from the text of USDA's Agricultural Prices report."""
    lines, out, i = text.splitlines(), {}, 0
    while i < len(lines):
        m = re.match(r"^Prices Received for (.+?) - States and", lines[i])
        crop = m and _US_TABLES.get(m[1].lower())
        if not crop or "...." in lines[i] or crop in out:
            i += 1
            continue
        months, unit, states, rules, j = [], None, {}, 0, i + 1
        while j < len(lines) and rules < 3 and j < i + 90:
            line = lines[j]
            rules += line.startswith("-----")
            if rules == 1 and not months:
                months = [f"{y}-{_NAMES.index(n) + 1:02d}" for n, y in _MONTH.findall(line)]
            if u := re.search(r"dollars per (bushel|cwt|pound|ton)\b", line):
                unit = unit or f"US$ per {u[1]}"
            row = re.match(r"^([A-Z][A-Za-z ]+?)(?: \d/)? ?\.+:(.*)$", line)
            if row and months:
                cells = re.findall(r"\([A-Z]+\)|\d[\d,]*\.\d+|\(X\)|-", row[2])
                if len(cells) == len(months):
                    states[row[1].strip()] = [[mo, float(v.replace(",", ""))] for mo, v in zip(months, cells) if v[0].isdigit()]
            j += 1
        if months and unit and states:
            out[crop] = {"unit": unit, "states": states}
        i = j
    return out


def prices_us() -> dict:
    day = date.today()
    for _ in range(4):
        url = NASS_REPORT.format(day)
        try:
            tables = parse_nass(fetch_text(url))
        except SourceError as exc:
            if exc.http_status not in (403, 404):
                raise
            tables = {}
        if tables:
            return {"tables": tables, "source": "USDA NASS, Agricultural Prices", "url": url}
        day = day.replace(day=1) - timedelta(days=1)
    raise SourceError("no recent price report")


_CA_PRODUCTS = {"wheat (except durum wheat) [": "wheat", "ontario wheat excluding": "wheat", "durum wheat [": "durum wheat"}


def _ca_crop(name: str) -> str | None:
    n = name.lower()
    for start, crop in _CA_PRODUCTS.items():
        if n.startswith(start):
            return crop
    if "wheat" in n or "animal feed" in n or "malt" in n:
        return None
    return crop_key(re.sub(r"\s*(\[|\().*$", "", name))


def prices_ca(region: str) -> dict:
    meta = fetch("POST", STATCAN + "getCubeMetadata", json=[{"productId": STATCAN_PRICES}])[0]["object"]
    dims = sorted(meta["dimension"], key=lambda d: d["dimensionPositionId"])
    place = next((m for m in dims[0]["member"] if m["memberNameEn"].strip() == PROVINCES.get(region)), None)
    url = "https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3210007701"
    source = "Statistics Canada, table 32-10-0077-01"
    if not place:
        return {"tables": {}, "source": source, "url": url}
    wanted = {}
    for m in dims[1]["member"]:
        if crop := _ca_crop(m["memberNameEn"] + (f" [{m['classificationCode']}]" if m.get("classificationCode") and "[" not in m["memberNameEn"] else "")):
            wanted[f"{place['memberId']}.{m['memberId']}.0.0.0.0.0.0.0.0"] = crop
    tables = {}
    for reply in fetch("POST", STATCAN + "getDataFromCubePidCoordAndLatestNPeriods",
                       json=[{"productId": STATCAN_PRICES, "coordinate": c, "latestN": 60} for c in wanted]):
        if reply.get("status") != "SUCCESS":
            continue
        points = [[p["refPer"][:7], float(p["value"])] for p in reply["object"]["vectorDataPoint"] if p["value"] is not None]
        if points:
            tables[wanted[reply["object"]["coordinate"]]] = {"unit": "C$ per tonne", "states": {PROVINCES[region]: points}}
    return {"tables": tables, "source": source, "url": url}
