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
        difference = check_subdistrict_totals(subdistricts, records)
        if difference:
            raise RuntimeError(f"sub-district totals differ from district totals by {difference:+d}")
        print(f"    {len(subdistricts)} sub-districts, {sum(d['population'] for d in subdistricts if d['population'] is not None):,} people")
        return {"vintage": VINTAGE, "_files": [FILE], "subdistricts": subdistricts}
