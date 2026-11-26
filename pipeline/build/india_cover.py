"""Land cover for the India map, from ESA WorldCover or OSM landuse polygons.

`usaciv` gets its cover from NLCD, a 30 m raster covering only the United States. India has
no equivalent, so this module maps two sources onto the SAME cover ids the renderer
already knows, so the terrain art, the world.json contract and every lens keep working.

* **ESA WorldCover** (the primary source) is a global 10 m land-cover raster for 2021.
  Its class codes map through `WORLDCOVER_CLASS` below.
* **OpenStreetMap landuse polygons** (the fallback) map through `FCLASS` below.

Building footprints are NOT classified: OSM gives them a dozen classes of their own
(house, apartments, church, ...) and no cover id describes a building.

Caveat, printed in the Almanac: OSM landuse is crowd-sourced and uneven. Farmland and forest
are well mapped over much of India; scrub, pasture and wetland are patchy.
"""

from __future__ import annotations

# Geofabrik's shapefiles carry `fclass` — the OSM VALUE — and `code`, a numeric Geofabrik
# code. There is no `fcode` and no `type` column: classify on `fclass`.
#
# A SUPERSET of the values present in the downloaded extract: the rows actually present
# were counted on 2026-11-26 and are listed in the COVER table above. Keeping a few
# extra keys costs nothing — a class with no rows simply never fires. Anything not
# listed here classifies as None (unknown), never as a guess.
FCLASS = {
    # landuse
    "farmland": 7, "orchard": 7, "farmyard": 7, "vineyard": 7, "greenhouse_horticulture": 7,
    "forest": 3,
    "residential": 9, "industrial": 9, "commercial": 9, "retail": 9, "military": 9,
    "quarry": 10, "landfill": 10, "brownfield": 10, "construction": 10,
    "grass": 5, "meadow": 5, "park": 5, "recreation_ground": 5, "village_green": 5,
    "allotments": 5, "pasture": 6,
    "scrub": 4, "heath": 4, "tundra": 4, "desert": 4,
    # natural
    "tree": 3, "wood": 3,
    "beach": 10, "sand": 10, "bare_rock": 10,
    "wetland": 8, "marsh": 8,
    "glacier": 11,
}

# ESA WorldCover's class codes -> the same cover ids. The WorldCover interim's grid
# holds one of these codes per cell, and a builder reads it through this table.
#
# Water (80) has NO cover id: it is water rather than a land cover, so a cell that is
# all water has no cover at all (cover 0) -- exactly as the OSM path treats water.
WORLDCOVER_CLASS = {
    10: 3,     # Trees             -> forest
    20: 4,     # Shrubland         -> scrub
    30: 5,     # Grassland         -> grassland
    40: 7,     # Cropland          -> cropland
    50: 9,     # Built-up          -> urban
    60: 10,    # Barren            -> barren
    70: 11,    # Snow and ice      -> ice
    80: None,  # Water             -> no cover id: it is water
    90: 8,     # Herbaceous wetland -> wetland
    95: 8,     # Mangroves         -> wetland
    100: 5,    # Moss and lichen   -> grassland
}

# (id, key, name, color, rule). The rule text reaches the Almanac, so it must name
# EVERY fclass the module maps — an under-described rule publishes a mapping the
# data does not follow. A class with no rows in today's extract is still named,
# with an honest note that it does not occur, so the published mapping is a
# complete statement of the code rather than a snapshot of one file.
#
# Two sources map onto these ids. ESA WorldCover (class 10 "Trees" and friends) is
# the primary one: the map samples its 1 km class grid first. The OSM landuse and
# natural polygons are the fallback, for the cells WorldCover leaves unmapped.
#
# Which ids the 2026-11-26 OSM extract can produce on its own, counted over both
# the landuse and the natural layers:
#   1 deciduous  - 0 rows: OSM landuse carries no species split
#   2 evergreen  - 0 rows: same
#   3 forest     - 42,701 landuse 'forest' + 30,281 natural 'tree' ('wood' has 0 rows)
#   4 scrub      - 8,611 'scrub' + 196 'heath'
#   5 grassland  - 20,945 'park' + 5,262 'grass' + 4,496 'recreation_ground' + 1,095 'meadow' + 111 'allotments'
#   6 pasture    - 0 rows: no 'pasture' polygon in the extract
#   7 cropland   - 51,478 'farmland' + 3,538 'orchard' + 2,481 'farmyard' + 16 'vineyard'
#   8 wetland    - 0 rows: no 'wetland' or 'marsh' polygon in the extract
#   9 urban      - 187,138 'residential' + 12,718 'industrial' + 6,055 'commercial' + 1,327 'military' + 1,275 'retail'
#   10 barren    - 3,920 'quarry' + 743 'beach'
#   11 ice       - 2,735 'glacier'
COVER = [
    (1, "forest_deciduous", "Deciduous forest", "#4f7a35", "not produced: neither ESA WorldCover nor OSM landuse carries a species split"),
    (2, "forest_evergreen", "Conifer forest", "#2f5a3a", "not produced: neither ESA WorldCover nor OSM landuse carries a species split"),
    (3, "forest_mixed", "Forest", "#43703f", "ESA WorldCover class 10 (Trees); OSM landuse 'forest', natural 'tree' and 'wood' where WorldCover has no class. 'wood' has 0 rows in the extract. Keyed forest_mixed to match the contract; neither source can split species"),
    (4, "scrub", "Scrub & desert", "#c9b07a", "ESA WorldCover class 20 (Shrubland); OSM landuse 'scrub', 'heath', 'tundra' and 'desert'"),
    (5, "grassland", "Grassland", "#a9b35a", "ESA WorldCover class 30 (Grassland) and class 100 (Moss and lichen); OSM landuse 'park', 'grass', 'recreation_ground', 'meadow', 'allotments' and 'village_green'"),
    (6, "pasture", "Pasture", "#8fb04e", "OSM landuse 'pasture'. Not produced: neither ESA WorldCover nor the OSM extract has a pasture class"),
    (7, "cropland", "Cropland", "#c2b84e", "ESA WorldCover class 40 (Cropland); OSM landuse 'farmland', 'orchard', 'farmyard', 'vineyard' and 'greenhouse_horticulture'"),
    (8, "wetland", "Wetland", "#4f8a6e", "ESA WorldCover class 90 (Herbaceous wetland) and class 95 (Mangroves); OSM landuse 'wetland' and 'marsh' where WorldCover has no class. Neither appears in the OSM extract"),
    (9, "urban", "Urban", "#8a8378", "ESA WorldCover class 50 (Built-up); OSM landuse 'residential', 'industrial', 'commercial', 'military' and 'retail'"),
    (10, "barren", "Barren", "#bfae95", "ESA WorldCover class 60 (Barren); OSM landuse 'quarry', 'landfill', 'brownfield' and 'construction'; natural 'beach', 'sand' and 'bare_rock'"),
    (11, "ice", "Ice & snow", "#e8eef2", "ESA WorldCover class 70 (Snow and ice); OSM natural 'glacier'"),
]

# Cover id -> the pct key it contributes to, matching world.json's pct keys.
#
# Barren (10) and ice (11) deliberately contribute to NO pct key — exactly as in
# usaciv, whose PCT has no barren/ice group. Folding them in would make a glacier
# hex report pct.forest = 100 while its cover is 11, and the browser would then
# blend forest green into the ice tile and scatter trees on a glacier.
PCT_KEY = {
    1: "forest", 2: "forest", 3: "forest",
    4: "shrub", 5: "grass", 6: "pasture", 7: "crop", 8: "wetland",
    9: "developed",
}


def classify_landuse(props: dict) -> int | None:
    """One OSM landuse/natural record -> a cover id, or None if it says nothing.

    Keyed on `fclass`, the OSM value, which is what Geofabrik's shapefiles carry.
    """
    fclass = props.get("fclass")
    if not isinstance(fclass, str):
        return None
    return FCLASS.get(fclass.strip().lower())


def cover_at(samples: list[tuple[tuple[float, float], int]]) -> tuple[int, dict[str, int]]:
    """(dominant cover id, per-group counts) over a hex's sample points.

    `samples` is a list of (point, cover id); a cover id of 0 means "no land cover here".
    Urban wins outright at 30% or more of the samples, exactly as in usaciv.
    """
    counts: dict[str, int] = {}
    total = 0
    urban = 0
    per_cover: dict[int, int] = {}
    for _, cid in samples:
        if not cid:
            continue
        total += 1
        per_cover[cid] = per_cover.get(cid, 0) + 1
        key = PCT_KEY.get(cid)
        if key:
            counts[key] = counts.get(key, 0) + 1
        if cid == 9:
            urban += 1
    if not total:
        return 0, counts
    if round(100 * urban / total) >= 30:
        return 9, counts
    best = max(per_cover.items(), key=lambda kv: (kv[1], -kv[0]))
    return best[0], counts
