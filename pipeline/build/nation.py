"""The nation: India's people, its work and its money, in one file.

`nation.json` is what the top bar reads: the population, the five yields and the
unemployment rate, plus the industry list behind the Employment panel. It is the
country's own economic shape — the same one a state has, at the scale of the country.

**The year is the census year.** India's census is a fixed year with nothing to
advance to, so `year` is 2011 and it is never a turn: the top bar prints the data's
vintage, not "Turn 2011".

**Every figure carries the vintage it came from.** The population and the workers are
the Census of India's 2011 count; the gold is MoSPI's state domestic product for
2022-23 (the states' figures, summed); the unemployment rate and the industry list
are the PLFS 2023-24 annual report; the institutions are AISHE 2023-24. `null` means
"not published", never zero.

**The industry breakdown is PLFS's, and PLFS publishes shares.** Its tables are
*percentage distributions* of usually working persons by NIC-2008 division; it
publishes no count of workers for an industry, and none is invented here. The
divisions' shares therefore sit in `jobs` beside the census's own worker categories,
and `jobs_unit` says which is which.
"""

from __future__ import annotations

import json

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from .india_yields import YIELDS as SHARED_YIELDS

REQUIRES = ["census_pca", "plfs", "aishe", "states.json", "districts.json"]
PRODUCES = ["nation.json"]

# The census year. India's only census so far, and a fixed one: nothing advances it.
CENSUS_YEAR = 2011
VINTAGE = "2011 census · Census of India"

# The five yields as the nation has them. The keys, icons, colours and the worker
# categories behind them come from the shared vocabulary in `india_yields.py`, so the
# browser's yield cards work unchanged; the units and the wording are the nation's.
#
#   food        cultivators + agricultural labourers (the census's main workers)
#   production  the "other workers": industry, trade, transport and services
#   gold        gross domestic product at current prices, ₹ crore
#   science     higher-education institutions — institutions, not research spending
#   culture     religious composition — composition, not attendance
YIELD_DESCRIPTIONS = {
    "food": "India's cultivators and agricultural labourers — the main workers the Census "
            "of India counted in 2011, from the Primary Census Abstract's main-worker "
            "categories. Caveat: 2011.",
    "production": "India's 'other workers': industry, trade, transport and services outside "
                  "the household (Census of India 2011 main workers). Broader than the US "
                  "'production'; the legend says so. Caveat: 2011.",
    "gold": "India's gross domestic product at current prices, in rupees crore (MoSPI's "
            "state-wise SDP, 2022-23). The national figure is the sum of the states' figures, "
            "which leaves out the union territories that publish no SDP of their own.",
    "science": "India's higher-education institutions (AISHE 2023-24). It counts institutions, "
               "not research spending — the label says 'Higher education'.",
    "culture": "India's religious composition (Census of India 2011, table C-01) and its "
               "protected monuments. Composition, not attendance. The composition is published "
               "with the religion table, so the figure is null until then.",
}
# The unit of each yield in the nation file. The shared vocabulary carries the US-era
# units; India's own are named here (the gate accepts them alongside the inherited ones).
YIELD_UNITS = {"food": "workers", "production": "workers", "gold": "inr",
               "science": "institutions", "culture": "people"}
# The publisher each yield's figure comes from. The browser shows it as the source of
# the yield's report, so it has to name the publisher the figure came from.
YIELD_SOURCES = {"food": "2011 census · Census of India", "production": "2011 census · Census of India",
                 "gold": "MoSPI SDP 2025", "science": "AISHE 2023-24",
                 "culture": "2011 census · Census of India"}


def _read_web(name: str):
    """A web data file, or None when it has not been built."""
    path = WEB_DATA / name
    if not path.exists():
        return None
    return json.loads(path.read_text())


def _census_totals(districts: list[dict]) -> dict:
    """The census's national totals: the people, and the workers by category."""
    fields = [
        "population", "population_workers", "population_main_workers",
        "population_cultivators", "population_agricultural_labourers",
        "population_household_workers", "population_other_workers",
        "population_marginal_workers", "population_marginal_cultivators",
        "population_marginal_agricultural_labourers", "population_marginal_household_workers",
        "population_marginal_other_workers", "population_non_workers",
    ]
    totals = {f: 0 for f in fields}
    for district in districts:
        for field in fields:
            totals[field] += district.get(field) or 0
    return totals


def _reconcile(population: int, states: list[dict], districts: list[dict]) -> None:
    """Check the national population against the states and today's districts.

    The census counted 640 districts; today's map has 767 of them, each carrying the
    2011 population of the tehsils it contains. Both have to add up to the same people.
    """
    for name, rows, key in (("states.json", states, "population"),):
        if not rows:
            continue
        held = sum(r.get(key) or 0 for r in rows)
        if held != population:
            print(f"    ! {name} holds {held:,} people, the census holds {population:,}"
                  f" — a difference of {held - population:+,d}")
        else:
            print(f"    {name}: {held:,} people — the same as the census")
    if districts:
        held = sum(r.get("population") or 0 for r in districts)
        if held != population:
            print(f"    ! today's {len(districts)} districts hold {held:,} people, the census holds"
                  f" {population:,} — a difference of {held - population:+,d}")
        else:
            print(f"    today's {len(districts)} districts: {held:,} people — the same as the census")


def _growth(states: list[dict]) -> tuple[float | None, list[int] | None]:
    """The nation's growth: the one window the states report, and the rate over it.

    India has one census, so there is no population series to grow along; the rate is
    the population-weighted mean of the states' rates over the window they share. With
    no window there is no rate: `null`, never a zero.
    """
    windows = {tuple(s["growth_years"]) for s in states
               if isinstance(s.get("growth_years"), list) and len(s["growth_years"]) == 2}
    if not windows:
        return None, None
    if len(windows) > 1:
        print(f"    ! the states report more than one growth window: {sorted(windows)} — the nation"
              " follows none of them")
        return None, None
    (window,) = windows
    if window[1] != CENSUS_YEAR:
        print(f"    ! the growth window ends in {window[1]}, but the nation's year is the census"
              f" year {CENSUS_YEAR}: the check wants them to agree")
    rates = [(s.get("population") or 0, s.get("growth")) for s in states
             if isinstance(s.get("growth"), (int, float))]
    people = sum(p for p, _ in rates)
    rate = round(sum(p * g for p, g in rates) / people, 4) if people and rates else None
    return rate, list(window)


def yields_definitions() -> list[dict]:
    """The five yields, as the nation defines them."""
    out = []
    for shared in SHARED_YIELDS:
        key = shared["key"]
        out.append({
            "key": key,
            "icon": shared["icon"],
            "emoji": shared["emoji"],
            "label": shared["label"],
            "color": shared["color"],
            "unit": YIELD_UNITS[key],
            "industries": list(shared.get("industries") or []),
            "source": YIELD_SOURCES[key],
            "description": YIELD_DESCRIPTIONS[key],
        })
    return out


def build() -> None:
    census = load_interim("census_pca")
    plfs = load_interim("plfs")
    aishe = load_interim("aishe")
    states = _read_web("states.json") or []
    districts_doc = _read_web("districts.json") or {}
    districts = districts_doc.get("rows") or []
    if districts and "population" in (districts_doc.get("columns") or []):
        districts = [{**dict(zip(districts_doc["columns"], row))} for row in districts]

    totals = _census_totals(census["districts"])
    population = totals["population"]
    print(f"    {population:,} people (the census's {len(census['districts'])} districts of 2011)")
    _reconcile(population, states, districts)

    # The gold: the states' own GSDP figures, summed. Two union territories publish no
    # SDP, so the sum leaves them out — and says so.
    gsdp = [s for s in states if isinstance(s.get("gsdp"), (int, float))]
    missing_gsdp = [s.get("abbr") or s.get("name") for s in states if s.get("gsdp") is None]
    gdp = round(sum(s["gsdp"] for s in gsdp), 2) if gsdp else None
    gdp_year = next((s.get("gdp_year") for s in states if s.get("gdp_year") is not None), None)
    gdp_vintage = next((s.get("gsdp_vintage") for s in states if s.get("gsdp_vintage")), None)
    if missing_gsdp:
        print(f"    the GSDP is the sum of the {len(gsdp)} states that publish one;"
              f" {', '.join(str(m) for m in missing_gsdp)} publish none and are left out")

    # The worker categories of the census, and the PLFS share of each NIC-2008 division.
    jobs = {
        "cultivators": totals["population_cultivators"],
        "agricultural_labourers": totals["population_agricultural_labourers"],
        "household_workers": totals["population_household_workers"],
        "other_workers": totals["population_other_workers"],
        "marginal_cultivators": totals["population_marginal_cultivators"],
        "marginal_agricultural_labourers": totals["population_marginal_agricultural_labourers"],
        "marginal_household_workers": totals["population_marginal_household_workers"],
        "marginal_other_workers": totals["population_marginal_other_workers"],
        "non_workers": totals["population_non_workers"],
    }
    jobs.update(plfs["jobs"])

    employed = totals["population_workers"]
    per_capita = round(gdp * 10_000_000 / population, 2) if gdp and population else None
    growth, growth_years = _growth(states)

    nation = {
        "population": population,
        "employed": employed,
        "yields": {
            "food": totals["population_cultivators"] + totals["population_agricultural_labourers"],
            "production": totals["population_other_workers"],
            "gold": gdp,
            "science": aishe.get("institutions"),
            "culture": None,  # the census's religious composition (table C-01)
        },
        "jobs": jobs,
        "median_income": None,   # India publishes no median household income in these sources
        "median_rent": None,     # and no rent series
        "home_value": None,      # and no house-price series
        "unemployment": plfs.get("unemployment"),
        "rent_burden": None,
        "gdp": gdp,
        "gdp_year": gdp_year,
        "growth": growth,
        "growth_years": growth_years,
        "per_capita": per_capita,
        "gsdp_vintage": gdp_vintage,
        "jobs_unit": "workers for the census's worker categories; "
                     + plfs.get("jobs_unit", "percent of usually working persons"),
        "jobs_note": plfs.get("jobs_note"),
        "vintage": VINTAGE,
    }
    doc = {
        "vintage": VINTAGE,
        "year": CENSUS_YEAR,
        "gdp_vintage": gdp_vintage,
        "nation": nation,
        "yields": yields_definitions(),
        "industries": plfs["industries"],
    }
    write_web("nation.json", doc)
    print(f"    gold {gdp:,.0f} ₹ crore ({gdp_vintage}), unemployment {plfs.get('unemployment')},"
          f" {len(plfs['industries'])} NIC-2008 divisions")
