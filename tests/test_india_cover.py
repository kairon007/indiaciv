"""OSM landuse -> the cover ids the renderer already knows."""

import unittest

from pipeline.build.india_cover import COVER, FCLASS, classify_landuse, cover_at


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

    def test_non_string_fclass_is_none(self):
        # A numeric or None fclass says nothing, so it is unknown -- never a crash.
        self.assertIsNone(classify_landuse({"fclass": 5}))
        self.assertIsNone(classify_landuse({"fclass": None}))


class TestCoverContract(unittest.TestCase):
    """The cover ids are a contract with the renderer: they must not be renumbered."""

    def test_cover_ids_and_keys_are_fixed(self):
        self.assertEqual(
            {row[0]: row[1] for row in COVER},
            {
                1: "forest_deciduous", 2: "forest_evergreen", 3: "forest_mixed",
                4: "scrub", 5: "grassland", 6: "pasture", 7: "cropland",
                8: "wetland", 9: "urban", 10: "barren", 11: "ice",
            },
        )

    def test_cover_colors_are_fixed(self):
        self.assertEqual(
            {row[0]: row[3] for row in COVER},
            {
                1: "#4f7a35", 2: "#2f5a3a", 3: "#43703f", 4: "#c9b07a", 5: "#a9b35a",
                6: "#8fb04e", 7: "#c2b84e", 8: "#4f8a6e", 9: "#8a8378", 10: "#bfae95",
                11: "#e8eef2",
            },
        )

    def test_every_mapped_fclass_is_named_in_its_rule(self):
        # The rule text is published in the Almanac, so it must be a complete
        # statement of the code: every fclass the module maps has to be named in
        # the rule of the cover id it maps to, or the published mapping is not
        # the mapping the code performs.
        rules = {row[0]: row[4] for row in COVER}
        unnamed = sorted(
            fclass for fclass, cid in FCLASS.items() if f"'{fclass}'" not in rules[cid]
        )
        self.assertEqual(unnamed, [])


class TestCoverAt(unittest.TestCase):
    def test_dominant_cover_wins(self):
        # Four cropland points and one forest point: cropland wins.
        pts = [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)]
        kinds = [7, 7, 7, 7, 3]
        cover, counts = cover_at(list(zip(pts, kinds)))
        self.assertEqual(cover, 7)
        # The counts are keyed by world.json's pct names, not by cover names.
        self.assertEqual(counts["crop"], 4)
        self.assertEqual(counts["forest"], 1)

    def test_empty_is_cover_zero(self):
        cover, counts = cover_at([])
        self.assertEqual(cover, 0)
        self.assertEqual(sum(counts.values()), 0)

    def test_urban_wins_at_thirty_percent(self):
        # 3 of 10 samples are urban: urban wins outright, whatever else is there.
        samples = [((0, 0), 9)] * 3 + [((0, 0), 7)] * 7
        cover, counts = cover_at(samples)
        self.assertEqual(cover, 9)
        self.assertEqual(counts["developed"], 3)
        self.assertEqual(counts["crop"], 7)

    def test_urban_below_thirty_percent_loses(self):
        # 2 of 7 samples are urban (29% rounded down): cropland wins instead.
        samples = [((0, 0), 9)] * 2 + [((0, 0), 7)] * 5
        cover, counts = cover_at(samples)
        self.assertEqual(cover, 7)
        self.assertEqual(counts["developed"], 2)

    def test_tie_goes_to_the_lower_cover_id(self):
        # Three forest and three cropland points tie, so the lower cover id wins --
        # the same tie-break usaciv gets from its GROUPS dict being in id order.
        samples = [((0, 0), 3)] * 3 + [((0, 0), 7)] * 3
        cover, counts = cover_at(samples)
        self.assertEqual(cover, 3)
        self.assertEqual(counts["forest"], 3)
        self.assertEqual(counts["crop"], 3)

    def test_ice_and_barren_feed_no_pct_key(self):
        # Ice and barren are land, so they count towards the sample total, but they
        # belong to no pct group: a glacier hex must not report pct.forest = 100.
        ice, counts = cover_at([((0, 0), 11)] * 5)
        self.assertEqual(ice, 11)
        self.assertEqual(counts, {})
        barren, counts = cover_at([((0, 0), 10)] * 5)
        self.assertEqual(barren, 10)
        self.assertEqual(counts, {})

    def test_ice_does_not_win_the_urban_rule(self):
        # Nine ice points and one urban point: 10% urban, and the ice hex is not
        # urban -- it is ice, with no pct share at all.
        samples = [((0, 0), 11)] * 9 + [((0, 0), 9)]
        cover, counts = cover_at(samples)
        self.assertEqual(cover, 11)
        self.assertEqual(counts["developed"], 1)
        self.assertNotIn("forest", counts)


if __name__ == "__main__":
    unittest.main()
