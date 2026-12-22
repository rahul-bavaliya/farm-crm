import pytest
from shapely.geometry import shape

import analysis
import geo
import imports
from conftest import SQUARE
from sources import base, canada, us, weather

FARM = {"id": "x", "lat": 42.005, "lon": -93.595, "region": "IA", "county_fips": "19169", "county_name": "Story County",
        "country": "US"}
GEOM = shape(SQUARE)


def answers(monkeypatch, module, reply):
    monkeypatch.setattr(module, "fetch", lambda method, url, **kw: reply(url, kw) if callable(reply) else reply)


def test_area_matches_a_known_size():
    # 0.01 x 0.01 degrees at 42 N is about 0.829 km by 1.111 km.
    assert geo.hectares(GEOM) == pytest.approx(92.0, rel=0.01)


def test_esri_rings_are_clockwise():
    from shapely.geometry import LinearRing
    assert not LinearRing(geo.esri_polygon(GEOM)["rings"][0]).is_ccw


def test_csb_ignores_neighbours_that_only_touch(monkeypatch):
    def field(coords, code):
        return {"geometry": {"type": "Polygon", "coordinates": [coords]},
                "properties": {"csbid": "1", **{f"cdl{y}": code for y in range(2018, 2026)}}}
    next_door = [[-93.59, 42.0], [-93.58, 42.0], [-93.58, 42.01], [-93.59, 42.01], [-93.59, 42.0]]
    answers(monkeypatch, us, {"features": [field(SQUARE["coordinates"][0], 1), field(next_door, 5)]})
    s = us._csb(GEOM)
    assert {h["crop"] for h in s["data"]["history"]} == {"Corn"} and len(s["rows"]) == 8


def test_crop_inventory_reads_class_codes_from_bins(monkeypatch):
    counts = [0] * 256
    counts[0], counts[153], counts[146] = 5, 75, 25
    answers(monkeypatch, canada, {"histograms": [{"size": 256, "min": -0.5, "max": 255.5, "counts": counts}]})
    s = canada.crops(FARM, GEOM)[0]
    latest = [h for h in s["data"]["history"] if h["year"] == 2025]
    assert [(h["crop"], h["share"]) for h in latest] == [("Canola and Rapeseed", 0.75), ("Spring Wheat", 0.25)]


def test_weather_skips_missing_days_and_marks_the_month_incomplete(monkeypatch):
    days = {f"202405{d:02d}": 20.0 for d in range(1, 32)}
    rain = {**{d: 1.0 for d in days}, "20240510": -999.0}
    answers(monkeypatch, weather, {"header": {"fill_value": -999.0}, "properties": {"parameter": {
        "T2M_MAX": days, "T2M_MIN": days, "PRECTOTCORR": rain}}})
    m = weather.monthly(FARM)["data"]["months"][0]
    assert m == {"month": "2024-05", "rain_mm": 30.0, "high_c": 20.0, "low_c": 20.0, "gdd": 300, "days": 30, "complete": False}


def test_nass_withheld_values_are_dropped(monkeypatch):
    monkeypatch.setenv("NASS_API_KEY", "k")
    row = {"year": 2024, "short_desc": "CORN, GRAIN - YIELD, MEASURED IN BU / ACRE", "unit_desc": "BU / ACRE"}
    answers(monkeypatch, us, {"data": [{**row, "Value": "(D)"}, {**row, "Value": "210.5"}]})
    assert [d["value"] for d in us.yields(FARM, GEOM)[0]["data"]["yields"]] == [210.5]


def test_an_odd_answer_becomes_an_error_not_a_crash(monkeypatch):
    answers(monkeypatch, us, {"unexpected": True})
    assert us.water(FARM, GEOM)[0]["status"] == "error"


def test_drought_not_analysed_is_left_out_of_the_count():
    s = base.section("drought", "t", "s", "u", data={"basis": "point", "periods": [
        {"date": "2025-01-31", "level": 5}, {"date": "2025-02-28", "level": 2}, {"date": "2025-03-31", "level": None}]})
    assert analysis.drought_summary([s])["years"] == [{"year": 2025, "periods": 2, "moderate": 1, "severe": 1}]


def test_a_year_that_failed_is_named_and_marks_the_answer_partial(monkeypatch):
    counts = [0] * 256
    counts[146] = 9

    def reply(url, kw):
        if "/2020/" in url:
            raise base.SourceError("down")
        return {"histograms": [{"size": 256, "min": -0.5, "max": 255.5, "counts": counts}]}
    answers(monkeypatch, canada, reply)
    s = canada.crops(FARM, GEOM)[0]
    assert s["partial"] and "No answer for 2020" in s["note"]


def test_alberta_wells_are_linked_not_copied():
    s = canada.water({**FARM, "region": "AB"}, GEOM)[0]
    assert s["status"] == "not_available" and s["source_url"]


@pytest.mark.parametrize("name,key", [
    ("CORN, GRAIN", "corn"), ("Corn for grain", "corn"), ("Corn", "corn"), ("Corn, Silage", "silage corn"),
    ("Wheat, Winter", "winter wheat"), ("Winter Wheat", "winter wheat"), ("Wheat, Spring, (Excl Durum)", "spring wheat"),
    ("Wheat, Spring, Durum", "durum wheat"), ("Wheat", "wheat"), ("Canola (rapeseed)", "canola"), ("Peas, dry", "peas"),
    ("Corn, Grain, Irrigated", None), ("Pumpkins", None)])
def test_crop_names(name, key):
    assert analysis.crop_key(name) == key


def test_bushels_are_never_converted_to_mass():
    assert analysis.convert(100, "bu/ac", "kg/ha") is None
    assert analysis.convert(1, "t/ha", "kg/ha") == 1000


def test_yield_comparison_needs_same_crop_year_and_unit():
    official = base.section("area-yield", "County", "USDA", "u", data={"yields": [
        {"year": 2024, "crop": "Corn, Grain", "value": 200.0, "unit": "BU / ACRE"}]})
    rec = {"year": 2024, "crop": "Corn", "yield_value": 220.0, "yield_unit": "bu/ac"}
    out = analysis.yield_vs_area([rec, {**rec, "year": 2023}], [official])
    assert out["rows"][0]["difference"] == 0.1 and out["unmatched"] == ["2023 Corn"]
    assert analysis.yield_vs_area([{**rec, "yield_unit": "kg/ha"}], [official])["status"] == "not_available"


def test_rotation_counts_repeats_only_across_consecutive_years():
    h = [{"year": y, "crop": c, "is_crop": True, "share": 1.0} for y, c in
         [(2019, "Corn"), (2020, "Corn"), (2021, "Corn"), (2023, "Corn"), (2024, "Soybeans")]]
    out = analysis.rotation([base.section("crop-fields", "t", "s", "u", data={"history": h})])
    assert out["repeat_years"] == [2020, 2021] and out["longest_run"] == 3 and out["different_crops"] == 2


def test_import_rejects_instead_of_guessing():
    bad = "year,crop,yield,yield_unit,area,area_unit,source\n2024,Corn,200,bushels,,,x\n2024,Corn,200,bu/ac,80,,x\n2024,Corn,200,bu/ac,,,\n"
    assert [e["line"] for e in imports.parse(bad, imports.YIELD_COLUMNS, imports.yield_row)["errors"]] == [2, 3, 4]
    assert imports.parse("yr,crop\n1,2\n", imports.YIELD_COLUMNS, imports.yield_row)["rows"] == []


def test_soil_row_without_results_is_rejected():
    out = imports.parse("sampled_on,lab,ph\n2025-04-30,A&L,6.5\n2025-04-30,A&L,\n", imports.SOIL_COLUMNS, imports.soil_row)
    assert len(out["rows"]) == 1 and out["errors"][0]["line"] == 3


def test_county_comes_from_the_usda_field_and_survives_a_broken_fcc(monkeypatch):
    answers(monkeypatch, us, {"features": [{"attributes": {"statefips": "19", "cntyfips": "169", "cnty": "Story"}}]})
    assert us.county_of(42.0, -93.6) == {"fips": "19169", "name": "Story", "state": "IA"}

    asked = []

    def broken(url, kw):
        asked.append(url)
        if "fcc.gov" in url:
            raise us.SourceError("down")
        return {"features": []}
    answers(monkeypatch, us, broken)
    monkeypatch.setattr(us, "_fcc_down_until", 0.0)
    with pytest.raises(us.SourceError):
        us.county_of(42.0, -93.6)
    assert us.county_of(42.0, -93.6) is None
    assert sum("fcc.gov" in u for u in asked) == 1
