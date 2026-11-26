"""ESA WorldCover: the tile window, the grid geometry and the class mapping."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build.india_cover import WORLDCOVER_CLASS
from pipeline.build.world import _WorldCoverIndex
from pipeline.core.paths import INTERIM
from pipeline.core.store import decode_grid, encode_grid
from pipeline.sources.worldcover import (
    CLASSES,
    COLS,
    LAT0,
    LAT1,
    LON0,
    LON1,
    ROWS,
    STEP,
    TILE,
    UNPUBLISHED_TILES,
    add_tile,
    cell_index,
    dst_transform,
    place_tile,
    tile_bands,
    window,
)

try:  # the project's one dependency; the module still imports without it
    import numpy as np
    import rasterio
    from rasterio.transform import Affine
except ImportError:  # pragma: no cover
    np = rasterio = Affine = None


class TestTiles(unittest.TestCase):
    def test_tile_name_carries_the_south_west_corner_in_degrees(self):
        # N21E078 is lat 21-24, lon 78-81 -- degrees, not the band index.
        self.assertEqual(TILE.format(lat=21, lon=78), "ESA_WorldCover_10m_2021_v200_N21E078_Map.tif")
        self.assertEqual(TILE.format(lat=6, lon=66), "ESA_WorldCover_10m_2021_v200_N06E066_Map.tif")

    def test_the_window_needs_121_tiles(self):
        tiles = tile_bands()
        self.assertEqual(len(tiles), 121)
        self.assertEqual(len({lat for lat, _ in tiles}), 11)
        self.assertEqual(len({lon for _, lon in tiles}), 11)

    def test_the_bands_cover_the_window(self):
        tiles = tile_bands()
        self.assertEqual(min(lat for lat, _ in tiles), 6)
        self.assertEqual(max(lat for lat, _ in tiles), 36)
        self.assertEqual(min(lon for _, lon in tiles), 66)
        self.assertEqual(max(lon for _, lon in tiles), 96)

    def test_nineteen_tiles_are_not_published(self):
        # ESA publishes a 3° tile only where it has land; these 19 are open sea and
        # answer 404, so the fetch skips them instead of failing.
        self.assertEqual(len(UNPUBLISHED_TILES), 19)
        self.assertEqual(
            UNPUBLISHED_TILES,
            {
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
            },
        )

    def test_every_unpublished_tile_is_inside_the_window(self):
        in_window = {TILE.format(lat=lat, lon=lon) for lat, lon in tile_bands()}
        self.assertEqual(UNPUBLISHED_TILES - in_window, set())


class TestWindow(unittest.TestCase):
    def test_an_interior_tile_is_300_by_300(self):
        # The tile at lat 21-24, lon 78-81 sits between rows 1400 and 1700 and
        # columns 1000 and 1300 of the global grid.
        self.assertEqual(window(21, 78), (1400, 1700, 1000, 1300))

    def test_the_ne_corners_are_clipped(self):
        self.assertEqual(window(36, 96), (0, 200, 2800, 3000))

    def test_the_sw_corner_is_clipped(self):
        self.assertEqual(window(24, 66), (1100, 1400, 0, 100))

    def test_every_window_stays_inside_the_grid(self):
        for lat, lon in tile_bands():
            row0, row1, col0, col1 = window(lat, lon)
            self.assertLess(row0, row1)
            self.assertLess(col0, col1)
            self.assertLessEqual(row1, ROWS)
            self.assertLessEqual(col1, COLS)


class TestGrid(unittest.TestCase):
    def test_the_grid_is_3000_by_3200(self):
        self.assertEqual((COLS, ROWS), (3000, 3200))
        self.assertEqual(COLS * ROWS, 9_600_000)

    def test_the_bbox_and_step_agree_with_the_grid(self):
        self.assertEqual((LON0, LAT0, LON1, LAT1), (68.0, 6.0, 98.0, 38.0))
        self.assertEqual(STEP, 0.01)
        self.assertAlmostEqual(COLS * STEP, LON1 - LON0)
        self.assertAlmostEqual(ROWS * STEP, LAT1 - LAT0)

    def test_row_zero_is_the_northernmost_row(self):
        # A point at the north-west corner of the window is cell (0, 0); one at the
        # south-east corner is the last cell. A flipped grid would swap these.
        self.assertEqual(cell_index(68.0, 37.99), (0, 0))
        self.assertEqual(cell_index(97.995, 6.005), (3199, 2999))

    def test_a_cell_index_names_the_cell_that_contains_the_point(self):
        row, col = cell_index(68.005, 37.995)
        self.assertEqual((row, col), (0, 0))
        self.assertAlmostEqual(LON0 + (col + 0.5) * STEP, 68.005)
        self.assertAlmostEqual(LAT1 - (row + 0.5) * STEP, 37.995)

    def test_the_grid_round_trips(self):
        grid = bytearray(COLS * ROWS)
        grid[0] = 40  # the north-west cell is cropland
        grid[-1] = 10  # the south-east cell is trees
        back = decode_grid(encode_grid(bytes(grid)))
        self.assertEqual(len(back), COLS * ROWS)
        self.assertEqual(back[0], 40)
        self.assertEqual(back[-1], 10)
        self.assertEqual(bytes(back), bytes(grid))

    def test_the_encoded_grid_is_small(self):
        # A uniform grid compresses to a few kB. The real 11-class grid is about
        # 1.7 MB, so this bound is about the encoding, not about the real payload.
        grid = bytes([40]) * (COLS * ROWS)
        self.assertLess(len(encode_grid(grid)), 400_000)


class TestProducerRowOrder(unittest.TestCase):
    """The producer's own row order: row 0 is the northernmost row.

    The consumer (world.py) reads the grid with its own arithmetic, so both sides
    have to agree that row 0 is the north. These tests pin the producer's half:
    the transform it reprojects into and the rows it writes a tile into. A flip
    there would leave a plausible-looking class mix and an upside-down map.
    """

    def test_the_destination_transform_maps_the_window_corner(self):
        # The window's upper-left corner is at (LON0 + col0*step, LAT1 - row0*step),
        # and the y step is negative: the rows run north to south.
        for col0, row0 in ((0, 0), (1000, 1400), (2800, 200)):
            a, b, c, d, e, f = dst_transform(col0, row0)
            self.assertAlmostEqual(c, LON0 + col0 * STEP)
            self.assertAlmostEqual(f, LAT1 - row0 * STEP)
            self.assertAlmostEqual(a, STEP)
            self.assertAlmostEqual(e, -STEP)
            self.assertEqual((b, d), (0.0, 0.0))

    def test_the_first_row_is_the_northernmost(self):
        # A synthetic grid with a marker in its first and last row, decoded back.
        grid = bytearray(COLS * ROWS)
        grid[0] = 40
        grid[(ROWS - 1) * COLS] = 10
        raw = decode_grid(encode_grid(bytes(grid)))
        self.assertEqual(raw[0], 40)
        self.assertEqual(raw[(ROWS - 1) * COLS], 10)
        # The producer's transform puts row 0 at the top of the window: its y step
        # is negative, so the latitude falls as the row index grows.
        a, b, c, d, e, f = dst_transform(0, 0)
        north = f + 0.5 * e  # the centre of row 0
        south = f + (ROWS - 0.5) * e  # the centre of the last row
        self.assertAlmostEqual(north, LAT1 - 0.5 * STEP)
        self.assertAlmostEqual(south, LAT0 + 0.5 * STEP)
        self.assertGreater(north, south)

    def test_a_tile_is_written_with_its_northern_edge_first(self):
        # The rows of a tile's window run from its northern edge (lat+3) down to
        # its southern edge (lat), cut to the window's own edges where the tile
        # hangs over them. A swapped row0/row1 would put the mountains at the
        # bottom of the country.
        for lat, lon in tile_bands():
            row0, row1, col0, col1 = window(lat, lon)
            a, b, c, d, e, f = dst_transform(col0, row0)
            top = LAT1 - row0 * STEP  # the latitude of the window's top edge
            bottom = LAT1 - row1 * STEP  # ... and of its bottom edge
            self.assertAlmostEqual(top, min(lat + 3, LAT1), places=6)
            self.assertAlmostEqual(bottom, max(lat, LAT0), places=6)
            self.assertLess(row0, row1)
            self.assertGreater(top, bottom)

    def test_the_northernmost_tile_starts_at_row_zero(self):
        # The top band of the window (lat 36-39) is cut down to the rows that lie
        # inside it, and it is the first row of the grid.
        row0, row1, col0, col1 = window(36, 78)
        self.assertEqual((row0, row1), (0, 200))
        a, b, c, d, e, f = dst_transform(col0, row0)
        self.assertAlmostEqual(f, LAT1)

    def test_a_cell_outside_the_window_has_no_cell(self):
        # math.floor, not int(): a point just west of the window is outside it,
        # not in the westernmost column.
        self.assertEqual(cell_index(LON0 - 0.001, LAT1), (0, -1))
        self.assertEqual(cell_index(LON0, LAT1 + 0.001), (-1, 0))


class TestTilePlacement(unittest.TestCase):
    """The row order of the write itself: the tile's first row goes to row0.

    The tile is reprojected north-up, so its first row is its northernmost one.
    Writing the rows the other way round would put the country upside down, which
    is why the write is a function of its own and not a slice assignment.
    """

    TILE = bytes([40, 41, 42, 43, 44, 45])  # three rows of two cells

    def test_the_tiles_first_row_lands_in_row0(self):
        grid = bytearray(COLS * ROWS)
        place_tile(grid, self.TILE, row0=10, col0=5, width=2)
        self.assertEqual(grid[10 * COLS + 5:10 * COLS + 7], bytes([40, 41]))
        self.assertEqual(grid[11 * COLS + 5:11 * COLS + 7], bytes([42, 43]))
        self.assertEqual(grid[12 * COLS + 5:12 * COLS + 7], bytes([44, 45]))

    def test_nothing_is_written_around_the_tile(self):
        grid = bytearray(COLS * ROWS)
        place_tile(grid, self.TILE, row0=10, col0=5, width=2)
        self.assertEqual(grid[9 * COLS + 5], 0)  # above
        self.assertEqual(grid[13 * COLS + 5], 0)  # below
        self.assertEqual(grid[10 * COLS + 4], 0)  # left
        self.assertEqual(grid[10 * COLS + 7], 0)  # right

    def test_the_tiles_rows_keep_their_order(self):
        # Each row of the tile is its own row of the grid: the tile is not
        # flattened into the grid sideways.
        grid = bytearray(COLS * ROWS)
        place_tile(grid, self.TILE, row0=10, col0=5, width=2)
        self.assertEqual(grid[10 * COLS + 5], 40)
        self.assertEqual(grid[10 * COLS + 6], 41)
        self.assertEqual(grid[11 * COLS + 5], 42)
        self.assertEqual(grid[11 * COLS + 6], 43)
        self.assertEqual(grid[12 * COLS + 5], 44)
        self.assertEqual(grid[12 * COLS + 6], 45)

    def test_a_short_row_raises(self):
        # Assigning a shorter slice to a bytearray would RESIZE it, silently
        # corrupting the grid, so a length mismatch has to be loud.
        grid = bytearray(100)
        with self.assertRaises(ValueError):
            place_tile(grid, bytes([40, 41, 42]), row0=0, col0=0, width=2)
        self.assertEqual(len(grid), 100)

    def test_a_row_that_runs_past_the_grid_raises(self):
        grid = bytearray(100)
        with self.assertRaises(ValueError):
            place_tile(grid, bytes([40, 41]), row0=0, col0=99, width=2)
        self.assertEqual(len(grid), 100)


class TestShippedGrid(unittest.TestCase):
    """The grid the producer actually wrote, when the interim is there.

    This reads a PRE-BUILT artifact, so it proves the shipped interim's integrity
    -- that the file in data/interim is the north-up grid -- and nothing about the
    code that wrote it. It skips when the interim is not built. The code path
    itself is observed by TestRealProducerPath below, which runs the producer on
    a synthetic tile.
    """

    @classmethod
    def setUpClass(cls):
        path = INTERIM / "worldcover.json"
        if not path.exists():
            raise unittest.SkipTest("worldcover interim not built yet")
        cls.data = json.loads(path.read_text())["data"]
        cls.grid = decode_grid(cls.data["grid"])
        cls.cols = cls.data["cols"]

    def share(self, code: int, r0: int, r1: int) -> float:
        block = self.grid[r0 * self.cols:r1 * self.cols]
        return block.count(code) / len(block)

    def test_the_top_of_the_grid_is_the_himalaya(self):
        # Rows 0-400 are lat 38-34: the Himalaya and Tibet, barren and snow.
        self.assertGreater(self.share(60, 0, 400) + self.share(70, 0, 400), 0.4)
        self.assertLess(self.share(40, 0, 400), 0.1)

    def test_the_middle_of_the_grid_is_the_indo_gangetic_plain(self):
        # Rows 1200-1600 are lat 26-22: the plain, cropland and trees.
        self.assertGreater(self.share(40, 1200, 1600), 0.25)

    def test_the_bottom_of_the_grid_is_the_sea(self):
        # Rows 3000-3200 are lat 8-6: the Indian Ocean, unmapped or water.
        self.assertGreater(self.share(80, 3000, 3200) + self.share(0, 3000, 3200), 0.5)


class TestRealProducerPath(unittest.TestCase):
    """The producer's real path, run on a synthetic tile.

    The unit tests above pin the helpers' own contracts. This one runs the code
    the producer runs -- open a tile, reproject it into the grid's window, write
    it there -- and looks at where the classes land, so it observes the
    transform, the window's origin, the row order and the call site at once. It
    needs no downloaded tile: the synthetic one is a 3° GeoTIFF whose northern
    half is cropland and whose southern half is trees.
    """

    LAT, LON = 24, 72  # the tile covers lat 24-27, lon 72-75

    def _tile(self, directory: Path) -> Path:
        """A 3° GeoTIFF: cropland in the north, trees in the south."""
        path = directory / "synthetic_N24E072.tif"
        data = np.full((300, 300), 10, dtype=np.uint8)
        data[:150, :] = 40  # the northern half is cropland
        transform = Affine(0.01, 0.0, 72.0, 0.0, -0.01, 27.0)
        with rasterio.open(path, "w", driver="GTiff", height=300, width=300, count=1,
                           dtype="uint8", crs="EPSG:4326", transform=transform, nodata=0) as dst:
            dst.write(data, 1)
        return path

    def test_the_northern_half_lands_in_the_northern_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._tile(Path(tmp))
            grid = bytearray(COLS * ROWS)
            add_tile(grid, path, self.LAT, self.LON)
        row0, row1, col0, col1 = window(self.LAT, self.LON)
        self.assertEqual((row0, row1, col0, col1), (1100, 1400, 400, 700))
        mid = (row0 + row1) // 2
        # the tile's northern half is cropland and it is in the northern rows
        self.assertEqual(grid[row0 * COLS + col0], 40)
        self.assertEqual(grid[(mid - 1) * COLS + col0], 40)
        # the tile's southern half is trees and it is in the southern rows
        self.assertEqual(grid[mid * COLS + col0], 10)
        self.assertEqual(grid[(row1 - 1) * COLS + col0], 10)
        # and nothing was written outside the tile's window
        self.assertEqual(grid[(row0 - 1) * COLS + col0], 0)
        self.assertEqual(grid[row1 * COLS + col0], 0)
        self.assertEqual(grid[row0 * COLS + (col0 - 1)], 0)
        self.assertEqual(grid[row0 * COLS + col1], 0)

    def test_the_tile_lands_in_its_own_window(self):
        # The same run, checked cell by cell over the whole window: the north is
        # cropland down to the middle and trees below it, and the rest of the grid
        # is untouched.
        with tempfile.TemporaryDirectory() as tmp:
            path = self._tile(Path(tmp))
            grid = bytearray(COLS * ROWS)
            add_tile(grid, path, self.LAT, self.LON)
        row0, row1, col0, col1 = window(self.LAT, self.LON)
        mid = (row0 + row1) // 2
        for r in range(row0, row1):
            for c in range(col0, col1):
                self.assertEqual(grid[r * COLS + c], 40 if r < mid else 10)
        outside = bytearray(grid[:row0 * COLS]) + bytearray(grid[row1 * COLS:])
        self.assertEqual(set(outside), {0})


class TestWorldcoverClass(unittest.TestCase):
    def test_cropland_is_cropland(self):
        self.assertEqual(WORLDCOVER_CLASS[40], 7)

    def test_trees_are_forest(self):
        self.assertEqual(WORLDCOVER_CLASS[10], 3)

    def test_built_up_is_urban(self):
        self.assertEqual(WORLDCOVER_CLASS[50], 9)

    def test_water_has_no_cover_id(self):
        self.assertIsNone(WORLDCOVER_CLASS[80])

    def test_every_esa_class_is_mapped(self):
        self.assertEqual(set(WORLDCOVER_CLASS), set(CLASSES))

    def test_the_class_names_are_esa_s_own(self):
        self.assertEqual(CLASSES[10], "Trees")
        self.assertEqual(CLASSES[40], "Cropland")
        self.assertEqual(CLASSES[80], "Water")


class TestWorldCoverIndex(unittest.TestCase):
    """The builder's lookup: map km -> cover id, over the class grid."""

    class _Flat:
        """A projection that takes map km straight as (lon, lat)."""

        def inverse(self, x, y):
            return x, y

    def _index(self, classes):
        grid = bytearray(COLS * ROWS)
        for (row, col), code in classes.items():
            grid[row * COLS + col] = code
        data = {"grid": encode_grid(bytes(grid)), "cols": COLS, "rows": ROWS,
                "step": STEP, "bbox": [LON0, LAT0, LON1, LAT1]}
        return _WorldCoverIndex(data, self._Flat())

    def test_a_cropland_cell_is_cropland(self):
        idx = self._index({(0, 0): 40})
        lon, lat = LON0 + 0.5 * STEP, LAT1 - 0.5 * STEP  # the north-west cell's centre
        self.assertEqual(idx.locate(lon, lat), 7)

    def test_a_tree_cell_is_forest(self):
        idx = self._index({(0, 0): 10})
        self.assertEqual(idx.locate(LON0 + 0.5 * STEP, LAT1 - 0.5 * STEP), 3)

    def test_water_has_no_cover(self):
        idx = self._index({(0, 0): 80})
        self.assertEqual(idx.locate(LON0 + 0.5 * STEP, LAT1 - 0.5 * STEP), 0)

    def test_an_unmapped_cell_has_no_cover(self):
        idx = self._index({})
        self.assertEqual(idx.locate(LON0 + 0.5 * STEP, LAT1 - 0.5 * STEP), 0)

    def test_outside_the_window_has_no_cover(self):
        idx = self._index({(0, 0): 40})
        self.assertEqual(idx.locate(LON0 - 1.0, LAT1), 0)
        self.assertEqual(idx.locate(LON0, LAT1 + 1.0), 0)

    def test_the_northernmost_row_is_row_zero(self):
        # A class planted in the north-west corner must be found at the north-west
        # corner of the window, not at its mirror image.
        idx = self._index({(0, 0): 40})
        self.assertEqual(idx.locate(LON0 + 0.005, LAT1 - 0.005), 7)
        self.assertEqual(idx.locate(LON0 + 0.005, LAT0 + 0.005), 0)


if __name__ == "__main__":
    unittest.main()
