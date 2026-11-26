"""India's 36 states and union territories, from geoBoundaries' ADM1 layer.

The layer is published by geoLab (William & Mary) and sourced from the DataMeet India
community. The publisher states the licence for this layer as Creative Commons Attribution
2.5 India (CC BY 2.5 IN) and reports boundaryYear 2011, although it carries all 36 current
units (Telangana, Ladakh and the merged Dadra and Nagar Haveli and Daman and Diu included).
Both facts are printed in the Almanac.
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

# Two-letter codes for the map and the panels. ISO 3166-2:IN codes are used where they
# read well ("IN-PB"); the UTs get the conventional short forms.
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
                continue
            rings = geojson_rings(feat["geometry"])
            if not rings:
                continue
            states.append({
                "code": props.get("shapeISO") or name[:2].upper(),
                "abbr": ABBR.get(name, (props.get("shapeISO") or "IN-")[-2:].upper()),
                "name": name,
                "since": SINCE.get(name),
                "rings": rings,
            })
        states.sort(key=lambda s: s["name"])
        return {
            "vintage": "geoBoundaries gbOpen IND ADM1 (DataMeet India community)",
            "_files": [FILE, "india_adm1_meta.json"],
            "states": states,
        }
