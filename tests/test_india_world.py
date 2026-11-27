"""The India world: grid, ownership and cross-references."""

import json
import unittest
from pathlib import Path

from pipeline.build.districts import NATIONAL_POPULATION
from pipeline.build.world import district_people
from pipeline.core.paths import WEB_DATA


class TestIndiaWorld(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = WEB_DATA / "world.json"
        if not path.exists():
            raise unittest.SkipTest("world.json not built yet")
        cls.world = json.loads(path.read_text())

    def test_grid_is_the_expected_size(self):
        grid = self.world["grid"]
        self.assertEqual(grid["radius"], 25)
        self.assertGreater(grid["cols"], 60)
        self.assertGreater(grid["rows"], 80)

    def test_every_cell_is_owned_by_something(self):
        n = self.world["grid"]["cols"] * self.world["grid"]["rows"]
        for key in ("owner", "district", "elev", "water", "relief", "cover"):
            self.assertEqual(len(self.world[key]), n, key)

    def test_indian_cells_belong_to_a_state_and_a_district(self):
        owner = self.world["owner"]
        district = self.world["district"]
        indian = [i for i, o in enumerate(owner) if o >= 0]
        self.assertGreater(len(indian), 1500)
        for i in indian:
            self.assertGreaterEqual(district[i], 0, f"cell {i} has no district")
            self.assertLess(owner[i], len(self.world["states"]), f"cell {i} has no state")

    def test_states_and_districts_are_listed(self):
        self.assertEqual(len(self.world["states"]), 36)
        self.assertGreater(len(self.world["districts"]), 600)

    def test_pct_keys_are_present(self):
        self.assertEqual(
            sorted(self.world["pct"].keys()),
            sorted(["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"]),
        )


def _map_district(code, censuscode):
    """A Census 2011 district of the map: a code, its national code and a polygon."""
    return {"code": code, "censuscode": censuscode, "name": code, "state_code": "01",
            "rings": [[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]]}


class DistrictPeopleTest(unittest.TestCase):
    """The people a map district's hexes hold, and the figure the Census published.

    The map is cut on the 2011 districts; today's districts are the ones that inherited
    their tehsils, so the crosswalk says which of them cover each map district.
    """

    def test_the_people_are_the_districts_that_inherited_the_area(self):
        districts = [_map_district("0101", "001")]
        current = {"0701": {"population": 100}, "0702": {"population": 250}}
        reverse = {"0101": ["0701", "0702"]}
        people = district_people(districts, current, reverse, {"001": 300})
        self.assertEqual(people["0101"]["population"], 350)

    def test_a_district_shared_with_another_carries_the_whole_of_todays_district(self):
        # Today's district 0701 inherited two 2011 districts, so each of them carries it.
        districts = [_map_district("0101", "001"), _map_district("0102", "002")]
        current = {"0701": {"population": 400}}
        reverse = {"0101": ["0701"], "0102": ["0701"]}
        people = district_people(districts, current, reverse, {"001": 250, "002": 150})
        self.assertEqual(people["0101"]["population"], 400)
        self.assertEqual(people["0102"]["population"], 400)
        self.assertEqual(people["0101"]["population_2011"], 250)
        self.assertEqual(people["0102"]["population_2011"], 150)

    def test_people_who_cannot_be_assembled_stay_null_and_never_zero(self):
        districts = [_map_district("0101", "001")]
        current = {"0701": {"population": None}}
        reverse = {"0101": ["0701"]}
        people = district_people(districts, current, reverse, {"001": 300})
        self.assertIsNone(people["0101"]["population"])
        self.assertEqual(people["0101"]["population_2011"], 300)

    def test_a_district_no_current_district_inherited_has_no_population(self):
        districts = [_map_district("0101", "001")]
        people = district_people(districts, {}, {}, {"001": 300})
        self.assertIsNone(people["0101"]["population"])

    def test_the_area_is_the_area_of_the_polygon(self):
        districts = [_map_district("0101", "001")]
        people = district_people(districts, {}, {}, {})
        self.assertAlmostEqual(people["0101"]["area_km2"], 12364, delta=100)


class BuiltDistrictsTest(unittest.TestCase):
    """The published map: the 640 districts of 2011, with the people their hexes hold."""

    @classmethod
    def setUpClass(cls):
        path = WEB_DATA / "world.json"
        if not path.exists():
            raise unittest.SkipTest("world.json not built yet")
        cls.world = json.loads(path.read_text())
        cls.rows = cls.world["districts"]

    def test_the_map_keeps_its_640_districts_and_their_codes(self):
        codes = [row["code"] for row in self.rows]
        self.assertEqual(len(codes), 640)
        self.assertEqual(len(set(codes)), 640)
        self.assertEqual(codes, sorted(codes))
        for row in self.rows:
            self.assertEqual(row["district_code"], row["code"])

    def test_every_district_carries_a_population_or_an_explicit_null(self):
        with_people = [row for row in self.rows if row["population"] is not None]
        self.assertGreaterEqual(len(with_people), 600)  # the map carries its districts' people
        for row in with_people:
            self.assertIsInstance(row["population"], int)
            self.assertGreater(row["population"], 0)  # a zero is never a stand-in for unknown

    def test_the_published_2011_figures_add_up_to_the_census_national_total(self):
        total = sum(row["population_2011"] or 0 for row in self.rows)
        self.assertEqual(total, NATIONAL_POPULATION)

    def test_every_district_carries_the_area_of_its_polygon(self):
        for row in self.rows:
            self.assertIsInstance(row["area_km2"], float)
            self.assertGreater(row["area_km2"], 0)

    def test_the_gate_reads_the_population_of_every_district_that_has_one(self):
        from pipeline.check import district_population

        seen = district_population(self.rows)
        for row in self.rows:
            if row["population"] is None:
                self.assertNotIn(row["district_code"], seen)
            else:
                self.assertEqual(seen[row["district_code"]], row["population"])


if __name__ == "__main__":
    unittest.main()
