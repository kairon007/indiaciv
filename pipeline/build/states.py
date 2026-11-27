"""States: the money each state makes, the workers behind the yields, and the ranks.

**What a state row carries.** The same economic shape a city and the nation carry
(`pipeline/check.py`'s `_check_econ`), so the browser's state panel and the yield cards
work unchanged: the population, the workers, the five yields, the jobs, the state
domestic product and the ranks among the 36.

**The money.** MoSPI's state-wise gross state domestic product at current prices, in rupees
crore, for one financial year — the latest year for which MoSPI publishes a figure for
every state in its table (`pipeline/sources/mospi_gsdp.py`). The per-capita income is that
figure over the state's people: `₹ crore × 10⁷ ÷ population`. Two units publish no state
domestic product in that table — Lakshadweep and Dadra and Nagar Haveli and Daman and
Diu — so their `gsdp` is **null**, never 0.

**The people.** The Census of India's own 2011 count, taken from today's 767 districts
(the `_districts` interim), so the population on the map is the population of the area the
map draws. Every state is checked against the 2011 census districts it came from, and the
difference is printed where the states were reorganised after 2011: Telangana and Andhra
Pradesh, Jammu & Kashmir and Ladakh, and the merge of Dadra and Nagar Haveli with Daman
and Diu.

**The workers.** The 2011 census's main-worker categories, counted for today's states. The
census counted 640 districts in 2011 and India has 36 states today, so the two are
reconciled through the district crosswalk: a 2011 district that today lies in one state is
counted whole, and a 2011 district that today straddles two states — Khammam, between
Andhra Pradesh and Telangana — is split between them in proportion to the people each
state's tehsils hold. That split is an estimate, and the states it touches say so in their
`note`.

**What is null, and why.**

* `growth` and `growth_years` are null. The growth window this build uses is the census's
  own 2001-2011 decade, which must end at the nation file's year; MoSPI's state-wise table
  publishes no population series, and the census's 2001 figures are not in this build, so
  there is no published rate to put in the window. A rate is never invented and never 0.
* `sector_mix` is null. MoSPI publishes each state's total state domestic product, not
  the split of it between agriculture, industry and services.
* `median_income`, `median_rent`, `home_value`, `unemployment` and `rent_burden` are null:
  India publishes none of them for its states, and the keys stay in the shape so the
  browser's panels do not have to special-case them.
* `science` and `culture` are null until the AISHE and C-01 tables land.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from ..core.store import load_interim, load_interim_payload, write_web
from .india_yields import YIELD_KEYS

REQUIRES = ["_world", "_districts", "india_districts", "census_pca", "census_pca_sub", "mospi_gsdp"]
PRODUCES = ["states.json"]

STATE_COUNT = 36
CRORE = 10 ** 7  # rupees in a crore, so ₹ crore × 10⁷ is rupees

#: The Census's worker categories, as the `jobs` map names them.
JOBS = {
    "cultivators": "population_cultivators",
    "agricultural_labourers": "population_agricultural_labourers",
    "household_workers": "population_household_workers",
    "other_workers": "population_other_workers",
    "marginal_cultivators": "population_marginal_cultivators",
    "marginal_agricultural_labourers": "population_marginal_agricultural_labourers",
    "marginal_household_workers": "population_marginal_household_workers",
    "marginal_other_workers": "population_marginal_other_workers",
    "non_workers": "population_non_workers",
}

#: The yields that count workers, and the job categories each one sums.
YIELD_JOBS = {
    "food": ["cultivators", "agricultural_labourers"],
    "production": ["other_workers"],
}

PCT_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"]

NOTE_NO_GROWTH = (
    "No growth rate: the window this build uses is the census's own 2001-2011 decade, and "
    "MoSPI's state-wise table publishes no population series for it."
)
NOTE_SPLIT = (
    "Part of a 2011 census district that today lies in two states, so the workers are "
    "split in proportion to the people each state's tehsils hold."
)
NOTE_ZERO = (
    "The census of India counted no cultivators and no agricultural labourers here: the "
    "zero is a measured figure, not a missing one."
)


def per_capita(gsdp: float | None, population: int | None) -> float | None:
    """The state's income per person, in rupees: ₹ crore × 10⁷ ÷ population."""
    if gsdp is None or not population:
        return None
    return round(gsdp * CRORE / population)


def state_population(districts: list[dict]) -> dict[str, int]:
    """Each state's people: the sum of today's districts that belong to it."""
    out: dict[str, int] = defaultdict(int)
    for district in districts:
        if district.get("population") is not None:
            out[district["state"]] += district["population"]
    return dict(out)


def state_owners(districts: dict[str, dict], crosswalk: list[dict],
                 census_of_map_code: dict[str, str]) -> dict[str, list[str]]:
    """Which of today's states each 2011 census district belongs to."""
    owners: dict[str, set[str]] = defaultdict(set)
    for row in crosswalk:
        state = districts[row["current_code"]]["state"]
        for source in row.get("sources_2011") or []:
            code = census_of_map_code.get(source)
            if code:
                owners[code].add(state)
    return {code: sorted(states) for code, states in owners.items()}


def split_weights(owners: dict[str, list[str]], crosswalk: list[dict],
                  districts: dict[str, dict], tehsil_population: dict[tuple, int]) -> dict[str, dict[str, int]]:
    """The share of a 2011 census district that each of today's states holds.

    Only the districts that today straddle two states need a split; the share is the
    population of the tehsils each state's districts hold of that 2011 district.
    """
    weights: dict[str, dict[str, int]] = {}
    for code, states in owners.items():
        if len(states) < 2:
            continue
        share: dict[str, int] = defaultdict(int)
        for row in crosswalk:
            state = districts[row["current_code"]]["state"]
            for tehsil in row.get("tehsils") or []:
                if len(tehsil) < 2 or tehsil[1] != code:
                    continue
                share[state] += tehsil_population.get(tuple(tehsil)) or 0
        if sum(share.values()):
            weights[code] = dict(share)
    return weights


def attribute_counts(counts: dict[str, dict], owners: dict[str, list[str]],
                     weights: dict[str, dict[str, int]]) -> dict[str, dict[str, int]]:
    """The census's counts, for today's states.

    A 2011 district that today lies in one state is counted whole. One that straddles two
    states is split between them in proportion to the weights.
    """
    out: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for code, row in counts.items():
        states = owners.get(code) or []
        if not states:
            continue
        if len(states) == 1:
            for key, value in row.items():
                out[states[0]][key] += value or 0
            continue
        share = weights.get(code) or {}
        total = sum(share.values()) or 1
        for state in states:
            part = share.get(state, 0) / total
            for key, value in row.items():
                out[state][key] += round((value or 0) * part)
    return {state: dict(values) for state, values in out.items()}


def land_shares(world: dict, index: int) -> dict | None:
    """Mean world `pct` (0..100) over the state's cells with land-cover samples, as 0..1."""
    pct, cover, owner = world.get("pct"), world.get("cover"), world["owner"]
    if not pct or not cover:
        return None
    cells = [i for i, o in enumerate(owner) if o == index and cover[i]]
    if not cells:
        return None
    return {k: round(sum(pct[k][i] for i in cells) / len(cells) / 100, 3) for k in PCT_KEYS}


def state_worker_counts(interims: dict) -> dict[str, dict]:
    """The census's own counts, for today's states.

    `interims` maps an interim name to its data: "census_pca", "_districts",
    "census_pca_sub" and "india_districts".
    """
    table = interims["_districts"]
    districts = {row["district_code"]: row for row in table["districts"]}
    crosswalk = table["crosswalk"]["rows"]
    census_of_map_code = {row["code"]: row["censuscode"]
                          for row in interims["india_districts"]["districts"]}
    tehsil_population = {(row["state_code"], row["district_code"], row["subdistrict_code"]):
                         row["population"] or 0 for row in interims["census_pca_sub"]["subdistricts"]}
    owners = state_owners(districts, crosswalk, census_of_map_code)
    weights = split_weights(owners, crosswalk, districts, tehsil_population)
    fields = set(JOBS.values())
    counts = {row["code"]: {field: row.get(field) for field in fields}
              | {"population_workers": row.get("population_workers")}
              for row in interims["census_pca"]["districts"]}
    return attribute_counts(counts, owners, weights)


def worker_yields(count: dict) -> dict:
    """The worker yields of one state: food (cultivators + agricultural labourers) and
    production (the other workers)."""
    jobs = {name: count.get(field) for name, field in JOBS.items()}
    yields = {}
    for key, names in YIELD_JOBS.items():
        values = [jobs.get(name) for name in names]
        yields[key] = None if any(v is None for v in values) else sum(values)
    return yields


def state_yields(interims: dict) -> dict[str, dict]:
    """The states' worker yields, recomputed from the census's own counts.

    The gate calls this to tell a real zero — a small sample the census really published
    as 0 — from a bug (a missing figure written as 0).
    """
    return {abbr: worker_yields(count) for abbr, count in state_worker_counts(interims).items()}


def build_states(states_meta: list[dict], population: dict[str, int], workers: dict[str, dict],
                 money: dict[str, dict], vintage: str, year: str, financial_year: str,
                 land: dict[str, dict] | None = None, split_states: set[str] | None = None) -> list[dict]:
    """The states file's rows: one per state, in the order the map draws them."""
    rows = []
    for index, meta in enumerate(states_meta):
        abbr = meta["abbr"]
        count = workers.get(abbr) or {}
        jobs = {name: count.get(field) for name, field in JOBS.items()}
        yields = {key: None for key in YIELD_KEYS}
        yields.update(worker_yields(count))
        gsdp = money.get(abbr, {}).get("gsdp")
        yields["gold"] = gsdp
        notes = []
        if abbr in (split_states or ()):
            notes.append(NOTE_SPLIT)
        if yields["food"] == 0:
            notes.append(NOTE_ZERO)
        notes.append(NOTE_NO_GROWTH)
        rows.append({
            "code": meta["code"],
            "abbr": abbr,
            "name": meta["name"],
            "population": population.get(abbr),
            "employed": count.get("population_workers"),
            "yields": yields,
            "jobs": jobs,
            "median_income": None,
            "median_rent": None,
            "home_value": None,
            "unemployment": None,
            "rent_burden": None,
            "gdp": gsdp,
            "gdp_year": year,
            "growth": None,
            "growth_years": None,
            "gsdp": gsdp,
            "gsdp_vintage": vintage,
            "gsdp_financial_year": financial_year,
            "per_capita": per_capita(gsdp, population.get(abbr)),
            "sector_mix": None,
            "vintage": f"2011 census; {vintage}",
            "ranks": {},
            "land": (land or {}).get(abbr),
            "energy": None,
            "note": " ".join(notes),
        })
    for key in YIELD_KEYS:
        ranked = sorted((r for r in rows if r["yields"][key] is not None),
                        key=lambda r: -r["yields"][key])
        for rank, row in enumerate(ranked, 1):
            row["ranks"][key] = rank
        for row in rows:
            row["ranks"].setdefault(key, None)
    return rows


def build() -> None:
    world = load_interim("_world")
    table = load_interim("_districts")
    pca = load_interim("census_pca")
    sub = load_interim("census_pca_sub")
    bounds = load_interim("india_boundaries")
    money = load_interim("mospi_gsdp")
    vintage = load_interim_payload("mospi_gsdp")["vintage"]

    districts = {row["district_code"]: row for row in table["districts"]}
    crosswalk = table["crosswalk"]["rows"]
    states_meta = bounds["states"]
    if len(states_meta) != STATE_COUNT:
        raise RuntimeError(f"the map has {len(states_meta)} states, not {STATE_COUNT}")
    if [s["code"] for s in states_meta] != world["states"]:
        raise RuntimeError("the states of the boundaries and of the map are not in the same order")

    # The census's own counts, for today's states.
    interims = {
        "census_pca": pca,
        "_districts": table,
        "census_pca_sub": sub,
        "india_districts": load_interim("india_districts"),
    }
    owners = state_owners(districts, crosswalk,
                          {row["code"]: row["censuscode"] for row in interims["india_districts"]["districts"]})
    weights = split_weights(owners, crosswalk, districts,
                             {(row["state_code"], row["district_code"], row["subdistrict_code"]):
                              row["population"] or 0 for row in sub["subdistricts"]})
    workers = state_worker_counts(interims)
    population = state_population(table["districts"])
    gsdp_rows = {row["name"]: row for row in money["states"]}
    name_of = {state["name"]: state["abbr"] for state in states_meta}
    money_by_abbr = {}
    for name, row in gsdp_rows.items():
        abbr = name_of.get(name)
        if abbr is None:
            raise RuntimeError(f"the SDP table names {name!r}, which is not a state of the map")
        money_by_abbr[abbr] = row

    financial_year = money["year"]
    year = int(financial_year.split("-")[0]) + 1  # FY 2022-23 ends in 2023
    land = {states_meta[index]["abbr"]: land_shares(world, index) for index in range(len(states_meta))}
    split_states = {state for code, states_of in owners.items() if len(states_of) > 1
                    for state in states_of}
    states = build_states(states_meta, population, workers, money_by_abbr, vintage,
                           year, financial_year, land, split_states)

    # The 2011 census's own state totals, against the population of today's states.
    by_2011_state = defaultdict(int)
    state_of_code = {}
    for row in pca["districts"]:
        by_2011_state[row["state_code"]] += row["population"] or 0
        state_of_code[row["code"]] = row["state_code"]
    sources_of = defaultdict(set)
    for code, states_of in owners.items():
        for state in states_of:
            sources_of[state].add(state_of_code[code])
    for state in states:
        old = sorted(sources_of.get(state["abbr"], ()))
        if len(old) == 1:
            difference = (state["population"] or 0) - by_2011_state[old[0]]
            if difference:
                print(f"    ! {state['abbr']} holds {state['population']:,} people, the census's own "
                      f"state row for {old[0]} says {by_2011_state[old[0]]:,} — {difference:+d}")
        elif old:
            print(f"    ! {state['abbr']} holds {state['population']:,} people; it was formed from the "
                  f"2011 census districts of {', '.join(old)}")

    write_web("states.json", states)
    no_gsdp = [s["abbr"] for s in states if s["gsdp"] is None]
    print(f"    {len(states)} states, {vintage} ({financial_year})"
          + (f"; no state domestic product for {', '.join(no_gsdp)}" if no_gsdp else ""))


def check(web_dir) -> list[tuple[str, str]]:
    """Report on the states file this builder writes."""
    path = Path(web_dir) / "states.json"
    if not path.exists():
        return [("NOTE", "states.json is not built yet")]
    states = json.loads(path.read_text())
    money = [s for s in states if s.get("gsdp") is not None]
    total = sum(s["gsdp"] for s in money)
    years = sorted({s.get("gsdp_financial_year") for s in money if s.get("gsdp_financial_year")})
    return [
        ("PASS", f"states.json: {len(states)} states, {len(money)} with a state domestic product"),
        ("NOTE", f"states.json: the states' state domestic product sums to {total:,.0f} rupees crore"
                 + (f" for {', '.join(years)}" if years else "")),
    ]
