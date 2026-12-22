"""Free official US sources."""
import os
import time
from collections import defaultdict
from datetime import date, datetime, timedelta

from shapely.geometry import shape

from geo import HA_PER_ACRE, esri_polygon, hectares, km_between
from sources.base import SourceError, compact_json, fetch, guarded, missing, section
from sources.codes import CDL, is_crop
from sources.parcels import LAYERS

CSB = LAYERS["us-fields"]
SDA = "https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest"
SDA_INFO = "https://sdmdataaccess.sc.egov.usda.gov/"
QUICKSTATS = "https://quickstats.nass.usda.gov/api/api_GET/"
QUICKSTATS_INFO = "https://quickstats.nass.usda.gov/"
USGS = "https://api.waterdata.usgs.gov/ogcapi/v0/collections/monitoring-locations/items"
USGS_INFO = "https://api.waterdata.usgs.gov/docs/ogcapi"
USDM = "https://usdmdataservices.unl.edu/api/CountyStatistics/GetDroughtSeverityStatisticsByAreaPercent"
USDM_INFO = "https://droughtmonitor.unl.edu/"
NWS = "https://api.weather.gov"
WELL_KM = 8
STATES = {
    "01": "AL", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE", "11": "DC", "12": "FL", "13": "GA",
    "16": "ID", "17": "IL", "18": "IN", "19": "IA", "20": "KS", "21": "KY", "22": "LA", "23": "ME", "24": "MD", "25": "MA",
    "26": "MI", "27": "MN", "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH", "34": "NJ", "35": "NM",
    "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI", "45": "SC", "46": "SD",
    "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA", "54": "WV", "55": "WI", "56": "WY"}
_fcc_down_until = 0.0


def county_of(lat: float, lon: float) -> dict | None:
    """USDA prints the county on every crop field. The FCC lookup covers land outside those fields."""
    global _fcc_down_until
    try:
        fields = fetch("GET", CSB["url"] + "/query", params={
            "where": "1=1", "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects", "outFields": "statefips,cntyfips,cnty",
            "returnGeometry": "false", "f": "json"})["features"]
        if fields:
            a = fields[0]["attributes"]
            return {"fips": a["statefips"] + a["cntyfips"], "name": a["cnty"], "state": STATES[a["statefips"]]}
    except (SourceError, KeyError, TypeError):
        pass
    if time.monotonic() < _fcc_down_until:
        return None
    try:
        return _fcc_county(lat, lon)
    except SourceError:
        _fcc_down_until = time.monotonic() + 300  # It fails slowly, so do not make every page wait for it.
        raise


def _fcc_county(lat: float, lon: float) -> dict | None:
    found = fetch("GET", "https://geo.fcc.gov/api/census/area", params={"lat": lat, "lon": lon, "format": "json"})
    hit = (found.get("results") or [None])[0]
    return hit and {"fips": hit["county_fips"], "name": hit["county_name"], "state": hit["state_code"]}


# --- crops -----------------------------------------------------------------------------------

def crops(farm: dict, geom) -> list[dict]:
    return [guarded("crop-fields", "Crop by field and year", CSB["source"], CSB["info"], lambda: _csb(geom))]


def _csb(geom) -> dict:
    years = list(range(2018, 2026))
    found = fetch("POST", CSB["url"] + "/query", data={
        "where": "1=1", "geometry": compact_json(esri_polygon(geom)), "geometryType": "esriGeometryPolygon", "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects", "outSR": 4326, "returnGeometry": "true", "f": "geojson",
        "outFields": "csbid,csbacres," + ",".join(f"cdl{y}" for y in years)})
    if found.get("exceededTransferLimit") or (found.get("properties") or {}).get("exceededTransferLimit"):
        raise SourceError("more fields than one answer can hold")
    acres: dict[int, dict[int, float]] = {y: defaultdict(float) for y in years}
    fields = 0
    for f in found["features"]:
        part = shape(f["geometry"]).buffer(0).intersection(geom)
        size = hectares(part) / HA_PER_ACRE if not part.is_empty else 0
        # Neighbouring fields that only share an edge overlap by a sliver; leave those out.
        if size < 0.5:
            continue
        fields += 1
        for y in years:
            code = f["properties"].get(f"cdl{y}")
            if code:
                acres[y][int(code)] += size
    history = _history(acres, "acres")
    if not history:
        return missing("crop-fields", "Crop by field and year", "USDA lists no crop field inside this boundary.",
                       CSB["source"], CSB["info"])
    return section("crop-fields", "Crop by field and year", CSB["source"], CSB["info"], as_of="2025 growing season",
                   note=f"{fields} USDA field(s) overlap this boundary. Crops are read from satellite images, "
                        "one crop per field per year, and can be wrong for a given field.",
                   columns=["Year", "Crop", "Acres", "Share"], rows=_history_rows(history), data={"history": history})


def _history(by_year: dict, unit: str) -> list[dict]:
    out = []
    for y, codes in sorted(by_year.items(), reverse=True):
        total = sum(codes.values())
        for code, amount in sorted(codes.items(), key=lambda kv: -kv[1]):
            out.append({"year": y, "crop": CDL.get(code, f"Class {code}"), "is_crop": is_crop("US", code),
                        unit: round(amount, 1), "share": round(amount / total, 4)})
    return out


def _history_rows(history: list[dict]) -> list[list]:
    return [[h["year"], h["crop"], h["acres"], f"{h['share']:.0%}"] for h in history]



# --- official yields ---------------------------------------------------------------------------

def yields(farm: dict, geom) -> list[dict]:
    id, title, src = "area-yield", "County average yields", "USDA NASS Quick Stats"
    key = os.environ.get("NASS_API_KEY")
    if not key:
        return [missing(id, title, "Free, but needs a USDA key. An admin can add one as NASS_API_KEY.", src,
                        "https://quickstats.nass.usda.gov/api", "setup")]
    if not farm["county_fips"]:
        return [missing(id, title, "The county lookup could not be reached. Try again later.", src, QUICKSTATS_INFO, "error")]

    def build():
        try:
            found = fetch("GET", QUICKSTATS, params={
                "key": key, "source_desc": "SURVEY", "statisticcat_desc": "YIELD", "agg_level_desc": "COUNTY",
                "state_fips_code": farm["county_fips"][:2], "county_code": farm["county_fips"][2:],
                "domain_desc": "TOTAL", "year__GE": date.today().year - 15, "format": "JSON"})["data"]
        except SourceError as exc:
            if exc.http_status in (401, 403):
                return missing(id, title, "USDA refused the key in NASS_API_KEY. An admin needs to check it.", src,
                               QUICKSTATS_INFO, "setup")
            if exc.http_status != 400:  # Quick Stats answers "no data" with HTTP 400
                raise
            found = []
        data = []
        for r in found:
            try:
                value = float(r["Value"].replace(",", ""))
            except ValueError:
                continue  # "(D)" and similar: withheld by USDA
            data.append({"year": int(r["year"]), "crop": r["short_desc"].split(" - YIELD")[0].title(),
                         "value": value, "unit": r["unit_desc"], "published": r.get("load_time")})
        if not data:
            return missing(id, title, "USDA publishes no yields for this county.", src, QUICKSTATS_INFO)
        data.sort(key=lambda d: (-d["year"], d["crop"]))
        return section(id, title, src, QUICKSTATS_INFO, as_of=str(data[0]["year"]),
                       note=f"Averages for {farm['county_name'] or 'the county'}. This is not this farm's own yield.",
                       columns=["Year", "Crop", "Average yield", "Unit"],
                       rows=[[d["year"], d["crop"], d["value"], d["unit"]] for d in data], data={"yields": data})

    return [guarded(id, title, src, QUICKSTATS_INFO, build)]


def _us_date(text: str | None) -> str | None:
    """'9/8/2026 7:01:27 PM' to '2026-09-08'."""
    return datetime.strptime(text.split()[0], "%m/%d/%Y").date().isoformat() if text else None


def _well_date(text: str | None) -> str | None:
    """USGS writes 19470101, 194701 or 1947, depending on what is known."""
    return "-".join(p for p in (text[:4], text[4:6], text[6:8]) if p) if text else None


# --- soil ----------------------------------------------------------------------------------------

def soil(farm: dict, geom) -> list[dict]:
    id, title, src = "soil-survey", "Soil survey", "USDA NRCS SSURGO"

    def build():
        wkt = geom.simplify(0.00005).wkt
        query = (
            "SELECT mu.musym, mu.muname, mu.farmlndcl, c.compname, c.comppct_r, c.slope_r, c.drainagecl, "
            "h.sandtotal_r, h.silttotal_r, h.claytotal_r, h.om_r, h.ph1to1h2o_r, h.awc_r, h.hzdepb_r, sa.saverest "
            "FROM mapunit mu JOIN legend l ON l.lkey=mu.lkey JOIN sacatalog sa ON sa.areasymbol=l.areasymbol "
            "JOIN component c ON c.mukey=mu.mukey AND c.majcompflag='Yes' "
            "LEFT JOIN chorizon h ON h.cokey=c.cokey AND h.hzdept_r=0 "
            f"WHERE mu.mukey IN (SELECT mukey FROM SDA_Get_Mukey_from_intersection_with_WktWgs84('{wkt}')) "
            "ORDER BY mu.musym, c.comppct_r DESC")
        table = fetch("POST", SDA, data={"query": query, "format": "JSON+COLUMNNAME"}).get("Table")
        if not table or len(table) < 2:
            return missing(id, title, "The soil survey has no map unit here.", src, SDA_INFO)
        items = [dict(zip(table[0], r)) for r in table[1:]]
        return section(id, title, src, SDA_INFO, as_of=_us_date(items[0].get("saverest")),
                       note="Every survey map unit that touches the boundary, with its main soils. Values are the "
                            "survey's representative values for the top layer, not a test of this field.",
                       columns=["Map unit", "Soil", "% of unit", "Farmland class", "Drainage", "Slope %", "Sand %",
                                "Silt %", "Clay %", "Organic matter %", "pH", "Water capacity"],
                       rows=[[f"{i['musym']} {i['muname']}", i["compname"], i["comppct_r"], i["farmlndcl"],
                              i["drainagecl"], i["slope_r"], i["sandtotal_r"], i["silttotal_r"], i["claytotal_r"],
                              i["om_r"], i["ph1to1h2o_r"], i["awc_r"]] for i in items])

    return [guarded(id, title, src, SDA_INFO, build)]


# --- weather ---------------------------------------------------------------------------------------

def local_weather(farm: dict) -> dict:
    id, title, src, url = "forecast", "Forecast", "US National Weather Service", "https://www.weather.gov/"

    def build():
        point = fetch("GET", f"{NWS}/points/{farm['lat']:.4f},{farm['lon']:.4f}")["properties"]
        props = fetch("GET", point["forecast"])["properties"]
        return section(id, title, src, url, as_of=props.get("updateTime") or props.get("generatedAt"),
                       columns=["Period", "Temperature", "Wind", "Forecast"],
                       rows=[[p["name"], f"{p['temperature']} °{p['temperatureUnit']}",
                              f"{p['windSpeed']} {p['windDirection']}", p["shortForecast"]] for p in props["periods"]])

    return guarded(id, title, src, url, build)


# --- water and drought ---------------------------------------------------------------------------

def water(farm: dict, geom) -> list[dict]:
    id, title, src = "wells", "Groundwater wells nearby", "USGS Water Data"

    def build():
        dlat = WELL_KM / 111
        dlon = dlat * 1.6
        found = fetch("GET", USGS, params={
            "f": "json", "limit": 500, "site_type_code": "GW",
            "bbox": f"{farm['lon'] - dlon:.5f},{farm['lat'] - dlat:.5f},{farm['lon'] + dlon:.5f},{farm['lat'] + dlat:.5f}"
        })["features"]
        wells = []
        for f in found:
            lon, lat = f["geometry"]["coordinates"][:2]
            km = km_between(farm["lat"], farm["lon"], lat, lon)
            if km <= WELL_KM:
                p = f["properties"]
                wells.append([p.get("monitoring_location_number"), p.get("monitoring_location_name"), round(km, 1),
                              p.get("well_constructed_depth"), _well_date(p.get("construction_date")),
                              p.get("national_aquifer_code")])
        if not wells:
            return missing(id, title, f"USGS lists no well within {WELL_KM} km.", src, USGS_INFO)
        wells.sort(key=lambda w: w[2])
        return section(id, title, src, USGS_INFO,
                       note=f"Wells USGS has on file within {WELL_KM} km of the farm's centre. Most private wells are "
                            "recorded by the state instead and are not in this list.",
                       columns=["USGS number", "Name", "Distance (km)", "Depth (ft)", "Built", "Aquifer code"],
                       rows=wells[:50])

    return [guarded(id, title, src, USGS_INFO, build)]


def drought(farm: dict, geom) -> list[dict]:
    id, title, src = "drought", "Drought history", "US Drought Monitor"
    if not farm["county_fips"]:
        return [missing(id, title, "The county lookup could not be reached. Try again later.", src, USDM_INFO, "error")]

    def build():
        end = date.today()
        start = end - timedelta(days=5 * 365)
        found = fetch("GET", USDM, headers={"Accept": "application/json"}, params={
            "aoi": farm["county_fips"], "startdate": f"{start.month}/{start.day}/{start.year}",
            "enddate": f"{end.month}/{end.day}/{end.year}", "statisticsType": 1})
        weeks = []
        for r in found:
            r = {k.lower(): v for k, v in r.items()}
            weeks.append({"date": str(r["mapdate"])[:10], **{f"d{i}": float(r[f"d{i}"]) for i in range(5)}})
        if not weeks:
            return missing(id, title, "The Drought Monitor has no weeks for this county.", src, USDM_INFO)
        weeks.sort(key=lambda w: w["date"], reverse=True)
        return section(id, title, src, USDM_INFO, as_of=weeks[0]["date"],
                       note=f"Percent of {farm['county_name'] or 'the county'} at each level or worse. The map is "
                            "drawn for regions, so it cannot say how dry this one farm was.",
                       columns=["Week", "D0 dry", "D1 moderate", "D2 severe", "D3 extreme", "D4 exceptional"],
                       rows=[[w["date"], *(f"{w[f'd{i}']:.0f}%" for i in range(5))] for w in weeks[:52]],
                       data={"basis": "county", "periods": weeks})

    return [guarded(id, title, src, USDM_INFO, build)]
