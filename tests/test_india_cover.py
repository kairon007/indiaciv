"""OSM landuse -> the cover ids the renderer already knows."""

import unittest

from pipeline.build.india_cover import classify_landuse, cover_at


class TestClassifyLanduse(unittest.TestCase):
    def test_farmland_is_cropland(self):
        self.assertEqual(classify_landuse({"fclass": "farmland"}), 7)

    def test_orchard_is_cropland(self):
        self.assertEqual(classify_landuse({"fclass": "orchard"}), 7)

    def test_forest_is_forest(self):
        self.assertEqual(classify_landuse({"fclass": "forest"}), 3)

    def test_natural_tree_is_forest(self):
        self.assertEqual(classify_landuse({"fclass": "tree"}), 3)

    def test_residential_is_urban(self):
        self.assertEqual(classify_landuse({"fclass": "residential"}), 9)

    def test_industrial_is_urban(self):
        self.assertEqual(classify_landuse({"fclass": "industrial"}), 9)

    def test_meadow_is_grassland(self):
        self.assertEqual(classify_landuse({"fclass": "meadow"}), 5)

    def test_scrub_is_scrub(self):
        self.assertEqual(classify_landuse({"fclass": "scrub"}), 4)

    def test_quarry_is_barren(self):
        self.assertEqual(classify_landuse({"fclass": "quarry"}), 10)

    def test_glacier_is_ice(self):
        self.assertEqual(classify_landuse({"fclass": "glacier"}), 11)

    def test_unknown_is_none(self):
        self.assertIsNone(classify_landuse({"fclass": "something_else"}))

    def test_missing_fclass_is_none(self):
        self.assertIsNone(classify_landuse({}))


class TestCoverAt(unittest.TestCase):
    def test_dominant_cover_wins(self):
        # Four cropland points and one forest point: cropland wins.
        pts = [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)]
        kinds = [7, 7, 7, 7, 1]
        cover, counts = cover_at(list(zip(pts, kinds)))
        self.assertEqual(cover, 7)
        # The counts are keyed by world.json's pct names, not by cover names.
        self.assertEqual(counts["crop"], 4)
        self.assertEqual(counts["forest"], 1)

    def test_empty_is_cover_zero(self):
        cover, counts = cover_at([])
        self.assertEqual(cover, 0)
        self.assertEqual(sum(counts.values()), 0)


if __name__ == "__main__":
    unittest.main()
