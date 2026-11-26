"""OpenStreetMap vector layers for India, from Geofabrik's free shapefiles.

One 1.87 GB zip holds the whole country: roads, railways, water areas and waterways,
landuse, natural features, places, points of interest, transport features and building
footprints. Everything is generalised line work and polygon work; it carries no traffic
counts and no ownership, and the January 2021 vintage is stated in the Almanac.

The zip is a set of ESRI shapefiles, so core/shapefile.py reads them with no dependency.

The attribute tables use Geofabrik's schema: ``code`` is a numeric Geofabrik code (7203
and friends) and ``fclass`` is the OSM value itself (``forest``, ``farmland``,
``residential``, ``city``, ``airport`` ...). ``places`` carries ``population`` as well.
Downstream builders filter on ``fclass``.

Airports and airfields are not a layer of their own in the free set: they live in the
``transport`` layer (``fclass`` = ``airport`` or ``airfield``), which Plan 3 filters down
to the airports when it draws the runway tiles.
"""

from __future__ import annotations

import tempfile
import zipfile
from pathlib import Path

from ..core.shapefile import read_shapefile
from ..core.source import Source, SourceInfo

URL = "https://download.geofabrik.de/asia/india/india-latest-free.shp.zip"
ZIP = "india-latest-free.shp.zip"

# The layer stems inside the zip. The "_a" layers hold areas, the "_free_1" ones points
# (natural, places, pois, transport) or lines (roads, railways, waterways).
LAYERS = {
    "roads": "gis_osm_roads_free_1",
    "rail": "gis_osm_railways_free_1",
    "water": "gis_osm_water_a_free_1",
    "waterways": "gis_osm_waterways_free_1",
    "landuse": "gis_osm_landuse_a_free_1",
    "natural": "gis_osm_natural_free_1",
    "places": "gis_osm_places_free_1",
    "pois": "gis_osm_pois_free_1",
    "transport": "gis_osm_transport_free_1",
    "buildings": "gis_osm_buildings_a_free_1",
}


class OsmVector(Source):
    info = SourceInfo(
        id="osm_vector",
        title="OpenStreetMap vector extract of India (Geofabrik free shapefiles)",
        publisher="OpenStreetMap contributors, packaged by Geofabrik",
        homepage="https://download.geofabrik.de/asia/india/",
        license="Open Database License (ODbL) 1.0",
        description="Roads, railways, lakes and rivers, landuse, natural features, populated "
                    "places, points of interest, transport features (airports and airfields) and "
                    "building footprints, as generalised vector line and polygon work. It carries "
                    "no traffic counts, no ownership and no service level; coverage of power "
                    "plants, quarries and minor roads varies by state.",
        used_for=["Roads on the map", "Railroads on the map", "Lakes and rivers",
                  "Land cover", "City and town positions", "Airports"],
    )

    def fetch(self, force=False):
        self.download(URL, ZIP, force=force)

    def _read(self, zf: zipfile.ZipFile, stem: str):
        shp = f"{stem}.shp"
        if shp not in zf.namelist():
            return []
        dbf = f"{stem}.dbf"
        out = []
        with zf.open(shp) as sf, (zf.open(dbf) if dbf in zf.namelist() else None) as df:
            with tempfile.TemporaryDirectory() as tmp:
                sp = Path(tmp) / "s.shp"
                dp = Path(tmp) / "s.dbf"
                sp.write_bytes(sf.read())
                if df is not None:
                    dp.write_bytes(df.read())
                for props, geom in read_shapefile(sp, dp):
                    out.append((props, geom))
        return out

    def process(self):
        path = self.raw_dir / ZIP
        data: dict = {}
        with zipfile.ZipFile(path) as zf:
            for key, stem in LAYERS.items():
                rows = self._read(zf, stem)
                data[key] = rows
                print(f"    {key}: {len(rows)} features")
        return {
            "vintage": "Geofabrik OSM extract for India (January 2021 snapshot)",
            "_files": [ZIP],
            **data,
        }
