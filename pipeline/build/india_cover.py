"""Land cover for the India map, from OpenStreetMap landuse polygons.

`usaciv` gets its cover from NLCD, a 30 m raster covering only the United States. India has
no equivalent, so this module reads OSM landuse, natural and building polygons instead and
maps them onto the SAME cover ids the renderer already knows, so the terrain art, the
world.json contract and every lens keep working.

Caveat, printed in the Almanac: OSM landuse is crowd-sourced and uneven. Farmland and forest
are well mapped over much of India; scrub, pasture and wetland are patchy.
"""

from __future__ import annotations

# Geofabrik's shapefiles carry `fclass` — the OSM VALUE — and `code`, a numeric Geofabrik
# code. There is no `fcode` and no `type` column: classify on `fclass`.
#
# The values below are the ones actually present in the downloaded extract, counted on
# 2026-11-26. Anything not listed here classifies as None (unknown), never as a guess.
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

COVER = [
    (1, "forest_deciduous", "Deciduous forest", "#4f7a35", "not produced in Stage 1: OSM landuse carries no species split"),
    (2, "forest_evergreen", "Conifer forest", "#2f5a3a", "not produced in Stage 1: OSM landuse carries no species split"),
    (3, "forest_mixed", "Forest", "#43703f", "OSM landuse 'forest' and natural 'tree'/'wood'"),
    (4, "scrub", "Scrub & desert", "#c9b07a", "OSM landuse 'heath', 'scrub' or 'desert'"),
    (5, "grassland", "Grassland", "#a9b35a", "OSM landuse 'meadow', 'grass' or 'village_green'"),
    (6, "pasture", "Pasture", "#8fb04e", "OSM landuse 'pasture'"),
    (7, "cropland", "Cropland", "#c2b84e", "OSM landuse 'farmland' or 'orchard'"),
    (8, "wetland", "Wetland", "#4f8a6e", "OSM landuse 'wetland'"),
    (9, "urban", "Urban", "#8a8378", "OSM landuse 'residential', 'industrial', 'commercial' or 'retail'"),
    (10, "barren", "Barren", "#bfae95", "OSM landuse 'quarry', 'landfill' or 'brownfield'"),
    (11, "ice", "Ice & snow", "#e8eef2", "OSM landuse 'glacier'"),
]

# Cover id -> the pct key it contributes to, matching world.json's pct keys.
PCT_KEY = {
    1: "forest", 2: "forest", 3: "forest",
    4: "shrub", 5: "grass", 6: "pasture", 7: "crop", 8: "wetland",
    9: "developed", 10: "shrub", 11: "forest",
}

GROUP_OF = {cid: key for cid, key in PCT_KEY.items()}


def classify_landuse(props: dict) -> int | None:
    """One OSM landuse/natural record -> a cover id, or None if it says nothing.

    Keyed on `fclass`, the OSM value, which is what Geofabrik's shapefiles carry.
    """
    fclass = (props.get("fclass") or "").strip().lower()
    return FCLASS.get(fclass)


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
        key = GROUP_OF.get(cid)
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
