"""The gates this build ships: which builders run, what the package needs, and the district check.

The India build retires the US sources Plan 1 does not use, so the still-US builders inherited from usaciv
cannot run here. They are skipped, with the reason printed, rather than left to crash the build.
"""

import types
import unittest

from pipeline import __main__ as cli
from pipeline import check, package
from pipeline.build import BUILDERS


class BuilderSkipTest(unittest.TestCase):
    def setUp(self):
        self.skipped = cli.plan_skips(BUILDERS)

    def test_the_india_builders_run(self):
        # districts is one of them: Plan 2 gave it India's census and the Local
        # Government Directory, so it no longer waits on the retired US sources.
        # cities is one of them too: Plan 2 gave it the Census of India's own urban
        # agglomerations, so it no longer waits on the ACS and the CBSA delineation.
        for name in ("world", "catalog", "districts", "cities"):
            self.assertNotIn(name, self.skipped, f"{name} must not be skipped")

    def test_the_us_builders_are_skipped(self):
        # states and lenses are not among them: Plan 2 rewrote them for India, on the
        # census, MoSPI's state domestic product and NITI's own figures.
        for name in ("citizens", "city_sectors", "disasters", "infrastructure",
                     "military", "resources", "trade", "wonders"):
            self.assertIn(name, self.skipped, f"{name} should be skipped: its sources are retired")
            self.assertTrue(self.skipped[name], f"{name} is skipped without saying why")

    def test_the_reason_names_the_missing_source(self):
        reasons = " ".join(self.skipped["citizens"])
        self.assertIn("acs_1yr", reasons)
        self.assertIn("retired", reasons)

    def test_a_source_whose_module_was_deleted_is_named_too(self):
        # census_boundaries was deleted in Plan 1, so no source module registers it any more.
        self.assertIn("census_boundaries", " ".join(self.skipped["infrastructure"]))

    def test_a_builder_that_needs_another_builders_output_is_skipped_with_it(self):
        reasons = " ".join(self.skipped["trade"])
        self.assertIn("infrastructure.json", reasons)
        self.assertIn("skipped builder infrastructure", reasons)

    def test_a_builder_with_only_live_sources_is_never_skipped(self):
        """A builder whose data is merely missing fails loudly on the file; it is not skipped."""
        mod = types.SimpleNamespace(REQUIRES=["natural_earth"], PRODUCES=["x.json"])
        self.assertNotIn("x", cli.plan_skips({"x": mod}))

    def test_a_per_layer_interim_is_not_read_as_an_unknown_source(self):
        # osm_vector_landuse is a layer of osm_vector, not a source of its own.
        mod = types.SimpleNamespace(REQUIRES=["osm_vector_landuse"], PRODUCES=["x.json"])
        self.assertNotIn("x", cli.plan_skips({"x": mod}))


class PackageTest(unittest.TestCase):
    def test_the_plan2_files_are_not_required_to_package(self):
        self.assertNotIn("data/cities.json", package.REQUIRED_SITE_FILES)
        self.assertIn("data/world.json", package.REQUIRED_SITE_FILES)
        self.assertIn("index.html", package.REQUIRED_SITE_FILES)


def world_doc():
    """A tiny 3×2 world: three Indian hexes, one sea hex, two foreign hexes."""
    owner = [0, 0, 0, -1, -2, -2]
    return {
        "version": 2, "grid": {"radius": 25.0, "cols": 3, "rows": 2}, "width": 120.0, "height": 60.0, "margin": 0,
        "owner": owner, "district": [0, 0, 0, -1, -1, -1], "elev": [10, 20, 30, -50, 0, 0],
        "water": [0, 0, 0, 1, 0, 0], "relief": [0, 1, 0, 0, 0, 0], "cover": [1, 7, 10, 0, 0, 0],
        "pct": {k: [0] * 6 for k in check.PCT_KEYS},
        "tables": {
            "water": [{"id": i, "name": n} for i, n in enumerate(["Land", "Ocean", "Coast", "Lake"])],
            "relief": [{"id": i, "name": n} for i, n in enumerate(["Flat", "Hills", "Mountains", "Peaks"])],
            "cover": [{"id": 0, "key": "none", "name": "None"}]
            + [{"id": i, "key": k, "name": k, "color": "#123456"} for i, k in enumerate(check.COVER_KEYS) if i],
        },
        "states": [{"code": "IN-UP", "abbr": "UP", "name": "Uttar Pradesh"}],
        "districts": [{"district_code": "0101", "name": "A District"}],
        "rivers": [],
    }


class DistrictCheckTest(unittest.TestCase):
    def levels(self, rep, level):
        return [m for lv, m in rep.lines if lv == level]

    def test_an_indian_hex_without_a_district_fails(self):
        world = world_doc()
        world["district"][1] = -1
        r = check.Report(quiet=True)
        check.check_world(r, world)
        self.assertTrue(any("no district" in m for m in self.levels(r, "FAIL")), self.levels(r, "FAIL"))

    def test_every_indian_hex_with_a_district_passes(self):
        r = check.Report(quiet=True)
        check.check_world(r, world_doc())
        self.assertEqual(self.levels(r, "FAIL"), [])

    def test_barren_and_ice_are_reported(self):
        """The land-cover shares leave barren and ice out; the report says how much of the map they are."""
        r = check.Report(quiet=True)
        check.check_world(r, world_doc())
        notes = " ".join(self.levels(r, "NOTE"))
        self.assertIn("barren", notes)
        self.assertIn("ice", notes)


if __name__ == "__main__":
    unittest.main()
