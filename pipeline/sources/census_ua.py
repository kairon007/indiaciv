"""India's cities, as the Census of India counted them in 2011.

The Primary Census Abstract for urban agglomerations (PCA-UA) is the Census of India's own
count of India's urban system: one row per urban agglomeration, its constituent towns and
their outgrowths, with the people, the households and the workers of each.

**What a row counts.** The workbook's "Level" column says:

* `0` — the urban agglomeration itself. 298 of them in 2011.
* `1` — a constituent group of an agglomeration: a town with its outgrowths, a municipal
  corporation, a census town. 1,946 rows.
* `2` — a town or ward inside a group: an outgrowth, a part of a town. 902 rows.
* `3` — a corporation nested inside a group — Siliguri's, Hyderabad's Greater Hyderabad
  Municipal Corporation, Vijayawada's. 3 rows.
* blank — a town that is a city in its own right and belongs to no agglomeration. 170 rows.

The rows of one agglomeration follow it in the file, and the "UA Code" numbers them: a
group's code is the agglomeration's code plus a hundred, a town's code is its group's code
plus one. A row's parent is found by arithmetic on the code, never by name.

**The three level-3 rows are not cities.** Siliguri's corporation, Hyderabad's Greater
Hyderabad Municipal Corporation and Vijayawada's corporation lie *inside* their
agglomeration, and their people are counted again in the agglomeration's own row. They are
published as constituents, not as cities; counting them as cities would count 8.3 million
people twice.

**The key is the state and the code together.** Only 61 distinct UA codes serve the 298
agglomerations — `500400000` is Srinagar in Jammu & Kashmir, Batala in Punjab and Kozhikode
in Kerala — because the code numbers the agglomerations of one state from one. A city's
key is therefore the state code with the UA code, and the state code with the town code
for a town. Never the code alone.

**The districts of a city are its constituents'.** An agglomeration row carries
`DT Code` `000` when the agglomeration spans more than one district, so the districts are
taken from the rows of its constituents: 286 agglomerations lie in one district and 12
span two to seven.

**What is published.** One row per city — 298 urban agglomerations and 170 towns, the
468 entities the Census's own A-04 series lists as Class I (100,000 people and above),
holding 264,745,519 people. Every figure is a 2011 census figure and carries the vintage.
"""

from __future__ import annotations

import re

from ..core.source import Source, SourceInfo
from ._resource_util import download_checked, num, xlsx_records

FILE = "PCA11-UA-0000.xlsx"

# The official Census of India catalogue. The census host answers without a "www." prefix —
# "www.censusindia.gov.in" times out from the build machine.
URLS = (
    "https://censusindia.gov.in/nada/index.php/catalog/45261/download/48987/PCA11-UA-0000.xlsx",
)

SHEET = "Data"          # the sheet the data is on
HEADER_CELL = "Level"   # the header row is the first one that says what a row counts
VINTAGE = "2011 census"

#: The Class I cities the 2011 census published: urban agglomerations and towns.
AGGLOMERATION_COUNT = 298
TOWN_COUNT = 170
CITY_COUNT = AGGLOMERATION_COUNT + TOWN_COUNT
#: The people in them, as the Census's own A-04 (I) table counts them.
CLASS_I_POPULATION = 264745519

#: The census's worker categories, as the interim publishes them.
WORKERS = (
    "cultivators",
    "agricultural_labourers",
    "household_workers",
    "other_workers",
    "marginal_cultivators",
    "marginal_agricultural_labourers",
    "marginal_household_workers",
    "marginal_other_workers",
    "non_workers",
)

#: The workbook's column for each worker category.
WORKER_COLUMNS = {
    "cultivators": "MAIN_CL_P",
    "agricultural_labourers": "MAIN_AL_P",
    "household_workers": "MAIN_HH_P",
    "other_workers": "MAIN_OT_P",
    "marginal_cultivators": "MARG_CL_P",
    "marginal_agricultural_labourers": "MARG_AL_P",
    "marginal_household_workers": "MARG_HH_P",
    "marginal_other_workers": "MARG_OT_P",
    "non_workers": "NON_WORK_P",
}

#: The enumeration marker the workbook puts in front of a constituent's name ("(a) ", "(i) ").
MARKER = re.compile(r"^\([a-zivx]+\)\s*", re.IGNORECASE)
#: The " UA" the workbook writes at the end of an agglomeration's name.
UA_SUFFIX = re.compile(r"\s+UA$")
#: The tag the workbook writes after a town's name ("(M Corp.)", "(M Cl)", "(CT)").
TAG = re.compile(r"\s*\([^)]*\)\s*$")


def read_records(path) -> list[dict]:
    """The workbook's rows as dicts, keyed by the header's field names."""
    return list(xlsx_records(path, HEADER_CELL, SHEET))


def _count(text) -> int | None:
    """A count from the workbook; None where the cell is empty, never 0."""
    value = num(text)
    return int(value) if value is not None else None


def city_name(published: str) -> str:
    """The name of a city as the map shows it: the workbook's name without its tags.

    The Census writes `Greater Mumbai UA`, `Ludhiana (M Corp.)` and `S.A.S. Nagar UA`; the
    map shows `Greater Mumbai`, `Ludhiana` and `S.A.S. Nagar`. The workbook's own spelling
    travels on in the `full` field.
    """
    name = MARKER.sub("", (published or "").strip())
    name = UA_SUFFIX.sub("", name)
    name = TAG.sub("", name)
    return name.strip()


def full_name(published: str) -> str:
    """The name the workbook prints, with its enumeration marker taken off."""
    return MARKER.sub("", (published or "").strip())


def _workers(row: dict) -> dict:
    """The census's worker counts of one row."""
    return {name: _count(row.get(column)) for name, column in WORKER_COLUMNS.items()}


def blocks(records: list[dict]) -> list[dict]:
    """The workbook's rows grouped by the agglomeration they belong to.

    The rows of an agglomeration follow it in the file. Each block is
    `{"ua": the agglomeration row, "rows": its constituents}`.
    """
    out: list[dict] = []
    for row in records:
        level = row.get("Level")
        if level == "0":
            out.append({"ua": row, "rows": []})
        elif level in ("1", "2", "3") and out:
            out[-1]["rows"].append(row)
    return out


def direct_children(ua_code: str, rows: list[dict]) -> list[dict]:
    """The constituents of an agglomeration: the groups it is made of.

    A group's code is the agglomeration's code plus a hundred, so a row belongs to the
    agglomeration itself when its code is a multiple of a hundred above it; the rows under
    a group are that group's children.
    """
    base = int(ua_code)
    return [r for r in rows if (int(r["UA Code"]) - base) % 100 == 0]


def districts_of(rows: list[dict]) -> list[str]:
    """The districts a city lies in, as the census's three-digit national codes.

    An agglomeration's own row carries `000` when it spans more than one district, so the
    districts come from its constituents.
    """
    out = set()
    for row in rows:
        code = (row.get("DT Code") or "").strip()
        if code and code != "000":
            out.add(code)
    return sorted(out)


def _city_row(published: str, city_class: str, state_code: str, code: str,
              rows: list[dict], components: list[dict]) -> dict:
    """One city, in the shape the interim publishes it."""
    head = rows[0]
    return {
        "id": f"{state_code}-{code}",
        "name": city_name(published),
        "full": full_name(published),
        "class": city_class,
        "ua_code": (head.get("UA Code") or "").strip() or None,
        "town_code": (head.get("Town Code") or "").strip() or None,
        "state_code": state_code,
        "district_codes": districts_of(rows),
        "population": _count(head.get("TOT_P")),
        "households": _count(head.get("No_HH")),
        "workers": _workers(head),
        "worker_total": _count(head.get("TOT_WORK_P")),
        "literate": _count(head.get("P_LIT")),
        "components": components,
        "vintage": VINTAGE,
    }


def build_cities(records: list[dict], agglomerations: int = AGGLOMERATION_COUNT,
                 towns: int = TOWN_COUNT) -> list[dict]:
    """The interim's city rows: the 298 urban agglomerations and the 170 towns.

    Fails loudly rather than returning a partial set: the census published 298
    agglomerations and 170 towns of Class I, and every one of them has to be here. The
    two counts are arguments so that a slice of the workbook can be read in a test.
    """
    cities: list[dict] = []
    for block in blocks(records):
        ua = block["ua"]
        children = direct_children(ua["UA Code"], block["rows"])
        components = [{
            "name": full_name(child.get("UA Name")),
            "population": _count(child.get("TOT_P")),
            "district_code": (child.get("DT Code") or "").strip() or None,
            "town_code": (child.get("Town Code") or "").strip() or None,
        } for child in children]
        cities.append(_city_row(ua.get("UA Name"), "UA", (ua.get("ST Code") or "").strip(),
                                 (ua.get("UA Code") or "").strip(), [ua] + block["rows"], components))
    for row in records:
        if row.get("Level") != "":
            continue
        state_code = (row.get("ST Code") or "").strip()
        town_code = (row.get("Town Code") or "").strip()
        cities.append(_city_row(row.get("UA Name"), "Town", state_code, f"T{town_code}",
                                 [row], []))

    found_ua = sum(1 for c in cities if c["class"] == "UA")
    found_towns = sum(1 for c in cities if c["class"] == "Town")
    if found_ua != agglomerations or found_towns != towns:
        raise RuntimeError(f"the workbook holds {found_ua} urban agglomerations and "
                           f"{found_towns} towns, not {agglomerations} and {towns}")
    ids = [c["id"] for c in cities]
    if len(set(ids)) != len(ids):
        raise RuntimeError("two cities share an id")
    return cities


def check_populations(cities: list[dict]) -> int:
    """The cities' people against the Census's own Class I total; return the difference."""
    total = sum(c["population"] for c in cities if c["population"] is not None)
    difference = total - CLASS_I_POPULATION
    if difference:
        print(f"    ! the cities hold {total} people, the Census's Class I total says "
              f"{CLASS_I_POPULATION} — a difference of {difference:+d}")
    return difference


class CensusUa(Source):
    info = SourceInfo(
        id="census_ua",
        title="Primary Census Abstract, urban agglomerations: India's cities in 2011",
        publisher="Census of India, Office of the Registrar General & Census Commissioner",
        homepage="https://censusindia.gov.in/census.website/data/census-tables",
        license="Government work (Census of India); no use restrictions stated",
        description="The Census of India's own count of its urban system in 2011: the 298 "
                    "urban agglomerations and 170 towns of Class I (100,000 people and above), "
                    "each with its people, its households, its workers and its literacy, and "
                    "the towns every agglomeration is made of. These are the figures of the "
                    "census itself, not estimates of today, so every number carries the 2011 "
                    "vintage.",
        used_for=["City population", "City workers and households", "City constituents",
                  "City districts"],
    )

    def fetch(self, force=False):
        for url in URLS:
            if download_checked(self, url, FILE, force=force, magic=b"PK", binary=True, skip_errors=True):
                return
        raise RuntimeError(f"the urban agglomeration workbook is not available from any of: {', '.join(URLS)}")

    def process(self):
        path = self.raw_dir / FILE
        if not path.exists():
            raise FileNotFoundError(f"{FILE} is not cached – run: uv run python -m pipeline fetch census_ua")
        records = read_records(path)
        cities = build_cities(records)
        difference = check_populations(cities)
        if difference:
            raise RuntimeError(f"the cities hold {difference:+d} people against the Census's Class I total")
        population = sum(c["population"] for c in cities if c["population"] is not None)
        print(f"    {len(cities)} cities ({AGGLOMERATION_COUNT} urban agglomerations, "
              f"{TOWN_COUNT} towns), {population:,} people")
        return {
            "vintage": VINTAGE,
            "_files": [FILE],
            "cities": cities,
        }
