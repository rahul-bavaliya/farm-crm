"""Boundary validation and measurement."""
from fastapi import HTTPException
from pyproj import Geod, Transformer
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.geometry.base import BaseGeometry

_GEOD = Geod(ellps="WGS84")
_ALBERS = Transformer.from_crs("EPSG:4326", "EPSG:5070", always_xy=True)
HA_PER_ACRE = 0.40468564224
MAX_HA = 100_000


def hectares(geom: BaseGeometry) -> float:
    return abs(_GEOD.geometry_area_perimeter(geom)[0]) / 10_000


def km_between(lat1, lon1, lat2, lon2) -> float:
    return _GEOD.inv(lon1, lat1, lon2, lat2)[2] / 1000


def parse_boundary(raw: dict) -> BaseGeometry:
    """A valid Polygon or MultiPolygon in longitude/latitude, or a 422 that says what is wrong."""
    try:
        geom = shape(raw)
    except Exception as exc:
        raise HTTPException(422, "The boundary is not valid GeoJSON") from exc
    if not isinstance(geom, (Polygon, MultiPolygon)) or geom.is_empty:
        raise HTTPException(422, "The boundary must be a polygon")
    west, south, east, north = geom.bounds
    if west < -180 or east > -50 or south < 18 or north > 84:
        raise HTTPException(422, "The boundary must be in the US or Canada, in longitude/latitude")
    if not geom.is_valid:
        raise HTTPException(422, "The boundary crosses itself")
    if hectares(geom) > MAX_HA:
        raise HTTPException(422, f"The boundary is larger than {MAX_HA:,} hectares")
    return geom


def as_geojson(geom: BaseGeometry) -> dict:
    return mapping(geom)


def esri_polygon(geom: BaseGeometry) -> dict:
    """ArcGIS wants outer rings clockwise and holes counter-clockwise."""
    from shapely.geometry.polygon import orient
    polys = geom.geoms if isinstance(geom, MultiPolygon) else [geom]
    rings = []
    for p in polys:
        p = orient(p, sign=-1.0)
        rings += [[list(c[:2]) for c in r.coords] for r in (p.exterior, *p.interiors)]
    return {"rings": rings, "spatialReference": {"wkid": 4326}}


def albers_points(poly: Polygon) -> str:
    """Outer ring as 'x,y,x,y' in US Albers metres, the form CropScape takes."""
    return ",".join(f"{v:.1f}" for lon, lat, *_ in poly.exterior.coords for v in _ALBERS.transform(lon, lat))
