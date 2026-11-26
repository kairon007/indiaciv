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
into a 3000 x 3200 byte grid (9.6 MB raw) that any builder can sample in
milliseconds. The interim is 1.7 MB: a real 11-class grid compresses about
seven-fold, where a uniform one would compress a thousand-fold. The 7.5 GB stays
in data/raw/worldcover/ and is never read again.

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

``rasterio`` and ``numpy`` are imported inside :func:`add_tile`, not at the top of the
module: the builder reads the grid through ``core.store``'s codec, and the one
dependency this project has must not be dragged into the build.
"""

from __future__ import annotations

import math
from pathlib import Path

from ..core import fetch
from ..core.source import Source, SourceInfo
from ..core.store import decode_grid, encode_grid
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
    """The (row, col) of the cell containing (lon, lat). Row 0 is the north edge.

    math.floor, not int(): int() truncates towards zero, so a point just west of
    the window would land in column 0 instead of falling outside the grid.
    """
    return math.floor((LAT1 - lat) / STEP), math.floor((lon - LON0) / STEP)


def dst_transform(col0: int, row0: int) -> tuple[float, float, float, float, float, float]:
    """The affine of the grid's window at (col0, row0), as (a, b, c, d, e, f).

    The grid is north-up: the y step is negative, so the rows run from the
    northern edge (row 0, latitude LAT1) downwards, and the window's upper-left
    corner sits at (LON0 + col0*step, LAT1 - row0*step). This is the transform
    the tiles are reprojected into, so a flip of its sign would put the whole
    country upside down.
    """
    return (STEP, 0.0, LON0 + col0 * STEP, 0.0, -STEP, LAT1 - row0 * STEP)


def place_tile(grid: bytearray, tile: bytes, row0: int, col0: int, width: int) -> None:
    """Write a reprojected tile into the grid at (row0, col0).

    `tile` holds the tile's rows in order, each `width` cells wide. The tile was
    reprojected north-up, so its FIRST row is the northernmost one and goes into
    the grid's row0; the rows follow downwards. Writing them the other way round
    would put the country upside down, so this is where the row order is decided
    -- and it is a plain function so a test can pin it.

    A chunk that is not exactly `width` cells long raises: assigning a shorter or
    longer slice to a bytearray would RESIZE it, silently corrupting the grid.
    """
    if width <= 0:  # a window with no columns writes nothing
        return
    for r, start in enumerate(range(0, len(tile), width)):
        chunk = tile[start:start + width]
        if len(chunk) != width:
            raise ValueError(f"place_tile: row {r} has {len(chunk)} cells, expected {width}")
        at = (row0 + r) * COLS + col0
        if at + width > len(grid):
            raise ValueError(f"place_tile: row {r} would run past the end of the grid")
        grid[at:at + width] = chunk


def add_tile(grid: bytearray, path: Path, lat: int, lon: int) -> None:
    """Reproject one downloaded tile into the grid, at its window's origin.

    This is the whole per-tile path -- open the tile, reproject it into the
    window of the grid, write it there -- so that a test can run it on a
    synthetic tile and see where the country ends up. The transforms, the window
    and the row order are all in here, which is the point: a test that runs this
    observes all of them at once.
    """
    import numpy as np
    import rasterio
    from rasterio.transform import Affine
    from rasterio.warp import Resampling, reproject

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
            dst_transform=Affine(*dst_transform(col0, row0)),
            dst_crs=src.crs,
            dst_nodata=0,
            resampling=Resampling.nearest,
            init_dest_nodata=True,
        )
    place_tile(grid, dst.tobytes(), row0, col0, col1 - col0)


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
        got, skipped, failed, total = 0, [], [], 0
        for i, (lat, lon) in enumerate(tiles, 1):
            name = TILE.format(lat=lat, lon=lon)
            if self.offline and name in UNPUBLISHED_TILES:
                skipped.append(name)
                continue
            path = download_checked(
                self, BASE_URL + name, name, force=force, magic=TIFF_MAGIC, binary=True, skip_errors=True
            )
            if path is None:
                # download_checked() returns None both for a tile ESA does not publish
                # (a 404) and for a transfer that failed, so ask the bucket which it
                # was: the two are counted separately, because one is expected and the
                # other is a hole in the data.
                if self.offline:
                    # offline the bucket cannot be asked, and the only way to get here
                    # is a cached file that was not a GeoTIFF
                    failed.append(name)
                    print(f"    ({i}/{len(tiles)}) {name}: cached file is not a GeoTIFF "
                          f"-- discarded", flush=True)
                    continue
                published = fetch.url_exists(BASE_URL + name)
                if published:
                    failed.append(name)
                    print(f"    ({i}/{len(tiles)}) {name}: download FAILED (published but not "
                          f"fetched) -- re-run the fetch", flush=True)
                else:
                    skipped.append(name)
                    print(f"    ({i}/{len(tiles)}) {name}: not published (open sea) -- skipped", flush=True)
                continue
            size = path.stat().st_size
            total += size
            got += 1
            print(f"    ({i}/{len(tiles)}) {name}: {size / 1e6:.0f} MB ({total / 1e9:.2f} GB so far)",
                  flush=True)
        print(f"    {got} tiles downloaded ({total / 1e9:.2f} GB), "
              f"{len(skipped)} not published (open sea), {len(failed)} failed", flush=True)
        if failed:
            print(f"    ! {len(failed)} tiles did not download: {', '.join(failed)}", flush=True)

    def process(self):
        grid = bytearray(COLS * ROWS)
        used: list[str] = []
        for lat, lon in tile_bands():
            name = TILE.format(lat=lat, lon=lon)
            path = self.raw_dir / name
            if not path.exists():
                if name not in UNPUBLISHED_TILES:
                    # "null never means 0": a tile that was never fetched leaves a hole
                    # the grid would report as "no cover", and the OSM fallback would
                    # fill it with an unrelated class. Refuse to build the interim.
                    raise RuntimeError(
                        f"a published tile is missing from {self.raw_dir}: {name}. Run "
                        f"'uv run python -m pipeline fetch worldcover' until it is there, "
                        f"then process again -- a grid with a hole would map it as no cover."
                    )
                continue
            add_tile(grid, path, lat, lon)
            used.append(name)
        print(f"    {len(used)} tiles -> {COLS} x {ROWS} cells of {STEP}°")
        for code, name in CLASSES.items():
            n = grid.count(code)
            print(f"      {code:>4} {name:<20} {n:>9,}  {100 * n / len(grid):5.1f}%")
        n = grid.count(0)
        print(f"       0 {'(unmapped)':<20} {n:>9,}  {100 * n / len(grid):5.1f}%")
        return {
            "bbox": [LON0, LAT0, LON1, LAT1],
            "step": STEP,
            "cols": COLS,
            "rows": ROWS,
            "classes": sorted(CLASSES),
            "grid": encode_grid(bytes(grid)),
            "vintage": VINTAGE,
            "note": "Class 80 is water and has no cover id; 0 means unmapped. The grid is "
                    "north-up: row 0 is the northernmost row of the bbox, column 0 the "
                    "westernmost, and a cell's centre is at (lon0 + (col+0.5)*step, "
                    "lat1 - (row+0.5)*step).",
            "_files": used,
        }
