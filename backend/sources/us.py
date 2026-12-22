"""Free official US sources."""
import os
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from shapely.geometry import MultiPolygon, shape

from geo import HA_PER_ACRE, albers_points, esri_polygon, hectares, km_between
from sources.base import SourceError, compact_json, fetch, fetch_text, guarded, missing, section
from sources.codes import CDL, is_crop
from sources.parcels import LAYERS

CSB = LAYERS["us-fields"]
CROPSCAPE = "https://nassgeodata.gmu.edu/axis2/services/CDLService/GetCDLStat"
CROPSCAPE_INFO = "https://www.nass.usda.gov/Research_and_Science/Cropland/SARS1a.php"
CROPSCAPE_YEAR = 2025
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


def county_of(lat: float, lon: float) -> dict | None:
    found = fetch("GET", "https://geo.fcc.gov/api/census/area", params={"lat": lat, "lon": lon, "format": "json"})
    hit = (found.get("results") or [None])[0]
    return hit and {"fips": hit["county_fips"], "name": hit["county_name"], "state": hit["state_code"]}


# --- crops -----------------------------------------------------------------------------------

def crops(farm: dict, geom) -> list[dict]:
    jobs = [("crop-fields", "Crop by field and year", CSB["source"], CSB["info"], lambda: _csb(geom)),
            ("crop-latest", f"Crop map {CROPSCAPE_YEAR}", "USDA NASS Cropland Data Layer", CROPSCAPE_INFO,
             lambda: _cropscape(geom))]
    with ThreadPoolExecutor() as pool:
        return list(pool.map(lambda j: guarded(*j), jobs))


def _csb(geom) -> dict:
    years = list(range(2017, 2025))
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
    return section("crop-fields", "Crop by field and year", CSB["source"], CSB["info"], as_of="2024 growing season",
                   note=f"{fields} USDA field(s) overlap this boundary. Crops are read from satellite images, "
                        "one crop per field per year, and can be wrong for a given field.",
                   columns=["Year", "Crop", "Acres", "Share"], rows=_history_rows(history), data={"history": history})


def _cropscape(geom) -> dict:
    title = f"Crop map {CROPSCAPE_YEAR}"
    if isinstance(geom, MultiPolygon):
        return missing("crop-latest", title, "This source accepts a single outline, and this farm has several.",
                       "USDA NASS Cropland Data Layer", CROPSCAPE_INFO)
    reply = fetch_text(CROPSCAPE, params={"year": CROPSCAPE_YEAR, "points": albers_points(geom), "format": "json"})
    link = re.search(r"<returnURL>\s*(https?://[^<\s]+)", reply)
    if not link:
        raise SourceError("CropScape returned no result file")
    rows = fetch("GET", link[1].replace("http://", "https://"))["rows"]
    acres = {CROPSCAPE_YEAR: {int(r["value"]): float(r["acreage"]) for r in rows if float(r["acreage"]) > 0}}
    history = _history(acres, "acres")
    if not history:
        return missing("crop-latest", title, "The crop map has no pixels here.", "USDA NASS Cropland Data Layer",
                       CROPSCAPE_INFO)
    return section("crop-latest", title, "USDA NASS Cropland Data Layer", CROPSCAPE_INFO,
                   as_of=f"{CROPSCAPE_YEAR} growing season",
                   note="Counted from a satellite crop map, so small amounts of stray crops are usually noise.",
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
        return [missing(id, title, "The county for this farm is not known yet.", src, QUICKSTATS_INFO)]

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
        return section(id, title, src, SDA_INFO, as_of=items[0].get("saverest"),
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
                              p.get("well_constructed_depth"), p.get("construction_date"),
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
        return [missing(id, title, "The county for this farm is not known yet.", src, USDM_INFO)]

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
