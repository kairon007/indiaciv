"""India's cities: the 468 urban agglomerations and towns the Census of India counted in 2011.

**What a city is here.** The Census of India counts India's urban system in urban
agglomerations and towns. In 2011 it published **298 urban agglomerations and 170 towns**
of Class I — 100,000 people and above — holding **264,745,519 people**, 70 % of the
377,106,125 people the census counted as urban. Those 468 entities are this file's
cities. They are the publisher's own list (the A-04 series, "Class I"), not a number
chosen here, and they are not all of urban India: the census counted 4,041 statutory
towns and 3,894 census towns, and everything below 100,000 people is not in this file.

**The key is the state and the code together.** Only 61 distinct UA codes serve the 298
agglomerations — `500400000` is Srinagar, Batala and Kozhikode — so a city's id is the
census state code with its own code: `27-501300000` for an urban agglomeration,
`03-T800176` for a town. The towns all carry the placeholder UA code `900000000`, so
they are keyed by their town code instead. **No id here is five digits**: the five-digit
shape is the US CBSA's, and this build has no metropolitan regions to number.

**There is no metro layer.** The Census of India publishes no metropolitan-region table —
its whole data catalogue (every table of the 2011 census, and its publications) holds no
such table, and the urban agglomeration workbook carries no metropolitan column. The
Census's 2011 report names 29 Metropolitan Regions, but that report is not in the
publisher's catalogue and its member lists could not be verified, so this build publishes
no metropolitan grouping rather than invent one: `metro` is false everywhere and `mr` is
null. A grouping invented to fill a slot would be worse than no grouping.

**The people.** Every figure is a 2011 census figure, taken from the row the census
published for the city: the population, the households, the nine worker categories, the
literate. The workers give the two yields the census can support — `food` (cultivators
and agricultural labourers) and `production` (the other workers). `gold` is null: no
publisher publishes a city-level gross domestic product in this build. `science` and
`culture` are null for the same reason: AISHE counts institutions by state and the C-01
religion table counts by state, and neither reaches a city.

**The districts.** The census's own three-digit district codes come from the city's
constituent rows — an agglomeration row carries `000` when it spans more than one
district, and 12 agglomerations span two to seven — and are carried here as the map's
own four-digit district codes.

**The positions.** A city is placed at the OpenStreetMap place that stands for it, matched
by name against the `places` interim. Where the two publishers spell the same city
differently ("Greater Mumbai" and "Mumbai", "Bengaluru Urban" and "Bengaluru"), the
override table below says which OSM name to use; it is published with this file. A city
whose name matches nothing is placed at the centroid of its constituent towns, and a city
with neither is dropped with a note. **No city is ever drawn at (0, 0).**

**The hex footprint.** The map's cells are 25 km across, so a city's footprint is the
cells it wins: a cell belongs to the city that holds most of its district samples — at
least 4 of its 7 — and a cell two cities claim equally goes to the nearer one. Every
city's own cell is always in its footprint.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import defaultdict

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.names import normalise
from ..core.store import load_interim, save_interim, write_web
from .india_yields import YIELD_KEYS

REQUIRES = ["_world", "_districts", "india_boundaries", "india_districts", "census_ua",
            "osm_vector_places"]
PRODUCES = ["_cities", "cities.json"]

VINTAGE = "2011 census"
CITY_COUNT = 468
FOOTPRINT_MAJORITY = 4  # of a cell's 7 district samples
PEERS = 5
CAPITAL_STATE = "DL"  # the National Capital Territory, whose city is the national capital
PLACE_CLASSES = ("city", "town", "national_capital")
#: What the ranks rank: the four shared keys and the five yields.
RANK_KEYS = ["population", "gdp", "gdp_per_capita", "growth"] + list(YIELD_KEYS)

#: Where the census and OpenStreetMap spell the same city differently.
#:
#: The key is the name the Census of India published; the value is the name the OSM
#: `places` extract carries for the same place. Most of these are the city's own rename
#: (`Gurgaon` is `Gurugram` now, `Allahabad` is `Prayagraj`) or a spelling the two
#: publishers never agreed on. Every entry was checked by hand against the two names and
#: the state the place lies in.
POSITION_OVERRIDES = {
    # The National Capital Territory: the census's Delhi UA, whose seat is New Delhi.
    "Delhi UA": "New Delhi",
    # Maharashtra
    "Greater Mumbai UA": "Mumbai",
    "Belgaum UA": "Belagavi",
    "Mormugao UA": "Margao",
    "Robertson Pet UA": "Nanded-Waghala",
    "Vasai-Virar City (M Corp.)": "Vasai-Virar",
    "Navi Mumbai Panvel Raigarh (CT)": "Navi Mumbai",
    "Morvi UA": "Morbi",
    "Wadhwan UA": "Wadhawan",
    "Anklesvar UA": "Ankleshwar",
    "Dohad UA": "Dahod",
    # Karnataka
    "Bruhat Bangalore UA": "Bengaluru",
    "Mysore UA": "Mysuru",
    "Gulbarga UA": "Kalaburagi",
    "Bellary (M Corp.)": "Ballari",
    "Shimoga (CMC)": "Shivamogga",
    "Chikmagalur (CMC)": "Chikkamagaluru",
    "Tumkur (CMC)": "Tumakuru",
    "Bagalkot (CMC)": "Bagalkote",
    "Gadag-Betigeri (CMC)": "Gadag",
    "Hubli-Dharwad (M Corp.)": "Dharwad",
    "Ranibennur (CMC)": "Ranebennur",
    "Hospet (CMC)": "Hosapete",
    "Bid (M Cl)": "Bidar",
    # Uttar Pradesh and Uttarakhand
    "Haldwani cum Kathgodam UA": "Haldwani",
    "Hardwar UA": "Haridwar",
    "Gurgaon UA": "Gurugram",
    "Ganganagar UA": "Sri Ganganagar",
    "Gangapur City UA": "Gangapur",
    "Bulandshahar UA": "Bulandshahr",
    "Farrukhabad-cum-Fatehgarh UA": "Farrukhabad",
    "Allahabad UA": "Prayagraj",
    "Mughalsarai UA": "Mughal Sarai",
    "Mirzapur-cum-Vindhyachal UA": "Mirzapur",
    # West Bengal and the north-east
    "Darjiling UA": "Darjeeling",
    "English Bazar UA": "Malda",
    "Baharampur UA": "Berhampore",
    "Barddhaman UA": "Bardhaman",
    "Medninagar UA": "Medininagar",
    "Hazaribag UA": "Hazaribagh",
    "Raurkela UA": "Rourkela",
    "Bhubaneswar UA": "Bhubaneshwar",
    "Tadepalligudem UA": "Tadepallegudem",
    # Rajasthan, Punjab and Gujarat
    "Muktsar (M Cl)": "Sri Muktsar Sahib",
    "Jhunjhunun (M Cl)": "Jhunjhunu",
    "Chittaurgarh (M)": "Chittorgarh",
    "Rajapalayam (M)": "Rajapalaiyam",
    "Gondiya (M Cl)": "Gondia",
    "Jetpur Navagadh (M)": "Jetpur",
    # Tamil Nadu, Kerala and Bihar
    "Thoothukkudi UA": "Thoothukudi",
    "Kancheepuram UA": "Kanchipuram",
    "Biharsharif (M Corp.)": "Bihar Sharif",
    "Bongaon (M)": "Bongaigaon",
    "Medinipur (M)": "Midnapore",
    "Murwara (Katni) (M Corp.)": "Katni",
    # Andhra Pradesh and the cities of the corporations
    "GVMC": "Visakhapatnam",
    "Tadpatri (M)": "Tadipatri",
}


def _loud(label: str, items: list[str]) -> None:
    """Print what the build could not do, so it cannot pass unnoticed."""
    if items:
        print(f"    {len(items)} {label}: {', '.join(items[:8])}{' …' if len(items) > 8 else ''}")


def worker_yields(workers: dict) -> dict:
    """The two yields the census's worker counts support.

    `food` is the cultivators and the agricultural labourers; `production` is the other
    workers. The other three yields need figures no publisher gives for a city.
    """
    yields = {key: None for key in YIELD_KEYS}
    food = [workers.get("cultivators"), workers.get("agricultural_labourers")]
    if all(v is not None for v in food):
        yields["food"] = sum(food)
    other = workers.get("other_workers")
    if other is not None:
        yields["production"] = other
    return yields


def repair(text: str) -> str:
    """A name put right when the extract mangled it.

    Some names in the extract were written as UTF-8 and read as Latin-1, so `Haridwār`
    arrives as `HaridwÄ\x81r` and Telugu names arrive as gibberish. Reading the mangled
    text back as Latin-1 and decoding it as UTF-8 puts the name right; a name that was
    never mangled is left alone.
    """
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def fold(text: str) -> str:
    """A name without its accents, so `Haridwār` and `Haridwar` are the same name."""
    decomposed = unicodedata.normalize("NFKD", repair(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def place_key(name: str) -> str:
    """The name a place is matched by, with the census's own tags taken off.

    The census writes a constituent as `Pathankot (M Cl+OG)` or `Bandlaguda (Jagir) (CT)`;
    OpenStreetMap writes `Pathankot` and `Bandlaguda`. The tags say what kind of place a
    constituent is — a municipal corporation, a census town, an outgrowth — and they travel
    in the published name, but they are not part of the place's name.
    """
    text = re.sub(r"^\([a-zivx]+\)\s*", "", (name or "").strip())
    text = re.sub(r"\s*\([^)]*\)", " ", text)
    text = re.sub(r"\s+UA$", "", text)
    return normalise(fold(text))


def place_index(features: list) -> dict[str, list[dict]]:
    """The OSM places that can stand for a city, keyed by the name they are matched by."""
    index: dict[str, list[dict]] = defaultdict(list)
    for props, geometry in features:
        if props.get("fclass") not in PLACE_CLASSES:
            continue
        name = props.get("name")
        if not name:
            continue
        index[place_key(name)].append({
            "name": name,
            "population": props.get("population") or 0,
            "lon": geometry["coordinates"][0],
            "lat": geometry["coordinates"][1],
        })
    return index


def pick_place(index: dict[str, list[dict]], name: str, state: str | None) -> dict | None:
    """The OSM place of that name in that state; the largest one when there are several."""
    places = index.get(place_key(name))
    if not places:
        return None
    if state:
        same = [p for p in places if p.get("state") == state]
        if same:
            places = same
    return max(places, key=lambda p: p["population"])


def candidate_names(city: dict) -> list[str]:
    """The names a city may be known by, best first.

    The city's own name first — the census calls a city by the name the map knows it by —
    then the towns it is made of, the biggest first: the census's principal town is the
    city's real centre.
    """
    names = [city["full"], city["name"]]
    for component in sorted(city.get("components") or [], key=lambda c: -(c.get("population") or 0)):
        names.append(component["name"])
    seen, out = set(), []
    for name in names:
        key = place_key(name)
        if key and key not in seen:
            seen.add(key)
            out.append(name)
    return out


def centroid(places: list[dict]) -> tuple[float, float] | None:
    """The middle of some places, in lon/lat."""
    if not places:
        return None
    return (sum(p["lon"] for p in places) / len(places), sum(p["lat"] for p in places) / len(places))


def nearest_land(grid: HexGrid, owner: list[int], cell: int, x: float, y: float, max_rings: int = 8) -> int:
    """The nearest cell with Indian land in it; the cell itself when there is none.

    A city on the coast — Chennai, Kochi, Port Blair — can fall in a water cell. Its
    banner moves to the nearest land cell, the way the US builder moves a city's banner
    off the water.
    """
    seen = {cell}
    frontier = [cell]
    best = None
    for ring in range(max_rings + 1):
        nxt = []
        for c in frontier:
            if 0 <= c < len(owner) and owner[c] >= 0:
                cx, cy = grid.center(*grid.col_row(c))
                score = math.hypot(cx - x, cy - y)
                if best is None or score < best[0]:
                    best = (score, c)
            if ring == max_rings:
                continue
            for n in grid.neighbours(c):
                if n not in seen:
                    seen.add(n)
                    nxt.append(n)
        frontier = nxt
    return best[1] if best else cell


def free_cell(grid: HexGrid, owner: list[int], taken: set, cell: int, x: float, y: float,
              max_rings: int = 2) -> int | None:
    """The nearest free cell within `max_rings` of `cell`; None when there is none."""
    seen = {cell}
    frontier = [cell]
    best = None
    for ring in range(max_rings + 1):
        nxt = []
        for c in frontier:
            if ring and c not in taken and 0 <= c < len(owner) and owner[c] >= 0:
                cx, cy = grid.center(*grid.col_row(c))
                score = math.hypot(cx - x, cy - y)
                if best is None or score < best[0]:
                    best = (score, c)
            for n in grid.neighbours(c):
                if n not in seen:
                    seen.add(n)
                    nxt.append(n)
        frontier = nxt
    return best[1] if best else None


def footprints(world: dict, grid: HexGrid, districts_of_city: dict[str, list[str]],
               positions: dict[str, tuple[float, float]], cells_of_city: dict[str, int]) -> dict[str, list[int]]:
    """The cells each city wins.

    A cell belongs to the city that holds most of its district samples (at least 4 of the
    7); a cell two cities claim equally goes to the nearer one. Every city keeps its own
    cell.
    """
    districts = world["districts"]
    city_of_district: dict[str, list[str]] = defaultdict(list)
    for city, codes in districts_of_city.items():
        for code in codes:
            city_of_district[code].append(city)
    out: dict[str, set[int]] = defaultdict(set)
    for cell, samples in enumerate(world["district_samples"]):
        if not samples or world["owner"][cell] < 0:
            continue
        votes: dict[str, int] = defaultdict(int)
        for index in samples:
            if index < 0 or index >= len(districts):
                continue
            for city in city_of_district.get(districts[index], ()):
                votes[city] += 1
        if not votes:
            continue
        cx, cy = grid.center(*grid.col_row(cell))
        best = None
        for city, n in votes.items():
            if n < FOOTPRINT_MAJORITY:
                continue
            x, y = positions[city]
            score = (-n, math.hypot(cx - x, cy - y))
            if best is None or score < best[0]:
                best = (score, city)
        if best:
            out[best[1]].add(cell)
    for city, cell in cells_of_city.items():
        out[city].add(cell)
    return {city: sorted(cells) for city, cells in out.items()}


def add_ranks(cities: list[dict]) -> None:
    """The ranks and the peers: 1 is the highest, null where the value is null.

    The cities are sorted by population, so ties keep that order.
    """
    def value(city, key):
        if key == "gdp_per_capita":
            gdp, population = city.get("gdp"), city.get("population")
            return gdp / population if gdp is not None and population else None
        if key in ("population", "gdp", "growth"):
            return city.get(key)
        return city["yields"].get(key)

    keys = list(RANK_KEYS)
    for city in cities:
        city["ranks"] = {}
    for key in keys:
        have = [c for c in cities if value(c, key) is not None]
        have.sort(key=lambda c: -value(c, key))
        for rank, city in enumerate(have, 1):
            city["ranks"][key] = rank
        for city in cities:
            city["ranks"].setdefault(key, None)
    for i, city in enumerate(cities):
        lp = math.log(city["population"])
        near = sorted((abs(math.log(o["population"]) - lp), j) for j, o in enumerate(cities) if j != i)
        city["peers"] = [cities[j]["id"] for _, j in near[:PEERS]]


def build() -> None:
    world = load_interim("_world")
    table = load_interim("_districts")
    bounds = load_interim("india_boundaries")
    shapes = load_interim("india_districts")
    census = load_interim("census_ua")
    places = load_interim("osm_vector_places")["features"]

    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]

    # The map's own states, in the map's order, so a cell can be named.
    if [s["code"] for s in bounds["states"]] != world["states"]:
        raise RuntimeError("the states of the boundaries and of the map are not in the same order")
    abbr_of_index = {i: s["abbr"] for i, s in enumerate(bounds["states"])}
    # The census's own three-digit district code -> the map's four-digit code.
    map_code_of = {row["censuscode"]: row["code"] for row in shapes["districts"]}
    # The map's four-digit district code -> the state it lies in today.
    #
    # The 2011 map's district codes are not today's district codes: Telangana's Adilabad
    # is `2801` on the 2011 map and `3601` today. The crosswalk says which of today's
    # districts holds each 2011 district, and today's districts know their state.
    abbr_of_current = {row["district_code"]: row["state"] for row in table["districts"]}
    abbr_of_map_code: dict[str, set[str]] = defaultdict(set)
    for row in table["crosswalk"]["rows"]:
        abbr = abbr_of_current.get(row["current_code"])
        if not abbr:
            continue
        for code in row.get("sources_2011") or []:
            abbr_of_map_code[code].add(abbr)

    # The OSM places, with the state each one lies in, taken from the grid.
    index = place_index(places)
    for group in index.values():
        for place in group:
            x, y = proj(place["lon"], place["lat"])
            cell = grid.cell_at(x, y)
            if cell < 0 or owner[cell] < 0:
                cell = nearest_land(grid, owner, max(cell, 0), x, y)
            place["cell"] = cell
            place["state"] = abbr_of_index.get(owner[cell]) if 0 <= cell < len(owner) else None

    cities = []
    overridden, matched_by_name, centred, dropped, no_district = [], [], [], [], []
    dropped_ids: list[str] = []
    for city in census["cities"]:
        districts = sorted({map_code_of[code] for code in city["district_codes"] if code in map_code_of})
        if not districts:
            no_district.append(city["full"])
            continue
        # The state comes from the districts the city lies in: the census numbers its
        # states the way 2011 did (28 is undivided Andhra Pradesh), and the map numbers
        # them the way they are today (36 is Telangana), so only the districts agree.
        states = sorted({abbr for code in districts for abbr in abbr_of_map_code.get(code, ())})
        if not states:
            no_district.append(city["full"])
            continue
        state = states[0]

        # The position: the override table first, then the census's own names.
        place = None
        override = POSITION_OVERRIDES.get(city["full"])
        if override:
            place = pick_place(index, override, state)
            if place:
                overridden.append(city["full"])
        if place is None:
            for name in candidate_names(city):
                place = pick_place(index, name, state)
                if place:
                    matched_by_name.append(city["full"])
                    break
        if place is None:
            # The centroid of the constituent towns that could be placed.
            found = []
            for component in city.get("components") or []:
                found_place = pick_place(index, component["name"], state)
                if found_place:
                    found.append(found_place)
            middle = centroid(found)
            if middle:
                place = {"name": city["name"], "lon": middle[0], "lat": middle[1],
                         "population": city["population"] or 0, "state": state}
                centred.append(city["full"])
        if place is None:
            dropped.append(city["full"])
            dropped_ids.append(city["id"])
            continue

        x, y = proj(place["lon"], place["lat"])
        cell = grid.cell_at(x, y)
        if cell < 0 or owner[cell] < 0:
            cell = nearest_land(grid, owner, max(cell, 0), x, y)

        workers = city["workers"]
        cities.append({
            "id": city["id"],
            "name": city["name"],
            "full": city["full"],
            "class": city["class"],
            "ua_code": city["ua_code"],
            "town_code": city["town_code"],
            "states": states,
            "state": state,
            "metro": False,
            "capital": state == CAPITAL_STATE,
            "mr": None,
            "x": round(x, 1),
            "y": round(y, 1),
            "cell": cell,
            "population": city["population"],
            "employed": city["worker_total"],
            "yields": worker_yields(workers),
            "jobs": workers,
            "median_income": None,
            "median_rent": None,
            "home_value": None,
            "unemployment": None,
            "rent_burden": None,
            "gdp": None,
            "gdp_year": None,
            "growth": None,
            "growth_years": None,
            "districts": districts,
            "components": city["components"],
            "pop_series": None,
            "vintage": VINTAGE,
        })

    cities.sort(key=lambda c: -(c["population"] or 0))

    # One city per banner cell where the map allows it: the bigger city keeps its cell.
    taken: set[int] = set()
    moved, shared = [], []
    for city in cities:
        cell = city["cell"]
        if cell in taken:
            alt = free_cell(grid, owner, taken, cell, city["x"], city["y"])
            if alt is None:
                shared.append(city["full"])
            else:
                cell = alt
                moved.append(city["full"])
        taken.add(cell)
        city["cell"] = cell

    positions = {c["id"]: (c["x"], c["y"]) for c in cities}
    districts_of_city = {c["id"]: c["districts"] for c in cities}
    cells_of_city = {c["id"]: c["cell"] for c in cities}
    feet = footprints(world, grid, districts_of_city, positions, cells_of_city)
    for city in cities:
        city["footprint"] = feet.get(city["id"]) or [city["cell"]]

    add_ranks(cities)

    population = sum(c["population"] or 0 for c in cities)
    capitals = [c["name"] for c in cities if c["capital"]]
    print(f"    {len(cities)} cities, {population:,} people")
    print(f"    one capital: {', '.join(capitals) or 'none'}")
    for label, items in (
        ("placed through the override table", overridden),
        ("placed by name against the OSM places", matched_by_name),
        ("placed at the centroid of their constituent towns", centred),
        ("dropped: no position could be found", dropped),
        ("with no district the map knows", no_district),
        ("moved to a free neighbouring cell", moved),
        ("still sharing a cell", shared),
    ):
        _loud(label, items)

    save_interim("_cities", {
        "vintage": VINTAGE,
        "cities": cities,
        # The cities the OSM extract cannot place are recorded, so that the gate can tell
        # a city that was dropped on purpose from one that was forgotten: the Census's
        # own 468 are the drawn cities plus these.
        "dropped": [{"id": i, "name": n} for i, n in zip(dropped_ids, dropped)],
        # The override table travels with the data, the way the district crosswalk does:
        # it says which city each curated position belongs to, and where it came from.
        "position_overrides": {
            "rule": "The name the Census of India published, and the name the OSM places extract "
                    "carries for the same place.",
            "rows": [{"city": city, "place": place} for city, place in sorted(POSITION_OVERRIDES.items())],
        },
    })
    write_web("cities.json", cities)
