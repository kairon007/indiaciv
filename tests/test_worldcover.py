"""ESA WorldCover: the tile window, the grid geometry and the class mapping."""

import unittest

from pipeline.build.india_cover import WORLDCOVER_CLASS
from pipeline.build.world import _WorldCoverIndex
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
    cell_index,
    decode_grid,
    encode_grid,
    tile_bands,
    window,
)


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
        grid = bytes([40]) * (COLS * ROWS)
        self.assertLess(len(encode_grid(grid)), 400_000)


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
