"""The Local Government Directory's 2024 sub-district layer, redistributed by DataMeet.

**Why this source exists.** The map's districts are the Census 2011 polygons, but the
game's districts are today's. India's administrative geography changed after 2011:
Telangana (2014), the Jammu & Kashmir reorganisation and Ladakh (2019), the
Dadra & Nagar Haveli / Daman & Diu merger (2020) and the 2022-24 creations. The
DataMeet historical tables give the *names* and the *years* of those changes, but
not which tehsils moved where — so the crosswalk could not be rebuilt from them.

This layer closes that gap. It is the Ministry of Panchayati Raj's **Local
Government Directory** (LGD) 2024 sub-district boundary layer, redistributed by the
DataMeet India community as a `.7z` archive of GeoJSONL.

**The licence is why this file and not SHRUG.** LGD is published under **CC0**
(public domain) — `data/administrative/subdistricts/metadata.json` in the
india-geodata repository says so — so the derived district table can be published
without a non-commercial or share-alike term. SHRUG, which carries the same
sub-district attributes, is CC-BY-NC-SA 4.0 and was therefore ruled out.

**The join keys are in the feature properties**, not in the geometry:

| field | meaning |
|---|---|
| `stcode11` | Census state code in the *post-reorganisation* numbering (Telangana 36, Ladakh 38, Andhra Pradesh 37, DNHDD 39) |
| `dtcode11` | the 2011 Census national district code (`023` Chamba, `536` Hyderabad) |
| `sdtcode11` | the 2011 sub-district code, the same string as the official workbook's column C |
| `stname`, `dtname`, `sdtname` | the *current* state, district and sub-district names |
| `dist_lgd`, `subdt_lgd` | LGD's own identifiers |
| `shape_Area` | the polygon's own area attribute |

Note the state numbering: the LGD uses the **current** Census state codes, which
differ from the 2011 ones the PCA and the boundary layer use (Andhra Pradesh is 37
here and 28 in 2011; Ladakh is 38 here and 37 in `india_boundaries.py`). Both
numberings are stated in `pipeline/build/districts.py`.

**One system tool.** The archive is 7-zipped, so it is read with `bsdtar`
(libarchive) — the project's single sanctioned system tool, used for `.7z`
archives only. When `bsdtar` is missing this source fails loudly and names it.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess

from ..core.source import Source, SourceInfo

FILE = "LGD_Subdistricts.geojsonl.7z"
URL = "https://github.com/yashveeeeeeer/india-geodata/releases/download/admin/subdistricts/LGD_Subdistricts.geojsonl.7z"
VINTAGE = "Local Government Directory 2024 sub-district boundaries (DataMeet redistribution)"
BSDTAR = "bsdtar"
EARTH_RADIUS_KM = 6371.0088


def polygon_area_km2(geometry: dict) -> float | None:
    """Area of a GeoJSON Polygon/MultiPolygon on a sphere, in km².

    GeoJSON winds an exterior ring counter-clockwise and its holes clockwise, so
    summing the signed ring areas and taking the absolute value keeps the holes
    subtracted. Null for a geometry without rings.
    """
    if not geometry:
        return None
    kind, coordinates = geometry.get("type"), geometry.get("coordinates") or []
    polygons = [coordinates] if kind == "Polygon" else coordinates if kind == "MultiPolygon" else []
    total = 0.0
    for polygon in polygons:
        for ring in polygon:
            if len(ring) < 3:
                continue
            signed = 0.0
            for (lon0, lat0), (lon1, lat1) in zip(ring, ring[1:] + ring[:1]):
                signed += math.radians(lon1 - lon0) * (
                    math.sin(math.radians(lat0)) + math.sin(math.radians(lat1))
                )
            total += signed
    return abs(total) * EARTH_RADIUS_KM ** 2 / 2 if total else None


def read_features(path) -> list[dict]:
    """Every feature of the archived GeoJSONL, with its area computed.

    The archive is streamed through `bsdtar -xOf` so nothing is unpacked to disk.
    """
    if not shutil.which(BSDTAR):
        raise RuntimeError(
            f"{BSDTAR} is not installed: it is required to read the 7-zipped Local Government "
            f"Directory archive ({FILE}). Install it (macOS: brew install libarchive; Debian: "
            f"apt install libarchive-tools) and run this source again."
        )
    listing = subprocess.run(
        [BSDTAR, "-tf", str(path)], check=True, capture_output=True, text=True
    ).stdout.split()
    members = [m for m in listing if m.endswith(".geojsonl")]
    if not members:
        raise RuntimeError(f"{FILE} holds no .geojsonl member: {listing[:5]}")
    member = max(members, key=lambda m: len(m))
    stream = subprocess.Popen(
        [BSDTAR, "-xOf", str(path), member], stdout=subprocess.PIPE, text=True
    )
    features = []
    try:
        for line in stream.stdout:
            line = line.strip()
            if not line:
                continue
            feature = json.loads(line)
            properties = feature.get("properties") or {}
            features.append({
                "stcode11": str(properties.get("stcode11") or "").strip(),
                "dtcode11": str(properties.get("dtcode11") or "").strip(),
                "sdtcode11": str(properties.get("sdtcode11") or "").strip(),
                "stname": str(properties.get("stname") or "").strip(),
                "dtname": str(properties.get("dtname") or "").strip(),
                "sdtname": str(properties.get("sdtname") or "").strip(),
                "dist_lgd": str(properties.get("dist_lgd") or "").strip(),
                "subdt_lgd": str(properties.get("subdt_lgd") or "").strip(),
                "area_km2": polygon_area_km2(feature.get("geometry")),
            })
    finally:
        stream.stdout.close()
        stream.wait()
    return features


class LgdSubdistricts(Source):
    info = SourceInfo(
        id="lgd_subdistricts",
        title="Local Government Directory 2024: sub-district boundaries",
        publisher="Ministry of Panchayati Raj, Local Government Directory, via the DataMeet India community",
        homepage="https://lgd.gov.in/",
        license="CC0 (public domain), as stated in the publisher's own metadata",
        description="The Local Government Directory's 2024 sub-district boundaries for India, "
                    "redistributed by DataMeet. It carries today's district and sub-district "
                    "names with the 2011 Census codes, so the district crosswalk can say which "
                    "2011 tehsils today's districts are made of. Published under CC0, so the "
                    "derived figures can be published without restriction.",
        used_for=["District crosswalk", "Current district and tehsil membership"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        path = self.raw_dir / FILE
        if not path.exists():
            raise FileNotFoundError(f"{FILE} is not cached – run: uv run python -m pipeline fetch lgd_subdistricts")
        features = read_features(path)
        if not features:
            raise RuntimeError(f"{FILE} holds no features")
        districts = {}
        for feature in features:
            key = (feature["stcode11"], feature["dtcode11"], feature["dtname"])
            districts.setdefault(key, []).append(feature)
        print(f"    {len(features)} sub-districts in {len(districts)} districts")
        return {
            "vintage": VINTAGE,
            "_files": [FILE],
            "subdistricts": features,
        }
