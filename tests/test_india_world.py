"""The India world: grid, ownership and cross-references."""

import contextlib
import io
import json
import unittest
from pathlib import Path

from pipeline.build.districts import NATIONAL_POPULATION
from pipeline.build.world import (
    check_rebuild,
    district_people,
    place_districts,
    tehsil_reconstruction,
)
from pipeline.core.geo import MapProjection
from pipeline.core.hexgrid import HexGrid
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


def _map_district(code, censuscode, rings=None):
    """A Census 2011 district of the map: a code, its national code and a polygon."""
    return {"code": code, "censuscode": censuscode, "name": code, "state_code": "01",
            "rings": rings or [[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]]}


class DistrictPeopleTest(unittest.TestCase):
    """The population a map district's hexes held: the Census's own published figure.

    The map is cut on the 2011 districts, and the Census published a figure for each of
    them, so that figure is the population of the area the hexes cover.
    """

    def test_a_district_carries_the_figure_the_census_published(self):
        people = district_people([_map_district("0101", "001")], {"001": 870354})
        self.assertEqual(people["0101"]["population"], 870354)

    def test_the_two_figures_are_the_same_number_on_purpose(self):
        # The map is cut on 2011 boundaries and there is no census after 2011 to differ
        # from it, so population and population_2011 cannot drift apart.
        people = district_people([_map_district("0101", "001")], {"001": 870354})
        self.assertEqual(people["0101"]["population"], people["0101"]["population_2011"])

    def test_a_district_the_census_could_not_enumerate_stays_null_and_never_zero(self):
        people = district_people([_map_district("0101", "001")], {})
        self.assertIsNone(people["0101"]["population"])
        self.assertIsNone(people["0101"]["population_2011"])

    def test_the_area_is_the_area_of_the_polygon(self):
        people = district_people([_map_district("0101", "001")], {})
        self.assertAlmostEqual(people["0101"]["area_km2"], 12364, delta=100)


class TehsilRebuildTest(unittest.TestCase):
    """The population rebuilt from the Census's tehsil figures, through the crosswalk.

    A current district that spans two 2011 districts is never summed whole: the rebuild
    counts each tehsil through the part that belongs to the district.
    """

    def _crosswalk(self, rows, reverse):
        return {"rows": rows, "reverse": reverse}

    def test_the_rebuild_reaches_the_published_figure(self):
        crosswalk = self._crosswalk(
            [{"current_code": "0701", "current_name": "Alpha", "tehsils": [["01", "001", "0001"]]}],
            {"0101": ["0701"]})
        tehsils = {("001", "0001"): 300}
        rebuilt, elsewhere = tehsil_reconstruction([_map_district("0101", "001")], crosswalk, tehsils)
        self.assertEqual(rebuilt["0101"], 300)
        self.assertEqual(elsewhere, {})

    def test_a_current_district_that_spans_two_districts_is_never_summed_whole(self):
        # Today's district 0701 inherited tehsils of two 2011 districts; each of them
        # gets only its own part of the tehsil the Census published in parts.
        crosswalk = self._crosswalk(
            [{"current_code": "0701", "current_name": "Alpha",
              "tehsils": [["01", "001", "0001"], ["01", "002", "0001"]]}],
            {"0101": ["0701"], "0102": ["0701"]})
        tehsils = {("001", "0001"): 300, ("002", "0001"): 150}
        districts = [_map_district("0101", "001"), _map_district("0102", "002")]
        rebuilt, elsewhere = tehsil_reconstruction(districts, crosswalk, tehsils)
        self.assertEqual(rebuilt["0101"], 300)
        self.assertEqual(rebuilt["0102"], 150)
        self.assertEqual(rebuilt["0101"] + rebuilt["0102"], 450)

    def test_a_tehsil_the_census_published_in_parts_is_counted_through_its_own_part(self):
        # The crosswalk's list names one district per tehsil; the other district's part
        # of that tehsil still belongs to it.
        crosswalk = self._crosswalk(
            [{"current_code": "0701", "current_name": "Alpha", "tehsils": [["01", "002", "0001"]]}],
            {"0101": ["0701"], "0102": ["0701"]})
        tehsils = {("001", "0001"): 300, ("002", "0001"): 150}
        districts = [_map_district("0101", "001"), _map_district("0102", "002")]
        rebuilt, elsewhere = tehsil_reconstruction(districts, crosswalk, tehsils)
        self.assertEqual(rebuilt["0101"], 300)
        self.assertEqual(rebuilt["0102"], 150)

    def test_a_tehsil_the_census_publishes_under_another_district_is_listed_not_zeroed(self):
        # The crosswalk holds this tehsil here, but the Census publishes its people under
        # another 2011 district: it is not this district's people, and it is listed.
        crosswalk = self._crosswalk(
            [{"current_code": "0701", "current_name": "Alpha", "tehsils": [["01", "002", "0001"]]}],
            {"0101": ["0701"], "0102": ["0701"]})
        tehsils = {("002", "0001"): 150}
        districts = [_map_district("0101", "001"), _map_district("0102", "002")]
        rebuilt, elsewhere = tehsil_reconstruction(districts, crosswalk, tehsils)
        self.assertEqual(rebuilt["0101"], 0)
        self.assertEqual(elsewhere["0101"], ["0001"])
        self.assertEqual(rebuilt["0102"], 150)
        self.assertEqual(elsewhere.get("0102", []), [])


class RebuildCheckTest(unittest.TestCase):
    """The rebuild has to land on the Census's figure: a difference stops the build."""

    def test_a_rebuild_that_lands_on_the_figure_passes(self):
        districts = [_map_district("0101", "001")]
        with contextlib.redirect_stdout(io.StringIO()):
            check_rebuild(districts, {"0101": 300}, {"001": 300}, {})

    def test_a_rebuild_that_does_not_land_on_the_figure_stops_the_build(self):
        districts = [_map_district("0101", "001")]
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            with self.assertRaises(RuntimeError):
                check_rebuild(districts, {"0101": 250}, {"001": 300}, {"0101": ["0009"]})
        self.assertIn("0101", printed.getvalue())


class PlaceDistrictsTest(unittest.TestCase):
    """A district the grid cannot resolve is placed on the map, so its people are shown.

    The placement takes the hex in the per-hex district array — the coverage check reads
    that array — and leaves the sample lists alone: they are seven district indices per
    hex, one for each sample point, and the hex's land share is read from them.
    """

    def _world(self):
        grid = HexGrid.covering(200, 200, 25)
        proj = MapProjection(0, 0, 0)
        owner = [0] * grid.size
        district = [-1] * grid.size
        samples = [[] for _ in range(grid.size)]
        return grid, proj, owner, district, samples

    def _district(self, code="0101"):
        return {"code": code, "censuscode": "001", "name": "Tiny",
                "rings": [[(78.0, 20.0), (78.1, 20.0), (78.1, 20.1), (78.0, 20.1)]]}

    def test_a_district_no_hex_samples_is_placed_on_a_land_hex(self):
        grid, proj, owner, district, samples = self._world()
        placed = place_districts([self._district()], samples, district, owner, [0], grid, proj)
        self.assertEqual(len(placed), 1)
        cell = placed[0]["cell"]
        self.assertGreaterEqual(owner[cell], 0)  # the hex is Indian land
        self.assertEqual(district[cell], 0)  # the district owns the hex, so the check sees it

    def test_the_sample_lists_are_left_alone(self):
        grid, proj, owner, district, samples = self._world()
        samples[3] = [0, 0, 0, 0, 0, 0, 0]
        place_districts([self._district()], samples, district, owner, [0], grid, proj)
        for sample in samples:
            self.assertLessEqual(len(sample), 7)

    def test_a_hex_on_the_sea_snaps_to_the_nearest_land_hex_in_the_same_state(self):
        grid, proj, owner, district, samples = self._world()
        owner[0] = -1  # the first hex is water
        placed = place_districts([self._district()], samples, district, owner, [0], grid, proj)
        self.assertEqual(len(placed), 1)
        cell = placed[0]["cell"]
        self.assertGreaterEqual(owner[cell], 0)
        self.assertEqual(owner[cell], 0)

    def test_two_districts_never_share_a_hex(self):
        grid, proj, owner, district, samples = self._world()
        placed = place_districts([self._district("0101"), self._district("0102")],
                                 samples, district, owner, [0, 0], grid, proj)
        self.assertEqual(len(placed), 2)
        self.assertEqual(len({item["cell"] for item in placed}), 2)

    def test_a_district_the_hexes_already_carry_is_left_alone(self):
        grid, proj, owner, district, samples = self._world()
        district[3] = 0
        placed = place_districts([self._district()], samples, district, owner, [0], grid, proj)
        self.assertEqual(placed, [])


class BuiltDistrictsTest(unittest.TestCase):
    """The published map: the 640 districts of 2011, with the population the Census gave them."""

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

    def test_the_map_holds_the_census_national_total_exactly(self):
        total = sum(row["population"] or 0 for row in self.rows)
        self.assertEqual(total, NATIONAL_POPULATION)

    def test_the_published_2011_figures_add_up_to_the_census_national_total(self):
        total = sum(row["population_2011"] or 0 for row in self.rows)
        self.assertEqual(total, NATIONAL_POPULATION)

    def test_the_two_figures_are_the_same_number(self):
        for row in self.rows:
            self.assertEqual(row["population"], row["population_2011"], row["code"])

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
