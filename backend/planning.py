"""What could grow on a field and when. It combines the last ten years of daily weather there with published
crop needs, what neighbours grow and what this field grew. Every answer carries its reasons and sources."""
import math
from datetime import date, timedelta
from statistics import median

from analysis import crop_key
from cropdata import MIN_SOIL_C, PLANTING_DATES, STAGES, USDA_DATES

YEARS = 10
FROST_C = 0
WARM_DAYS = 7
NEARBY_KM = 8
FALL_PLANTED = {"winter wheat", "fall barley", "fall oats"}


def season_year(today: date) -> int:
    """From August on, the next spring is the one still to plan."""
    return today.year + (today.month >= 8)


def heat(crop: dict, hi: float, lo: float) -> float:
    """Growing degree days for one day, counted the way that crop's source counts them."""
    if crop["unit"] == "F":
        hi, lo = hi * 9 / 5 + 32, lo * 9 / 5 + 32
    low, high = crop["low"], crop["high"]
    if high is not None:
        hi, lo = min(max(hi, low), high), min(max(lo, low), high)
    return max(0.0, (hi + lo) / 2 - low)


class Climate:
    """Daily highs, lows and top-layer soil temperature (°C), starting on 1 January of the first year."""

    def __init__(self, data: dict):
        self.start = date.fromisoformat(data["start"])
        self.hi, self.lo, self.soil = ([None if v is None else v / 10 for v in data[k]] for k in ("hi", "lo", "soil"))
        self.last = self.start + timedelta(days=len(self.hi) - 1)
        self.years = [y for y in range(self.start.year, self.last.year + 1) if date(y, 12, 31) <= self.last][-YEARS:]

    def at(self, series: list, day: date):
        i = (day - self.start).days
        return series[i] if 0 <= i < len(series) else None

    def days(self, first: date, last: date):
        while first <= last:
            yield first
            first += timedelta(days=1)

    def last_spring_frost(self, y: int) -> date | None:
        cold = [d for d in self.days(date(y, 1, 1), date(y, 6, 30)) if (t := self.at(self.lo, d)) is not None and t <= FROST_C]
        return cold[-1] if cold else None

    def first_fall_frost(self, y: int) -> date | None:
        return next((d for d in self.days(date(y, 7, 1), date(y, 12, 31))
                     if (t := self.at(self.lo, d)) is not None and t <= FROST_C), None)

    def warm_from(self, y: int, minimum: float) -> date | None:
        """First day the soil has averaged at least `minimum` over a week."""
        week = []
        for d in self.days(date(y, 1, 1), date(y, 8, 31)):
            t = self.at(self.soil, d)
            week = [*week, t][-WARM_DAYS:]
            if len(week) == WARM_DAYS and None not in week and sum(week) / WARM_DAYS >= minimum:
                return d
        return None

    def reach(self, crop: dict, seeded: date, targets: list[float], stop: date | None = None) -> list[date | None]:
        total, out, day = 0.0, [], seeded
        stop = stop or date(seeded.year + 1, 6, 30)
        while len(out) < len(targets) and day <= min(stop, self.last):
            hi, lo = self.at(self.hi, day), self.at(self.lo, day)
            if hi is not None and lo is not None:
                total += heat(crop, hi, lo)
            while len(out) < len(targets) and total >= targets[len(out)]:
                out.append(day)
            day += timedelta(days=1)
        return out + [None] * (len(targets) - len(out))

    def latest_seeding(self, crop: dict, y: int, need: float) -> date | None:
        """Last day a crop could go in and still get its heat before the first fall frost."""
        end = self.first_fall_frost(y) or date(y, 12, 31)
        total, day = 0.0, end - timedelta(days=1)
        while day >= date(y, 1, 1):
            hi, lo = self.at(self.hi, day), self.at(self.lo, day)
            if hi is not None and lo is not None:
                total += heat(crop, hi, lo)
            if total >= need:
                return day
            day -= timedelta(days=1)
        return None


def _doy(d: date) -> int:
    return (date(2001, d.month, min(d.day, 28) if d.month == 2 else d.day) - date(2001, 1, 1)).days


def _on(year: int, doy: float) -> date:
    return date(year, 1, 1) + timedelta(days=round(doy))


def typical(days: list[date | None], year: int) -> str | None:
    real = [_doy(d) for d in days if d]
    return _on(year, median(real)).isoformat() if len(real) > len(days) / 2 else None


def frost(c: Climate, year: int) -> dict:
    spring, fall = [c.last_spring_frost(y) for y in c.years], [c.first_fall_frost(y) for y in c.years]
    free = [(b - a).days - 1 for a, b in zip(spring, fall) if a and b]
    return {"last_spring": typical(spring, year), "first_fall": typical(fall, year),
            "frost_free_days": round(median(free)) if free else None, "years": len(c.years)}


def usda_window(country: str, region: str, crop: str, year: int) -> dict | None:
    row = country == "US" and PLANTING_DATES.get(crop, {}).get(region)
    if not row:
        return None
    fall = crop in FALL_PLANTED
    out, floor = [], None
    # Dates run in order from planting to harvest, so one that looks earlier belongs to the next year.
    y = year - 1 if fall else year
    for text in row:
        m, d = map(int, text.split("-"))
        day = date(y, m, d)
        if floor and day < floor and (floor - day).days > 60:
            y += 1
            day = date(y, m, d)
        out.append(day)
        floor = day
    iso = [d.isoformat() for d in out]
    return {"plant": iso[1:3], "plant_full": [iso[0], iso[3]], "harvest": iso[5:7], "harvest_full": [iso[4], iso[7]]}


def _safe_in_most(days: list[date | None], year: int) -> str | None:
    """The date that still works in at least 8 of 10 years."""
    need = math.ceil(0.8 * len(days))
    real = sorted((_doy(d) for d in days if d), reverse=True)
    return _on(year, real[need - 1]).isoformat() if len(real) >= need else None


def one_crop(c: Climate, farm: dict, crop: str, year: int, today: date) -> dict:
    """When to seed this crop here, and how often the season was long enough."""
    window = usda_window(farm["country"], farm["region"], crop, year)
    if window and crop in FALL_PLANTED and window["plant_full"][1] < today.isoformat():
        year += 1  # this fall's planting is over, so the next one is the one to plan
        window = usda_window(farm["country"], farm["region"], crop, year)
    out = {"crop": crop, "window": window, "soil": None, "seed_by": None, "season": None, "seed": None, "harvest": None}
    needs, minimum = STAGES.get(crop), MIN_SOIL_C.get(crop)
    if minimum:
        warm = typical([c.warm_from(y, minimum[0]) for y in c.years], year)
        out["soil"] = {"from": warm, "min_c": minimum[0], "source": minimum[1]}
    if window:
        a, b = (date.fromisoformat(d) for d in window["plant"])
        start = a + (b - a) / 2
    else:
        start = out["soil"] and out["soil"]["from"] and date.fromisoformat(out["soil"]["from"])
    if needs:
        done = needs["stages"][-1]
        out["seed_by"] = _safe_in_most([c.latest_seeding(needs, y, done[3]) for y in c.years], year)
        if start:
            ends, ready = [], []
            for y in c.years:
                end = c.first_fall_frost(y) or date(y, 12, 31)
                early, late = c.reach(needs, _on(y, _doy(start)), [done[2], done[3]], end)
                ends.append(late)
                ready.append((early, late))
            out["season"] = {"ok": sum(d is not None for d in ends), "years": len(ends)}
            if "early_max" in needs and out["season"]["ok"] < 8:
                early = [c.reach(needs, _on(y, _doy(start)), [needs["early_max"]], c.first_fall_frost(y) or date(y, 12, 31))[0]
                         for y in c.years]
                out["season"]["early_ok"] = sum(d is not None for d in early)
            first, last = typical([r[0] for r in ready], year), typical([r[1] for r in ready], year)
            out["harvest"] = {"from": first, "to": last, "basis": "heat"} if first else None
    if window:
        out["seed"] = {"from": window["plant"][0], "to": window["plant"][1], "basis": "usda"}
        out["harvest"] = {"from": window["harvest"][0], "to": window["harvest"][1], "basis": "usda"}
    elif start and (not out["seed_by"] or out["seed_by"] >= start.isoformat()):
        out["seed"] = {"from": start.isoformat(), "to": out["seed_by"], "basis": "soil"}
    return out


def plan(climate: dict, farm: dict, nearby: dict | None, crops: list[dict], today: date) -> dict:
    """`nearby` maps crop names to their share of local cropland; `crops` are this field's own crop sections."""
    c, year = Climate(climate), season_year(today)
    around: dict[str, float] = {}
    for name, share in (nearby or {}).get("shares", {}).items():
        if key := crop_key(name):
            around[key] = around.get(key, 0) + share
    here: dict[int, tuple[str, float]] = {}
    for s in crops:
        for h in (s["data"] or {}).get("history", []) if s["status"] == "ok" else []:
            key = h["is_crop"] and crop_key(h["crop"])
            if key and h["share"] > here.get(h["year"], ("", 0))[1]:
                here[h["year"]] = (key, h["share"])
    last_year = max(here, default=None)
    grown = {k for k, _ in here.values()}
    listed = {k for k, states in PLANTING_DATES.items() if farm["country"] == "US" and farm["region"] in states}
    known = set(STAGES) | listed | set(MIN_SOIL_C)
    chosen = {k for k in known if around.get(k, 0) >= 0.005 or k in grown}
    out = []
    for crop in sorted(chosen):
        item = one_crop(c, farm, crop, year, today)
        reasons = []
        season = item["season"]
        if season:
            ok, n = season["ok"], season["years"]
            good = "good" if ok >= 0.8 * n else "check" if ok >= 0.5 * n else "risk"
            text = f"The season was long enough before frost in {ok} of the last {n} years."
            if season.get("early_ok", 0) >= 0.8 * n:
                good, text = "check", f"Only an early hybrid had enough season: {season['early_ok']} of the last {n} years. A mid-season one had {ok}."
            reasons.append({"level": good, "text": text})
        elif item["window"]:
            reasons.append({"level": "good", "text": f"USDA lists usual planting dates for it in {farm['region']}."})
        else:
            reasons.append({"level": "check", "text": "No free source gives this crop's heat needs, so the season is not checked."})
        if nearby is None:
            reasons.append({"level": "check", "text": "The map of nearby crops could not be reached."})
        else:
            share = around.get(crop, 0)
            reasons.append({"level": "good" if share >= 0.05 else "check",
                            "text": f"It covered {share:.0%} of the cropland within {NEARBY_KM} km in 2025." if share >= 0.005
                            else f"Almost none was grown within {NEARBY_KM} km in 2025."})
        years = sorted(y for y, (k, _) in here.items() if k == crop)
        if last_year and years and years[-1] == last_year:
            reasons.append({"level": "check", "text": f"It was already the main crop here in {last_year}. Growing it again can build up disease and pests."})
        elif years:
            reasons.append({"level": "good", "text": f"It was last the main crop here in {years[-1]}."})
        elif here:
            reasons.append({"level": "check", "text": f"The crop maps never show it as the main crop here since {min(here)}."})
        levels = [r["level"] for r in reasons]
        item |= {"reasons": reasons, "nearby": around.get(crop, 0),
                 "verdict": "risk" if "risk" in levels else "good" if levels.count("check") == 0 else "check"}
        out.append(item)
    order = {"good": 0, "check": 1, "risk": 2}
    out.sort(key=lambda i: (order[i["verdict"]], sum(r["level"] == "check" for r in i["reasons"]), -i["nearby"]))
    return {"year": year, "frost": frost(c, year), "crops": out, "weather_to": c.last.isoformat(),
            "nearby": nearby and {k: nearby[k] for k in ("source", "url", "as_of")}, "usda": USDA_DATES}


def lifecycle(climate: dict, farm: dict, crop: str, seeded: date | None, today: date) -> dict:
    """Expected dates for each growth stage. Past days use real weather, later days use the last ten years."""
    c = Climate(climate)
    actual = seeded is not None
    info = one_crop(c, farm, crop, seeded.year if seeded else season_year(today), today)
    if not seeded:
        if not info["seed"]:
            return {"status": "not_available", "crop": crop, "reason": "There is no published planting window or soil temperature for this crop here."}
        a = date.fromisoformat(info["seed"]["from"])
        b = date.fromisoformat(info["seed"]["to"] or info["seed"]["from"])
        seeded = a + (b - a) / 2 if info["seed"]["basis"] == "usda" else a
    base = {"status": "ok", "crop": crop, "seeded": seeded.isoformat(), "actual": actual, "window": info["window"], "seed": info["seed"],
            "harvest": info["harvest"], "weather_to": c.last.isoformat(), "stages": [], "source": USDA_DATES}
    needs = STAGES.get(crop)
    if not needs:
        return base if info["window"] else {**base, "status": "not_available",
                                            "reason": "No free source gives the growth stages of this crop."}
    soak, day = 0.0, seeded
    while day <= c.last:  # heat already received
        hi, lo = c.at(c.hi, day), c.at(c.lo, day)
        soak += heat(needs, hi, lo) if hi is not None and lo is not None else 0
        day += timedelta(days=1)
    known = c.last if c.last >= seeded else None
    reached = c.reach(needs, seeded, [s[2] for s in needs["stages"]]) if known else [None] * len(needs["stages"])
    begin = known + timedelta(days=1) if known else seeded
    futures = []
    for y in c.years:
        try:
            start = begin.replace(year=y)
        except ValueError:
            start = date(y, 2, 28)
        left = sorted({max(0.0, t - soak) for s in needs["stages"] for t in s[2:4]})
        hit = dict(zip(left, c.reach(needs, start, left, start + timedelta(days=300))))
        futures.append({t: hit[max(0.0, t - soak)] and begin + (hit[max(0.0, t - soak)] - start)
                        for s in needs["stages"] for t in s[2:4]})

    def expected(target):
        real = [(f[target] - begin).days for f in futures if f[target]]
        return (begin + timedelta(days=round(median(real)))).isoformat() if len(real) > len(futures) / 2 else None

    fall = [c.first_fall_frost(y) for y in c.years]
    frost_day = typical(fall, seeded.year)
    for (name, what, lo, hi), was in zip(needs["stages"], reached):
        first = was.isoformat() if was else expected(lo)
        last = expected(hi) if soak < hi else first
        # A crop seeded in spring does not carry on into the next year.
        season_end = date(seeded.year, 12, 31).isoformat()
        if first and first > season_end:
            first = last = None
        elif last and last > season_end:
            last = None
        base["stages"].append({"name": name, "what": what, "from": first, "to": max(last, first) if last and first else last,
                               "reached": was is not None, "heat": [lo, hi],
                               "after_frost": bool(first and frost_day and first > frost_day)})
    return {**base, "source": needs["source"], "heat_unit": f"°{needs['unit']}", "heat_so_far": round(soak) if known else None,
            "frost": frost_day}
