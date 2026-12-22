"""Public boundary layers. The map draws them; saving a farm re-reads the feature here, on the
server, so a stored boundary and owner always come from the source and not from the browser."""
from datetime import datetime, timezone

from fastapi import HTTPException

from sources.base import SourceError, fetch

LAYERS = {
    "us-fields": {
        "title": "US crop fields (USDA)", "country": "US", "region": None,
        "url": "https://pdi.scinet.usda.gov/hosting/rest/services/Hosted/Crop_Sequence_Boundaries_2025/FeatureServer/0",
        "id_field": "csbid", "where": "1=1", "label_field": "csbid", "min_zoom": 12,
        "source": "USDA NASS Crop Sequence Boundaries 2025", "as_of": "2025",
        "info": "https://www.nass.usda.gov/research-and-science/crop-sequence-boundaries",
        "note": "Field shapes USDA derived from satellite crop maps. They are not legal property lines and carry no owner.",
        "bounds": [-125, 24, -66, 49.5],
    },
    "mt-parcels": {
        "title": "Montana farm parcels", "country": "US", "region": "MT",
        "url": "https://gisservice.mt.gov/ArcGIS/rest/services/msdi_cadastral_map_v1/MapServer/1",
        "id_field": "PARCELID", "label_field": "PARCELID", "min_zoom": 12,
        "where": "ContinuousCropAcres>0 OR FallowAcres>0 OR GrazingAcres>0 OR WildHayAcres>0 OR IrrigatedAcres>0",
        "source": "Montana State Library and Department of Revenue cadastral", "as_of_field": "TaxYear",
        "info": "https://gisservice.mt.gov/ArcGIS/rest/services/msdi_cadastral_map_v1/MapServer/1",
        "owner": ["OwnerName"],
        "address": ["OwnerAddress1", "OwnerAddress2", "OwnerAddress3", "OwnerCity", "OwnerState", "OwnerZipCode"],
        "note": "Tax parcels with farm acreage. The owner of record may not be the person farming the land.",
        "bounds": [-116.1, 44.3, -104, 49.1],
    },
    "wi-parcels": {
        "title": "Wisconsin farm parcels", "country": "US", "region": "WI",
        "url": "https://services3.arcgis.com/n6uYoouQZW75n5WI/ArcGIS/rest/services/Wisconsin_Statewide_Parcels_DB/FeatureServer/0",
        "id_field": "STATEID", "where": "PROPCLASS LIKE '%4%'", "label_field": "PARCELID", "min_zoom": 13,
        "source": "Wisconsin Statewide Parcel Map (V12)", "as_of_field": "TAXROLLYEAR",
        "info": "https://www.sco.wisc.edu/data/parcels",
        "owner": ["OWNERNME1", "OWNERNME2"], "address": ["PSTLADRESS"],
        "note": "Tax parcels classed as agricultural. Some counties withhold owner names.",
        "bounds": [-92.9, 42.4, -86.2, 47.1],
    },
    "bc-parcels": {
        "title": "British Columbia parcels", "country": "CA", "region": "BC",
        "url": "https://geoweb-ags.bc-er.ca/arcgis/rest/services/REFERENCE/PMBC/MapServer/6",
        "id_field": "PID", "where": "PID IS NOT NULL AND OWNERTYPE='PRIVATE'", "id_is_number": True, "label_field": "PID", "min_zoom": 14,
        "source": "ParcelMap BC", "as_of_field": "MODIFIEDDATE",
        "info": "https://open.canada.ca/data/en/dataset/2f4117d9-41fc-44db-87d4-dbdb77f14086",
        "note": "All privately owned parcels, not only farms. BC does not publish owner names for free.",
        "bounds": [-139.1, 48.2, -114, 60],
    },
}


def public_layers() -> list[dict]:
    keys = ("title", "country", "region", "url", "id_field", "where", "label_field", "min_zoom", "source", "info",
            "note", "bounds")
    return [{"id": k, "has_owner": "owner" in v, **{f: v.get(f) for f in keys}} for k, v in LAYERS.items()]


def _text(props: dict, names: list[str], joiner: str) -> str | None:
    return joiner.join(str(props[n]).strip() for n in names if str(props.get(n) or "").strip()) or None


def _as_of(layer: dict, props: dict) -> str | None:
    value = props.get(layer["as_of_field"]) if "as_of_field" in layer else layer.get("as_of")
    if isinstance(value, (int, float)) and value > 1e10:
        return datetime.fromtimestamp(value / 1000, timezone.utc).date().isoformat()
    return str(value) if value not in (None, "") else None


def read_feature(layer_id: str, feature_id: str) -> dict:
    layer = LAYERS.get(layer_id)
    if not layer:
        raise HTTPException(404, "Unknown map layer")
    if layer.get("id_is_number"):
        if not feature_id.isdigit():
            raise HTTPException(422, "That is not a valid parcel number")
        wanted = feature_id
    else:
        wanted = "'" + feature_id.replace("'", "''") + "'"
    try:
        found = fetch("GET", layer["url"] + "/query", params={
            "where": f"{layer['id_field']}={wanted}", "outFields": "*", "outSR": 4326,
            "returnGeometry": "true", "f": "geojson"})["features"]
    except (SourceError, KeyError, TypeError) as exc:
        raise HTTPException(502, f"{layer['source']} could not be reached. Try again later.") from exc
    if not found or not found[0].get("geometry"):
        raise HTTPException(404, "The source no longer lists this boundary")
    props = found[0]["properties"]
    return {"layer": layer, "geometry": found[0]["geometry"], "as_of": _as_of(layer, props),
            "owner_name": _text(props, layer.get("owner", []), " & "),
            "owner_address": _text(props, layer.get("address", []), ", ")}
