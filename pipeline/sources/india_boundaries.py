"""India's 36 states and union territories, from geoBoundaries' ADM1 layer.

The layer is published by geoLab (William & Mary) and sourced from the DataMeet India
community. The publisher states the licence for this layer as Creative Commons Attribution
2.5 India (CC BY 2.5 IN) and reports boundaryYear 2011, although it carries all 36 current
units (Telangana, Ladakh and the merged Dadra and Nagar Haveli and Daman and Diu included).
Both facts are printed in the Almanac.

Each unit's "abbr" is its ISO 3166-2:IN subdivision code, for all 36 units: "MZ" for Mizoram,
"UK" for Uttarakhand (ISO changed IN-UT to IN-UK on 23 November 2023) and "DH" for Dadra and
Nagar Haveli and Daman and Diu (ISO replaced IN-DN and IN-DD with IN-DH on 11 November 2020).

Each unit's "code" is the publisher's own shapeISO. For 33 of the 36 units that string is the ISO
3166-2:IN code with the "IN-" prefix (IN-PB, IN-KL, IN-UK...); it differs for exactly three: Mizoram
"IN-MA" (ISO "MZ"), Telangana "IN-TG" (ISO "TS") and Dadra and Nagar Haveli and Daman and Diu "IN-DD"
(ISO "DH"). Key on "abbr" instead.

process() asserts that the layer still holds every unit the ABBR table knows, so a renamed or
dropped unit fails the build loudly instead of vanishing from the map.
"""

from __future__ import annotations

import json

from ..core.geo import geojson_rings
from ..core.source import Source, SourceInfo

API = "https://www.geoboundaries.org/api/current/gbOpen/IND/ADM1/"
FILE = "india_adm1.geojson"

# The year each unit took its present form. 26 states and the older UTs are unchanged
# since the States Reorganisation Act of 1956.
SINCE = {
    "Telangana": 2014,
    "Jammu & Kashmir": 2019,
    "Ladakh": 2019,
    "Dadra and Nagar Haveli and Daman and Diu": 2020,
}

# Two-letter codes for the map and the panels: the ISO 3166-2:IN subdivision code of each
# unit, for all 36 of them — the 28 states and the 8 union territories alike.
ABBR = {
    "Andaman & Nicobar": "AN",
    "Andhra Pradesh": "AP",
    "Arunachal Pradesh": "AR",
    "Assam": "AS",
    "Bihar": "BR",
    "Chandigarh": "CH",
    "Chhattisgarh": "CG",
    "Dadra and Nagar Haveli and Daman and Diu": "DH",
    "Delhi": "DL",
    "Goa": "GA",
    "Gujarat": "GJ",
    "Haryana": "HR",
    "Himachal Pradesh": "HP",
    "Jammu & Kashmir": "JK",
    "Jharkhand": "JH",
    "Karnataka": "KA",
    "Kerala": "KL",
    "Ladakh": "LA",
    "Lakshadweep": "LD",
    "Madhya Pradesh": "MP",
    "Maharashtra": "MH",
    "Manipur": "MN",
    "Meghalaya": "ML",
    "Mizoram": "MZ",
    "Nagaland": "NL",
    "Odisha": "OD",
    "Puducherry": "PY",
    "Punjab": "PB",
    "Rajasthan": "RJ",
    "Sikkim": "SK",
    "Tamil Nadu": "TN",
    "Telangana": "TS",
    "Tripura": "TR",
    "Uttar Pradesh": "UP",
    "Uttarakhand": "UK",
    "West Bengal": "WB",
}


class IndiaBoundaries(Source):
    info = SourceInfo(
        id="india_boundaries",
        title="India administrative boundaries, level 1 (states and union territories)",
        publisher="geoBoundaries (geoLab, William & Mary), sourced from the DataMeet India community",
        homepage="https://www.geoboundaries.org/",
        license="Creative Commons Attribution 2.5 India (CC BY 2.5 IN)",
        description="The 36 current states and union territories of India, generalised. Used to "
                    "decide which state each hex belongs to and to draw state borders. The "
                    "publisher reports boundaryYear 2011 for this layer while carrying all 36 "
                    "current units.",
        used_for=["State borders", "Hex ownership"],
    )

    def fetch(self, force=False):
        meta = self.download(API, "india_adm1_meta.json", force=force)
        payload = json.loads(meta.read_text())
        url = payload.get("simplifiedGeometryGeoJSON")
        if not url:
            raise RuntimeError("geoBoundaries API gave no simplifiedGeometryGeoJSON URL")
        self.download(url, FILE, force=force)

    def process(self):
        path = self.raw_dir / FILE
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        states = []
        for feat in doc.get("features", []):
            props = feat.get("properties") or {}
            name = props.get("shapeName")
            if not name:
                print(f"    ! skipping a feature with no shapeName: {props.get('shapeISO') or props}")
                continue
            geom = feat.get("geometry")
            rings = geojson_rings(geom) if geom else []
            if not rings:
                print(f"    ! skipping {name}: the feature has no geometry rings")
                continue
            states.append({
                "code": props.get("shapeISO") or name[:2].upper(),
                "abbr": ABBR.get(name, (props.get("shapeISO") or "IN-")[-2:].upper()),
                "name": name,
                "since": SINCE.get(name),
                "rings": rings,
            })
        states.sort(key=lambda s: s["name"])
        # A unit that silently drops out of the layer, or a name the tables do not know,
        # must fail the build, not the map.
        names = {s["name"] for s in states}
        missing = sorted(set(ABBR) - names)
        unknown = sorted(names - set(ABBR))
        assert len(states) == len(ABBR), (
            f"expected {len(ABBR)} states and union territories, got {len(states)}"
            + (f"; not in the layer: {', '.join(missing)}" if missing else "")
            + (f"; not in the ABBR table: {', '.join(unknown)}" if unknown else "")
        )
        assert not unknown, (
            "units not in the ABBR table, so their code and year are unknown: "
            + ", ".join(unknown)
        )
        return {
            "vintage": "geoBoundaries gbOpen IND ADM1 (DataMeet India community)",
            "_files": [FILE, "india_adm1_meta.json"],
            "states": states,
        }
