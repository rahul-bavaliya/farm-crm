"""CSV import for yield records and soil tests. Every row is checked; nothing is filled in or corrected."""
import csv
import io
from datetime import date

from analysis import unit_key

YIELD_COLUMNS = ["year", "crop", "yield", "yield_unit", "area", "area_unit", "source"]
SOIL_COLUMNS = ["sampled_on", "lab", "field", "depth", "ph", "organic_matter_pct", "nitrogen_ppm", "phosphorus_ppm",
                "potassium_ppm"]
MAX_ROWS = 2000


def _number(value: str, name: str, low: float, high: float, required=False) -> float | None:
    value = value.strip()
    if not value:
        if required:
            raise ValueError(f"{name} is missing")
        return None
    try:
        n = float(value)
    except ValueError:
        raise ValueError(f"{name} '{value}' is not a number") from None
    if not low <= n <= high:
        raise ValueError(f"{name} {value} is outside {low:g} to {high:g}")
    return n


def _text(row: dict, name: str, required=False) -> str | None:
    value = (row.get(name) or "").strip()
    if required and not value:
        raise ValueError(f"{name} is missing")
    if len(value) > 200:
        raise ValueError(f"{name} is too long")
    return value or None


def yield_row(row: dict) -> dict:
    year = _number(row.get("year") or "", "year", 1900, date.today().year, required=True)
    if year != int(year):
        raise ValueError("year must be a whole number")
    unit = unit_key(_text(row, "yield_unit", required=True))
    if not unit:
        raise ValueError(f"yield_unit '{row['yield_unit'].strip()}' is not one of bu/ac, kg/ha, t/ha, lb/ac, ton/ac, cwt/ac")
    area = _number(row.get("area") or "", "area", 0, 1_000_000)
    area_unit = _text(row, "area_unit")
    if area is not None and area_unit not in ("ac", "ha"):
        raise ValueError("area_unit must be ac or ha")
    return {"year": int(year), "crop": _text(row, "crop", required=True),
            "yield_value": _number(row.get("yield") or "", "yield", 0, 200_000, required=True), "yield_unit": unit,
            "area": area, "area_unit": area_unit if area is not None else None,
            "source": _text(row, "source", required=True)}


def soil_row(row: dict) -> dict:
    raw = _text(row, "sampled_on", required=True)
    try:
        day = date.fromisoformat(raw)
    except ValueError:
        raise ValueError(f"sampled_on '{raw}' must look like 2025-04-30") from None
    if day > date.today():
        raise ValueError("sampled_on is in the future")
    out = {"sampled_on": day, "lab": _text(row, "lab", required=True), "field": _text(row, "field"),
           "depth": _text(row, "depth"), "ph": _number(row.get("ph") or "", "ph", 0, 14),
           "organic_matter_pct": _number(row.get("organic_matter_pct") or "", "organic_matter_pct", 0, 100),
           **{k: _number(row.get(k) or "", k, 0, 100_000) for k in SOIL_COLUMNS[6:]}}
    if all(out[k] is None for k in SOIL_COLUMNS[4:]):
        raise ValueError("the row has no test result")
    return out


def parse(text: str, columns: list[str], check) -> dict:
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    header = [(h or "").strip().lower() for h in reader.fieldnames or []]
    unknown = [h for h in header if h not in columns]
    if not header or unknown:
        return {"rows": [], "errors": [{"line": 1, "problem": "Unknown column(s): " + ", ".join(map(repr, unknown))
                                        + ". Use " + ", ".join(columns) if header else "The file is empty"}]}
    reader.fieldnames = header
    rows, errors = [], []
    for raw in reader:
        if len(rows) + len(errors) >= MAX_ROWS:
            errors.append({"line": reader.line_num, "problem": f"Only {MAX_ROWS} rows can be imported at once"})
            break
        try:
            if None in raw:
                raise ValueError("the row has more values than the header")
            rows.append(check(raw))
        except ValueError as exc:
            errors.append({"line": reader.line_num, "problem": str(exc)})
    if not rows and not errors:
        errors.append({"line": 1, "problem": "The file has no rows"})
    return {"rows": rows, "errors": errors}
