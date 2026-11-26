"""ESA WorldCover 10 m land cover for India, downsampled to a 1 km class grid.

ESA's WorldCover is a global 10 m land-cover map, published as 3°x3° GeoTIFF tiles
under CC BY 4.0 -- free, no login, no API key. The 2021 v200 release is the one this
source reads.

**Why this and not the OSM landuse polygons.** Measured over the 2026-11-26 Geofabrik
extract, OSM maps India's farmland at 0.3% of the country's area (645,235 km² of
'forest' against 10,585 km² of 'farmland', 'orchard', 'farmyard' and 'vineyard').
Farmland is essentially absent, so the dominant-class vote picks forest almost
everywhere it appears and the map reads as 50.6% forest and 2.9% cropland. India is
roughly 45% cropland. WorldCover says so.

**Why a grid and not the raster.** The tiles are 7.5 GB of 10 m data. The map only
needs one class per ~1 km cell, so the source downsamples once, at process time,
into a 3000 x 3200 byte grid (9.6 MB raw, a few hundred KB compressed) that any
builder can sample in milliseconds. The 7.5 GB stays in data/raw/worldcover/ and is
never read again.

**The window.** lon 68-98, lat 6-38, with room for the border states. The grid is
north-up: row 0 is the northernmost row (lat 38), column 0 the westernmost (lon 68),
and a cell's centre sits at (lon0 + (col+0.5)*step, lat1 - (row+0.5)*step).

**The tiles.** ESA publishes a 3° tile only where it contains land, so 19 of the
window's 121 tiles are open sea and are not published at all: they answer 404. The
fetch treats a missing tile as "no land there" and leaves those cells unmapped (0).
The tile name carries the south-west corner in DEGREES -- N21E078 is lat 21-24,
lon 78-81 -- not the band index.

**Why the tiles land on disk.** GDAL reads the same tiles over HTTP with its
``/vsicurl/`` driver, so a later raster source never has to pull 7.5 GB down just to
read it. This run kept a local copy because a download was already in flight; the
``/vsicurl/`` route is the one any new raster source should take.

``rasterio`` and ``numpy`` are imported inside :meth:`Worldcover.process`, not at the
top of the module: the builder reads this module's grid helpers, and the one
dependency this project has must not be dragged into the build.
"""

from __future__ import annotations

import base64
import zlib

from ..core.source import Source, SourceInfo
from ._resource_util import download_checked

BASE_URL = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
TILE = "ESA_WorldCover_10m_2021_v200_N{lat:02d}E{lon:03d}_Map.tif"
VINTAGE = "ESA WorldCover 10 m, 2021 v200"

# The window the map covers: India's bounding box, with room for the border states.
LON0, LAT0, LON1, LAT1 = 68.0, 6.0, 98.0, 38.0

# One cell per 0.01° (about 1.1 km). The grid is north-up, so the rows run from
# the northern edge (lat 38) downwards.
STEP = 0.01
COLS = int(round((LON1 - LON0) / STEP))  # 3000
ROWS = int(round((LAT1 - LAT0) / STEP))  # 3200

# ESA's own class codes. Water (80) is one of them, but it is water rather than a
# land cover, so it has no cover id; 0 means the cell was never mapped.
CLASSES = {
    10: "Trees",
    20: "Shrubland",
    30: "Grassland",
    40: "Cropland",
    50: "Built-up",
    60: "Barren",
    70: "Snow and ice",
    80: "Water",
    90: "Herbaceous wetland",
    95: "Mangroves",
    100: "Moss and lichen",
}

# The 19 tiles of the window ESA does not publish: they hold no land at all.
# Only used to keep an --offline fetch from asking for files that do not exist;
# online, the fetch finds the 404 itself.
UNPUBLISHED_TILES = {
    "ESA_WorldCover_10m_2021_v200_N06E066_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N06E069_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N06E084_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N06E087_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N09E066_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N09E069_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N09E084_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N09E087_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N12E066_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N12E069_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N12E081_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N12E084_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N12E087_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N15E066_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N15E069_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N15E084_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N15E087_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N15E090_Map.tif",
    "ESA_WorldCover_10m_2021_v200_N18E066_Map.tif",
}

# Every tile is a GeoTIFF, so it starts with a little-endian TIFF header.
TIFF_MAGIC = b"II*\x00"


def tile_bands() -> list[tuple[int, int]]:
    """The (lat, lon) south-west corners of the 3° x 3° tiles the window needs.

    The window spans 11 lat bands (6..36) and 11 lon bands (66..96): 121 tiles.
    """
    lats = range(int(LAT0 // 3) * 3, int(LAT1 // 3) * 3 + 1, 3)
    lons = range(int(LON0 // 3) * 3, int(LON1 // 3) * 3 + 1, 3)
    return [(lat, lon) for lat in lats for lon in lons]


def window(lat: int, lon: int) -> tuple[int, int, int, int]:
    """The tile's window in the global grid: (row0, row1, col0, col1), clipped.

    An interior tile covers 300 x 300 cells; the tiles at the edge of the window
    are cut down to what lies inside it.
    """
    col0 = max(0, int(round((lon - LON0) / STEP)))
    col1 = min(COLS, int(round((lon + 3 - LON0) / STEP)))
    row0 = max(0, int(round((LAT1 - (lat + 3)) / STEP)))
    row1 = min(ROWS, int(round((LAT1 - lat) / STEP)))
    return row0, row1, col0, col1


def cell_index(lon: float, lat: float) -> tuple[int, int]:
    """The (row, col) of the cell containing (lon, lat). Row 0 is the north edge."""
    return int((LAT1 - lat) / STEP), int((lon - LON0) / STEP)


def encode_grid(grid: bytes) -> str:
    """The grid as one base64 string of zlib-compressed bytes, row 0 first."""
    return base64.b64encode(zlib.compress(grid, 9)).decode("ascii")


def decode_grid(text: str) -> bytes:
    """The grid back: one class code per byte, row 0 first, COLS * ROWS bytes."""
    return zlib.decompress(base64.b64decode(text))


class Worldcover(Source):
    info = SourceInfo(
        id="worldcover",
        title="ESA WorldCover 10 m global land cover (2021 v200), for India",
        publisher="European Space Agency (ESA) and the WorldCover consortium",
        homepage="https://esa-worldcover.org/",
        license="CC BY 4.0 (ESA WorldCover 10m v200, 2021)",
        description="A global 10 m land-cover map for 2021, published as 3°x3° GeoTIFF tiles "
                    "covering every part of the world that has land. Eleven classes: trees, "
                    "shrubland, grassland, cropland, built-up, barren, snow and ice, water, "
                    "herbaceous wetland, mangroves and moss and lichen. The tiles are "
                    "downsampled here to a 1 km class grid over lon 68-98, lat 6-38, so the "
                    "map's land cover is measured land cover rather than whatever a crowd "
                    "mapped as farmland.",
        used_for=["Land cover (biomes)", "Forest / cropland / developed shares"],
    )

    def fetch(self, force=False):
        tiles = tile_bands()
        print(f"    {len(tiles)} tiles to try (~7.5 GB at ~4 MB/s -- this takes about 30 minutes)",
              flush=True)
        got, skipped, total = 0, [], 0
        for i, (lat, lon) in enumerate(tiles, 1):
            name = TILE.format(lat=lat, lon=lon)
            if self.offline and name in UNPUBLISHED_TILES:
                skipped.append(name)
                continue
            path = download_checked(
                self, BASE_URL + name, name, force=force, magic=TIFF_MAGIC, binary=True, skip_errors=True
            )
            if path is None:
                skipped.append(name)
                print(f"    ({i}/{len(tiles)}) {name}: not published (open sea) -- skipped", flush=True)
                continue
            size = path.stat().st_size
            total += size
            got += 1
            print(f"    ({i}/{len(tiles)}) {name}: {size / 1e6:.0f} MB ({total / 1e9:.2f} GB so far)",
                  flush=True)
        print(f"    {got} tiles downloaded ({total / 1e9:.2f} GB), {len(skipped)} not published (open sea)",
              flush=True)

    def process(self):
        # The one dependency, imported here so that the builders -- which read the
        # grid helpers above -- never pull it in.
        import numpy as np
        import rasterio
        from rasterio.transform import Affine
        from rasterio.warp import Resampling, reproject

        grid = np.zeros((ROWS, COLS), dtype=np.uint8)
        transform = Affine(STEP, 0.0, LON0, 0.0, -STEP, LAT1)
        used: list[str] = []
        missing: list[str] = []
        for lat, lon in tile_bands():
            name = TILE.format(lat=lat, lon=lon)
            path = self.raw_dir / name
            if not path.exists():
                if name not in UNPUBLISHED_TILES:
                    missing.append(name)
                continue
            row0, row1, col0, col1 = window(lat, lon)
            with rasterio.open(path) as src:
                # GDAL reads the tile itself and downsamples it into the window of
                # the global grid, so the 10 m raster is never held in memory here.
                dst = np.zeros((row1 - row0, col1 - col0), dtype=np.uint8)
                reproject(
                    source=rasterio.band(src, 1),
                    destination=dst,
                    src_transform=src.transform,
                    src_crs=src.crs,
                    src_nodata=src.nodata,
                    dst_transform=transform * Affine.translation(col0, row0),
                    dst_crs=src.crs,
                    dst_nodata=0,
                    resampling=Resampling.nearest,
                    init_dest_nodata=True,
                )
            grid[row0:row1, col0:col1] = dst
            used.append(name)
        if missing:
            print(f"    ! {len(missing)} published tiles are missing: {', '.join(missing)}")
        print(f"    {len(used)} tiles -> {COLS} x {ROWS} cells of {STEP}°")
        counts = np.bincount(grid.ravel(), minlength=101)
        for code, name in CLASSES.items():
            n = int(counts[code])
            print(f"      {code:>4} {name:<20} {n:>9,}  {100 * n / grid.size:5.1f}%")
        n = int(counts[0])
        print(f"       0 {'(unmapped)':<20} {n:>9,}  {100 * n / grid.size:5.1f}%")
        return {
            "bbox": [LON0, LAT0, LON1, LAT1],
            "step": STEP,
            "cols": COLS,
            "rows": ROWS,
            "classes": sorted(CLASSES),
            "grid": encode_grid(grid.tobytes()),
            "vintage": VINTAGE,
            "note": "Class 80 is water and has no cover id; 0 means unmapped. The grid is "
                    "north-up: row 0 is the northernmost row of the bbox, column 0 the "
                    "westernmost, and a cell's centre is at (lon0 + (col+0.5)*step, "
                    "lat1 - (row+0.5)*step).",
            "_files": used,
        }
