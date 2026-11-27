"""Census 2011 basic population figures at sub-district (tehsil) level.

The Census of India's official workbook carries the India, state, district and
sub-district totals in one sheet.  The crosswalk builder uses its Total
sub-district rows to reconstruct a current district's 2011 population; it
never estimates a missing value as zero.
"""

from __future__ import annotations

from ..core.source import Source, SourceInfo
from ._resource_util import download_checked, num, xlsx_records

FILE = "2011-IndiaStateDistSbDistTwn-0000.xlsx"
URLS = (
    "https://censusindia.gov.in/nada/index.php/catalog/42559/download/46185/2011-IndiaStateDistSbDistTwn-0000.xlsx",
)
SHEET = "Data"  # the workbook's populated worksheet; "Record Structure" is its data dictionary
HEADER_CELL = "Level"
SUBDISTRICT_COUNT = 5988
STATE_COUNT = 35
VINTAGE = "2011 census"


def read_records(path) -> list[dict]:
    """Return worksheet rows keyed by their printed headings."""
    return list(xlsx_records(path, HEADER_CELL, SHEET))


def _code(value, width: int, label: str) -> str:
    text = (value or "").strip()
    if not text.isdigit():
        raise RuntimeError(f"{label} code {text!r} is not a number")
    return f"{int(text):0{width}d}"


def _count(value) -> int | None:
    value = num(value)
    return int(value) if value is not None else None


def build_subdistricts(records: list[dict]) -> list[dict]:
    """Build unique Total sub-district rows keyed by (state, district, sub-district)."""
    out, seen = [], set()
    for row in records:
        if row.get("Level") != "SUB-DISTRICT" or row.get("TRU") != "Total":
            continue
        key = (
            _code(row.get("State"), 2, "state"),
            _code(row.get("District"), 3, "district"),
            _code(row.get("Subdistt"), 4, "sub-district"),
        )
        if key in seen:
            raise RuntimeError(f"sub-district {key} appears twice")
        seen.add(key)
        out.append({
            "state_code": key[0], "district_code": key[1], "subdistrict_code": key[2],
            "name": (row.get("Name") or "").strip(), "population": _count(row.get("TOT_P")),
            "vintage": VINTAGE,
        })
    if len(out) != SUBDISTRICT_COUNT:
        raise RuntimeError(f"the workbook holds {len(out)} sub-districts, not {SUBDISTRICT_COUNT}")
    return sorted(out, key=lambda row: (row["state_code"], row["district_code"], row["subdistrict_code"]))


def check_subdistrict_totals(subdistricts: list[dict], records: list[dict]) -> int:
    """Require each complete tehsil partition to equal the workbook district total exactly."""
    actual = {}
    for row in subdistricts:
        if row["population"] is not None:
            key = (row["state_code"], row["district_code"])
            actual[key] = actual.get(key, 0) + row["population"]
    difference = 0
    for row in records:
        if row.get("Level") != "DISTRICT" or row.get("TRU") != "Total":
            continue
        key = (_code(row.get("State"), 2, "state"), _code(row.get("District"), 3, "district"))
        published = _count(row.get("TOT_P"))
        held = actual.get(key)
        if held is None or published is None:
            continue
        delta = held - published
        if delta:
            print(f"    ! sub-districts of {key[0]}/{key[1]} hold {held}, district row says {published} — {delta:+d}")
            difference += delta
    return difference


def build_states(records: list[dict]) -> list[dict]:
    """The workbook's own state totals — 35 states and union territories.

    These are the published 2011 figures for each state, and they are what the
    crosswalk builder reconciles today's districts against: the people of a
    state today must add up to the state's own 2011 total. The workbook's India
    row is not one of them; it is the country.
    """
    out = []
    for row in records:
        if row.get("Level") != "STATE" or row.get("TRU") != "Total":
            continue
        out.append({
            "state_code": _code(row.get("State"), 2, "state"),
            "name": (row.get("Name") or "").strip(),
            "population": _count(row.get("TOT_P")),
            "vintage": VINTAGE,
        })
    if len(out) != STATE_COUNT:
        raise RuntimeError(f"the workbook holds {len(out)} state totals, not {STATE_COUNT}")
    return sorted(out, key=lambda row: row["state_code"])


def check_state_totals(states: list[dict], subdistricts: list[dict], records: list[dict]) -> int:
    """Require each state's tehsils to add up to the state's published total."""
    actual: dict[str, int] = {}
    for row in subdistricts:
        if row["population"] is not None:
            actual[row["state_code"]] = actual.get(row["state_code"], 0) + row["population"]
    difference = 0
    for row in states:
        published = row["population"]
        held = actual.get(row["state_code"])
        if published is None or held is None:
            continue
        delta = held - published
        if delta:
            print(f"    ! sub-districts of state {row['state_code']} hold {held}, the state row "
                  f"says {published} — {delta:+d}")
            difference += delta
    india = [row for row in records if row.get("Level") == "India" and row.get("TRU") == "Total"]
    if india:
        published = _count(india[0].get("TOT_P"))
        total = sum(row["population"] or 0 for row in states)
        if published is not None and total != published:
            print(f"    ! the {len(states)} state rows hold {total}, the India row says {published} "
                  f"— {total - published:+d}")
            difference += total - published
    return difference


class CensusPcaSub(Source):
    info = SourceInfo(
        id="census_pca_sub",
        title="Basic Population Figures 2011: sub-districts",
        publisher="Census of India, Office of the Registrar General & Census Commissioner",
        homepage="https://censusindia.gov.in/nada/index.php/catalog/42559",
        license="Government work (Census of India); no use restrictions stated",
        description="The Census of India's 2011 basic population figures at sub-district level. "
                    "Its Total rows reconstruct today's district boundaries from their 2011 tehsils.",
        used_for=["District crosswalk tehsil populations"],
    )

    def fetch(self, force=False):
        for url in URLS:
            if download_checked(self, url, FILE, force=force, magic=b"PK", binary=True, skip_errors=True):
                return
        raise RuntimeError(f"the Census sub-district workbook is not available from any of: {', '.join(URLS)}")

    def process(self):
        path = self.raw_dir / FILE
        if not path.exists():
            raise FileNotFoundError(f"{FILE} is not cached – run: uv run python -m pipeline fetch census_pca_sub")
        records = read_records(path)
        subdistricts = build_subdistricts(records)
        states = build_states(records)
        difference = check_subdistrict_totals(subdistricts, records)
        difference += check_state_totals(states, subdistricts, records)
        if difference:
            raise RuntimeError(f"sub-district totals differ from the workbook's own totals by {difference:+d}")
        print(f"    {len(subdistricts)} sub-districts, {sum(d['population'] for d in subdistricts if d['population'] is not None):,} people")
        print(f"    {len(states)} state totals, {sum(s['population'] or 0 for s in states):,} people")
        return {"vintage": VINTAGE, "_files": [FILE], "subdistricts": subdistricts, "states": states}
