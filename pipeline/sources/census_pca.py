"""India's people, as the 2011 Census counted them.

The Primary Census Abstract is the Census of India's own summary of the census: one
row per district with its people, its households, its workers and its literacy. This
source reads the official PCA workbook for the 640 districts of 2011 and publishes one
row per district.

**The key is the Census district code.** The workbook's "District" column is the
national district code — three digits, 001 (Kupwara) to 640 (South Andaman), running
across the states in code order. It is *not* the map's own key: `india_districts.py`
keys the 2011 polygons by the state code and the Census's within-state district
number, so Agra is "0915" there and 146 here. Those are different schemes, and the
crosswalk between them belongs to the district reconciliation, not to this source. It
is not the NSS `District_Code` of the microdata either: that is a third sequence
again, which diverges for hundreds of districts. Never join those without an explicit
crosswalk.

**One sheet, three levels.** The workbook has a single populated sheet. Its "Level"
column says what a row counts — India, a state or a district — and its "TRU" column
says whether it counts everyone, the rural population or the urban one. The figures
published here are the "Total" rows; the state rows and India's row are the totals
the districts are checked against.

**Two rates, the Census's way.** The literacy rate is the *effective* rate: literate
people aged 7 and above over the population aged 7 and above, which is the total
minus the 0-6 group (P_06). The sex ratio is females per 1,000 males. Both are
rounded the way the Census prints them.

**No area.** The Primary Census Abstract counts people; it does not measure ground.
`area_km2` is therefore null for every district — a district's area belongs to the
boundary layer, and is published with the crosswalk.
"""

from __future__ import annotations

from ..core.source import Source, SourceInfo
from ._resource_util import download_checked, num, xlsx_records

FILE = "DDW_PCA0000_2011_Indiastatedist.xlsx"

# The official Census of India catalogue first, then a mirror of the very same file.
# The census host answers without a "www." prefix — "www.censusindia.gov.in" times
# out from the build machine — and the mirror is a fallback only: the Almanac always
# names the Census of India as the publisher and cites the URL that was used.
URLS = (
    "https://censusindia.gov.in/nada/index.php/catalog/6191/download/9268/DDW_PCA0000_2011_Indiastatedist.xlsx",
    "https://raw.githubusercontent.com/aumirza/census-dash/main/DDW_PCA0000_2011_Indiastatedist.xlsx",
)

SHEET = "Sheet1"        # the only populated sheet; the workbook's other two are empty
HEADER_CELL = "Level"   # the header row is the first one that says what a row is
DISTRICT_COUNT = 640    # the districts the 2011 census counted
VINTAGE = "2011 census"


def read_records(path) -> list[dict]:
    """The workbook's rows as dicts, keyed by the header's field names."""
    return list(xlsx_records(path, HEADER_CELL, SHEET))


def _rows_at(records: list[dict], level: str) -> list[dict]:
    """The rows of one level that count everyone, not the rural and urban halves."""
    return [r for r in records if r.get("Level") == level and r.get("TRU") == "Total"]


def _split_population(records: list[dict]) -> tuple[dict[str, int | None], dict[str, int | None]]:
    """The rural and the urban population of every district: the PCA's own halves.

    The workbook prints each district three times -- Total, Rural and Urban -- and
    the two halves add up to the total. The urban half is what the map's urbanisation
    lens needs; a district with no town in it has an urban population of zero, which
    the census prints and this keeps.
    """
    rural: dict[str, int | None] = {}
    urban: dict[str, int | None] = {}
    for row in records:
        if row.get("Level") != "DISTRICT":
            continue
        code = _code(row.get("District"))
        if row.get("TRU") == "Rural":
            rural[code] = _count(row.get("TOT_P"))
        elif row.get("TRU") == "Urban":
            urban[code] = _count(row.get("TOT_P"))
    return rural, urban


def _count(text) -> int | None:
    """A count from the workbook; None where the cell is empty, never 0."""
    value = num(text)
    return int(value) if value is not None else None


def _code(text) -> str:
    """The Census district code, zero-padded to three digits."""
    digits = (text or "").strip()
    if not digits.isdigit():
        raise RuntimeError(f"district code {digits!r} is not a number")
    return f"{int(digits):03d}"


def _literacy_rate(literate: int | None, population: int | None, children: int | None) -> float | None:
    """The effective literacy rate: literates aged 7 and above over the 7+ population."""
    if literate is None or population is None or children is None:
        return None
    adults = population - children
    if adults <= 0:
        return None
    return round(literate / adults * 100, 2)


def _sex_ratio(female: int | None, male: int | None) -> int | None:
    """Females per 1,000 males."""
    if female is None or male is None or male <= 0:
        return None
    return round(female / male * 1000)


def _district_row(row: dict, code: str, urban: int | None) -> dict:
    """One district's figures, in the shape the interim publishes them."""
    population = _count(row.get("TOT_P"))
    return {
        "code": code,
        "name": (row.get("Name") or "").strip(),
        "state_code": (row.get("State") or "").strip(),
        "population": population,
        "population_urban": urban,
        "population_workers": _count(row.get("TOT_WORK_P")),
        "population_main_workers": _count(row.get("MAINWORK_P")),
        "population_cultivators": _count(row.get("MAIN_CL_P")),
        "population_agricultural_labourers": _count(row.get("MAIN_AL_P")),
        "population_household_workers": _count(row.get("MAIN_HH_P")),
        "population_other_workers": _count(row.get("MAIN_OT_P")),
        "population_marginal_workers": _count(row.get("MARGWORK_P")),
        "population_marginal_cultivators": _count(row.get("MARG_CL_P")),
        "population_marginal_agricultural_labourers": _count(row.get("MARG_AL_P")),
        "population_marginal_household_workers": _count(row.get("MARG_HH_P")),
        "population_marginal_other_workers": _count(row.get("MARG_OT_P")),
        "population_non_workers": _count(row.get("NON_WORK_P")),
        "households": _count(row.get("No_HH")),
        "literacy_rate": _literacy_rate(_count(row.get("P_LIT")), population, _count(row.get("P_06"))),
        "sex_ratio": _sex_ratio(_count(row.get("TOT_F")), _count(row.get("TOT_M"))),
        "area_km2": None,  # the abstract counts people, it does not measure ground
        "vintage": VINTAGE,
    }


def build_districts(records: list[dict]) -> list[dict]:
    """The interim's district rows: one per district, in code order.

    Fails loudly rather than returning a partial set: the census counted 640
    districts and every one of them has to be here.
    """
    rows = _rows_at(records, "DISTRICT")
    if len(rows) != DISTRICT_COUNT:
        raise RuntimeError(f"the workbook holds {len(rows)} districts, not {DISTRICT_COUNT}")
    rural, urban = _split_population(records)
    districts, seen = [], set()
    for row in rows:
        code = _code(row.get("District"))
        if not 1 <= int(code) <= DISTRICT_COUNT:
            raise RuntimeError(f"district code {code} is outside 001-{DISTRICT_COUNT}")
        if code in seen:
            raise RuntimeError(f"district code {code} appears twice")
        seen.add(code)
        districts.append(_district_row(row, code, urban.get(code)))
    districts.sort(key=lambda d: d["code"])
    return districts


def check_split(districts: list[dict], records: list[dict]) -> int:
    """The rural and urban halves of every district against its own total.

    The workbook prints each district three times, and the two halves add up to the
    third. A difference means a row was read out of step, so it is reported.
    """
    rural, urban = _split_population(records)
    difference = 0
    for district in districts:
        code = district["code"]
        total = district["population"]
        held = (rural.get(code) or 0) + (urban.get(code) or 0)
        if total is None:
            continue
        if held != total:
            print(f"    ! district {code} {district['name']}: its rural and urban halves hold {held}, "
                  f"its total says {total} — a difference of {held - total:+d}")
            difference += held - total
    return difference


def population_total(districts: list[dict]) -> int:
    """The districts' population; a district whose population is missing counts for nothing."""
    return sum(d["population"] for d in districts if d["population"] is not None)


def check_populations(districts: list[dict], records: list[dict]) -> int:
    """Check the districts against the workbook's own totals; return the difference.

    The workbook carries India's row and a row per state, so the districts are checked
    against the publisher's own numbers rather than against a figure typed in here. A
    difference is reported, never hidden.
    """
    national = _rows_at(records, "India")
    if not national:
        raise RuntimeError("the workbook has no India row to check the districts against")
    published = _count(national[0].get("TOT_P"))
    if published is None:
        raise RuntimeError("the workbook's India row holds no population")
    total = population_total(districts)
    difference = total - published
    if difference:
        print(f"    ! the districts hold {total} people, the workbook's India row says {published}"
              f" — a difference of {difference:+d}")
    state_rows = {r.get("State"): _count(r.get("TOT_P")) for r in _rows_at(records, "STATE")}
    for state in sorted({d["state_code"] for d in districts}):
        held = sum(d["population"] for d in districts
                   if d["state_code"] == state and d["population"] is not None)
        published_state = state_rows.get(state)
        if published_state is None:
            print(f"    ! no state row for state {state}: its districts cannot be checked")
        elif held != published_state:
            print(f"    ! the districts of state {state} hold {held} people, "
                  f"the workbook's own row says {published_state} — a difference of {held - published_state:+d}")
    return difference


class CensusPca(Source):
    info = SourceInfo(
        id="census_pca",
        title="Primary Census Abstract 2011: the people of every district",
        publisher="Census of India, Office of the Registrar General & Census Commissioner",
        homepage="https://censusindia.gov.in/census.website/data/census-tables",
        license="Government work (Census of India); no use restrictions stated",
        description="The Census of India's own count of every district in 2011: its people, "
                    "its households, its workers (main, marginal and non-workers), its "
                    "literacy and the rural and urban halves of its population. These are "
                    "the figures of the census itself, not estimates of today, so every "
                    "number carries the 2011 vintage.",
        used_for=["District population", "District literacy and sex ratio", "District workers",
                  "District households", "District urbanisation"],
    )

    def fetch(self, force=False):
        for url in URLS:
            if download_checked(self, url, FILE, force=force, magic=b"PK", binary=True, skip_errors=True):
                return
        raise RuntimeError(f"the Primary Census Abstract workbook is not available from any of: {', '.join(URLS)}")

    def process(self):
        path = self.raw_dir / FILE
        if not path.exists():
            raise FileNotFoundError(f"{FILE} is not cached – run: uv run python -m pipeline fetch census_pca")
        records = read_records(path)
        districts = build_districts(records)
        difference = check_populations(districts, records)
        split = check_split(districts, records)
        if split:
            raise RuntimeError(f"the rural and urban halves of the districts differ from their totals by {split:+d}")
        print(f"    {len(districts)} districts, {population_total(districts):,} people"
              + ("" if not difference else f" — {difference:+d} against the national total"))
        return {
            "vintage": VINTAGE,
            "_files": [FILE],
            "districts": districts,
        }
