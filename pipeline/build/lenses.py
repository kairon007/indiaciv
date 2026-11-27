"""Lenses = the overlays the map can be read through.

Every lens is one value per cell of the hex grid: `null` where the lens has nothing
to say. The grid is the Census 2011 map's 7,777 cells over the 640 districts the
census counted, and the numbers that colour the map are the numbers India's own
statistical instruments published -- never an estimate of today.

**How a district's number reaches the hexes.** Each hex is sampled at seven points
and each point falls in a district. A district's population is spread over the hexes
that sample it, in proportion to how many of its sample points each hex holds, so
every district's people are counted exactly once, and the density lens conserves
them: what the hexes carry adds up to the census's own national total. The fourteen
districts the grid is too coarse to resolve -- Delhi's three, Yanam, Mahe, Karaikal,
the island districts, Lakshadweep -- are placed by `world.py` on the hex at the centre
of their own outline, and `_world.placed_districts` says where; their people are
counted whole there.

**Four lenses are state-level.** `per_capita`, `poverty`, `faith` and
`faith_tradition` are published for states and union territories, not for districts:
they colour the states, and a district reads `null` with the lens's caveat. A state's
figure is never spread over a district, and a state the publisher leaves out is
never given a neighbour's figure.

**`null` never means `0`.** A district with no published figure keeps a null value.
A lens whose source could not be reached is not built at all, and the Almanac says
which and why: `degrees`, `veterans`, `amenities` and `income` are dropped for the
reasons the design gives, and `sdg_score`, `unemployment`, `disasters` and
`broadband` are not built because no machine-readable file for them was found.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.names import names_match, normalise
from ..core.store import load_interim, load_interim_payload, write_web
from .india_cover import COVER
from .states import per_capita, state_population

REQUIRES = ["_world", "_districts", "india_boundaries", "india_districts", "census_pca",
            "census_pca_sub", "mospi_gsdp", "census_religion", "niti_sdg", "nfhs5"]
PRODUCES = ["lenses.json"]

#: The sources whose lenses are built when their interim is there. A source that is
#: missing takes its lenses with it: the lens is not built, and the Almanac says so.
OPTIONAL = ("census_religion", "niti_sdg", "nfhs5")

GROUPS = [
    {"id": "people", "name": "People"},
    {"id": "prosperity", "name": "Prosperity"},
    {"id": "knowledge", "name": "Knowledge"},
    {"id": "life", "name": "Daily life"},
    {"id": "faith", "name": "Faith"},
    {"id": "land", "name": "Land"},
]

#: The lenses this build does not make, and why. The first four are the US build's
#: lenses the design drops; the rest are the ones whose source could not be read.
DROPPED = {
    "degrees": "no Indian equivalent at the same granularity; the literacy lens covers it",
    "veterans": "India keeps no register of veterans",
    "amenities": "no CDC PLACES equivalent; the poverty and health lenses replace it",
    "income": "the ACS income lens is dropped; NITI's per-capita income replaces it as "
              "per_capita, with a different definition",
    "sdg_score": "NITI's SDG India Index 2023-24 is published as 356 page images with no "
                 "text layer, and NITI publishes no machine-readable score file",
    "unemployment": "PLFS publishes the unemployment rate for India and for each state, but "
                    "this build carries India's figure only, and a national figure is never "
                    "spread over the map",
    "disasters": "no reachable NDMA or SDMA list of disaster declarations by district",
    "broadband": "no reachable TRAI or BharatNet file of broadband subscriptions by state",
}

# The state names the publishers write, against the map's own names. The map's names
# are the ISO 3166-2:IN ones; "&" reads as "and", so the spellings differ in the words
# and in how much of the unit they name.
STATE_ALIASES = {
    "NCT OF DELHI": "Delhi",
    "ANDAMAN & NICOBAR ISLANDS": "Andaman & Nicobar",
    "DADRA & NAGAR HAVELI": "Dadra and Nagar Haveli and Daman and Diu",
    "DAMAN & DIU": "Dadra and Nagar Haveli and Daman and Diu",
    "DADRA & NAGAR HAVELI & DAMAN & DIU": "Dadra and Nagar Haveli and Daman and Diu",
}

# The NFHS-5 indicators the health index is built from, all of them "higher is
# better", and the one the electricity lens shows.
HEALTH_INDICATORS = (
    "Births attended by skilled health personnel (%)",
    "Children age 12-23 months fully vaccinated based on information from either "
    "vaccination card or mother's recall (%)",
    "Population living in households with an improved drinkingwater source (%)",
    "Population living in households that use an improved sanitation facility (%)",
)
ELECTRICITY_INDICATOR = "Population living in households with electricity (%)"

# The faith lenses' categories: the communities the census counted. "Religion not
# stated" is what a person who answered no religion is recorded as, and it is never
# counted as a faith.
FAITH_CATEGORIES = [
    {"id": "hindu", "name": "Hindu", "color": "#e08b3a"},
    {"id": "muslim", "name": "Muslim", "color": "#4f7f4f"},
    {"id": "christian", "name": "Christian", "color": "#7a5ea8"},
    {"id": "sikh", "name": "Sikh", "color": "#b98b2e"},
    {"id": "buddhist", "name": "Buddhist", "color": "#c2703e"},
    {"id": "jain", "name": "Jain", "color": "#c0392b"},
    {"id": "other", "name": "Other religions", "color": "#8a8a8a"},
]

DOMAIN_NOTE = (" Colours span the 2nd–98th percentile of the hexes; values beyond are "
               "drawn at the end colours.")

STATE_LEVEL_NOTE = (" State level only: this figure is published for the states and union "
                    "territories, not for districts, so it colours the states and a "
                    "district reads null.")


# ---------------------------------------------------------------- helpers


def nice(v: float, up: bool) -> float:
    """v rounded outward (up or down) to 2 significant digits."""
    if v == 0:
        return 0
    mag = 10 ** (math.floor(math.log10(abs(v))) - 1)
    return round((math.ceil if up else math.floor)(v / mag) * mag, 10)


def percentile_domain(values: list, log: bool) -> list[float] | None:
    """[2nd, 98th] percentile of the non-null hex values, rounded outward; positive values only on a log scale."""
    vals = sorted(v for v in values if v is not None and (v > 0 or not log))
    if not vals:
        return None
    lo, hi = vals[int(0.02 * (len(vals) - 1))], vals[int(0.98 * (len(vals) - 1))]
    lo, hi = nice(lo, False), nice(hi, True)
    return [lo, hi] if hi > lo else [lo, nice(vals[-1], True)]


def spread(weights: list, cvals: list, digits: int) -> list:
    """Population-weighted mean of the district values over each hex's parts (None where no part has a value)."""
    out = [None] * len(weights)
    for i, parts in enumerate(weights):
        vals = [(cvals[k], p) for k, p in parts if cvals[k] is not None]
        wsum = sum(p for _, p in vals)
        if wsum:
            out[i] = round(sum(v * p for v, p in vals) / wsum, digits)
    return out


def _key(text: str) -> str:
    """A name reduced to comparable letters: '&' reads as 'and'."""
    return re.sub(r"[^A-Z0-9]", "", str(text).upper().replace("&", " AND "))


def state_lookup(states_meta: list[dict]) -> dict[str, int]:
    """The map's states, keyed by the name the publishers write for them."""
    return {_key(state["name"]): index for index, state in enumerate(states_meta)}


def resolve_state(name: str, by_key: dict[str, int]) -> int | None:
    """The map's state index for a publisher's name of a state; None when it names none."""
    name = str(name).strip()
    if name.upper().startswith("STATE - "):
        name = name[len("STATE - "):].strip()  # the census's own rows are titled "State - NAME"
    name = STATE_ALIASES.get(name.upper(), name)
    key = _key(name)
    if not key:
        return None
    if key in by_key:
        return by_key[key]
    # A publisher may name more of the unit than the map does ("Andaman & Nicobar
    # Islands" for "Andaman & Nicobar"): the name that starts the other is the same
    # state. Never a name too short to be told apart from another.
    for other, index in by_key.items():
        if len(other) >= 8 and (key.startswith(other) or other.startswith(key)):
            return index
    return None


def _district_key(name: str) -> str:
    """A district's name reduced to comparable words, without a publisher's bracket."""
    return normalise(re.sub(r"\(.*?\)", " ", str(name)))


def join_districts(map_districts: list[dict], other: list[dict], state_names: dict) -> dict[str, dict]:
    """The survey's districts and the map's, joined by name.

    The map's districts are the census's of 2011 and the survey's are its own of
    2019-21: they are joined by the name of the district, and a district whose name
    no survey district carries keeps no value. A name several districts share is
    settled by the state; a name that differs by a character is accepted when
    exactly one district is that close to it.
    """
    by_name = defaultdict(list)
    for district in map_districts:
        by_name[_district_key(district["name"])].append(district)
    out = {}
    for row in other:
        key = _district_key(row["name"])
        candidates = list(by_name.get(key) or [])
        if len(candidates) > 1:
            state = _key(row.get("state") or "")
            same = [c for c in candidates
                    if _key(state_names.get(c.get("state_code")) or "") == state]
            candidates = same or []
        if not candidates:
            close = [d for d in map_districts if names_match(key, _district_key(d["name"]))]
            if len(close) == 1:
                candidates = close
        if len(candidates) != 1:
            continue
        out[candidates[0]["code"]] = row
    return out


def health_index(districts: list[dict], indicators: tuple[str, ...]) -> dict[str, float | None]:
    """A health index per district: 100 + 10 × the mean z-score of the indicators.

    The indicators all read "higher is better", so the index does too: a district one
    standard deviation above the average on every one of them scores 110. The
    z-scores use the mean and the standard deviation over the districts that carry
    every indicator. A district missing one of them gets None — never an imputed
    value.
    """
    full = {d["code"]: d for d in districts
            if all(d["indicators"].get(name) is not None for name in indicators)}
    if not full:
        return {}
    stats = {}
    for name in indicators:
        vals = [d["indicators"][name] for d in full.values()]
        mean = sum(vals) / len(vals)
        stats[name] = (mean, math.sqrt(sum((v - mean) ** 2 for v in vals) / len(vals)))
    out = {}
    for district in districts:
        if district["code"] not in full:
            out[district["code"]] = None
            continue
        z = sum((district["indicators"][name] - stats[name][0]) / stats[name][1]
                if stats[name][1] else 0.0 for name in indicators)
        out[district["code"]] = round(100 + 10 * z / len(indicators), 1)
    return out


def dominant_tradition(counts: dict) -> int | None:
    """Index into FAITH_CATEGORIES of the community with the most adherents; None when nobody is counted."""
    best = max(range(len(FAITH_CATEGORIES)), key=lambda i: counts.get(FAITH_CATEGORIES[i]["id"], 0))
    return best if counts.get(FAITH_CATEGORIES[best]["id"], 0) > 0 else None


def _payload(name: str):
    """A source's interim payload, or None when it has not been fetched yet."""
    try:
        return load_interim_payload(name)
    except FileNotFoundError:
        return None


def _optional(name: str):
    """A source's interim payload, or None when it has not been fetched yet (and it says so)."""
    payload = _payload(name)
    if payload is None:
        print(f"    ! interim {name} missing: its lens is skipped (run: uv run python -m pipeline fetch {name} "
              f"&& uv run python -m pipeline process {name})")
    return payload


def state_values(values: dict[int, float | None], owner: list[int]) -> list:
    """A state's value on every hex of that state; None on the hexes of no state."""
    return [values.get(owner[i]) if owner[i] >= 0 else None for i in range(len(owner))]


# ---------------------------------------------------------------- the build


def build() -> None:
    world = load_interim("_world")
    table = load_interim("_districts")
    geometry = load_interim("india_districts")
    boundaries = load_interim("india_boundaries")
    pca = load_interim("census_pca")
    sub = load_interim("census_pca_sub")
    money = load_interim("mospi_gsdp")
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    samples = world["district_samples"]
    placed = world.get("placed_districts") or []
    hex_area = 1.5 * math.sqrt(3) * grid.radius ** 2
    states_meta = boundaries["states"]
    by_key = state_lookup(states_meta)

    # The map's districts, each with the census's own figures for it.
    census_of = {row["code"]: row for row in geometry["districts"]}
    pca_of = {row["code"]: row for row in pca["districts"]}
    districts = []
    for code in world["districts"]:
        row = census_of.get(code) or {}
        figures = pca_of.get(row.get("censuscode")) or {}
        people = figures.get("population")
        urban = figures.get("population_urban")
        districts.append({
            "code": code,
            "name": row.get("name"),
            "state_code": row.get("state_code"),
            "pop": people,
            "literacy": figures.get("literacy_rate"),
            "sex_ratio": figures.get("sex_ratio"),
            "urbanisation": (urban / people) if urban is not None and people else None,
        })

    # The people, spread over the hexes that sample their district.
    total_hits = Counter(k for s in samples for k in s if k >= 0)
    weights: list[list[tuple[int, float]]] = [[] for _ in range(grid.size)]
    for i, s in enumerate(samples):
        if not s:
            continue
        weights[i] = [(k, districts[k]["pop"] * hits / total_hits[k])
                     for k, hits in Counter(x for x in s if x >= 0).items()
                     if districts[k]["pop"] is not None]
    # The districts the grid cannot resolve are placed on the hex at the centre of
    # their own outline; their people are counted whole there.
    index_of = {code: k for k, code in enumerate(world["districts"])}
    for item in placed:
        k = index_of.get(item.get("code"))
        if k is None or districts[k]["pop"] is None:
            continue
        weights[item["cell"]].append((k, districts[k]["pop"]))
    people = [None] * grid.size
    density = [None] * grid.size
    for i, s in enumerate(samples):
        if not s or not weights[i]:
            continue
        land = sum(1 for x in s if x >= 0) or 1
        people[i] = sum(p for _, p in weights[i])
        density[i] = round(people[i] / (hex_area * land / len(s)), 2)
    held = sum(p for p in people if p)
    census_total = sum(d["pop"] for d in districts if d["pop"] is not None)
    print(f"    population on hexes {held:,.0f} of {census_total:,.0f} ({held / census_total:.4%})")

    lenses = [
        {
            "id": "density", "group": "people", "name": "Population", "icon": "l-people", "emoji": "👥",
            "unit": "people / km²", "format": "int", "scale": "log",
            "ramp": ["#1b1035", "#4b2377", "#9a3b8a", "#e0645e", "#f9b24a", "#fff3a8"], "higher_is": "neutral",
            "source": "census_pca",
            "note": "The census's own 2011 count, spread over the hexes that sample each district.",
            "description": "Residents per km² of land, from the census's own population for each of "
                           "the 640 districts of 2011, spread over the hexes that sample the district in "
                           "proportion to how much of the district each hex covers. The population is "
                           "conserved: the hexes carry the census's national total.",
            "values": density,
        },
        {
            "id": "literacy", "group": "knowledge", "name": "Literacy", "icon": "l-degrees", "emoji": "📖",
            "unit": "share of people aged 7 and above who can read and write", "format": "pct",
            "scale": "linear", "ramp": ["#10233f", "#1d4f7a", "#3f86b8", "#7fbcd4", "#c3e6e0", "#f2fbee"],
            "higher_is": "good", "source": "census_pca",
            "note": "The 2011 census, for people aged 7 and above.",
            "description": "The effective literacy rate the census published for each district: literates "
                           "aged 7 and above over the population aged 7 and above, weighted by population "
                           "over a hex's districts.",
            "values": spread(weights, [d["literacy"] / 100 if d["literacy"] is not None else None
                                        for d in districts], 4),
        },
        {
            "id": "sex_ratio", "group": "people", "name": "Sex ratio", "icon": "l-sex-ratio", "emoji": "⚖️",
            "unit": "females per 1,000 males", "format": "int", "scale": "linear",
            "ramp": ["#2b1a3d", "#4a3b7a", "#6f6aa8", "#9a9ec4", "#c6cbe0", "#f0f2f7"], "higher_is": "neutral",
            "source": "census_pca",
            "note": "The 2011 census, for the whole population.",
            "description": "Females per 1,000 males, as the census counted them for each district, "
                           "population-weighted over a hex's districts.",
            "values": spread(weights, [d["sex_ratio"] for d in districts], 0),
        },
        {
            "id": "urbanisation", "group": "people", "name": "Urban", "icon": "l-developed", "emoji": "🏙️",
            "unit": "share of the population living in urban areas", "format": "pct", "scale": "linear",
            "ramp": ["#2f2410", "#5a4a1c", "#8a7629", "#b5a341", "#d9cf8c", "#f4f1d8"],
            "higher_is": "neutral", "source": "census_pca",
            "note": "The 2011 census, on the census's own rural and urban halves.",
            "description": "The share of each district's people the census counted in its urban areas "
                           "(the census's own Urban rows over its Total row), population-weighted over a "
                           "hex's districts.",
            "values": spread(weights, [d["urbanisation"] for d in districts], 4),
        },
    ]

    lenses += state_lenses(money, table, states_meta, by_key, owner)
    lenses += district_lenses(districts, weights, sub)
    lenses.append(landcover_lens(world))

    for lens in lenses:
        if "domain" in lens:  # fixed by the lens itself (categorical, or a clamped scale)
            continue
        lens["domain"] = percentile_domain(lens["values"], lens["scale"] == "log")
        lens["description"] += DOMAIN_NOTE

    groups = [g for g in GROUPS if any(l["group"] == g["id"] for l in lenses)]
    vintages = []
    for name in ("census_pca", "mospi_gsdp", "census_religion", "niti_sdg", "nfhs5"):
        payload = _payload(name)
        if payload and payload.get("vintage") and payload["vintage"] not in vintages:
            vintages.append(payload["vintage"])
    write_web("lenses.json", {"vintage": "; ".join(vintages), "groups": groups, "lenses": lenses})


def state_lenses(money: dict, table: dict, states_meta: list[dict], by_key: dict[str, int],
                 owner: list[int]) -> list[dict]:
    """The lenses that are published for states: income per person, poverty and faith."""
    lenses = []

    # The income per person: the state's state domestic product over its people.
    population = state_population(table["districts"])
    gsdp_rows = {row["name"]: row for row in money["states"]}
    income = {}
    for index, state in enumerate(states_meta):
        row = gsdp_rows.get(state["name"])
        income[index] = per_capita(row.get("gsdp") if row else None, population.get(state["abbr"]))
    lenses.append({
        "id": "per_capita", "group": "prosperity", "name": "Per capita income", "icon": "l-income",
        "emoji": "💵", "unit": "₹ per person", "format": "int", "scale": "linear",
        "ramp": ["#231a08", "#4d3a10", "#7a5c1a", "#a8822b", "#cfab52", "#efd98f"], "higher_is": "good",
        "source": "mospi_gsdp",
        "note": "The state's gross state domestic product for 2022-23 over its people as the census "
                "counted them in 2011, so the year of the money and the year of the people do not "
                "match." + STATE_LEVEL_NOTE,
        "description": "The state's gross state domestic product at current prices for 2022-23 (MoSPI) "
                       "over the state's people as the 2011 census counted them, in rupees per person. Two "
                       "states publish no state domestic product in MoSPI's table, so their income per "
                       "person is null rather than zero." + STATE_LEVEL_NOTE,
        "values": state_values(income, owner),
    })

    # Poverty: NITI's headcount ratio for each state.
    mpi = _optional("niti_sdg")
    if mpi:
        values = {}
        for row in mpi["data"].get("states") or []:
            index = resolve_state(row["name"], by_key)
            if index is not None:
                values[index] = round(row["headcount_ratio"] / 100, 4)
        lenses.append({
            "id": "poverty", "group": "prosperity", "name": "Multidimensional poverty",
            "icon": "l-poverty", "emoji": "🥣",
            "unit": "share of the people multidimensionally poor", "format": "pct", "scale": "linear",
            "ramp": ["#03051a", "#4c1d4b", "#a11a5b", "#e83f3f", "#f69c73", "#faebdd"], "higher_is": "bad",
            "source": "niti_sdg",
            "note": "NITI's National MPI for 2019-21, from the NFHS-5 survey. The report estimates the "
                    "index for the states and publishes the district figures as maps, not as numbers."
                    + STATE_LEVEL_NOTE,
            "description": "The share of each state's people who are poor on three or more of the ten "
                           "indicators of NITI's National Multidimensional Poverty Index, for 2019-21 "
                           "(NFHS-5). The index is estimated for the states and union territories; the "
                           "district figures the report publishes are maps, not numbers this build can "
                           "carry, so a district reads null." + STATE_LEVEL_NOTE,
            "values": state_values(values, owner),
        })

    # Faith: the census's C-01 table, which is published for the states.
    religion = _optional("census_religion")
    if religion:
        merged: dict[int, dict] = {}
        for row in religion["data"].get("states") or []:
            index = resolve_state(row["name"], by_key)
            if index is None:
                continue
            entry = merged.setdefault(index, {"persons": 0, "communities": Counter()})
            entry["persons"] += row["persons"]
            for key, value in row["communities"].items():
                entry["communities"][key] += value
        share, tradition = {}, {}
        for index, entry in merged.items():
            total = entry["persons"]
            counts = {c["id"]: entry["communities"].get(c["id"], 0) for c in FAITH_CATEGORIES}
            largest = max(counts.values()) if counts else 0
            share[index] = round(largest / total * 100, 1) if total else None
            tradition[index] = dominant_tradition(counts)
        lenses.append({
            "id": "faith", "group": "faith", "name": "Faith", "icon": "l-faith", "emoji": "🙏",
            "unit": "residents in the largest religious community, per 100", "format": "float",
            "scale": "linear", "domain": [0, 100],
            "ramp": ["#1a1033", "#3d2466", "#6b3d8f", "#a5649c", "#d99a8f", "#f7dca0"],
            "higher_is": "neutral", "source": "census_religion",
            "note": "The census counted its own 2011 population by religious community for the states of "
                    "2011; the map's 36 states of today are not those units, so an undivided state is "
                    "shown for the state that continues it, and Ladakh and Telangana have none."
                    + STATE_LEVEL_NOTE,
            "description": "The share of each state's people in the largest of the religious communities "
                           "the census counted in 2011, per 100 residents. The table (C-01) is published "
                           "for the 35 states and union territories of 2011, so the map's 36 states are "
                           "served from those: Jammu & Kashmir and Andhra Pradesh carry the figures of "
                           "the undivided units of 2011, Dadra and Nagar Haveli and Daman and Diu are the "
                           "two of 2011 counted together, and Ladakh and Telangana have none and read "
                           "null." + STATE_LEVEL_NOTE,
            "values": state_values(share, owner),
        })
        lenses.append({
            "id": "faith_tradition", "group": "faith", "name": "Largest tradition",
            "icon": "l-faith-tradition", "emoji": "⛪",
            "unit": "largest religious community", "format": "category", "scale": "linear",
            "categories": FAITH_CATEGORIES, "ramp": [c["color"] for c in FAITH_CATEGORIES],
            "domain": [0, len(FAITH_CATEGORIES) - 1], "higher_is": "neutral",
            "source": "census_religion",
            "note": "The census's C-01 table, which is published for the states of 2011 and counts the "
                    "people who answered no religion in none of the communities." + STATE_LEVEL_NOTE,
            "description": "The religious community with the most people in each state, as the census "
                           "counted them in 2011 (C-01). A community counts only where the census "
                           "counted it: 'religion not stated' is not a community and is left out."
                           + STATE_LEVEL_NOTE,
            "values": state_values(tradition, owner),
        })
    return lenses


def district_lenses(districts: list[dict], weights: list, sub: dict) -> list[dict]:
    """The lenses the survey publishes for the districts: health and electricity."""
    nfhs = _optional("nfhs5")
    if not nfhs:
        return []
    # The survey's districts are joined to the map's by name; the state settles a name
    # several districts share.
    state_names = {row["state_code"]: row["name"] for row in sub["states"]}
    rows = nfhs["data"].get("districts") or []
    joined = join_districts(districts, rows, state_names)
    survey = {code: (row.get("indicators") or {}) for code, row in joined.items()}
    print(f"    {len(survey)} of the {len(districts)} districts joined to the survey's")

    index = health_index([{"code": code, "indicators": values} for code, values in survey.items()],
                         HEALTH_INDICATORS)
    out = []
    if index:
        out.append({
            "id": "health", "group": "life", "name": "Health", "icon": "l-uninsured", "emoji": "🩺",
            "unit": "index (100 = the average district)", "format": "float", "scale": "linear",
            "ramp": ["#3b0a1e", "#7a1f3d", "#b9534f", "#e3a35c", "#c9d97a", "#7ecf8e"],
            "higher_is": "good", "source": "nfhs5",
            "note": "The National Family Health Survey's own district figures for 2019-21, joined to the "
                    "census's districts of 2011 by name. A district the survey did not cover, or that it "
                    "names differently, has no value.",
            "description": "An index of the district's health, built from four of the National Family "
                           "Health Survey's own indicators for 2019-21: births attended by skilled health "
                           "personnel, children 12-23 months fully vaccinated, the population with an "
                           "improved drinking water source and the population with an improved sanitation "
                           "facility. The index is 100 + 10 × the mean z-score of the four, over the "
                           "districts that carry all four, so 110 is one standard deviation better than "
                           "average on all four.",
            "values": spread(weights, [index.get(d["code"]) for d in districts], 1),
        })
    electricity = [survey.get(d["code"], {}).get(ELECTRICITY_INDICATOR) for d in districts]
    out.append({
        "id": "electricity", "group": "life", "name": "Electricity", "icon": "l-electricity",
        "emoji": "💡", "unit": "share of the population living in a household with electricity",
        "format": "pct", "scale": "linear",
        "ramp": ["#0b0b12", "#23233a", "#3e3f63", "#63648c", "#9394b4", "#d6d6e6"], "higher_is": "good",
        "source": "nfhs5",
        "note": "The National Family Health Survey's own district figures for 2019-21, joined to the "
                "census's districts of 2011 by name. A district the survey did not cover has no value.",
        "description": "The share of each district's people who live in a household with electricity, as "
                       "the National Family Health Survey counted it for 2019-21, population-weighted over "
                       "a hex's districts.",
        "values": spread(weights, [v / 100 if v is not None else None for v in electricity], 4),
    })
    return out


def landcover_lens(world: dict) -> dict:
    """The land cover of each hex: ESA WorldCover's classes, as the map classifies them."""
    categories = [{"id": key, "name": name, "color": color} for _id, key, name, color, _rule in COVER]
    cover = world.get("cover") or []
    owner = world["owner"]
    values = [cover[i] - 1 if owner[i] >= 0 and cover[i] else None for i in range(len(owner))]
    return {
        "id": "landcover", "group": "land", "name": "Land cover", "icon": "l-forest", "emoji": "🛰️",
        "unit": "land cover class", "format": "category", "scale": "linear",
        "categories": categories, "ramp": [c["color"] for c in categories],
        "domain": [0, len(categories) - 1], "higher_is": "neutral",
        "source": "worldcover",
        "note": "ESA WorldCover for 2021, sampled inside each hex, with the OpenStreetMap land use as "
                "the fallback where WorldCover has no class.",
        "description": "The land cover that dominates each hex, in the map's own classes, which are "
                       "ESA WorldCover's 10 m classes for 2021 (with the OpenStreetMap land use and "
                       "natural polygons where WorldCover leaves a cell unmapped). The two forest "
                       "classes the sources cannot split never occur.",
        "values": values,
    }


# ---------------------------------------------------------------- the check


def check(web_dir) -> list[tuple[str, str]]:
    """The lenses this builder writes: presence, coverage and the lenses that are not built."""
    path = Path(web_dir) / "lenses.json"
    if not path.exists():
        return [("NOTE", "lenses.json is not built yet")]
    doc = json.loads(path.read_text())
    lenses = [l for l in doc.get("lenses", []) if isinstance(l, dict)]
    by_id = {l.get("id"): l for l in lenses}
    out = []
    for lens in lenses:
        values = lens.get("values") or []
        filled = sum(1 for v in values if v is not None)
        if not lens.get("note"):
            out.append(("FAIL", f"lens {lens.get('id')}: the legend caveat (note) is required"))
        if not lens.get("domain"):
            out.append(("FAIL", f"lens {lens.get('id')}: the domain is required"))
        out.append(("PASS", f"lens {lens.get('id')}: {filled} of {len(values)} hexes carry a value"))
    for lid, reason in DROPPED.items():
        if lid in by_id:
            continue
        out.append(("NOTE", f"lens {lid} is not built: {reason}"))
    return out
