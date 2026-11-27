"""MoSPI's state-wise gross state domestic product: the money each state makes.

**The table.** The eSankhyiki catalogue's release of the state-wise SDP, sheet `SDP-Curr.`:
"GROSS STATE DOMESTIC PRODUCT AT CURRENT PRICES; BASE YEAR 2011-12", one row per state and
union territory, one column per financial year, the latest first, followed by the growth
over the previous year for the same years. The figures come from the Directorate of
Economics and Statistics of each state government and are published by MoSPI's National
Accounts Division.

**Two files, one table.** The catalogue's own release is an OOXML `.xlsx`; MoSPI's press
release page serves the same table as an Excel 97-2003 `.xls` (a BIFF8 file in an OLE2
compound file). The OOXML is preferred — it keeps the full precision of the published
figures — and the `.xls` is the fallback. The reader for that format lives in
`_resource_util.py` beside the OOXML one (`biff_rows`, `biff_records`), so a caller does
not care which of the two it was handed.

**One year for every state.** The table's last year is not complete: many states have no
figure for it yet. So the published year is the latest financial year for which *every*
state in the table has a figure — the same year for all of them, which is what makes the
states comparable. `common_year` finds it; `build_interim` refuses to publish a table in
which no such year exists.

**The join to the map.** MoSPI and the map name some units differently, and the two
publishers of this table (the catalogue's release and the press-release `.xls`) have used
different spellings over the years: "Uttaranchal" for "Uttarakhand", "Orissa" for
"Odisha", "Andaman & Nicobar Islands" for the map's "Andaman & Nicobar", "Jammu &
Kashmir-UT*" for "Jammu & Kashmir". `STATE_NAMES` maps every spelling to the map's unit
name, and a name that is not in that table stops the build: a state that silently
disappears from the map is worse than a build that fails.

**What the table does not have.** It publishes each state's *total* GSDP, not the sector
split (agriculture, industry, services), and no population series — so the state's growth
over the Census's own 2001-2011 window cannot be computed from it either.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..core.source import Source, SourceInfo
from ._resource_util import OLE_MAGIC, biff_rows, download_checked, num, xlsx_rows

FILE_OOXML = "State_wise_SDP-17032025_GSDP_Current.xlsx"
FILE_BIFF = "Statewise_SDP.xls"

#: The catalogue's OOXML release first, then MoSPI's own BIFF press-release file. Each
#: candidate is (url, file name, the bytes the file must start with).
CANDIDATES = (
    ("https://api.mospi.gov.in/api/esankhyiki/file/download/datacatalogue/NASdata/SDP/"
     "SDP-as%20on%2017.03.2025/State_wise_SDP-17032025_GSDP_Current.xlsx", FILE_OOXML, b"PK"),
    ("https://mospi.gov.in/sites/default/files/press_releases_statements/Statewise_SDP.xls",
     FILE_BIFF, OLE_MAGIC),
)

SHEET = "SDP-Curr."     # the sheet with the GSDP at current prices
NAME_HEADER = "State\\UT"
NUMBER_HEADER = "S. No."
YEAR = re.compile(r"^\d{4}-\d{2}$")
AS_ON = re.compile(r"^As on (\d{2})\.(\d{2})\.(\d{4})$")

#: MoSPI's name → the map's unit name (the key of `india_boundaries.ABBR`). The spellings
#: the older releases used are listed too, so a release that renames a state is a loud
#: failure rather than a missing row.
STATE_NAMES = {
    "Andaman & Nicobar": "Andaman & Nicobar",
    "Andaman & Nicobar Islands": "Andaman & Nicobar",
    "Andhra Pradesh": "Andhra Pradesh",
    "Arunachal Pradesh": "Arunachal Pradesh",
    "Assam": "Assam",
    "Bihar": "Bihar",
    "Chandigarh": "Chandigarh",
    "Chhattisgarh": "Chhattisgarh",
    "Dadra & Nagar Haveli and Daman & Diu": "Dadra and Nagar Haveli and Daman and Diu",
    "Dadra and Nagar Haveli and Daman and Diu": "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi": "Delhi",
    "Goa": "Goa",
    "Gujarat": "Gujarat",
    "Haryana": "Haryana",
    "Himachal Pradesh": "Himachal Pradesh",
    "Jammu & Kashmir": "Jammu & Kashmir",
    "Jammu & Kashmir-UT": "Jammu & Kashmir",
    "Jammu & Kashmir-UT*": "Jammu & Kashmir",
    "Jharkhand": "Jharkhand",
    "Karnataka": "Karnataka",
    "Kerala": "Kerala",
    "Ladakh": "Ladakh",
    "Lakshadweep": "Lakshadweep",
    "Madhya Pradesh": "Madhya Pradesh",
    "Maharashtra": "Maharashtra",
    "Manipur": "Manipur",
    "Meghalaya": "Meghalaya",
    "Mizoram": "Mizoram",
    "Nagaland": "Nagaland",
    "Odisha": "Odisha",
    "Orissa": "Odisha",
    "Puducherry": "Puducherry",
    "Punjab": "Punjab",
    "Rajasthan": "Rajasthan",
    "Sikkim": "Sikkim",
    "Tamil Nadu": "Tamil Nadu",
    "Tamilnadu": "Tamil Nadu",
    "Telangana": "Telangana",
    "Tripura": "Tripura",
    "Uttar Pradesh": "Uttar Pradesh",
    "Uttaranchal": "Uttarakhand",
    "Uttarakhand": "Uttarakhand",
    "West Bengal": "West Bengal",
}


def read_rows(path: Path) -> list[dict[str, str]]:
    """The workbook's rows as {column letter: text}, whichever format the file is."""
    with open(path, "rb") as f:
        magic = f.read(8)
    if magic[:4] == b"PK\x03\x04":
        return list(xlsx_rows(path, SHEET))
    if magic == OLE_MAGIC:
        return list(biff_rows(path, SHEET))
    raise RuntimeError(f"{path} is neither an OOXML nor a BIFF workbook")


def _header(rows: list[dict[str, str]]) -> tuple[int, dict[str, str]]:
    """The header row: the first one that names the states, and where it is."""
    for index, row in enumerate(rows):
        if NAME_HEADER in row.values():
            return index, row
    raise RuntimeError("the table has no header row naming the states")


def year_columns(header: dict[str, str]) -> list[tuple[str, str]]:
    """The value columns of the header: (column letter, financial year).

    The table ends its values with a block of growth percentages under the same year
    headings, so the years stop at the first one that repeats.
    """
    columns: list[tuple[str, str]] = []
    seen: set[str] = set()
    for letter, value in header.items():
        if not YEAR.match(value or ""):
            continue
        if value in seen:
            break
        seen.add(value)
        columns.append((letter, value))
    return columns


def parse_states(rows: list[dict[str, str]]) -> list[dict]:
    """The table's state rows: the map's unit name and the figure for each year.

    A row is a state when its "S. No." cell is a number; the column-number row and the
    notes under the table are not. A name that is not in `STATE_NAMES` stops the build.
    """
    header_index, header = _header(rows)
    name_col = next((col for col, name in header.items() if name == NAME_HEADER), None)
    number_col = next((col for col, name in header.items() if name == NUMBER_HEADER), None)
    if name_col is None or number_col is None:
        raise RuntimeError("the table's header row does not name its states and numbers")
    columns = year_columns(header)
    if not columns:
        raise RuntimeError("the table has no financial-year columns")
    states = []
    for row in rows[header_index + 1:]:
        if not (row.get(number_col) or "").strip().isdigit():
            continue
        name = (row.get(name_col) or "").strip()
        if name not in STATE_NAMES:
            raise RuntimeError(
                f"the table names {name!r}, which is not in the state table; add it to "
                "STATE_NAMES with the map's unit name, or the state would be dropped"
            )
        states.append({
            "name": STATE_NAMES[name],
            "source_name": name,
            "values": {year: num(row.get(letter, "")) for letter, year in columns},
        })
    if not states:
        raise RuntimeError("the table holds no state rows")
    return states


def common_year(states: list[dict]) -> str | None:
    """The latest financial year every state in the table has a figure for."""
    years = sorted({year for state in states for year in state["values"]})
    for year in reversed(years):
        if all(state["values"].get(year) is not None for state in states):
            return year
    return None


def release_vintage(rows: list[dict[str, str]]) -> str:
    """The vintage of the release: the year the table says it was made."""
    for row in rows:
        for value in row.values():
            found = AS_ON.match(value or "")
            if found:
                return f"MoSPI SDP {found.group(3)}"
    return "MoSPI SDP"


def build_interim(rows: list[dict[str, str]], files: list[str]) -> dict:
    """The interim the source publishes: the states and the year they are published for."""
    states = parse_states(rows)
    year = common_year(states)
    if year is None:
        raise RuntimeError("no financial year has a figure for every state in the table")
    return {
        "vintage": release_vintage(rows),
        "_files": files,
        "year": year,
        "states": [
            {
                "name": state["name"],
                "source_name": state["source_name"],
                "gsdp": state["values"].get(year),
                "values": state["values"],
            }
            for state in states
        ],
    }


class MospiGsdp(Source):
    info = SourceInfo(
        id="mospi_gsdp",
        title="State-wise gross state domestic product at current prices",
        publisher="Ministry of Statistics and Programme Implementation (MoSPI), National Accounts Division",
        homepage="https://esankhyiki.mospi.gov.in/",
        license="Government work (MoSPI); no use restrictions stated",
        description="Each state's gross state domestic product at current prices, in rupees crore, "
                    "year by year since 2011-12, as MoSPI's National Accounts Division publishes it "
                    "from the Directorate of Economics and Statistics of each state government. The "
                    "table gives the total; it does not split the output by sector, and it carries "
                    "no population series.",
        used_for=["State gross state domestic product", "State per-capita income",
                  "The Gold yield of a state"],
    )

    def fetch(self, force=False):
        for url, name, magic in CANDIDATES:
            if download_checked(self, url, name, force=force, magic=magic, binary=True, skip_errors=True):
                return
        raise RuntimeError(f"the state-wise SDP table is not available from any of: "
                           f"{', '.join(url for url, _, _ in CANDIDATES)}")

    def process(self):
        used = []
        for url, name, _magic in CANDIDATES:
            path = self.raw_dir / name
            if path.exists():
                used.append(name)
                break
        if not used:
            raise FileNotFoundError(f"no SDP workbook is cached – run: uv run python -m pipeline fetch mospi_gsdp")
        rows = read_rows(self.raw_dir / used[0])
        interim = build_interim(rows, used)
        year = interim["year"]
        states = interim["states"]
        missing = [state["name"] for state in states if state["gsdp"] is None]
        print(f"    {len(states)} states, {interim['vintage']}, {year}"
              + (f"; no figure for {', '.join(missing)}" if missing else ""))
        return interim
