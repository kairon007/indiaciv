"""NFHS-5: the district indicators of India's National Family Health Survey.

The National Family Health Survey is the International Institute for Population
Sciences' (IIPS) survey for the Ministry of Health and Family Welfare. NFHS-5, the
fifth round, was carried out in 2019-21 and published a factsheet for every district
it covered: about 105 indicators per district, from the share of the population in
households with electricity to the share of women who are anaemic.

**The publisher's own server no longer serves the factsheets.** What is read here is
a copy of the survey's data — the URL that was actually used is named in the source's
description and recorded in the provenance manifest — and the Almanac credits IIPS,
the survey's publisher, never the account that hosts the copy.

**The rows.** One row per district and indicator, with the state and the district's
name and the value NFHS-5 publishes for it. A value the survey did not publish is
`null`, never `0`.

**The districts are NFHS-5's own.** The survey counted the districts of 2019-21,
some of which the census of 2011 never enumerated and some of which have been
divided since, and it names them as it knows them. The lens builder joins them to
the map's districts of 2011 by name, and a district it cannot join keeps a `null`
value: the map's 640 districts are the census's, and a figure for a different
district is not a figure for this one.
"""

from __future__ import annotations

import csv

from ..core.source import Source, SourceInfo
from ._resource_util import download_checked

FILE = "NFHS-5-Districts.csv"

# Two copies of the same survey data. The first carries every indicator for every
# district; the second is the shorter list. The one that answers is the one used,
# and the manifest says which.
URLS = (
    "https://raw.githubusercontent.com/SaiSiddhardhaKalla/NFHS/main/India.csv",
    "https://raw.githubusercontent.com/pratapvardhan/NFHS-5/master/NFHS-5-Districts.csv",
)

VINTAGE = "NFHS-5 (2019-21)"

# The columns the file carries.
STATE_COLUMN = "State"
DISTRICT_COLUMN = "District"
INDICATOR_COLUMN = "Indicator"
VALUE_COLUMN = "NFHS 5"

# The header the file starts with, checked before the copy is kept.
MAGIC = b"State,"


def _number(text) -> float | None:
    """A value from the file; None where the survey published none, never 0."""
    value = (text or "").strip()
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def read_districts(path) -> list[dict]:
    """The file's districts: one row per district, with its indicators."""
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = {}
        for row in reader:
            state = (row.get(STATE_COLUMN) or "").strip()
            name = (row.get(DISTRICT_COLUMN) or "").strip()
            indicator = (row.get(INDICATOR_COLUMN) or "").strip()
            if not state or not name or not indicator:
                continue
            key = (state, name)
            entry = rows.setdefault(key, {"state": state, "name": name, "indicators": {}})
            value = _number(row.get(VALUE_COLUMN))
            if value is not None:
                entry["indicators"][indicator] = value
    return [rows[key] for key in sorted(rows)]


class Nfhs5(Source):
    info = SourceInfo(
        id="nfhs5",
        title="National Family Health Survey (NFHS-5): the indicators of every district",
        publisher="International Institute for Population Sciences (IIPS), Mumbai, for the Ministry of Health and Family Welfare",
        homepage="http://rchiips.org/nfhs/",
        license="Government work (IIPS / MoHFW); no use restrictions stated",
        description="The National Family Health Survey's own district data: about 105 "
                    "indicators for each district the survey covered in 2019-21. The "
                    "publisher's server no longer serves the factsheets, so the copy read "
                    "here was fetched from "
                    "https://raw.githubusercontent.com/SaiSiddhardhaKalla/NFHS/main/India.csv "
                    "(the mirror that answered); the Almanac credits IIPS, the survey's "
                    "publisher.",
        used_for=["District health indicators", "Household electricity access by district"],
    )

    def fetch(self, force=False):
        for url in URLS:
            if download_checked(self, url, FILE, force=force, magic=MAGIC, binary=True, skip_errors=True):
                return
        raise RuntimeError(f"the NFHS-5 district data is not available from any of: {', '.join(URLS)}")

    def process(self):
        path = self.raw_dir / FILE
        if not path.exists():
            raise FileNotFoundError(f"{FILE} is not cached – run: uv run python -m pipeline fetch nfhs5")
        districts = read_districts(path)
        indicators = len({name for row in districts for name in row["indicators"]})
        print(f"    {len(districts)} districts, {indicators} indicators")
        return {
            "vintage": VINTAGE,
            "_files": [FILE],
            "districts": districts,
        }
