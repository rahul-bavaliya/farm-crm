"""Monthly weather for any point in both countries, from NASA POWER."""
from collections import defaultdict
from datetime import date, timedelta

from sources.base import fetch, guarded, missing, section

POWER = "https://power.larc.nasa.gov/api/temporal/daily/point"
INFO = "https://power.larc.nasa.gov/"
SRC = "NASA POWER"
YEARS = 5
GDD_BASE_C = 10


def monthly(farm: dict) -> dict:
    id, title = "weather-history", "Weather by month"

    def build():
        end = date.today() - timedelta(days=1)
        reply = fetch("GET", POWER, params={
            "parameters": "T2M_MAX,T2M_MIN,PRECTOTCORR", "community": "AG", "latitude": round(farm["lat"], 4),
            "longitude": round(farm["lon"], 4), "start": f"{end.year - YEARS}0101", "end": end.strftime("%Y%m%d"),
            "format": "JSON"})
        fill = reply["header"]["fill_value"]
        p = reply["properties"]["parameter"]
        months = defaultdict(lambda: {"days": 0, "rain": 0.0, "hi": 0.0, "lo": 0.0, "gdd": 0.0})
        last = None
        for day in sorted(p["T2M_MAX"]):
            hi, lo, rain = p["T2M_MAX"][day], p["T2M_MIN"][day], p["PRECTOTCORR"][day]
            if fill in (hi, lo, rain):
                continue
            m = months[day[:6]]
            m["days"] += 1
            m["rain"] += rain
            m["hi"] += hi
            m["lo"] += lo
            m["gdd"] += max(0.0, (hi + lo) / 2 - GDD_BASE_C)
            last = day
        if not last:
            return missing(id, title, "NASA POWER has no values here.", SRC, INFO)
        data = []
        for key, m in sorted(months.items(), reverse=True):
            y, mo = int(key[:4]), int(key[4:])
            length = ((date(y + mo // 12, mo % 12 + 1, 1)) - date(y, mo, 1)).days
            data.append({"month": f"{y}-{mo:02d}", "rain_mm": round(m["rain"], 1), "high_c": round(m["hi"] / m["days"], 1),
                         "low_c": round(m["lo"] / m["days"], 1), "gdd": round(m["gdd"]), "days": m["days"],
                         "complete": m["days"] == length})
        return section(id, title, SRC, INFO, as_of=f"{last[:4]}-{last[4:6]}-{last[6:]}",
                       note="Modelled from satellites and weather stations on a coarse grid, so a local storm can be "
                            f"missed. Growing degree days use a {GDD_BASE_C} °C base.",
                       columns=["Month", "Precipitation mm", "Average high °C", "Average low °C",
                                "Growing degree days", "Days with data"],
                       rows=[[d["month"], d["rain_mm"], d["high_c"], d["low_c"], d["gdd"], d["days"]] for d in data],
                       data={"months": data})

    return guarded(id, title, SRC, INFO, build)
