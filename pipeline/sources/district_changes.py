"""DataMeet's historical district-change tables, retained as cited source material.

The CSVs establish names and years only.  The published crosswalk is deliberately
hand-authored in the districts builder: tehsil membership and population come from
the Census of India's 2011 workbook, not inferred from these historical names.
"""

from __future__ import annotations

import csv

from ..core.source import Source, SourceInfo

BASE = "https://raw.githubusercontent.com/yashveeeeeeer/india-geodata/main/data/census/historical"
FILES = (
    "New_districts_created_1951_to_2024.csv",
    "District_splits_and_carveouts_1951_to_2024.csv",
    "District_name_changes_1951_to_2021.csv",
)
VINTAGE = "DataMeet historical district tables, through 2024"


class DistrictChanges(Source):
    info = SourceInfo(
        id="district_changes",
        title="Historical district creations, splits and name changes",
        publisher="DataMeet India community",
        homepage="https://projects.datameet.org/maps/",
        license="As published by DataMeet; underlying administrative information is public",
        description="Historical district-change tables used as evidence for the hand-built current-to-2011 district crosswalk.",
        used_for=["District crosswalk change years and names"],
    )

    def fetch(self, force=False):
        for name in FILES:
            self.download(f"{BASE}/{name}", name, force=force)

    def process(self):
        rows = {}
        for name in FILES:
            path = self.raw_dir / name
            if not path.exists():
                raise FileNotFoundError(f"{name} is not cached – run: uv run python -m pipeline fetch district_changes")
            with path.open(newline="", encoding="utf-8-sig") as f:
                rows[name] = list(csv.DictReader(f))
        return {"vintage": VINTAGE, "_files": list(FILES), "tables": rows}
