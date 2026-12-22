from datetime import date, timedelta

import pytest

import planning
from cropdata import PLANTING_DATES, STAGES
from sources import markets

TODAY = date(2026, 12, 22)
FARM = {"country": "CA", "region": "SK"}


def climate(summer=20.0, frost=True):
    """Eleven years that repeat exactly: warm from 1 May to 30 September, below zero otherwise."""
    start, end = date(2016, 1, 1), date(2026, 12, 20)
    hi, lo, soil = [], [], []
    for i in range((end - start).days + 1):
        d = start + timedelta(days=i)
        warm = 5 <= d.month <= 9
        hi.append(round(10 * (summer + 5 if warm else -5 if frost else 12)))
        lo.append(round(10 * (summer - 5 if warm else -15 if frost else 8)))
        soil.append(120 if warm else -20)
    return {"start": start.isoformat(), "hi": hi, "lo": lo, "soil": soil}


def test_heat_is_counted_the_way_each_source_counts_it():
    assert planning.heat(STAGES["canola"], 20, 10) == 15
    assert planning.heat(STAGES["canola"], -2, -10) == 0
    assert planning.heat(STAGES["corn"], 40, 22.2222) == pytest.approx((86 + 72) / 2 - 50, abs=0.01)  # Kansas State example 3


def test_seasons_come_from_real_days():
    c = planning.Climate(climate())
    assert (c.last_spring_frost(2020), c.first_fall_frost(2020)) == (date(2020, 4, 30), date(2020, 10, 1))
    assert c.warm_from(2020, 5) == date(2020, 5, 4)  # the first week that averages 5 °C or more
    assert c.years == list(range(2016, 2026))
    crop = planning.one_crop(c, FARM, "canola", 2027, TODAY)
    assert crop["season"] == {"ok": 10, "years": 10}
    # 1,557 degree days at 20 a day takes 78 days, counting back from 30 September.
    assert crop["seed_by"] == "2027-07-15"
    assert planning.one_crop(planning.Climate(climate(summer=8)), FARM, "canola", 2027, TODAY)["season"]["ok"] == 0


def test_plan_gives_reasons_and_never_scores_what_it_cannot_check():
    crops = [{"status": "ok", "data": {"history": [
        {"year": 2025, "crop": "Canola and Rapeseed", "share": 0.9, "is_crop": True},
        {"year": 2024, "crop": "Lentils", "share": 1, "is_crop": True}]}}]
    near = {"shares": {"Lentils": 0.3, "Canola and Rapeseed": 0.4, "Soybeans": 0.1}, "source": "s", "url": "u", "as_of": "2025"}
    found = {c["crop"]: c for c in planning.plan(climate(), FARM, near, crops, TODAY)["crops"]}
    assert found["lentils"]["verdict"] == "good"
    assert found["canola"]["verdict"] == "check" and "already the main crop" in found["canola"]["reasons"][2]["text"]
    assert found["soybeans"]["season"] is None and found["soybeans"]["verdict"] == "check"
    assert "corn" not in found  # nobody nearby grows it


def test_usda_windows_cross_the_new_year_in_order():
    w = planning.usda_window("US", "KS", "winter wheat", 2027)
    assert w["plant"][0] < w["plant"][1] < "2027-01-01" < w["harvest"][0] < w["harvest"][1]
    for crop, states in PLANTING_DATES.items():
        for state in states:
            w = planning.usda_window("US", state, crop, 2027)
            # Only the "most active" dates are shown. USDA's Kansas fall barley row starts harvest after them.
            days = [w["plant_full"][0], *w["plant"], *w["harvest"], w["harvest_full"][1]]
            assert days == sorted(days), (crop, state, days)


def test_next_fall_is_planned_once_this_fall_is_over():
    c = planning.Climate(climate())
    farm = {"country": "US", "region": "KS"}
    assert planning.one_crop(c, farm, "winter wheat", 2027, TODAY)["seed"]["from"].startswith("2027")


def test_lifecycle_uses_real_weather_then_the_usual_weather():
    past = planning.lifecycle(climate(), FARM, "canola", date(2026, 5, 10), TODAY)
    assert all(s["reached"] for s in past["stages"])
    assert past["stages"][0]["from"] == "2026-05-17"  # 152 degree days at 20 a day
    ahead = planning.lifecycle(climate(), FARM, "canola", date(2027, 5, 10), TODAY)
    assert not any(s["reached"] for s in ahead["stages"])
    assert ahead["stages"][0]["from"] == "2027-05-17"
    dates = [s["from"] for s in ahead["stages"]]
    assert dates == sorted(dates)
    assert planning.lifecycle(climate(), FARM, "soybeans", None, TODAY)["status"] == "not_available"


REPORT = """Prices Received for Corn - States and United States: October 2026 with Comparisons............................ 13

Prices Received for Corn - States and United States: October 2026
with Comparisons
--------------------------------------------------------------------------------
        State       :   October 2025    :  September 2026   :   October 2026    
--------------------------------------------------------------------------------
                    :                    dollars per bushel                     
Iowa ...............:       3.91                (D)                 4.49        
                    :                                                           
United States ......:       3.93                4.81                4.47        
--------------------------------------------------------------------------------
"""


def test_nass_report_skips_withheld_prices():
    corn = markets.parse_nass(REPORT)["corn"]
    assert corn["unit"] == "US$ per bushel"
    assert corn["states"]["Iowa"] == [["2025-10", 3.91], ["2026-10", 4.49]]
    assert len(corn["states"]["United States"]) == 3


def test_statcan_wheat_classes_stay_apart():
    names = ["Wheat (except durum wheat) [1121111]", "Durum wheat [112111211]", "Barley for animal feed [115114111]",
             "Canola (including rapeseed) [113111]", "Dry peas [114314]", "Hogs [111121]"]
    assert [markets._ca_crop(n) for n in names] == ["wheat", "durum wheat", None, "canola", "peas", None]


def test_a_crop_that_ran_out_of_heat_does_not_grow_on_next_year():
    late = planning.lifecycle(climate(), FARM, "canola", date(2026, 8, 20), TODAY)
    assert late["stages"][0]["reached"] and not late["stages"][-1]["reached"]
    assert late["stages"][-1]["from"] is None
