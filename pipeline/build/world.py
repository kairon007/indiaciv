"""The map itself: hex grid, land/water, relief, land cover, states, districts, rivers.

Also saves interim "_world" (grid + projection + per-cell state/district/water/cover)
so the other builders can drop their data onto the same hexes.

The districts are the Census 2011 ones the map is cut from, and they carry the
population the Census published for them in 2011 — what their hexes held. A
district too small for the grid to sample (an enclave such as Yanam, a district
inside a city such as Delhi's Central) is placed on the hex at the centre of
its own outline, so its people are population the map can show.
"""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import MapProjection, Shape, ShapeIndex, spherical_area_km2
from ..core.hexgrid import SQRT3, HexGrid
from ..core.store import decode_grid, load_interim, save_interim, write_web
from . import india_cover

REQUIRES = ["india_boundaries", "india_districts", "census_pca", "census_pca_sub", "_districts",
            "natural_earth", "etopo", "osm_vector_landuse", "osm_vector_natural", "worldcover"]
PRODUCES = ["_world", "world.json"]

HEX_RADIUS_KM = 25.0
MARGIN_KM = 200.0
# One sample every 4 km inside each hex: about 96 points, which is what a 25 km hex
# needs to pick a dominant class. The step is set by the hex, not by the source: the
# WorldCover cells are 1.1 km, so each point reads one cell of a finer raster and a
# hex's shares are point samples rather than an area measurement.
COVER_STEP_KM = 4.0

# Cell owner codes (besides state index >= 0)
WATER, FOREIGN = -1, -2

PCT_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"]

# Cover id by key, from the cover table. Barren and ice are cover classes with no pct key, so the
# land-cover shares leave them out; the note that reports the mix says how much of the map they are.
COVER_ID = {key: cid for cid, key, _name, _color, _rule in india_cover.COVER}

# --- tables (written to world.json so the frontend and Almanac read one definition) ---------

LAND, OCEAN, COAST, LAKE = range(4)
TIDAL_SEA_SHARE = 0.5  # share of ETOPO samples below 0 m that keeps a sea-centred hex as water
COAST_DEPTH_M = -200
WATER_TABLE = [
    {"id": LAND, "name": "Land", "rule": "At least 4 of the hex's 7 sample points (centre + 6) fall on a geoBoundaries state outline or a Natural Earth country outline, unless the centre is sea and the ETOPO1 mean is at or below sea level, or at least half its ETOPO1 samples are (tidal bays such as the Gulf of Khambhat stay water)."},
    {"id": OCEAN, "name": "Ocean", "color": "#1b4266", "rule": "Sea deeper than 200 m and not next to land."},
    {"id": COAST, "name": "Coast", "color": "#2d6d97", "rule": "Sea next to a land hex, or shallower than 200 m (ETOPO1 mean)."},
    {"id": LAKE, "name": "Lake", "color": "#3a80b0", "rule": "Water hex (most of its 7 sample points off land) with Natural Earth 1:50m lake points that outnumber sea points, or above sea level."},
]

WATER_NOTE = (
    "geoBoundaries ADM1 state outlines and Natural Earth 1:50m country and lake outlines don't meet exactly. A sea hex whose "
    "ETOPO1 mean is above sea level (and under half of its samples below it) becomes land when at least 4 of its 6 neighbours are land, or when it touches both "
    "Indian and foreign land; it takes the neighbours' majority owner. Narrow reservoirs that cover less than half a hex "
    "are land, and their river is drawn through them. Tidal bays stay water when the hex centre is sea and its "
    "ETOPO1 mean is at or below sea level or at least half of its ETOPO1 samples are. A sea hex's "
    "elevation is the mean of its ETOPO1 samples below sea level (its water depth)."
)

FLAT, HILLS, MOUNTAINS, PEAKS = range(4)
LAND_MIN_ALT_M = -100  # ETOPO samples below this inside a land hex are treated as sea floor
RELIEF_TABLE = [
    {"id": FLAT, "name": "Flat", "rule": "Elevation standard deviation inside the hex under 85 m."},
    {"id": HILLS, "name": "Hills", "rule": "Elevation standard deviation ≥ 85 m."},
    {"id": MOUNTAINS, "name": "Mountains", "rule": "Elevation standard deviation ≥ 260 m, or mean elevation ≥ 2,300 m."},
    {"id": PEAKS, "name": "Peaks", "rule": "Mean elevation ≥ 2,700 m (alpine)."},
]
RELIEF_NOTE = (
    "From ETOPO1 samples (~9 km apart, about 20 per hex) with altitude ≥ -100 m, so bays and sea floor don't "
    "count; all samples are used if none qualify. Water hexes are always flat."
)

COVER_NOTE = (
    "From ESA WorldCover 10 m land cover for 2021 (v200), sampled on a 4 km lattice inside each "
    "Indian hex (about 100 points). The largest group wins; urban wins outright at 30% or more of the "
    "points. Shares are of the points that fall on a land cover, rounded to whole percent. Where "
    "WorldCover has no class (open water, or a cell it leaves unmapped) the OpenStreetMap landuse "
    "and natural polygons (Geofabrik's India extract, 2026) are the fallback. That fallback is "
    "crowd-sourced and uneven: forest is mapped over large parts of the country, while farmland "
    "appears as small field boundaries, so a hex can read as forest where it is really farmland; "
    "scrub, pasture and wetland are patchy and often absent. Foreign hexes (Pakistan, Nepal, "
    "China, ...) carry no cover."
)

DISTRICT_NOTE = (
    "The map is cut on the Census 2011 districts (640 of them; the far north of Jammu & Kashmir, "
    "which the census could not enumerate, is not one of them). A district's population is the "
    "figure the Census published for it in 2011 — the primary census abstract, keyed by the "
    "district's national code — which is the population its area held. `population_2011` carries "
    "the same figure: the map is cut on 2011 boundaries and India has no census after 2011, so the "
    "two cannot differ. The area is computed from the district's own polygon, not a District "
    "Census Handbook figure. A district the census could not enumerate has no published figure: "
    "its population is null, never 0."
)


def classify_relief(mean: float, std: float) -> int:
    if mean >= 2700:
        return PEAKS
    if std >= 260 or mean >= 2300:
        return MOUNTAINS
    if std >= 85:
        return HILLS
    return FLAT


def is_valley_floor(samples: list) -> bool:
    """True when the lower 60% of a hex's land samples is flat lowland (within 60 m, under 400 m): the hex is mostly
    valley floor even if a range at its edge makes the whole hex's spread look hilly or mountainous."""
    if len(samples) < 6:
        return False
    v = sorted(samples)
    lo = v[: max(3, int(len(v) * 0.6))]
    return lo[-1] < 400 and lo[-1] - lo[0] < 60


def simplify(points: list[tuple[float, float]], min_km: float) -> list[tuple[float, float]]:
    out = [points[0]]
    for p in points[1:-1]:
        if math.dist(p, out[-1]) >= min_km:
            out.append(p)
    out.append(points[-1])
    return out


def clip_segment(p, q, w, h):
    """Liang–Barsky: the part of segment p→q inside [0,w]×[0,h], or None."""
    (x0, y0), (x1, y1) = p, q
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, x0), (dx, w - x0), (-dy, y0), (dy, h - y0)):
        if pk == 0:
            if qk < 0:
                return None
            continue
        t = qk / pk
        if pk < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def clip_polyline(pts, w, h) -> list[list[tuple[float, float]]]:
    """Split a polyline into the pieces that lie inside the map rectangle."""
    pieces, cur = [], []
    for p, q in zip(pts, pts[1:]):
        seg = clip_segment(p, q, w, h)
        if seg is None:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = []
            continue
        a, b = seg
        if cur and math.dist(cur[-1], a) < 1e-9:
            cur.append(b)
        else:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = [a, b]
        if b != q:  # left the map inside this segment
            pieces.append(cur)
            cur = []
    if len(cur) >= 2:
        pieces.append(cur)
    return pieces


def land_runs(pts, is_land, step: float = 2.0) -> list[list[tuple[float, float]]]:
    """Split a projected polyline (densified every `step` km) into the runs whose points satisfy is_land."""
    runs, cur = [], []
    for k, (p, q) in enumerate(zip(pts, pts[1:])):
        n = max(1, math.ceil(math.dist(p, q) / step))
        for j in range(0 if k == 0 else 1, n + 1):
            t = j / n
            pt = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
            if is_land(pt):
                cur.append(pt)
            else:
                if len(cur) >= 2:
                    runs.append(cur)
                cur = []
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def join_lines(lines: list[list[tuple[float, float]]], tol: float = 0.5) -> list[list[tuple[float, float]]]:
    """Greedily join polylines whose ends meet (within `tol` km), reversing pieces as needed."""
    lines = [list(l) for l in lines]
    joined = True
    while joined:
        joined = False
        for a in range(len(lines)):
            for b in range(len(lines)):
                if a == b or not lines[a] or not lines[b]:
                    continue
                la, lb = lines[a], lines[b]
                for la2, lb2 in ((la, lb), (la, lb[::-1]), (la[::-1], lb), (la[::-1], lb[::-1])):
                    if math.dist(la2[-1], lb2[0]) <= tol:
                        lines[a] = la2 + lb2[1:]
                        lines[b] = []
                        joined = True
                        break
        lines = [l for l in lines if l]
    return lines


def hex_lattice(radius: float, step: float) -> list[tuple[float, float]]:
    """Offsets of a square lattice (spacing `step`) that fall inside a pointy-top hex."""
    half_w = SQRT3 / 2 * radius
    n = int(radius // step) + 1
    out = []
    for iy in range(-n, n + 1):
        for ix in range(-n, n + 1):
            x, y = (ix + 0.5) * step, (iy + 0.5) * step
            if abs(x) <= half_w and abs(y) <= radius - abs(x) / SQRT3:
                out.append((x, y))
    return out


def majority(values: list, centre) -> object:
    """Most common value; ties go to `centre` if it is among the tied, else to the first seen."""
    counts = Counter(values)
    top = max(counts.values())
    tied = [v for v in counts if counts[v] == top]
    return centre if centre in tied else tied[0]


def _rings_of(geom: dict) -> list[list[tuple[float, float]]]:
    """Flatten a GeoJSON Polygon/MultiPolygon into a list of rings."""
    t, c = geom.get("type"), geom.get("coordinates") or []
    polys = [c] if t == "Polygon" else c if t == "MultiPolygon" else []
    return [[(round(x, 5), round(y, 5)) for x, y in ring] for poly in polys for ring in poly]


def _ring_area(ring: list[tuple[float, float]]) -> float:
    """Shoelace area of a projected ring (km², signed)."""
    a = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        a += x0 * y1 - x1 * y0
    return a / 2.0


def _ring_centroid(ring: list[tuple[float, float]]) -> tuple[float, float]:
    """Area-weighted centre of a projected ring."""
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        cross = x0 * y1 - x1 * y0
        a += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    a *= 0.5
    if abs(a) < 1e-9:
        return ring[0]
    return (cx / (6 * a), cy / (6 * a))


class _CoverIndex:
    """Point lookup from map km to a cover id, over the OSM landuse and natural polygons."""

    def __init__(self, shapes: list[tuple[dict, list]], proj):
        self.covers = [india_cover.classify_landuse(p) for p, _ in shapes]
        self.index = ShapeIndex(
            [Shape([[proj(lon, lat) for lon, lat in ring] for ring in rings]) for _, rings in shapes],
            cell_km=60,
        )

    def locate(self, x: float, y: float) -> int:
        k = self.index.locate(x, y)
        return self.covers[k] if k >= 0 and self.covers[k] else 0


class _WorldCoverIndex:
    """Point lookup from map km to a cover id, over the ESA WorldCover class grid.

    The grid is the world's 1 km class raster over lon 68-98, lat 6-38, north-up:
    row 0 is the northernmost row. A cell has no cover id when ESA calls it water
    (class 80) or leaves it unmapped (class 0) — the OSM land use is then used
    instead, so a hex the raster does not cover still gets a cover.
    """

    def __init__(self, data: dict, proj):
        self.raw = decode_grid(data["grid"])
        self.cols = data["cols"]
        self.rows = data["rows"]
        self.step = data["step"]
        self.lon0, self.lat0, self.lon1, self.lat1 = data["bbox"]
        self.proj = proj

    def locate(self, x: float, y: float) -> int:
        lon, lat = self.proj.inverse(x, y)
        # math.floor, not int(): int() truncates towards zero, so a point just west
        # of the window would read the westernmost column instead of falling out.
        col = math.floor((lon - self.lon0) / self.step)
        row = math.floor((self.lat1 - lat) / self.step)
        if not (0 <= row < self.rows and 0 <= col < self.cols):
            return 0
        return india_cover.WORLDCOVER_CLASS.get(self.raw[row * self.cols + col]) or 0


# --- district populations ---------------------------------------------------------------------
# The map is cut on the Census 2011 districts, so the figure the Census published for each of
# them — the primary census abstract, keyed by the district's national code — is the population
# its area held, and that is what the map carries. `population_2011` holds the same figure: the
# map is cut on 2011 boundaries and India has no census after 2011 to differ from it, so the two
# cannot drift apart. A district the census could not enumerate has no published figure and
# keeps a null population; it is never 0.
#
# The rebuild from the Census's own tehsil figures is the cross-check on that number: it
# reaches the published figure through the crosswalk, never by summing a current district that
# spans two 2011 districts. A difference is printed for the district it touches and stops the
# build — a broken reconciliation is not a rounding.


def _is_number(value) -> bool:
    """True for a finite number, the way the gate counts one (a bool is not a number)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def district_people(districts, published) -> dict:
    """The map's districts, with the population the Census published for them.

    `population` is the Census's own 2011 figure for the district — what its area held —
    taken from the primary census abstract and keyed by the map's national district code.
    `population_2011` carries the same figure: the map is cut on 2011 boundaries and there
    is no census after 2011 to differ from it, so the two are the same number on purpose.
    `area_km2` is the area of the district's own polygon.

    A district the census could not enumerate has no published figure and keeps a null
    population. It is never 0.
    """
    out = {}
    for district in districts:
        people = published.get(district.get("censuscode"))
        area = spherical_area_km2(district["rings"])
        out[district["code"]] = {
            "area_km2": round(area, 1) if area is not None else None,
            "population": people,
            "population_2011": people,
        }
    return out


def tehsil_reconstruction(districts, crosswalk, tehsil_population) -> tuple[dict, dict]:
    """Each map district's population, rebuilt from the Census's own tehsil figures.

    The tehsils come from the crosswalk — the tehsils today's districts inherited — and the
    figures from the Census's basic population figures, so a current district that spans two
    2011 districts is never summed whole. A tehsil the Census published in parts is counted
    through the part that belongs to the district.

    Returns the rebuilt population per district and, per district, the tehsils the crosswalk
    holds there whose people the Census publishes under another 2011 district: they are not
    this district's people, and they are listed rather than counted as zero.
    """
    tehsils_of: dict[str, set] = defaultdict(set)
    for row in crosswalk["rows"]:
        for _state, _district, tehsil in row["tehsils"]:
            tehsils_of[row["current_code"]].add(tehsil)
    rebuilt: dict[str, int] = {}
    elsewhere: dict[str, list] = {}
    for district in districts:
        census_code = district.get("censuscode")
        held: set = set()
        for current in crosswalk["reverse"].get(district["code"], []):
            held |= tehsils_of.get(current, set())
        total = 0
        other: list = []
        for tehsil in sorted(held):
            figure = tehsil_population.get((census_code, tehsil))
            if figure is None:
                other.append(tehsil)  # the Census publishes these people under another district
                continue
            total += figure
        rebuilt[district["code"]] = total
        if other:
            elsewhere[district["code"]] = other
    return rebuilt, elsewhere


def check_rebuild(districts, rebuilt, published, elsewhere) -> None:
    """Print every difference between the tehsil rebuild and the Census's figures, and fail
    the build when they disagree.

    A district whose people the crosswalk does not put where the census says they are is a
    broken reconciliation, not a rounding: the difference is printed for that district and
    the build stops, the way the district builder stops on a national total out of tolerance.
    """
    differing = []
    for district in districts:
        code = district["code"]
        people = published.get(district.get("censuscode"))
        if people is None or rebuilt[code] == people:
            continue
        differing.append(district)
        print(f"    ~ {code} {district['name']}: {rebuilt[code]:,} people rebuilt from the Census's tehsil "
              f"figures against {people:,} published (difference {rebuilt[code] - people:+,})")
    if differing:
        for district in differing:
            code = district["code"]
            if code in elsewhere:
                print(f"    ! {code} {district['name']}: the crosswalk holds tehsil(s) {elsewhere[code]} here, "
                      f"but the Census publishes their people under another 2011 district")
        raise RuntimeError(
            f"{len(differing)} of {len(districts)} districts rebuild to a different population than the "
            f"Census published for them (listed above). The crosswalk does not put the people where the "
            f"census says they are; nothing is averaged away."
        )
    print(f"    {len(districts)} districts rebuild to the Census's own published figure")
    print(f"    {len(elsewhere)} districts hold {sum(len(v) for v in elsewhere.values())} tehsil(s) whose "
          f"people the Census publishes under another 2011 district — not this district's people")


def _district_centre(district, proj) -> tuple[float, float] | None:
    """The area-weighted centre of a district's largest ring, in map km."""
    rings = [[proj(lon, lat) for lon, lat in ring] for ring in district["rings"]]
    rings = [ring for ring in rings if len(ring) >= 3]
    if not rings:
        return None
    outer = max(rings, key=lambda r: abs(_ring_area(r)))
    return _ring_centroid(outer)


def _nearest_land_cell(point, owner, state, grid, taken) -> int:
    """The Indian land hex nearest a map point, preferring the hexes of the given state."""
    land = [i for i in range(grid.size) if owner[i] >= 0 and i not in taken]
    same_state = [i for i in land if owner[i] == state]
    pool = same_state or land
    return min(pool, key=lambda i: math.dist(grid.center(*grid.col_row(i)), point))


def place_districts(districts, district_samples, hex_district, owner, district_state, grid, proj) -> list:
    """Put the districts the grid cannot resolve on the map, and say where they went.

    A district smaller than the grid's sampling — an enclave such as Yanam, a district inside
    a city such as Delhi's Central — is hit by no hex at all: its people would be population
    the map cannot show. Each such district is placed on the hex at the centre of its own
    outline; when that centre falls in the sea the hex is snapped to the nearest Indian land
    hex, preferring one in the district's own state. Two districts never share a hex.

    The placement takes the hex in the per-hex district array, so the district is on the map
    and the coverage check finds it there. The sample lists are left alone: they are seven
    district indices per hex, one for each sample point, and the hex's land share is read
    from them. The placements are published beside them, in `placed_districts`, so the density
    lens knows where these districts' people belong.
    """
    hit = {k for sample in district_samples for k in sample if k >= 0}
    hit |= {k for k in hex_district if k >= 0}
    waiting = []
    for k, district in enumerate(districts):
        if k in hit:
            continue
        centre = _district_centre(district, proj)
        if centre is None:
            continue
        waiting.append((k, district, centre))

    taken: set = set()
    placed: list = []

    def place(k, district, cell, centre, snapped):
        """Give the hex to the district and say where it went."""
        taken.add(cell)
        displaced = hex_district[cell]
        hex_district[cell] = k
        placed.append({"code": district["code"], "name": district["name"], "cell": cell,
                       "state": owner[cell], "displaced": displaced, "snapped": snapped,
                       "distance_km": round(math.dist(grid.center(*grid.col_row(cell)), centre))})

    # First the districts whose own centre hex is free: the hex at the centre of their outline
    # is where they belong. Only then the districts that share a centre hex, which are snapped
    # to the nearest free Indian land hex, preferring their own state.
    sharing = []
    for k, district, centre in waiting:
        cell = grid.cell_at(*centre)
        if cell < 0 or owner[cell] < 0 or cell in taken:
            sharing.append((k, district, centre))
            continue
        place(k, district, cell, centre, False)
    for k, district, centre in sharing:
        cell = _nearest_land_cell(centre, owner, district_state[k], grid, taken)
        place(k, district, cell, centre, True)
    return placed


def build() -> None:
    bounds = load_interim("india_boundaries")
    districts_src = load_interim("india_districts")
    ne = load_interim("natural_earth")
    etopo = load_interim("etopo")
    osm = load_interim("osm_vector_landuse")
    osm_nat = load_interim("osm_vector_natural")

    # Both interims are already in their published order: states by name, districts by code.
    states = bounds["states"]
    districts = districts_src["districts"]

    # The people of those districts: the Census's own published figure for each 2011
    # district, keyed by the national code the map carries, and the rebuild from the
    # Census's tehsil figures that has to agree with it.
    table = load_interim("_districts")
    crosswalk = table["crosswalk"]
    published = {row["code"]: row["population"] for row in load_interim("census_pca")["districts"]}
    tehsil_population: dict = defaultdict(int)
    for row in load_interim("census_pca_sub")["subdistricts"]:
        tehsil_population[(row["district_code"], row["subdistrict_code"])] += row["population"]
    people = district_people(districts, published)
    rebuilt, elsewhere_tehsils = tehsil_reconstruction(districts, crosswalk, tehsil_population)

    # Projection: fit India with a margin.
    probe = MapProjection(0, 0, 0)
    xs, ys = [], []
    for s in states:
        for ring in s["rings"]:
            for lon, lat in ring:
                x, y = probe._albers(lon, lat)
                xs.append(x)
                ys.append(y)
    proj = MapProjection(min(xs), max(ys), MARGIN_KM)
    width = max(xs) - min(xs) + 2 * MARGIN_KM
    height = max(ys) - min(ys) + 2 * MARGIN_KM
    grid = HexGrid.covering(width, height, HEX_RADIUS_KM)
    print(f"    grid {grid.cols}×{grid.rows} = {grid.size} hexes of {HEX_RADIUS_KM:g} km")

    def shape(rings):
        return Shape([[proj(lon, lat) for lon, lat in r] for r in rings])

    state_idx = ShapeIndex([shape(s["rings"]) for s in states])
    district_idx = ShapeIndex([shape(x["rings"]) for x in districts], cell_km=60)
    foreign_idx = ShapeIndex([shape(c["rings"]) for c in ne["countries"]], cell_km=200)
    lake_idx = ShapeIndex([shape(l["rings"]) for l in ne["lakes"]])

    # --- elevation statistics per hex (land samples and all samples) -----------------------------
    stats_all = [[0, 0.0, 0.0] for _ in range(grid.size)]
    stats_land = [[0, 0.0, 0.0] for _ in range(grid.size)]
    samples_land = [[] for _ in range(grid.size)]  # land altitudes, for the peak height and the valley-floor test
    below_sea = [0] * grid.size  # ETOPO samples below 0 m ...
    below_sum = [0.0] * grid.size  # ... and their altitude sum
    for lat, lon, alt in zip(etopo["lat"], etopo["lon"], etopo["alt"]):
        i = grid.cell_at(*proj(lon, lat))
        if i < 0:
            continue
        if alt < 0:
            below_sea[i] += 1
            below_sum[i] += alt
        for st in (stats_all[i], stats_land[i]) if alt >= LAND_MIN_ALT_M else (stats_all[i],):
            st[0] += 1
            st[1] += alt
            st[2] += alt * alt
        if alt >= LAND_MIN_ALT_M:
            samples_land[i].append(alt)

    def sea_share(i):
        return below_sea[i] / stats_all[i][0] if stats_all[i][0] else 0.0

    def mean_std(st):
        n, s1, s2 = st
        if not n:
            return None, None
        m = s1 / n
        return m, math.sqrt(max(0.0, s2 / n - m * m))

    # --- ownership: majority of 7 sample points --------------------------------------------------
    # The centre plus six points 60% of the way to each corner. Each point is lake, a state, foreign
    # land or other water; the majority decides (the centre breaks ties). All seven also give an
    # area-weighted district mix for lenses.
    offsets = [(0.0, 0.0)] + [
        (0.6 * HEX_RADIUS_KM * math.cos(math.radians(60 * k - 30)), 0.6 * HEX_RADIUS_KM * math.sin(math.radians(60 * k - 30)))
        for k in range(6)
    ]
    owner = [WATER] * grid.size
    water = [OCEAN] * grid.size
    for i in range(grid.size):
        cx, cy = grid.center(*grid.col_row(i))
        kinds = []
        for dx, dy in offsets:
            x, y = cx + dx, cy + dy
            if lake_idx.locate(x, y) >= 0:
                kinds.append("lake")
            elif (s := state_idx.locate(x, y)) >= 0:
                kinds.append(s)
            elif foreign_idx.locate(x, y) >= 0:
                kinds.append(FOREIGN)
            else:
                kinds.append("sea")
        land = [k for k in kinds if not isinstance(k, str)]
        m_all, _ = mean_std(stats_all[i])
        # Tidal bays (the Gulf of Khambhat, the Gulf of Mannar, the Sundarbans delta) are narrower than
        # half a hex; keep them water when the centre is sea and the hex is mostly at or below sea level.
        tidal = kinds[0] == "sea" and m_all is not None and (m_all <= 0 or sea_share(i) >= TIDAL_SEA_SHARE)
        if len(land) * 2 > len(kinds) and not tidal:
            us = [k for k in land if k >= 0]
            n_foreign = len(land) - len(us)
            if len(us) > n_foreign or (len(us) == n_foreign and kinds[0] != FOREIGN):
                owner[i] = majority(us, kinds[0])
            else:
                owner[i] = FOREIGN
            water[i] = LAND
        else:
            wet = [k for k in kinds if isinstance(k, str)]
            # Points in neither the lake nor the land outlines are usually sea, but next to a lake they are
            # mostly gaps between the two datasets' shorelines, so a lake hex needs only to be above sea level.
            above_sea = m_all is not None and m_all > 0
            lakeish = "lake" in wet and (above_sea or majority(wet, kinds[0] if kinds[0] in wet else "lake") == "lake")
            water[i] = LAKE if lakeish else OCEAN

    # Sliver fix: geoBoundaries (ADM1) and Natural Earth (1:50m) outlines don't meet exactly, leaving water
    # hexes on land along the northern border and the coast. A non-lake water hex whose ETOPO mean is above
    # sea level becomes land if at least 4 of its neighbours are land, or if it touches both Indian and
    # foreign land. It takes its land neighbours' majority owner.
    slivers = []
    for i in range(grid.size):
        if water[i] != OCEAN:
            continue
        m, _ = mean_std(stats_all[i])
        land_nb = [owner[j] for j in grid.neighbours(i) if water[j] == LAND]
        border = FOREIGN in land_nb and any(o >= 0 for o in land_nb)
        if m is not None and m > 0 and sea_share(i) < TIDAL_SEA_SHARE and (len(land_nb) >= 4 or border):
            slivers.append((i, Counter(land_nb).most_common(1)[0][0]))
    for i, o in slivers:
        owner[i], water[i] = o, LAND
    print(f"    {len(slivers)} sliver water hexes turned into land: {[i for i, _ in slivers]}")

    indian = sum(1 for o in owner if o >= 0)
    foreign = sum(1 for o in owner if o == FOREIGN)
    sea = sum(1 for o in owner if o == WATER)
    print(f"    {indian} Indian land hexes, {foreign} foreign, {sea} water")

    # --- districts for Indian cells ---------------------------------------------------------------
    # The districts interim keys districts by the Census 2011 district code ("0915") and the states
    # interim keys states by shapeISO ("IN-UP"), so the two vocabularies are bridged from the geometry
    # below: a district belongs to the state that owns most of the hexes it is sampled in.
    district = [-1] * grid.size
    district_samples: list[list[int]] = [[] for _ in range(grid.size)]
    for i in range(grid.size):
        if owner[i] >= 0:
            cx, cy = grid.center(*grid.col_row(i))
            district_samples[i] = [district_idx.locate(cx + dx, cy + dy) for dx, dy in offsets]

    # Hexes whose seven points all miss the district polygons borrow the most common district of
    # their same-state neighbours for the centre sample. The far-north Ladakh and Jammu & Kashmir
    # area the 2011 census could not enumerate (~85,700 km², no district at all) is a blob several
    # hexes across, so the borrow is repeated until it stops changing: the hole fills inward from
    # its edge and stays Indian land.
    borrowed = 0
    changed = True
    while changed:
        changed = False
        for i in range(grid.size):
            smp = district_samples[i]
            if not smp or max(smp) >= 0:
                continue
            nb = [k for j in grid.neighbours(i) if owner[j] == owner[i] for k in district_samples[j] if k >= 0]
            if nb:
                smp[0] = Counter(nb).most_common(1)[0][0]
                borrowed += 1
                changed = True
    no_district = [i for i in range(grid.size) if owner[i] >= 0 and district_samples[i] and max(district_samples[i]) < 0]
    print(f"    {borrowed} hexes borrowed a neighbour's district; {len(no_district)} Indian hexes still have no district"
          + (f": {no_district}" if no_district else ""))

    # Which state each district belongs to (the hex's district must lie in its owner state).
    votes: dict[int, Counter] = {}
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        for k in set(district_samples[i]):
            if k >= 0:
                votes.setdefault(k, Counter())[owner[i]] += 1
    district_state = [-1] * len(districts)
    for k, c in votes.items():
        district_state[k] = c.most_common(1)[0][0]
    # A district too small for any hex (an enclave such as Yanam) falls back to the state that
    # contains the centre of its outline.
    fallback = 0
    for k, x in enumerate(districts):
        if district_state[k] >= 0:
            continue
        sh = shape(x["rings"])
        if not sh.rings:
            continue
        outer = max(sh.rings, key=lambda r: abs(_ring_area(r)))
        cx, cy = _ring_centroid(outer)
        st = state_idx.locate(cx, cy)
        if st >= 0:
            district_state[k] = st
            fallback += 1
    unmapped = [x["code"] for k, x in enumerate(districts) if district_state[k] < 0]
    print(f"    {len(votes)} districts mapped to a state by their hexes, {fallback} by their outline's centre"
          + (f"; {len(unmapped)} unmapped: {unmapped}" if unmapped else ""))

    # The hex's district must lie in its owner state (majority ownership can differ from the centre
    # point): the centre if it does, else the most common in-state sample, else any sample.
    # district_samples keep every point, so lenses still area-weight across state lines.
    off_state = 0
    for i, smp in enumerate(district_samples):
        valid = [k for k in smp if k >= 0]
        if not valid:
            continue
        same = [k for k in valid if district_state[k] == owner[i]]
        pool = same or valid
        district[i] = smp[0] if smp[0] in pool else Counter(pool).most_common(1)[0][0]
        off_state += not same
    print(f"    {off_state} hexes have no district in their own state")

    # Districts the grid cannot resolve are placed on the map, so their people are not
    # population the map cannot show. This runs after the ownership above: a placed district
    # takes the hex it is placed on, and the hex's state is left as it is.
    placed = place_districts(districts, district_samples, district, owner, district_state, grid, proj)
    for item in placed:
        displaced = districts[item["displaced"]]["code"] if item["displaced"] >= 0 else "no district"
        print(f"    ~ placed {item['code']} {item['name']} on hex {item['cell']} of {states[item['state']]['name']} "
              f"({item['distance_km']} km from its centre"
              + (", snapped to the nearest Indian land hex" if item["snapped"] else "")
              + f"; it takes the hex from {displaced})")
    print(f"    {len(placed)} districts the grid could not resolve were placed on the map")

    # --- coverage gaps: hexes on no state outline at all ---------------------------------------------
    # Natural Earth no longer holds India, so a hex that falls on no geoBoundaries state outline is
    # water (or foreign land), never Indian land. Such a hex surrounded by Indian land is one of
    # three things: the two country outlines disagree along the international border, coastal sea
    # below sea level, or - the case that would mean a hole in the map - land that no state outline
    # covers. Only the last is a coverage gap, and it is reported here rather than drawn as sea.
    border_gaps, sea_gaps, holes = [], [], []
    for i in range(grid.size):
        if owner[i] >= 0:
            continue
        if sum(1 for j in grid.neighbours(i) if owner[j] >= 0) < 4:
            continue
        m, _ = mean_std(stats_all[i])
        if any(owner[j] == FOREIGN for j in grid.neighbours(i)):
            border_gaps.append(i)
        elif m is not None and m > 0 and sea_share(i) < TIDAL_SEA_SHARE:
            # land by the sliver rule, but the sliver fix left it sea: a hole in the map
            holes.append(i)
        else:
            sea_gaps.append(i)
    print(f"    {len(border_gaps) + len(sea_gaps) + len(holes)} hexes on no state outline surrounded by Indian land: "
          f"{len(border_gaps)} on the border, {len(sea_gaps)} coastal sea below sea level, "
          f"{len(holes)} holes inside India: {holes}")

    # --- elevation, water depth classes and relief -------------------------------------------------
    elev = [0] * grid.size
    relief = [FLAT] * grid.size
    elev_max = [0] * grid.size  # highest land sample (m): snow on high ranges whose mean is held down by valleys
    valley_floor = 0
    no_elev = 0
    for i in range(grid.size):
        if water[i] == LAND:
            m, sd = mean_std(stats_land[i])
            if m is None:
                m, sd = mean_std(stats_all[i])
                m = None if m is None else max(m, 0.0)
            if m is None:
                no_elev += 1
                continue  # elev 0, flat
            elev[i] = round(m)
            relief[i] = classify_relief(max(m, 0.0), sd)
            if relief[i] in (HILLS, MOUNTAINS) and is_valley_floor(samples_land[i]):
                relief[i] -= 1  # mostly flat lowland with a range at one edge (the Central Valley's rim)
                valley_floor += 1
            if samples_land[i]:
                elev_max[i] = max(0, round(max(samples_land[i])))
        else:
            m, _ = mean_std(stats_all[i])
            if m is None:
                no_elev += 1
                elev[i] = -4000  # outside the elevation window: assume deep ocean
            elif water[i] != LAKE and below_sea[i]:
                elev[i] = round(below_sum[i] / below_sea[i])  # sea: mean depth of the samples under water
            else:
                elev[i] = min(round(m), 0)
            if water[i] == OCEAN:
                near_land = any(water[j] == LAND for j in grid.neighbours(i))
                water[i] = COAST if near_land or elev[i] > COAST_DEPTH_M else OCEAN
    print(f"    {no_elev} hexes without elevation samples; {valley_floor} valley-floor hexes eased one relief class")

    # --- land cover: ESA WorldCover first, OSM landuse where it has nothing ----------------------
    shapes = [(p, r) for p, g in osm["features"] if (r := _rings_of(g))]
    shapes += [(p, r) for p, g in osm_nat["features"] if (r := _rings_of(g))]
    del osm, osm_nat
    cover_idx = _CoverIndex(shapes, proj)
    del shapes
    wc_idx = _WorldCoverIndex(load_interim("worldcover"), proj)
    lattice = hex_lattice(HEX_RADIUS_KM, COVER_STEP_KM)
    cover = [0] * grid.size
    pct = {k: [0] * grid.size for k in PCT_KEYS}
    for i in range(grid.size):
        if owner[i] < 0:
            continue  # sea and foreign hexes carry no cover, as in usaciv
        cx, cy = grid.center(*grid.col_row(i))
        samples = []
        for ox, oy in lattice:
            cid = wc_idx.locate(cx + ox, cy + oy) or cover_idx.locate(cx + ox, cy + oy)
            if cid:
                samples.append(((cx + ox, cy + oy), cid))
        cid, counts = india_cover.cover_at(samples)
        cover[i] = cid
        total = len(samples)  # the points that landed on land cover, not the sum of the group counts
        if total:
            for key, n in counts.items():
                pct[key][i] = round(100 * n / total)
    print(f"    {len(lattice)} cover points per hex; {sum(1 for c in cover if c)} hexes with cover")

    # --- rivers ----------------------------------------------------------------------------------
    # Lake centerlines are kept only where they cross land hexes (reservoirs narrower than half a hex),
    # so rivers don't stop in the middle of land; over water hexes they go.
    def on_land(pt):
        c = grid.cell_at(*pt)
        return c >= 0 and water[c] == LAND

    by_river: dict[tuple, list] = {}
    for r in ne["rivers"]:
        if r["rank"] > 8:
            continue
        line = [proj(lon, lat) for lon, lat in r["line"]]
        if (r.get("featurecla") or "").startswith("Lake Centerline"):
            parts = [run for p in clip_polyline(line, width, height) for run in land_runs(p, on_land)]
        else:
            parts = clip_polyline(line, width, height)
        by_river.setdefault((r["name"], r["rank"]), []).extend(parts)
    rivers = []
    for (name, rank), parts in by_river.items():
        for piece in join_lines(parts):
            if sum(math.dist(a, b) for a, b in zip(piece, piece[1:])) < 1.0:
                continue  # a corner clipped down to nothing
            pts = simplify(piece, 4.0)
            if len(pts) >= 2:
                rivers.append({"name": name, "rank": rank, "pts": [round(v, 1) for p in pts for v in p]})
    print(f"    {len(rivers)} rivers drawn")

    cover_table = [{"id": 0, "key": "none", "name": "None", "rule": "Water, foreign land, or land with neither an ESA WorldCover class nor an OSM land-use polygon."}] + [
        {"id": cid, "key": key, "name": name, "color": color, "rule": rule}
        for cid, key, name, color, rule in india_cover.COVER
    ]
    tables = {
        "water": WATER_TABLE,
        "relief": RELIEF_TABLE,
        "cover": cover_table,
        "notes": {"water": WATER_NOTE, "relief": RELIEF_NOTE, "cover": COVER_NOTE,
                  "districts": DISTRICT_NOTE},
    }
    states_out = [{"code": s["code"], "abbr": s["abbr"], "name": s["name"], "since": s["since"]} for s in states]

    # The rebuild from the Census's tehsil figures has to land on the published figure: a
    # difference is a district whose people are not where the census says they are. It is
    # printed for that district and stops the build.
    check_rebuild(districts, rebuilt, published, elsewhere_tehsils)
    without = sum(1 for x in districts if people[x["code"]]["population"] is None)
    print(f"    {sum(people[x['code']]['population'] or 0 for x in districts):,} people on the map "
          f"({without} district(s) without a published figure)")

    districts_out = [
        {"code": x["code"], "district_code": x["code"], "name": x["name"], "state_code": x["state_code"],
         "since": None, **people[x["code"]]}
        for x in districts
    ]
    write_web(
        "world.json",
        {
            "version": 2,
            "grid": grid.to_dict(),
            "width": round(width, 1),
            "height": round(height, 1),
            "margin": MARGIN_KM,
            "owner": owner,
            "district": district,
            "elev": elev,
            "elev_max": elev_max,
            "water": water,
            "relief": relief,
            "cover": cover,
            "pct": pct,
            "tables": tables,
            "states": states_out,
            "districts": districts_out,
            "rivers": rivers,
        },
    )
    save_interim(
        "_world",
        {
            "grid": grid.to_dict(),
            "projection": proj.to_dict(),
            "owner": owner,
            "district": district,
            "district_samples": district_samples,
            "placed_districts": [
                {"code": item["code"], "name": item["name"], "cell": item["cell"],
                 "state": states[item["state"]]["code"],
                 "displaced": districts[item["displaced"]]["code"] if item["displaced"] >= 0 else None,
                 "snapped": item["snapped"], "distance_km": item["distance_km"]}
                for item in placed],
            "states": [s["code"] for s in states],
            "districts": [x["code"] for x in districts],
            "water": water,
            "cover": cover,
            "pct": pct,
        },
    )


def check(web_dir: Path) -> list[tuple[str, str]]:
    """District coverage: how many districts own at least one hex, and how much land a hex carries."""
    path = Path(web_dir) / "world.json"
    if not path.exists():
        return [("NOTE", "world.json not built (run: build world --deps)")]
    world = json.loads(path.read_text())
    grid = HexGrid(**world["grid"])
    owner, district = world["owner"], world["district"]
    hex_km2 = 2.598 * grid.radius ** 2
    seen: dict[int, int] = {}
    for i, d in enumerate(district):
        if d >= 0 and owner[i] >= 0:
            seen[d] = seen.get(d, 0) + 1
    covered = [i for i, c in enumerate(world["cover"]) if c]
    mix = ""
    if covered:
        mix = ", ".join(
            f"{k} {sum(world['pct'][k][i] for i in covered) / len(covered):.0f}%"
            for k in world["pct"] if sum(world["pct"][k][i] for i in covered)
        )
        # Barren and ice carry no pct group, so the shares above leave them out and never add up to
        # 100 %. Say how much of the map they are instead of leaving the remainder unexplained.
        barren = sum(1 for i in covered if world["cover"][i] == COVER_ID["barren"])
        ice = sum(1 for i in covered if world["cover"][i] == COVER_ID["ice"])
        mix += (f"; {barren + ice} of those hexes are barren ({barren}) or ice ({ice}): those two "
                f"classes carry no pct group, so the shares leave them out")
    # The district populations the conservation check reads: the same numbers check.py's
    # district_population() takes from these rows, and the Census's own figures beside them.
    rows = [row for row in world["districts"] if isinstance(row, dict)]
    people = [row for row in rows if _is_number(row.get("population"))]
    total = sum(row["population"] for row in people)
    published_total = sum(row["population_2011"] for row in rows if _is_number(row.get("population_2011")))
    if people:
        published_note = (f"; the Census published {published_total:,} for the 2011 districts themselves, and "
                          f"{len(rows) - len(people)} district(s) carry no population") if published_total else ""
        district_line = ("PASS", f"world.json: {len(people)} of {len(rows)} districts carry a 2011 census "
                                f"population — {total:,} people in all{published_note}")
    else:
        district_line = ("NOTE", "world.json: no district carries a 2011 census population yet")
    return [
        ("PASS", f"world.json: {len(world['states'])} states, {len(world['districts'])} districts, "
                 f"{sum(1 for o in owner if o >= 0)} Indian land hexes"),
        district_line,
        ("NOTE", f"world.json: {len(seen)} districts own at least one hex "
                 f"(of {len(world['districts'])}); mean {hex_km2:.0f} km² per hex"),
        ("NOTE", f"world.json: land cover over the {len(covered)} hexes that have one — {mix}"),
    ]
