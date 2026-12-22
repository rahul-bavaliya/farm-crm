"""Class names of the two national satellite crop maps, as their publishers list them."""

CDL = {
    1: "Corn", 2: "Cotton", 3: "Rice", 4: "Sorghum", 5: "Soybeans", 6: "Sunflower", 10: "Peanuts", 11: "Tobacco",
    12: "Sweet Corn", 13: "Pop or Orn Corn", 14: "Mint", 21: "Barley", 22: "Durum Wheat", 23: "Spring Wheat",
    24: "Winter Wheat", 25: "Other Small Grains", 26: "Dbl Crop WinWht/Soybeans", 27: "Rye", 28: "Oats", 29: "Millet",
    30: "Speltz", 31: "Canola", 32: "Flaxseed", 33: "Safflower", 34: "Rape Seed", 35: "Mustard", 36: "Alfalfa",
    37: "Other Hay/Non Alfalfa", 38: "Camelina", 39: "Buckwheat", 41: "Sugarbeets", 42: "Dry Beans", 43: "Potatoes",
    44: "Other Crops", 45: "Sugarcane", 46: "Sweet Potatoes", 47: "Misc Vegs & Fruits", 48: "Watermelons",
    49: "Onions", 50: "Cucumbers", 51: "Chick Peas", 52: "Lentils", 53: "Peas", 54: "Tomatoes", 55: "Caneberries",
    56: "Hops", 57: "Herbs", 58: "Clover/Wildflowers", 59: "Sod/Grass Seed", 60: "Switchgrass",
    61: "Fallow/Idle Cropland", 66: "Cherries", 67: "Peaches", 68: "Apples", 69: "Grapes", 70: "Christmas Trees",
    71: "Other Tree Crops", 72: "Citrus", 74: "Pecans", 75: "Almonds", 76: "Walnuts", 77: "Pears", 92: "Aquaculture",
    111: "Open Water", 112: "Perennial Ice/Snow", 121: "Developed/Open Space", 122: "Developed/Low Intensity",
    123: "Developed/Med Intensity", 124: "Developed/High Intensity", 131: "Barren", 141: "Deciduous Forest",
    142: "Evergreen Forest", 143: "Mixed Forest", 152: "Shrubland", 176: "Grassland/Pasture", 190: "Woody Wetlands",
    195: "Herbaceous Wetlands", 204: "Pistachios", 205: "Triticale", 206: "Carrots", 207: "Asparagus", 208: "Garlic",
    209: "Cantaloupes", 210: "Prunes", 211: "Olives", 212: "Oranges", 213: "Honeydew Melons", 214: "Broccoli",
    215: "Avocados", 216: "Peppers", 217: "Pomegranates", 218: "Nectarines", 219: "Greens", 220: "Plums",
    221: "Strawberries", 222: "Squash", 223: "Apricots", 224: "Vetch", 225: "Dbl Crop WinWht/Corn",
    226: "Dbl Crop Oats/Corn", 227: "Lettuce", 228: "Dbl Crop Triticale/Corn", 229: "Pumpkins",
    230: "Dbl Crop Lettuce/Durum Wht", 231: "Dbl Crop Lettuce/Cantaloupe", 232: "Dbl Crop Lettuce/Cotton",
    233: "Dbl Crop Lettuce/Barley", 236: "Dbl Crop WinWht/Sorghum", 237: "Dbl Crop Barley/Corn",
    238: "Dbl Crop WinWht/Cotton", 240: "Dbl Crop Soybeans/Oats", 241: "Dbl Crop Corn/Soybeans", 242: "Blueberries",
    243: "Cabbage", 244: "Cauliflower", 245: "Celery", 246: "Radishes", 247: "Turnips", 248: "Eggplants",
    249: "Gourds", 250: "Cranberries", 254: "Dbl Crop Barley/Soybeans",
}

ACI = {
    10: "Cloud", 20: "Water", 30: "Exposed Land and Barren", 34: "Urban and Developed", 35: "Greenhouses",
    50: "Shrubland", 60: "Forest Fire and Burnt Area", 80: "Wetland", 85: "Peatland", 110: "Grassland",
    120: "Agriculture (undifferentiated)", 121: "Cropland", 122: "Pasture and Forages", 130: "Too Wet to be Seeded",
    131: "Fallow", 132: "Cereals", 133: "Barley", 134: "Other Grains", 135: "Millet", 136: "Oats", 137: "Rye",
    138: "Spelt", 139: "Triticale", 140: "Wheat", 141: "Switchgrass", 142: "Sorghum", 143: "Quinoa",
    145: "Winter Wheat", 146: "Spring Wheat", 147: "Corn for Grain", 148: "Tobacco", 149: "Ginseng", 150: "Oilseeds",
    151: "Borage", 152: "Camelina", 153: "Canola and Rapeseed", 154: "Flaxseed", 155: "Mustard", 156: "Safflower",
    157: "Sunflower", 158: "Soybeans", 159: "Other Oilseeds", 160: "Pulses", 161: "Other Pulses", 162: "Peas",
    163: "Chickpeas", 167: "Beans", 168: "Fababeans", 174: "Lentils", 175: "Vegetables", 176: "Tomatoes",
    177: "Potatoes", 178: "Sugarbeets", 179: "Other Vegetables", 180: "Fruits", 181: "Berries", 182: "Blueberry",
    183: "Cranberry", 185: "Other Berries", 188: "Orchards", 189: "Other Fruits", 190: "Vineyards", 191: "Hops",
    192: "Sod", 193: "Herbs", 194: "Nursery", 195: "Buckwheat", 196: "Canaryseed", 197: "Hemp", 198: "Vetch",
    199: "Other Crops", 200: "Forest (undifferentiated)", 210: "Coniferous", 220: "Broadleaf", 230: "Mixedwood",
}

# Classes that are not a crop: water, towns, forest, grass and the like. Fallow counts as a rotation year.
_CDL_NOT_CROP = {92, 111, 112, 121, 122, 123, 124, 131, 141, 142, 143, 152, 176, 190, 195}


def is_crop(country: str, code: int) -> bool:
    if country == "US":
        return code in CDL and code not in _CDL_NOT_CROP
    return 120 < code < 200 and code not in (122, 130)
