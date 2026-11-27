"""Census 2011, table C-01: the people of each state by religious community.

The Census of India's own C-01 table is published as a BIFF8 workbook (an OLE2
compound file), so it is read with the project's `.xls` reader rather than the xlsx
one. The workbook holds 113 rows: a title row, three header rows, and one row per
place and rural/urban split -- India, the 35 states and union territories of 2011,
each with a Total, a Rural and an Urban row.

**The table is published for states, not for districts.** The catalogue that carries
C-01 (NADA catalogue 11361) holds this one file, and every row of it is a state
row: the district column reads 000 throughout. The faith lenses are therefore
state-level lenses -- they colour the states -- and the Almanac says so.

**The eight communities.** The header names them: Hindu, Muslim, Christian, Sikh,
Buddhist, Jain, "Other religions and persuasions (incl. Unclassified Sect.)" and
"Religion not stated". Each is a Persons / Males / Females triple; only the Persons
column is published here. A row's eight community counts add up to its total
population, which this source checks for every row it publishes -- a check that
pins the columns as the eight communities of the table and catches a row that was
read one column out of step.

**The units of 2011.** These are the people the census counted in 2011, and the map's
36 states of today are not the same 35 units: Ladakh and Telangana were formed after
the census, and Dadra and Nagar Haveli and Daman and Diu are one unit now and two
there. The lens builder applies the 2011 rows to the map's states and says which
states have no row of their own.
"""

from __future__ import annotations

from ..core.source import Source, SourceInfo
from ._resource_util import OLE_MAGIC, biff_rows, download_checked

FILE = "DDW00C-01 MDDS.XLS"

# The Census's own catalogue. The host answers without a "www." prefix -- the
# prefixed one times out from the build machine -- so the bare host is the route.
URLS = (
    "https://censusindia.gov.in/nada/index.php/catalog/11361/download/14474/DDW00C-01%20MDDS.XLS",
)

VINTAGE = "2011 census"

# The header cells that mark the two header rows: the first names the place and
# its columns, the second names the communities.
PLACE_HEADER_CELL = "Area Name"
COMMUNITY_HEADER_CELL = "Hindu"

# The communities, in the order the table counts them. "Religion not stated" is not
# a community: it is what the table records for people who answered no religion, and
# it is published here but never counted as a faith.
COMMUNITIES = ("Hindu", "Muslim", "Christian", "Sikh", "Buddhist", "Jain",
                "Other religions and persuasions (incl.Unclassified Sect.)")
NOT_STATED = "Religion not stated"

# The keys the interim publishes the communities under.
COMMUNITY_KEYS = ("hindu", "muslim", "christian", "sikh", "buddhist", "jain", "other", "not_stated")

# The state code of the row that counts India.
INDIA_CODE = "00"


def read_rows(path) -> list[dict]:
    """The workbook's rows, each keyed by its column letter."""
    return list(biff_rows(path))


def _header(rows: list[dict], cell: str) -> dict[str, str]:
    """The first row that carries `cell`: column letter -> the name it carries."""
    for row in rows:
        if cell in row.values():
            return {letter: name for letter, name in row.items() if name}
    raise RuntimeError(f"the C-01 workbook holds no header row carrying {cell!r}")


def _columns(place: dict[str, str], communities: dict[str, str]) -> dict[str, str]:
    """The columns this source reads: the place, its code, its rural/urban split and each community.

    The table's two header rows carry different halves of the caption: the first
    names the place and the split ("Total/" over "Rural/" and "Urban/"), the second
    names the totals and the communities.
    """
    columns = {}
    for letter, name in place.items():
        if name == "Area Name":
            columns["name"] = letter
        elif name == "State":
            columns["state"] = letter
        elif name == "Distt.":
            columns["district"] = letter
        elif name == "Total/":
            columns["tru"] = letter
    for letter, name in communities.items():
        if name == "Total":
            columns["persons"] = letter
        elif name in COMMUNITIES or name == NOT_STATED:
            columns[name] = letter
    missing = [key for key in ("name", "state", "district", "tru", "persons") if key not in columns]
    if missing:
        raise RuntimeError(f"the C-01 header lacks the {', '.join(missing)} column(s)")
    return columns


def _count(text) -> int | None:
    """A count from the workbook; None where the cell is empty, never 0."""
    try:
        return int(str(text).strip())
    except (TypeError, ValueError):
        return None


def parse_states(rows: list[dict]) -> tuple[list[dict], dict]:
    """The state rows of the table: one per state, with its community counts.

    Only the "Total" rows are published; the Rural and Urban rows of the same state
    are the same people counted twice, in two halves. A row whose community counts
    do not add up to its own total is refused, because such a row was read out of
    step with the header.
    """
    header = _header(rows, PLACE_HEADER_CELL)
    communities = _header(rows, COMMUNITY_HEADER_CELL)
    columns = _columns(header, communities)
    people = columns["persons"]
    states, india = [], None
    for row in rows:
        name = (row.get(columns["name"]) or "").strip()
        code = (row.get(columns["state"]) or "").strip()
        if not name or not code or not code.isdigit():
            continue
        if (row.get(columns["district"]) or "").strip() not in ("", "000"):
            continue  # a district row: this file publishes none, and one would change the join
        if (row.get(columns["tru"]) or "").strip() != "Total":
            continue  # the Rural and Urban halves of the same state
        total = _count(row.get(people))
        if total is None:
            continue
        counts = {}
        for community, key in zip(COMMUNITIES + (NOT_STATED,), COMMUNITY_KEYS):
            value = _count(row.get(columns[community]))
            if value is None:
                raise RuntimeError(f"the C-01 row for {name} holds no {community} count")
            counts[key] = value
        if sum(counts.values()) != total:
            raise RuntimeError(
                f"the C-01 row for {name} holds {sum(counts.values())} people in its communities "
                f"but {total} in total: the row was read out of step with the header")
        if code == INDIA_CODE:
            india = {"code": code, "name": name, "persons": total, "communities": counts}
        else:
            states.append({"code": code, "name": name, "persons": total, "communities": counts})
    if india is None:
        raise RuntimeError("the C-01 workbook holds no row for India")
    return sorted(states, key=lambda row: row["code"]), india


def check_against_india(states: list[dict], india: dict) -> int:
    """The states' people against India's own row; returns the difference."""
    held = sum(row["persons"] for row in states)
    difference = held - india["persons"]
    if difference:
        print(f"    ! the {len(states)} states hold {held:,} people, the workbook's India row says "
              f"{india['persons']:,} -- a difference of {difference:+,}")
    return difference


class CensusReligion(Source):
    info = SourceInfo(
        id="census_religion",
        title="C-01: population by religious community, 2011",
        publisher="Census of India, Office of the Registrar General & Census Commissioner",
        homepage="https://censusindia.gov.in/census.website/data/census-tables",
        license="Government work (Census of India); no use restrictions stated",
        description="The Census of India's own table C-01: how many people of each state "
                    "reported each religious community in 2011, as a table of states and "
                    "union territories. The table is published for states, not for "
                    "districts. Every row's community counts are checked against its own "
                    "total.",
        used_for=["Religious composition by state", "Largest religious community by state"],
    )

    def fetch(self, force=False):
        for url in URLS:
            if download_checked(self, url, FILE, force=force, magic=OLE_MAGIC, binary=True, skip_errors=True):
                return
        raise RuntimeError(f"the C-01 religion table is not available from any of: {', '.join(URLS)}")

    def process(self):
        path = self.raw_dir / FILE
        if not path.exists():
            raise FileNotFoundError(f"{FILE} is not cached – run: uv run python -m pipeline fetch census_religion")
        rows = read_rows(path)
        states, india = parse_states(rows)
        difference = check_against_india(states, india)
        print(f"    {len(states)} states, {india['persons']:,} people"
              + ("" if not difference else f" — {difference:+d} against India's own row"))
        return {
            "vintage": VINTAGE,
            "_files": [FILE],
            "states": states,
            "india": india,
        }
