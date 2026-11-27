"""Plan 2's acceptance cross-checks — the eight numbers that have to agree.

The design's §15.2 lists the cross-checks that decide whether "India in numbers" is
done. Each one is a line in the gate, and each one is a *real* comparison between
two independent figures: the census's own count and the states' own total, the
state-wise domestic product and the nation's, the Census's urban table and the
cities this build draws. None of them compares a file with itself.

    state populations sum to 1.21 billion            ±0.1 %
    district populations sum to the state total       exact
    MoSPI GSDP sums to the nation's figure            ±0.5 % (not independent — see below)
    UA populations sum to the Census's urban total   exact (see below)
    hex land area per district vs the 2011 area      ±2 % (a national aggregate — see below)
    every district world.district names is in districts.json   exact
    every lens value is null or a finite number       exact
    no 0 written as a stand-in for unknown            exact

**Two of the eight are not independent comparisons, and say so.**

*The GSDP line.* MoSPI's workbook publishes a state-wise table and **no national
row**, so there is no second, independent figure to check the sum against. This
build's `nation.json` figure *is* the sum of the states' figures (see
`pipeline/build/nation.py`). The line therefore checks one thing only: that
`states.json` still agrees with the figure `nation.json` published when the
nation file was built. That can fail — edit a state's GSDP in `states.json` and
it does — but it is a consistency check between two of this build's own files,
not corroboration by a publisher, and the line says so in its own text.

*The area line.* The ±2 % is on the **national total**: the hexes' land against
the Census's areas, summed. It is not a per-district guarantee and cannot be:
a 25 km hex is about 1,624 km² and the average Indian district is about
4,990 km², so per-district resolution is geometrically impossible. The line
reports the per-district median deviation (about 6 %) and how many districts
agree within ±2 %, so no reader infers a per-district guarantee from it.

**Why a helper module and not a builder.** `pipeline/check.py` must not be edited
to make a failure pass, and the house rule is that a builder validates the files it
produces. These checks read *several* files at once — the states against the
districts, the cities against the census's own urban table — so they belong to no
single builder. `check.py` runs the `check(web_dir)` of every module in this
package, builders and helpers alike, so this module is picked up the same way
`lenses.py` and `states.py` are.

**Where the numbers come from.** Everything is read from `web/data/`, except two things the browser never sees: the
Census's own urban table (`census_ua`), which the city builder used and which holds the nine cities the OSM extract
cannot place, and the hex samples (`_world.district_samples`) that split a hex between the districts that touch it.
Those two are read from the project's own `data/interim`, where the builders wrote them. A missing interim is a NOTE,
never a FAIL: the gate must still run on a checkout that has not processed every source.

**What they run against.** These are cross-checks of *this* build's data, so they only run against it: a dataset that
is not India's map (the unit tests' synthetic one, say) gets a NOTE and no failures. The guard that decides this keys
on the **data's own content markers** — the Census's national total in `nation.json` and the map's own 640 Census-2011
districts in `world.json` — and not on the grid's geometry, so a change of the hex grid (Plan 3 contemplates a 20 km
one) does not switch the eight checks off. A dataset that carries this build's grid but has lost its content markers
fails loudly instead: skipping the checks there would hide a broken build behind a NOTE.

**The urban total, restated.** The Census of India counts 468 Class-I urban
entities holding 264,745,519 people — 70 % of the 377,106,125 people it counted
as urban. This build draws 459 of them, because the OSM extract has no place at
all for the other nine. So the check is not "the cities sum to the urban total"
(they cannot: 1 % of the urban population is in the nine that are not drawn) but
"the cities this build draws, plus the nine it drops with a note, are exactly
the Census's 468". That is an exact reconciliation, and it is the one that says
where every urban person went.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

from ..core.paths import INTERIM

# The tolerances the design's §15.2 sets.
POPULATION_TARGET = 1.21e9  # 1.21 billion people
POPULATION_TOLERANCE = 0.001  # ±0.1 %
GSDP_TOLERANCE = 0.005  # ±0.5 %
AREA_TOLERANCE = 0.02  # ±2 %

# The hex grid's own geometry: a pointy-top hex of the given radius covers
# 1.5·√3·r² km². The same figure the density lens and the conservation check use.
HEX_AREA_FACTOR = 1.5 * math.sqrt(3)

# This build's map: 77 × 101 hexes of 25 km. The cross-checks are about *this* build's
# data, so they only run against it. On any other dataset — the unit tests' synthetic
# one, say — they report a NOTE instead of failing a build that is not this one.
# The grid is only used to tell a broken build from someone else's dataset; it is never
# what decides whether the checks run (see `BUILD_MARKERS`).
BUILD_GRID = {"radius": 25.0, "cols": 77, "rows": 101}

# **This build's own content markers.** They are what says "this is India's 2011 census
# map, and these are the numbers that go with it": the Census's own national total, and
# the map's own 640 Census-2011 districts. They are content, not geometry, so a change to
# the hex grid does not touch them and the eight checks keep running when the grid
# changes. A dataset that keeps the grid but has lost these is *this* build with broken
# data, and it fails loudly rather than going quiet.
BUILD_MARKERS = {
    "nation.json": ("the Census's own national total", 1_210_854_977),
    "world.json": ("the map's own Census-2011 districts", 640),
}

# The figures that count people, money or land. A zero in one of them would say
# "nothing" where the truth is "nobody published this", so the contract says null.
# The yields and the worker categories are deliberately NOT here: they are the
# census's own published figures, and a state with no cultivators (Lakshadweep)
# publishes a zero, which is a real zero — the gate confirms such zeros against
# the source. A growth rate of 0 is a real rate too, so growth is not here either.
COUNT_FIGURES = {
    "states.json": ["population", "employed", "per_capita", "unemployment", "gsdp", "gdp",
                    "median_income", "median_rent", "home_value"],
    "districts.json": ["population", "population_2011", "area_km2", "land_km2", "density"],
    "cities.json": ["population", "employed", "median_income", "median_rent", "home_value",
                    "unemployment", "gdp"],
    "nation.json": ["population", "employed", "per_capita", "unemployment", "gdp",
                     "median_income", "median_rent", "home_value"],
    "world.json": ["population", "population_2011", "area_km2"],
}


# ---------------------------------------------------------------- helpers


def _read(path: Path):
    """The JSON at `path`, or None when it is not there."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return None


def _interim(name: str):
    """A builder's interim, or None when it has not been processed."""
    return _read(INTERIM / f"{name}.json")


def _number(value) -> bool:
    """True for a real number (not a bool, not NaN, not infinity)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _rows(doc, columns_key="columns", rows_key="rows") -> list[dict]:
    """A column-oriented document as a list of dicts."""
    if not isinstance(doc, dict):
        return []
    columns = doc.get(columns_key) or []
    out = []
    for row in doc.get(rows_key) or []:
        if isinstance(row, list) and len(row) == len(columns):
            out.append(dict(zip(columns, row)))
    return out


def _pct(value: float) -> str:
    """A ratio's departure from 1, in words as well as in figures."""
    if abs(value) < 5e-7:
        return "the same figure"
    return f"{value:+.2%}"


# ---------------------------------------------------------------- the checks


def _check_state_population(states: list[dict], nation: dict) -> list[tuple[str, str]]:
    """The states' populations add up to 1.21 billion, and to the census's own total."""
    people = [s for s in states if _number(s.get("population"))]
    if not people:
        return [("NOTE", "states.json: no state carries a population")]
    total = sum(s["population"] for s in people)
    ratio = total / POPULATION_TARGET
    if abs(ratio - 1) > POPULATION_TOLERANCE:
        return [("FAIL", f"states.json: the {len(people)} states hold {total:,} people, "
                        f"{_pct(ratio - 1)} against 1.21 billion (tolerance ±{POPULATION_TOLERANCE:.1%})")]
    lines = [("PASS", f"states.json: the {len(people)} states hold {total:,} people — "
                     f"{_pct(ratio - 1)} against 1.21 billion (tolerance ±{POPULATION_TOLERANCE:.1%})")]
    census = (nation.get("nation") or {}).get("population")
    if _number(census):
        if total == census:
            lines.append(("PASS", f"states.json: the states hold exactly the census's own national total "
                                  f"({census:,} people)"))
        else:
            lines.append(("FAIL", f"states.json: the states hold {total:,} people, the census's own total is "
                                  f"{census:,} — a difference of {total - census:+,d}"))
    return lines


def _check_district_population(states: list[dict], districts: list[dict], nation: dict) -> list[tuple[str, str]]:
    """Today's districts hold exactly what the states hold — district by district."""
    if not districts:
        return [("NOTE", "districts.json: no district rows to reconcile against the states")]
    by_state: dict[str, int] = defaultdict(int)
    for row in districts:
        if _number(row.get("population")):
            by_state[row.get("state") or ""] += row["population"]
    bad = []
    for state in states:
        abbr = state.get("abbr") or ""
        held = by_state.get(abbr, 0)
        if held != state.get("population"):
            bad.append(f"{abbr} {held:,} against {state.get('population'):,}")
    if bad:
        return [("FAIL", f"districts.json: today's {len(districts)} districts do not add up to the states' "
                        f"own totals — {'; '.join(bad[:6])}")]
    total = sum(by_state.values())
    census = (nation.get("nation") or {}).get("population")
    line = ("PASS", f"districts.json: today's {len(districts)} districts hold {total:,} people, "
                    f"the same as the {len(states)} states' own totals, district by district (exact)")
    if _number(census) and total != census:
        line = ("FAIL", f"districts.json: today's {len(districts)} districts hold {total:,} people, the "
                        f"census's own total is {census:,} — a difference of {total - census:+,d}")
    return [line]


def _check_gsdp(states: list[dict], nation: dict) -> list[tuple[str, str]]:
    """The states' domestic product against the nation's — which *is* the states' sum.

    MoSPI's workbook publishes a state-wise table and no national row, so there is no
    independent figure to corroborate the sum against: this build's `nation.json` figure
    is computed from the same states (see `pipeline/build/nation.py`). The line says so,
    and checks the one thing that can still be checked — that `states.json` still agrees
    with the figure `nation.json` published at build time.
    """
    money = [s for s in states if _number(s.get("gsdp"))]
    gdp = (nation.get("nation") or {}).get("gdp")
    if not money or not _number(gdp):
        return [("NOTE", "states.json/nation.json: no state domestic product to add up")]
    total = sum(s["gsdp"] for s in money)
    ratio = total / gdp
    missing = [s.get("abbr") or s.get("name") for s in states if s.get("gsdp") is None]
    note = f"; {', '.join(str(m) for m in missing)} publish none and are left out" if missing else ""
    if abs(ratio - 1) > GSDP_TOLERANCE:
        return [("FAIL", f"states.json: the {len(money)} states' domestic product sums to {total:,.0f} rupees "
                        f"crore, which no longer agrees with the nation's {gdp:,.0f} — {_pct(ratio - 1)} "
                        f"(tolerance ±{GSDP_TOLERANCE:.1%}). The nation's figure is the states' sum by "
                        f"construction, so this is states.json disagreeing with nation.json, not a "
                        f"disagreement with a publisher{note}")]
    return [("PASS", f"states.json: the nation's {gdp:,.0f} rupees crore is what the {len(money)} states' "
                     f"domestic product sums to — there is no independent national total in this build to "
                     f"corroborate it (MoSPI's workbook publishes none), so this line only checks that "
                     f"states.json still agrees with the figure nation.json published at build time: "
                     f"{total:,.0f} against {gdp:,.0f} ({_pct(ratio - 1)}, tolerance "
                     f"±{GSDP_TOLERANCE:.1%}){note}")]


def _check_cities(cities: list[dict]) -> list[tuple[str, str]]:
    """The cities this build draws, plus the nine it drops, are the Census's 468."""
    interim = _interim("census_ua")
    built = _interim("_cities")
    if not interim:
        return [("NOTE", "cities.json: the census_ua interim is not processed, so the cities cannot be "
                        "reconciled against the Census's own urban table")]
    table = (interim.get("data") or {}).get("cities") or []
    if not table:
        return [("NOTE", "cities.json: the census_ua interim carries no urban table")]
    published = sum(c.get("population") or 0 for c in table)
    drawn = {c.get("id"): c for c in cities}
    held = sum(c.get("population") or 0 for c in cities if _number(c.get("population")))
    # The cities the city builder could not place: its own record of them, so that a
    # city that was forgotten is not mistaken for one that was dropped on purpose.
    dropped_rows = ((built or {}).get("data") or {}).get("dropped") or []
    dropped = {row.get("id"): row for row in dropped_rows if isinstance(row, dict)}
    missing = [c for c in table if c.get("id") not in drawn and c.get("id") not in dropped]
    extra = [i for i in drawn if i not in {c.get("id") for c in table}]
    if missing or extra:
        detail = []
        if missing:
            detail.append(f"{len(missing)} of the Census's cities are neither drawn nor dropped"
                          f" ({', '.join(str(c.get('name')) for c in missing[:6])})")
        if extra:
            detail.append(f"{len(extra)} drawn cities are not in the Census's table")
        return [("FAIL", "cities.json: " + "; ".join(detail))]
    dropped_people = sum((c.get("population") or 0) for c in table if c.get("id") in dropped)
    if held + dropped_people != published:
        return [("FAIL", f"cities.json: the {len(drawn)} cities drawn hold {held:,} people and the "
                        f"{len(dropped)} dropped hold {dropped_people:,} — {held + dropped_people:,} "
                        f"against the Census's own {published:,} (a difference of "
                        f"{held + dropped_people - published:+,d})")]
    names = ", ".join(str(row.get("name")) for row in dropped.values())
    return [("PASS", f"cities.json: the {len(drawn)} cities drawn hold {held:,} people and the {len(dropped)} "
                     f"the OSM extract cannot place hold {dropped_people:,} — {held + dropped_people:,} in "
                     f"all, exactly the Census's own {published:,} for its {len(table)} Class-I urban entities"),
            ("NOTE", f"cities.json: the {len(dropped)} cities not drawn ({names}) have no place in the OSM "
                     f"extract; they are dropped with a note, not drawn at (0, 0)")]


def _check_area(world: dict, interim: dict | None) -> list[tuple[str, str]]:
    """The hex grid's land, district by district, against the Census 2011 areas."""
    samples = (interim or {}).get("data", {}).get("district_samples") if interim else None
    if not samples:
        return [("NOTE", "world.json: the _world interim carries no district samples, so the hex land area "
                        "cannot be measured against the Census's district areas")]
    grid = world.get("grid") or {}
    radius = grid.get("radius")
    if not _number(radius):
        return [("NOTE", "world.json: no grid radius, so the hex land area cannot be measured")]
    hex_area = HEX_AREA_FACTOR * radius ** 2
    codes = [d.get("district_code") for d in world.get("districts") or []]
    census_area = {d.get("district_code"): d.get("area_km2") for d in world.get("districts") or []}
    placed = {p.get("code") for p in (interim or {}).get("data", {}).get("placed_districts") or []}
    # A hex's land area is its full area times the share of its seven sample points
    # that fall on land; that land is split between the districts that sample it, in
    # proportion to the sample points each of them holds there.
    held: dict[int, float] = defaultdict(float)
    for cell_samples in samples:
        if not cell_samples:
            continue
        land = sum(1 for s in cell_samples if s >= 0)
        if not land:
            continue
        share = hex_area * land / len(cell_samples)
        hits: dict[int, int] = defaultdict(int)
        for s in cell_samples:
            if s >= 0:
                hits[s] += 1
        for index, n in hits.items():
            held[index] += share * n / land
    measured = 0.0
    published = 0.0
    deviations = []
    for index, code in enumerate(codes):
        area = census_area.get(code)
        if not _number(area) or code in placed:
            continue
        measured += held.get(index, 0.0)
        published += area
        if area:
            deviations.append(abs(held.get(index, 0.0) - area) / area)
    if not published:
        return [("NOTE", "world.json: no district carries a Census 2011 area to measure the hexes against")]
    ratio = measured / published
    if abs(ratio - 1) > AREA_TOLERANCE:
        return [("FAIL", f"world.json: the hexes give the districts {measured:,.0f} km² of land against the "
                        f"Census's {published:,.0f} km² — {_pct(ratio - 1)} (tolerance ±{AREA_TOLERANCE:.1%}; "
                        f"the tolerance is on the national total, not on each district)")]
    within = sum(1 for d in deviations if d <= AREA_TOLERANCE)
    median = sorted(deviations)[len(deviations) // 2] if deviations else 0.0
    placed_note = (f"; the {len(placed)} districts the grid cannot resolve are left out of both sides"
                   if placed else "")
    return [("PASS", f"world.json: the hexes give the districts {measured:,.0f} km² of land against the "
                     f"Census's {published:,.0f} km² — {_pct(ratio - 1)} (tolerance ±{AREA_TOLERANCE:.1%}); "
                     f"the tolerance is on the national total, not on each district — per district the "
                     f"median deviation is {median:.1%} and {within} of {len(deviations)} districts agree "
                     f"within {AREA_TOLERANCE:.0%} — a {radius:.0f} km hex cannot resolve a district smaller "
                     f"than itself{placed_note}")]


def _check_district_refs(world: dict, districts: list[dict], crosswalk: dict) -> list[tuple[str, str]]:
    """Every district the map names is a district of today's India."""
    if not districts:
        return [("NOTE", "districts.json: no rows to resolve the map's districts against")]
    codes = {row.get("district_code") for row in districts}
    reverse = crosswalk.get("reverse") or {}
    named = [d.get("district_code") for d in world.get("districts") or []]
    used = {d for d in (world.get("district") or []) if isinstance(d, int) and d >= 0}
    referenced = {named[i] for i in used if i < len(named)}
    # Every district the map names has to resolve, whether or not it owns a hex: the
    # map's own district list is what the browser looks a hex up in.
    missing = []
    for code in sorted(c for c in set(named) | referenced if c):
        targets = reverse.get(code) or []
        if not targets:
            missing.append(f"{code} has no current district")
        elif not set(targets) <= codes:
            missing.append(f"{code} -> {', '.join(t for t in targets if t not in codes)}")
    if missing:
        return [("FAIL", f"districts.json: {len(missing)} of the {len(set(named) | referenced)} districts "
                        f"world.json names are not in today's districts — {'; '.join(missing[:6])}")]
    return [("PASS", f"districts.json: every one of the {len(set(named) | referenced)} districts world.json "
                     f"names ({len(referenced)} of them referenced by a hex) resolves to a district of today's "
                     f"{len(districts)} (exact)")]


def _check_lens_values(lenses: dict, world: dict) -> list[tuple[str, str]]:
    """Every lens value is null or a finite number."""
    grid = world.get("grid") or {}
    cells = grid.get("cols", 0) * grid.get("rows", 0)
    bad = []
    for lens in lenses.get("lenses") or []:
        values = lens.get("values")
        if not isinstance(values, list):
            bad.append(f"{lens.get('id')} has no values")
            continue
        if cells and len(values) != cells:
            bad.append(f"{lens.get('id')} has {len(values)} values, the grid has {cells} cells")
        for i, v in enumerate(values):
            if v is None:
                continue
            if not _number(v):
                bad.append(f"{lens.get('id')}[{i}] is {v!r}")
                break
    if bad:
        return [("FAIL", f"lenses.json: {len(bad)} lens value(s) are neither null nor a finite number — "
                        f"{'; '.join(bad[:6])}")]
    return [("PASS", f"lenses.json: every value of all {len(lenses.get('lenses') or [])} lenses is null or a "
                     f"finite number (exact)")]


def _check_no_zero_stand_in(world: dict, states: list[dict], districts: list[dict],
                            cities: list[dict], nation: dict) -> list[tuple[str, str]]:
    """No figure that counts people, money or land is written as 0."""
    docs = {
        "states.json": states,
        "districts.json": districts,
        "cities.json": cities,
        "nation.json": [nation.get("nation") or {}],
        "world.json": world.get("districts") or [],
    }
    bad = []
    for name, figures in COUNT_FIGURES.items():
        rows = docs.get(name) or []
        for row in rows:
            for field in figures:
                value = row.get(field)
                if isinstance(value, (int, float)) and not isinstance(value, bool) and value == 0:
                    label = row.get("abbr") or row.get("name") or row.get("district_code") or "?"
                    bad.append(f"{name} {label}.{field}")
    if bad:
        return [("FAIL", f"{len(bad)} figure(s) are written as 0 where the contract says null — "
                        f"{', '.join(bad[:8])}")]
    return [("PASS", "no figure that counts people, money or land is written as 0 (exact); a missing "
                     "figure is null")]


# ---------------------------------------------------------------- the gate's lines


def _markers(world: dict, nation: dict) -> tuple[list[str], list[str]]:
    """This build's content markers: the ones the data carries, and the ones it does not.

    The markers are the Census's own national total and the map's own 640 Census-2011
    districts: content, not geometry. A dataset that carries neither is somebody else's
    (the unit tests' synthetic one, say); a dataset that carries one of them and has
    lost the other is this build with broken data.
    """
    held, missing = [], []
    if (nation.get("nation") or {}).get("population") == BUILD_MARKERS["nation.json"][1]:
        held.append(f"{BUILD_MARKERS['nation.json'][0]} in nation.json")
    else:
        missing.append(f"{BUILD_MARKERS['nation.json'][0]} in nation.json")
    if len(world.get("districts") or []) == BUILD_MARKERS["world.json"][1]:
        held.append(f"{BUILD_MARKERS['world.json'][0]} in world.json")
    else:
        missing.append(f"{BUILD_MARKERS['world.json'][0]} in world.json")
    return held, missing


def check(web_dir) -> list[tuple[str, str]]:
    """Plan 2's cross-checks, as gate lines. A missing file is a NOTE, never a FAIL."""
    web_dir = Path(web_dir)
    world = _read(web_dir / "world.json") or {}
    nation = _read(web_dir / "nation.json") or {}
    held, missing = _markers(world, nation)
    if missing:
        grid = world.get("grid") or {}
        this_grid = not any(grid.get(k) != v for k, v in BUILD_GRID.items())
        if this_grid:
            # This build's map, with data that no longer matches it. Skip the checks here
            # and the build would look green while eight cross-checks never ran.
            return [("FAIL", f"world.json is this build's {BUILD_GRID['cols']} × {BUILD_GRID['rows']} grid of "
                             f"{BUILD_GRID['radius']:.0f} km hexes, but the data does not carry "
                             f"{' or '.join(missing)} — the eight cross-checks cannot run, and skipping them "
                             f"would hide a broken build behind a note")]
        if held:
            # This build's data with something missing — not somebody else's dataset.
            return [("FAIL", f"the data carries {' and '.join(held)} but not {' or '.join(missing)} — this is "
                             f"this build's data with something missing, not another dataset, so the eight "
                             f"cross-checks cannot run")]
        # Another dataset: not this build's data, so the checks do not apply to it.
        return [("NOTE", "the cross-checks are about this build's data (the Census of India's 2011 map: its "
                         "own national total and its own 640 Census-2011 districts); this dataset carries "
                         "neither, so they are skipped")]
    states_doc = _read(web_dir / "states.json")
    states = states_doc if isinstance(states_doc, list) else []
    districts_doc = _read(web_dir / "districts.json") or {}
    districts = _rows(districts_doc)
    cities_doc = _read(web_dir / "cities.json")
    cities = cities_doc if isinstance(cities_doc, list) else []
    lenses = _read(web_dir / "lenses.json") or {}

    out: list[tuple[str, str]] = []
    if states:
        out += _check_state_population(states, nation)
    else:
        out.append(("NOTE", "states.json is not built yet"))
    if districts:
        out += _check_district_population(states, districts, nation)
    else:
        out.append(("NOTE", "districts.json is not built yet"))
    if states and nation:
        out += _check_gsdp(states, nation)
    if cities:
        out += _check_cities(cities)
    else:
        out.append(("NOTE", "cities.json is not built yet"))
    if world:
        out += _check_area(world, _interim("_world"))
    if world and districts:
        out += _check_district_refs(world, districts, districts_doc.get("crosswalk") or {})
    if lenses:
        out += _check_lens_values(lenses, world)
    out += _check_no_zero_stand_in(world, states, districts, cities, nation)
    return out
