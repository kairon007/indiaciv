"""India's 640 districts as they stood at the 2011 census.

Polygons come from the Census of India via the DataMeet community (india-geodata). The
shapefile is downloaded file by file, because GitHub raw serves each sibling separately.

These are 2011 boundaries. Districts created afterwards (Telangana in 2014, Ladakh in 2019,
and the 2022-24 creations) are reconciled by the district crosswalk in Plan 2, which is
published in the Almanac.
"""

from __future__ import annotations

from ..core.geo import geojson_rings
from ..core.shapefile import read_shapefile
from ..core.source import Source, SourceInfo

BASE = "https://raw.githubusercontent.com/yashveeeeeeer/india-geodata/main/data/administrative/districts/census-2011"
STEM = "2011_Dist"
EXTS = ("shp", "shx", "dbf", "prj")

# The attribute table of the 2011 district shapefile:
#   DISTRICT      district name
#   ST_NM         state / union territory name
#   ST_CEN_CD     state census code (01 Jammu & Kashmir ... 35 Andaman & Nicobar)
#   DT_CEN_CD     district census code, numbered within the state
#   censuscode    national running number, 1..640, in the file's own order
# The official Census of India district code is the state code and the district code
# together: Agra is 09 (Uttar Pradesh) + 15, so "0915".
#
# The table holds 641 rows: the 640 districts plus one placeholder. Its district code and
# state code are both 99 and its name is "Data Not Available" - the far north of Jammu &
# Kashmir, which was not enumerated in 2011. It is not a district and is skipped.
NOT_AVAILABLE_CODE = 99
NOT_AVAILABLE_NAME = "Data Not Available"


class IndiaDistricts(Source):
    info = SourceInfo(
        id="india_districts",
        title="District boundaries of India, 2011 census",
        publisher="Census of India, via the DataMeet India community (india-geodata)",
        homepage="https://projects.datameet.org/maps/",
        license="Government work (Census of India), redistributed openly by DataMeet",
        description="The 640 districts of India as they existed at the 2011 census, with their "
                    "official codes. Used to decide which district each hex belongs to and to draw "
                    "district borders. Boundaries are the 2011 ones; districts created since are "
                    "reconciled by a published crosswalk.",
        used_for=["District borders", "District lookup for lenses"],
    )

    def fetch(self, force=False):
        for ext in EXTS:
            self.download(f"{BASE}/{STEM}.{ext}", f"{STEM}.{ext}", force=force)

    def process(self):
        districts = []
        for props, geom in read_shapefile(self.raw_dir / f"{STEM}.shp", self.raw_dir / f"{STEM}.dbf"):
            name = (props.get("DISTRICT") or "").strip()
            state_code = props.get("ST_CEN_CD")
            district_code = props.get("DT_CEN_CD")
            if not name or name == NOT_AVAILABLE_NAME:
                continue
            if state_code is None or district_code is None:
                continue
            state_code, district_code = int(state_code), int(district_code)
            if state_code == NOT_AVAILABLE_CODE or district_code == NOT_AVAILABLE_CODE:
                continue
            rings = geojson_rings(geom)
            if not rings:
                continue
            districts.append({
                "code": f"{state_code:02d}{district_code:02d}",
                "name": name,
                "state_code": f"{state_code:02d}",
                "rings": rings,
            })
        districts.sort(key=lambda d: d["code"])
        return {
            "vintage": "Census of India 2011 district boundaries",
            "_files": [f"{STEM}.{e}" for e in EXTS],
            "districts": districts,
        }
