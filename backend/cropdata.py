"""Published crop requirements, copied from the sources named here. Nothing in this file is estimated."""
import json
from pathlib import Path

MSU = {"name": "Montana State University Extension, MT200103",
       "url": "https://landresources.montana.edu/soilfertility/documents/PDF/pub/GDDPlantStagesMT200103AG.pdf", "as_of": "2001",
       "note": "Heat needs measured at Swift Current and Scott, Saskatchewan, 1993 to 1998. Your variety can differ."}
KSU = {"name": "Kansas State University Extension, MF3740 (2026)",
       "url": "https://bookstore.ksre.ksu.edu/download/understanding-growing-degree-days_MF3740", "as_of": "June 2026",
       "note": "Typical heat needs. Your hybrid or variety can differ."}
NEB = {"name": "University of Nebraska Extension, G2122", "url": "https://extensionpubs.unl.edu/publication/g2122/2012/html/view"}
SASK = {"name": "Government of Saskatchewan, soil temperatures and seeding",
        "url": "https://www.saskatchewan.ca/business/agriculture-natural-resources-and-industry/agribusiness-farmers-and-ranchers/crops-and-irrigation/soils-fertility-and-nutrients/soil-temperatures-and-seeding"}
USDA_DATES = {"name": "USDA NASS, Usual Planting and Harvesting Dates (2010)",
              "url": "https://esmis.nal.usda.gov/concern/publications/vm40xr56k", "as_of": "October 2010"}

# crop: {state: [planting begins, most active from, to, ends, harvest begins, most active from, to, ends]} as MM-DD
PLANTING_DATES = json.loads((Path(__file__).parent / "data" / "usda_planting_dates.json").read_text())

_MSU_STAGES = {  # code on the Universal Growth Staging Scale: (name, what the source says you see)
    "1.0": ("Emergence", "Shoots come through the soil"), "1.1": ("Two leaves", "Two leaves open"),
    "1.2": ("Two leaves", "Two leaves open"), "1.4": ("Four leaves", "Four leaves open"),
    "1.6": ("Six leaves", "Six leaves open"), "1.8": ("Eight leaves", "Eight leaves open"),
    "2.1": ("Tillering", "First side shoot (tiller) visible"), "3.1": ("Stem growth", "First node can be felt on the stem"),
    "6.0": ("Flowering starts", "At least one open flower on half of the plants"), "6.1": ("Flowering", "First anthers visible"),
    "6.5": ("Mid flowering", "Flowering half complete"), "7.1": ("Seed fill", "Seeds start to fill"),
    "8.1": ("Ripening", "10% of seed has changed colour"), "8.4": ("Ready to swath", "40% of seed on the main stem has changed colour"),
    "8.5": ("Soft dough", "Grain is soft but dry"), "8.7": ("Swathing stage", "70% of seed has changed colour"),
    "8.9": ("Mature", "Fully mature. Ready to harvest when dry")}
_MSU = {
    "barley": "1.0:109-145 1.2:145-184 2.1:308-360 3.1:489-555 6.1:738-936 7.1:927-1145 8.5:1193-1438 8.9:1269-1522",
    "spring wheat": "1.0:125-160 1.1:169-208 2.1:369-421 3.1:592-659 6.1:807-901 7.1:1068-1174 8.5:1434-1556 8.9:1538-1665",
    "oats": "6.1:760-947 7.1:1019-1229 8.5:1380-1625 8.9:1483-1738",
    "flax": "1.0:104-154 1.2:150-208 1.4:197-262 1.6:243-315 6.0:582-706 6.5:758-895 7.1:969-1121 8.1:1321-1499 8.9:1603-1801",
    "canola": "1.0:152-186 1.2:282-324 1.4:411-463 6.0:582-666 6.5:759-852 7.1:972-1074 8.1:1326-1445 8.4:1432-1557",
    "mustard": "1.0:108-136 1.2:214-251 1.4:320-365 6.0:506-567 6.5:679-747 7.1:886-962 8.1:1232-1322 8.7:1440-1538 8.9:1509-1610",
    "chickpeas": "1.2:179-243 1.4:262-337 1.6:346-431 1.8:429-525 6.0:645-724 6.5:823-910 7.1:1037-1133 8.1:1394-1505 8.9:1679-1803",
    "lentils": "1.2:161-192 1.4:248-285 1.6:335-378 1.8:423-471 6.0:762-853 6.5:931-1030 7.1:1133-1241 8.1:1470-1594 8.7:1673-1806 8.9:1740-1876",
    "peas": "1.2:198-230 1.4:301-340 1.6:404-449 1.8:507-558 6.0:724-835 6.5:862-982 7.1:1028-1158 8.1:1305-1451 8.9:1527-1686",
    "sunflower": "1.0:138-191 1.2:249-313 1.4:359-435 1.6:470-558 6.0:935-1077 6.5:1081-1232 7.1:1255-1417 8.1:1547-1725 8.9:1780-1972",
}


def _msu(text: str) -> list[tuple]:
    out = []
    for part in text.split():
        code, span = part.split(":")
        lo, hi = map(int, span.split("-"))
        out.append((*_MSU_STAGES[code], lo, hi))
    return out


# Heat is counted in °C above 0 for the Montana table, and in °F between a lower and upper limit for the Kansas one.
STAGES = {crop: {"unit": "C", "low": 0, "high": None, "source": MSU, "stages": _msu(t)} for crop, t in _MSU.items()}
STAGES |= {
    "corn": {"unit": "F", "low": 50, "high": 86, "source": KSU, "early_max": 2400, "stages": [
        ("Emergence", "Shoots come through the soil (VE)", 100, 200), ("Six leaves", "Tassel starts to form (V6)", 475, 590),
        ("Tassel", "Tassel emerges (VT)", 1000, 1170), ("Silking", "Silks show (R1)", 1400, 1830),
        ("Dough", "Kernels are doughy (R4)", 1925, 1980), ("Dent", "Kernels dent (R5)", 2190, 2450),
        ("Mature", "Black layer forms (R6). Harvest follows once the grain dries down", 2650, 2700)]},
    "sorghum": {"unit": "F", "low": 46, "high": 100, "source": KSU, "stages": [
        ("Emergence", "Shoots come through the soil", 200, 200), ("Three leaves", "Three leaves open", 500, 500),
        ("Five leaves", "Five leaves open", 660, 660), ("Head forms", "Panicle starts to form", 924, 1365),
        ("Boot", "Head is in the boot", 1683, 1750), ("Flowering", "Head flowers", 1848, 1995),
        ("Soft dough", "Grain is soft", 2211, 2310), ("Hard dough", "Grain is firm", 2508, 2765),
        ("Mature", "Black layer forms. Short-season hybrids get here first", 2673, 3360)]},
    "cotton": {"unit": "F", "low": 60, "high": 95, "source": KSU, "stages": [
        ("Emergence", "Seedlings come through the soil", 50, 130), ("First square", "First flower bud", 425, 550),
        ("First flower", "First flower opens", 775, 900), ("Peak bloom", "Most flowers open", 1350, 1500),
        ("Defoliation and harvest", "Ready to defoliate and pick", 1900, 2600)]},
}

# Lowest soil temperature for planting, °C. Where both sources list a crop, the warmer (safer) figure is used.
_f = lambda f: round((f - 32) * 5 / 9, 1)  # noqa: E731
MIN_SOIL_C = {
    "spring wheat": (5, SASK), "barley": (5, SASK), "oats": (_f(43), NEB), "canola": (_f(50), NEB), "corn": (_f(55), NEB),
    "soybeans": (_f(59), NEB), "sunflower": (_f(60), NEB), "sorghum": (_f(65), NEB), "dry beans": (_f(70), NEB),
    "sugarbeets": (_f(50), NEB), "mustard": (2, SASK), "flax": (4, SASK), "chickpeas": (5, SASK), "peas": (5, SASK),
    "lentils": (5, SASK), "durum wheat": (5, SASK), "rye": (_f(41), NEB)}
