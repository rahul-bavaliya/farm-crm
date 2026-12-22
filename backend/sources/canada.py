"""Free official Canadian sources."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from shapely.geometry import shape

from geo import esri_polygon, hectares, km_between
from sources.base import SourceError, compact_json, fetch, guarded, missing, section
from sources.codes import ACI, is_crop
from sources.us import WELL_KM

ACI_URL = "https://www.agr.gc.ca/imagery-images/rest/services/annual_crop_inventory/{year}/ImageServer"
ACI_INFO = "https://open.canada.ca/data/en/dataset/ba2645d5-4458-414d-b196-6303ac06c1c9"
ACI_YEARS = range(2011, 2026)
STATCAN = "https://www150.statcan.gc.ca/t1/wds/rest/"
STATCAN_TABLE = 32100359
STATCAN_INFO = "https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3210035901"
SLC = "https://services.arcgis.com/lGOekm0RsNxYnT3j/ArcGIS/rest/services/Soil_landscapes_of_Canada/FeatureServer/0"
SLC_INFO = "https://open.canada.ca/data/en/dataset/410457b9-ab46-4e5f-9e0b-242d6ea465fb"
CDM = "https://www.agr.gc.ca/imagery-images/rest/services/canadian_drought_monitor/ImageServer"
CDM_INFO = "https://agriculture.canada.ca/en/agricultural-production/weather/canadian-drought-monitor"
ECCC = "https://api.weather.gc.ca/collections/climate-daily/items"
ECCC_INFO = "https://climate.weather.gc.ca/"

PROVINCES = {"AB": "Alberta", "BC": "British Columbia", "MB": "Manitoba", "NB": "New Brunswick",
             "NL": "Newfoundland and Labrador", "NS": "Nova Scotia", "ON": "Ontario", "PE": "Prince Edward Island",
             "QC": "Quebec", "SK": "Saskatchewan", "NT": "Northwest Territories", "NU": "Nunavut", "YT": "Yukon"}

WELLS = {
    "SK": {"url": "https://gis.wsask.ca/arcgiswa/rest/services/Public/Water_Wells/MapServer/4",
           "source": "Saskatchewan Water Security Agency wells", "info": "https://gis.wsask.ca/",
           "fields": {"cWWDRId": "Record", "dCompleted": "Completed", "cwateruse": "Use",
                      "nBoreHoleDepthInFeet": "Depth (ft)", "nWaterLevel": "Water level",
                      "cLandLocationDisplay": "Land location"}},
}


# --- crops ------------------------------------------------------------------------------------------

def crops(farm: dict, geom) -> list[dict]:
    id, title, src = "crop-fields", "Crop by year", "AAFC Annual Crop Inventory"
    polygon = compact_json(esri_polygon(geom))

    def one_year(year: int) -> dict[int, float] | None:
        try:
            found = fetch("POST", ACI_URL.format(year=year) + "/computeHistograms", data={
                "geometry": polygon, "geometryType": "esriGeometryPolygon", "f": "json"})["histograms"]
        except SourceError:
            return None
        if not found:
            return {}
        h = found[0]
        step = (h["max"] - h["min"]) / h["size"]
        # Each bin holds one class; its centre is the class code. 0 is the raster's empty value.
        codes = {round(h["min"] + step * (i + 0.5)): n for i, n in enumerate(h["counts"]) if n}
        codes.pop(0, None)
        return codes

    def build():
        with ThreadPoolExecutor(3) as pool:
            years = dict(zip(ACI_YEARS, pool.map(one_year, ACI_YEARS)))
        failed = [y for y, c in years.items() if c is None]
        if len(failed) == len(years):
            raise SourceError("no year of the crop inventory answered")
        history = []
        for y, codes in sorted(years.items(), reverse=True):
            total = sum((codes or {}).values())
            for code, n in sorted((codes or {}).items(), key=lambda kv: -kv[1]):
                history.append({"year": y, "crop": ACI.get(code, f"Class {code}"), "is_crop": is_crop("CA", code),
                                "share": round(n / total, 4)})
        if not history:
            return missing(id, title, "The crop inventory does not cover this location.", src, ACI_INFO)
        note = ("Share of the farm's area in each class, from a 30 m satellite crop map. It can be wrong for a given "
                "field, and small shares are usually noise.")
        if failed:
            note += " No answer for " + ", ".join(map(str, failed)) + "."
        return section(id, title, src, ACI_INFO, as_of=f"{history[0]['year']} growing season", note=note,
                       columns=["Year", "Crop", "Share"],
                       rows=[[h["year"], h["crop"], f"{h['share']:.0%}"] for h in history], data={"history": history},
                       partial=bool(failed))

    return [guarded(id, title, src, ACI_INFO, build)]


# --- official yields -----------------------------------------------------------------------------------

def yields(farm: dict, geom) -> list[dict]:
    id, title, src = "area-yield", "Provincial average yields", "Statistics Canada, table 32-10-0359-01"

    def build():
        meta = fetch("POST", STATCAN + "getCubeMetadata", json=[{"productId": STATCAN_TABLE}])[0]["object"]
        dims = sorted(meta["dimension"], key=lambda d: d["dimensionPositionId"])

        def find(word):
            return next(i for i, d in enumerate(dims) if word in d["dimensionNameEn"].lower())
        geo_i, measure_i, crop_i = find("geograph"), find("disposition"), find("crop")
        province = next((m for m in dims[geo_i]["member"]
                         if m["memberNameEn"].strip() == PROVINCES.get(farm["region"])), None)
        measures = [m for m in dims[measure_i]["member"] if "average yield" in m["memberNameEn"].lower()]
        if not province or not measures:
            return missing(id, title, "The table has no yields for this province.", src, STATCAN_INFO)
        wanted, labels = [], {}
        for measure in measures:
            for crop in dims[crop_i]["member"]:
                parts = ["0"] * 10
                parts[geo_i], parts[measure_i], parts[crop_i] = (
                    str(province["memberId"]), str(measure["memberId"]), str(crop["memberId"]))
                coordinate = ".".join(parts)
                unit = measure["memberNameEn"].split("(")[-1].rstrip(") ")
                labels[coordinate] = (crop["memberNameEn"], unit)
                wanted.append({"productId": STATCAN_TABLE, "coordinate": coordinate, "latestN": 15})
        data = []
        for i in range(0, len(wanted), 100):
            for reply in fetch("POST", STATCAN + "getDataFromCubePidCoordAndLatestNPeriods", json=wanted[i:i + 100]):
                if reply.get("status") != "SUCCESS":
                    continue  # that crop is not published for that province
                crop, unit = labels[reply["object"]["coordinate"]]
                for p in reply["object"]["vectorDataPoint"]:
                    if p["value"] is not None:
                        data.append({"year": int(p["refPer"][:4]), "crop": crop, "unit": unit,
                                     "value": float(p["value"]) * 10 ** p.get("scalarFactorCode", 0),
                                     "published": p.get("releaseTime")})
        if not data:
            return missing(id, title, "The table has no yields for this province.", src, STATCAN_INFO)
        data.sort(key=lambda d: (-d["year"], d["crop"], d["unit"]))
        return section(id, title, src, STATCAN_INFO, as_of=str(data[0]["year"]),
                       note=f"Averages for all of {province['memberNameEn']}. This is not this farm's own yield.",
                       columns=["Year", "Crop", "Average yield", "Unit"],
                       rows=[[d["year"], d["crop"], d["value"], d["unit"]] for d in data], data={"yields": data})

    return [guarded(id, title, src, STATCAN_INFO, build)]


# --- soil -------------------------------------------------------------------------------------------------

def soil(farm: dict, geom) -> list[dict]:
    id, title, src = "soil-survey", "Soil landscape", "Soil Landscapes of Canada (AAFC)"

    def build():
        meta = fetch("GET", SLC, params={"f": "json"})
        names = {f["name"]: {str(v["code"]): v["name"] for v in ((f.get("domain") or {}).get("codedValues") or [])}
                 for f in meta["fields"]}
        found = fetch("POST", SLC + "/query", data={
            "where": "1=1", "geometry": compact_json(esri_polygon(geom)), "geometryType": "esriGeometryPolygon",
            "inSR": 4326, "outSR": 4326, "spatialRel": "esriSpatialRelIntersects", "returnGeometry": "true",
            "outFields": "*", "f": "geojson"})["features"]
        shares: dict[tuple, float] = defaultdict(float)
        for f in found:
            p = f["properties"]

            def read(key):
                code = p.get(key)
                return names.get(key, {}).get(str(code), code)
            shares[(read("SOIL_ORDER_CODE"), read("SOIL_GREAT_GROUP_CODE"), read("DRAINAGE_CODE"),
                    read("KIND_MATERIAL_CODE"), read("LOCAL_SURFACE_FORM_CODE"), p.get("SLC_V31_22_ID"))
                   ] += hectares(shape(f["geometry"]).buffer(0).intersection(geom))
        total = sum(shares.values())
        if not total:
            return missing(id, title, "The national soil map has no unit here.", src, SLC_INFO)
        return section(id, title, src, SLC_INFO, as_of="Version 3.1 / 2.2",
                       note="A 1:1,000,000 national map. It describes the wider landscape, not this field. Only a "
                            "soil test can do that. Codes are shown where the source gives no description.",
                       columns=["Soil order", "Great group", "Drainage", "Material", "Surface form", "Map unit",
                                "Share"],
                       rows=[[*k, f"{ha / total:.0%}"] for k, ha in sorted(shares.items(), key=lambda kv: -kv[1])])

    return [guarded(id, title, src, SLC_INFO, build)]


# --- weather -----------------------------------------------------------------------------------------------

def local_weather(farm: dict) -> dict:
    id, title, src = "station", "Nearest weather station", "Environment and Climate Change Canada"

    def build():
        start = date.today() - timedelta(days=30)
        found = fetch("GET", ECCC, params={
            "f": "json", "limit": 3000, "datetime": f"{start}/..",
            "bbox": f"{farm['lon'] - 1:.4f},{farm['lat'] - .6:.4f},{farm['lon'] + 1:.4f},{farm['lat'] + .6:.4f}",
        })["features"]
        stations = defaultdict(list)
        for f in found:
            p = f["properties"]
            if f.get("geometry") and any(p.get(k) is not None for k in ("MEAN_TEMPERATURE", "TOTAL_PRECIPITATION")):
                stations[(p["STATION_NAME"], *f["geometry"]["coordinates"][:2])].append(p)
        if not stations:
            return missing(id, title, "No station within about 65 km reported in the last 30 days.", src, ECCC_INFO)
        (name, lon, lat), days = min(
            stations.items(), key=lambda s: km_between(farm["lat"], farm["lon"], s[0][2], s[0][1]))
        days.sort(key=lambda p: p["LOCAL_DATE"], reverse=True)
        km = km_between(farm["lat"], farm["lon"], lat, lon)
        return section(id, title, src, ECCC_INFO, as_of=days[0]["LOCAL_DATE"][:10],
                       note=f"{name.title()}, {km:.0f} km from the farm. Rain can differ a lot over that distance.",
                       columns=["Day", "Low °C", "High °C", "Mean °C", "Precipitation mm"],
                       rows=[[p["LOCAL_DATE"][:10], p.get("MIN_TEMPERATURE"), p.get("MAX_TEMPERATURE"),
                              p.get("MEAN_TEMPERATURE"), p.get("TOTAL_PRECIPITATION")] for p in days])

    return guarded(id, title, src, ECCC_INFO, build)


# --- water and drought ----------------------------------------------------------------------------------

def water(farm: dict, geom) -> list[dict]:
    id, title = "wells", "Water wells nearby"
    if farm["region"] == "BC":
        # The province's ArcGIS well layer answers, but with no wells at all, so an empty answer means nothing.
        return [missing(id, title, "BC's free map service for wells is empty at the moment. Look wells up on the "
                        "province's own site.", "BC GWELLS", "https://apps.nrs.gov.bc.ca/gwells/")]
    if farm["region"] == "AB":
        return [missing(id, title, "Alberta does not allow its well records to be redistributed without written "
                        "permission. Look them up on the province's own site.", "Alberta Water Wells",
                        "https://www.alberta.ca/alberta-water-well-information-database-overview")]
    cfg = WELLS.get(farm["region"])
    if not cfg:
        return [missing(id, title, "This app has no free well-record service for this province yet.")]

    def build():
        found = fetch("GET", cfg["url"] + "/query", params={
            "where": "1=1", "geometry": f"{farm['lon']},{farm['lat']}", "geometryType": "esriGeometryPoint",
            "inSR": 4326, "outSR": 4326, "distance": WELL_KM * 1000, "units": "esriSRUnit_Meter",
            "spatialRel": "esriSpatialRelIntersects", "outFields": ",".join(cfg["fields"]),
            "returnGeometry": "true", "f": "geojson"})["features"]
        wells = []
        for f in found:
            if f.get("geometry"):
                lon, lat = f["geometry"]["coordinates"][:2]
                wells.append([round(km_between(farm["lat"], farm["lon"], lat, lon), 1),
                              *(f["properties"].get(k) for k in cfg["fields"])])
        if not wells:
            return missing(id, title, f"No recorded well within {WELL_KM} km.", cfg["source"], cfg["info"])
        wells.sort(key=lambda w: w[0])
        return section(id, title, cfg["source"], cfg["info"],
                       note=f"Recorded wells within {WELL_KM} km of the farm's centre, nearest first. Older wells may "
                            "be missing or placed only roughly, and a 0 may mean the value was not recorded.",
                       columns=["Distance (km)", *cfg["fields"].values()], rows=wells[:50])

    return [guarded(id, title, cfg["source"], cfg["info"], build)]


def drought(farm: dict, geom) -> list[dict]:
    id, title, src = "drought", "Drought history", "Canadian Drought Monitor (AAFC)"

    def build():
        found = fetch("GET", CDM + "/query", params={
            "where": "Category=1", "outFields": "OBJECTID,dateEnd", "orderByFields": "dateEnd DESC",
            "resultRecordCount": 60, "returnGeometry": "false", "f": "json"})["features"]
        months = [f["attributes"] for f in found if f["attributes"].get("dateEnd")]

        def level(m) -> dict | None:
            got = fetch("GET", CDM + "/identify", params={
                "geometry": compact_json({"x": farm["lon"], "y": farm["lat"], "spatialReference": {"wkid": 4326}}),
                "geometryType": "esriGeometryPoint", "returnGeometry": "false", "returnCatalogItems": "false",
                "mosaicRule": compact_json({"mosaicMethod": "esriMosaicLockRaster", "lockRasterIds": [m["OBJECTID"]]}),
                "f": "json"})["value"]
            when = datetime.fromtimestamp(m["dateEnd"] / 1000, timezone.utc).date().isoformat()
            # 0 to 4 are D0 to D4 and 5 is "Drought not analyzed". -1 and NoData both mean no class was drawn.
            return {"date": when, "level": int(got) if got in ("0", "1", "2", "3", "4", "5") else None}
        if not months:
            return missing(id, title, "The Drought Monitor returned no months.", src, CDM_INFO)
        with ThreadPoolExecutor(3) as pool:
            periods = list(pool.map(level, months))
        return section(id, title, src, CDM_INFO, as_of=periods[0]["date"],
                       note="The map class at the farm's centre each month. The map uses 5 km squares.",
                       columns=["Month", "Class"],
                       rows=[[p["date"][:7], "None drawn" if p["level"] is None else "Not analyzed" if p["level"] == 5 else f"D{p['level']}"]
                             for p in periods],
                       data={"basis": "point", "periods": periods})

    return [guarded(id, title, src, CDM_INFO, build)]
