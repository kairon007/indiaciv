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

Two layers of the archive are deliberately left out, because a country-scale strategy map
draws neither and both of them are most of the file:

* **buildings** -- 9,978,664 footprints, 1.45 GB of ``.shp`` and 1.63 GB of ``.dbf`` inside
  the archive. The map draws its cities from the hex grid, not from building outlines, and
  nothing in the plan reads them. ``SKIP_LAYERS`` leaves them unread; the interim has no
  ``buildings`` key.
* **the minor street network** -- of the 4,333,599 road features only the major classes are
  kept (``ROAD_KEEP``). The other 4.1 million are the residential, unclassified, service,
  track and path features: the streets of every town, which a map of India never draws.

Airports and airfields are not a layer of their own in the free set: they live in the
``transport`` layer (``fclass`` = ``airport`` or ``airfield``), which Plan 3 filters down
to the airports when it draws the runway tiles.

**One interim per layer.** ``process()`` writes each layer as its own interim --
``osm_vector_roads``, ``osm_vector_landuse`` and so on, each holding the layer's
``(properties, geometry)`` tuples under ``data.features`` -- and returns a small index
that the CLI writes as ``osm_vector.json``. The layers are written one at a time and
released before the next is read, so the process never holds more than one of them, and a
builder that needs two of the nine reads two small files instead of the whole extract.
"""

from __future__ import annotations

import shutil
import struct
import tempfile
import zipfile
from pathlib import Path

from ..core.shapefile import read_shapefile
from ..core.source import Source, SourceInfo
from ..core.store import save_interim

URL = "https://download.geofabrik.de/asia/india/india-latest-free.shp.zip"
ZIP = "india-latest-free.shp.zip"
VINTAGE = "Geofabrik OSM extract for India (January 2021 snapshot)"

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

# Layers that are in the archive but not in the interim. Their shapefile is never opened,
# so their bytes are never read: the buildings layer alone is 3.1 GB of the archive.
SKIP_LAYERS = {"buildings"}

# The road classes a country-scale map draws. The archive's other 4.1 million road features
# -- residential, unclassified, service, track, path, footway, living_street and the rest --
# are the street network of every town and are dropped. Tertiary roads (the state and
# district roads) are in the archive too but are not in this list.
ROAD_KEEP = {
    "motorway", "trunk", "primary", "secondary",
    "motorway_link", "trunk_link", "primary_link", "secondary_link",
}

# Bytes copied at a time when a zip member is written out to disk.
CHUNK = 1 << 22


def _dbf_layout(head: bytes) -> tuple[int, int, dict[str, tuple[int, int]]]:
    """(header length, record length, {field: (offset in record, length)}) from a .dbf header."""
    header_len = struct.unpack_from("<H", head, 8)[0]
    record_len = struct.unpack_from("<H", head, 10)[0]
    fields: dict[str, tuple[int, int]] = {}
    pos = 32
    offset = 1  # byte 0 of a record is the deletion flag
    while pos < header_len and head[pos] != 0x0D:
        raw = head[pos:pos + 32]
        name = raw[:11].split(b"\0")[0].decode("latin-1")
        fields[name] = (offset, raw[16])
        offset += raw[16]
        pos += 32
    return header_len, record_len, fields


def _extract(zf: zipfile.ZipFile, stem: str, ext: str, dest: Path) -> Path:
    """Write one member of the archive to `dest`."""
    with zf.open(f"{stem}{ext}") as src, dest.open("wb") as out:
        shutil.copyfileobj(src, out, CHUNK)
    return dest


class OsmVector(Source):
    info = SourceInfo(
        id="osm_vector",
        title="OpenStreetMap vector extract of India (Geofabrik free shapefiles)",
        publisher="OpenStreetMap contributors, packaged by Geofabrik",
        homepage="https://download.geofabrik.de/asia/india/",
        license="Open Database License (ODbL) 1.0",
        description="The major road classes (motorway, trunk, primary, secondary and their "
                    "links), the whole railway network including narrow gauge, lakes and rivers, "
                    "landuse, natural features, populated places with their population, points "
                    "of interest and transport features such as airports and ferry terminals — "
                    "as generalised vector line and polygon work. The minor street network (4.1 "
                    "million residential, service and path features) and the 10 million building "
                    "footprints are NOT included: a country-scale map draws neither. Tertiary "
                    "roads (the state and district roads) are in the archive but not in this "
                    "layer. The layer carries no traffic counts, no ownership and no service "
                    "level, and coverage varies by state.",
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

    def _read_selected(self, zf: zipfile.ZipFile, stem: str, keep: set[str]) -> tuple[list, int]:
        """Read only the records whose `fclass` is in `keep`. Returns (features, scanned).

        The reader loads a whole layer into memory, and the roads layer is 4,333,599
        features of which only 215,311 are wanted: read whole it costs 9 GB and 44 seconds,
        and 4.1 million features are built only to be thrown away. The archive ships a .shx
        index with every record's byte offset, so the wanted records are copied into a
        small temporary .shp/.dbf pair first and the reader never sees the rest. The
        features it returns are the same ones a full read would produce, in file order.
        """
        shp, shx, dbf = f"{stem}.shp", f"{stem}.shx", f"{stem}.dbf"
        if not all(n in zf.namelist() for n in (shp, shx, dbf)):
            return [], 0
        want = {k.lower().encode("latin-1") for k in keep}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src_shp = _extract(zf, stem, ".shp", tmp / "s.shp")
            src_shx = _extract(zf, stem, ".shx", tmp / "s.shx")
            src_dbf = _extract(zf, stem, ".dbf", tmp / "s.dbf")

            # Which records to keep: the fclass of every row of the attribute table.
            with src_dbf.open("rb") as f:
                head = f.read(1024)
            n_records = struct.unpack_from("<I", head, 4)[0]
            header_len, record_len, fields = _dbf_layout(head)
            f_offset, f_length = fields["fclass"]
            flags = bytearray(n_records)
            with src_dbf.open("rb") as f:
                f.seek(header_len)
                i = 0
                while i < n_records:
                    block = f.read(record_len * 4096)
                    if not block:
                        break
                    for j in range(len(block) // record_len):
                        base = j * record_len
                        value = block[base + f_offset:base + f_offset + f_length].strip()
                        if value.lower() in want:
                            flags[i + j] = 1
                    i += len(block) // record_len

            # The .shx index: every record's offset and length.
            index = src_shx.read_bytes()
            n_indexed = (len(index) - 100) // 8
            if n_indexed != n_records:
                raise ValueError(f"{stem}: the .shx indexes {n_indexed} records, the .dbf has {n_records}")

            # The filtered shapefile: the same header, the wanted records only.
            out_shp = tmp / "new.shp"
            total = 100
            with src_shp.open("rb") as src, out_shp.open("wb") as dst:
                header = bytearray(src.read(100))
                dst.write(header)
                for i in range(n_indexed):
                    if not flags[i]:
                        continue
                    off_words, len_words = struct.unpack_from(">ii", index, 100 + 8 * i)
                    src.seek(off_words * 2)
                    # the .shx content length excludes the record's own 8-byte header
                    rec = src.read(8 + len_words * 2)
                    dst.write(rec)
                    total += len(rec)
                struct.pack_into(">i", header, 24, total // 2)  # the file length, in 16-bit words
                dst.seek(0)
                dst.write(header)

            # The filtered attribute table: the same header and rows, the kept ones only.
            out_dbf = tmp / "new.dbf"
            kept = sum(flags)
            with src_dbf.open("rb") as src, out_dbf.open("wb") as dst:
                dbf_header = bytearray(src.read(header_len))
                struct.pack_into("<I", dbf_header, 4, kept)
                dst.write(dbf_header)
                for i in range(n_indexed):
                    if not flags[i]:
                        continue
                    src.seek(header_len + i * record_len)
                    dst.write(src.read(record_len))

            return list(read_shapefile(out_shp, out_dbf)), n_records

    def _process_layer(self, zf: zipfile.ZipFile, key: str, stem: str) -> tuple[str, int]:
        """Read one layer, write its own interim, and return (interim name, feature count).

        The layer is written out and released before the next one is read, so only one
        layer is ever in memory at a time.
        """
        if key == "roads":
            rows, scanned = self._read_selected(zf, stem, ROAD_KEEP)
            print(f"    {key}: {len(rows)} features (of {scanned}; the minor street network is dropped)")
        else:
            rows = self._read(zf, stem)
            print(f"    {key}: {len(rows)} features")
        name = f"{self.id}_{key}"
        save_interim(name, {"features": rows}, vintage=VINTAGE)
        return name, len(rows)

    def process(self):
        path = self.raw_dir / ZIP
        layers: list[str] = []
        counts: dict[str, int] = {}
        with zipfile.ZipFile(path) as zf:
            for key, stem in LAYERS.items():
                if key in SKIP_LAYERS:
                    print(f"    {key}: skipped ({stem} is not read at all)")
                    continue
                name, count = self._process_layer(zf, key, stem)
                layers.append(name)
                counts[key] = count
        # The CLI writes this dict as osm_vector.json: an index, not the data itself.
        # Each layer lives in its own interim, so a builder that needs two of the nine
        # reads two small files instead of the whole extract.
        return {
            "vintage": VINTAGE,
            "layers": layers,
            "counts": counts,
            "skipped": sorted(SKIP_LAYERS),
            "note": "Each layer is written as its own interim, named osm_vector_<layer>, so a "
                    "builder reads only the layers it needs; its data is under 'features'. "
                    "This file is the index: the layer names, their feature counts, and the "
                    "layers the archive carries that are deliberately not read.",
            "_files": [ZIP],
        }
