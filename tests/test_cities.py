"""Cities: the Census of India's own urban agglomerations and towns, and the file the map reads.

The source is tested against a synthetic slice of the workbook (an agglomeration with its
groups and towns, a town of its own right), and the builder against the same kind of
synthetic data, so no network and no cached download is needed. The tests that read the
built file skip themselves when it is not there yet.
"""

import json
import unittest

from pipeline.build.cities import (
    CITY_COUNT,
    FOOTPRINT_MAJORITY,
    PEERS,
    POSITION_OVERRIDES,
    add_ranks,
    candidate_names,
    centroid,
    footprints,
    pick_place,
    place_key,
    worker_yields,
)
from pipeline.build.india_yields import YIELD_KEYS
from pipeline.core.paths import INTERIM, WEB_DATA
from pipeline.sources.census_ua import (
    AGGLOMERATION_COUNT,
    CLASS_I_POPULATION,
    TOWN_COUNT,
    build_cities,
    city_name,
    direct_children,
    districts_of,
    full_name,
)


def row(**kw):
    """A workbook row, with the columns the source reads."""
    base = {
        "ST Code": "27", "DT Code": "517", "SubDT Code": "00", "Town Code": "802786",
        "UA Code": "501300000", "UA Name": "Greater Mumbai UA", "Level": "0",
        "Ward From": "", "Ward To": "", "No_HH": "10", "TOT_P": "100",
        "TOT_M": "50", "TOT_F": "50", "P_06": "0", "M_06": "0", "F_06": "0",
        "P_SC": "0", "M_SC": "0", "F_SC": "0", "P_ST": "0", "M_ST": "0", "F_ST": "0",
        "P_LIT": "90", "M_LIT": "45", "F_LIT": "45", "P_ILL": "10", "M_ILL": "5", "F_ILL": "5",
        "TOT_WORK_P": "40", "TOT_WORK_M": "30", "TOT_WORK_F": "10",
        "MAINWORK_P": "30", "MAINWORK_M": "25", "MAINWORK_F": "5",
        "MAIN_CL_P": "3", "MAIN_CL_M": "2", "MAIN_CL_F": "1",
        "MAIN_AL_P": "2", "MAIN_AL_M": "1", "MAIN_AL_F": "1",
        "MAIN_HH_P": "1", "MAIN_HH_M": "1", "MAIN_HH_F": "0",
        "MAIN_OT_P": "24", "MAIN_OT_M": "21", "MAIN_OT_F": "3",
        "MARGWORK_P": "10", "MARGWORK_M": "5", "MARGWORK_F": "5",
        "MARG_CL_P": "1", "MARG_CL_M": "1", "MARG_CL_F": "0",
        "MARG_AL_P": "1", "MARG_AL_M": "0", "MARG_AL_F": "1",
        "MARG_HH_P": "1", "MARG_HH_M": "1", "MARG_HH_F": "0",
        "MARG_OT_P": "7", "MARG_OT_M": "3", "MARG_OT_F": "4",
        "NON_WORK_P": "60", "NON_WORK_M": "30", "NON_WORK_F": "30",
    }
    base.update(kw)
    return base


def records():
    """A slice of the workbook: one agglomeration with two groups and a town, and a town of its own."""
    return [
        row(),
        # (a) the corporation of the agglomeration, with an outgrowth inside it.
        row(**{"UA Code": "501300100", "UA Name": "(a) Greater Mumbai (M Corp.)", "Level": "1",
               "Town Code": "802794", "TOT_P": "60"}),
        row(**{"UA Code": "501300101", "UA Name": "(i) Worli (Ward)", "Level": "2",
               "Town Code": "802795", "TOT_P": "40"}),
        row(**{"UA Code": "501300102", "UA Name": "(ii) Malad (Ward)", "Level": "2",
               "Town Code": "802796", "TOT_P": "20"}),
        # (b) a town in another district of the same agglomeration.
        row(**{"UA Code": "501300200", "UA Name": "(b) Mira Bhayandar (M corp.)", "Level": "1",
               "Town Code": "802786", "DT Code": "518", "TOT_P": "40"}),
        # a town of its own right: no agglomeration.
        row(**{"ST Code": "03", "DT Code": "041", "UA Code": "900000000",
               "UA Name": "Ludhiana (M Corp.)", "Level": "", "Town Code": "800196",
               "TOT_P": "1618879"}),
    ]


class SourceTest(unittest.TestCase):
    def test_the_cities_are_the_agglomerations_and_the_towns(self):
        cities = build_cities(records(), agglomerations=1, towns=1)
        self.assertEqual(len(cities), 2)
        self.assertEqual([c["class"] for c in cities], ["UA", "Town"])

    def test_the_agglomeration_keeps_its_people_and_its_workers(self):
        ua = build_cities(records(), agglomerations=1, towns=1)[0]
        self.assertEqual(ua["population"], 100)
        self.assertEqual(ua["households"], 10)
        self.assertEqual(ua["worker_total"], 40)
        self.assertEqual(ua["workers"]["cultivators"], 3)
        self.assertEqual(ua["workers"]["other_workers"], 24)
        self.assertEqual(ua["vintage"], "2011 census")

    def test_the_id_is_the_state_code_with_the_city_own_code(self):
        ua, town = build_cities(records(), agglomerations=1, towns=1)
        self.assertEqual(ua["id"], "27-501300000")
        self.assertEqual(town["id"], "03-T800196")

    def test_the_agglomeration_code_is_not_used_alone(self):
        """The same UA code serves several states, so the id carries the state."""
        other = records()
        other[0] = row(**{"ST Code": "03", "UA Name": "Batala UA"})
        cities = build_cities(other, agglomerations=1, towns=1)
        self.assertNotEqual(cities[0]["id"], "27-501300000")
        self.assertTrue(cities[0]["id"].startswith("03-"))

    def test_the_districts_come_from_the_constituents(self):
        """An agglomeration row carries DT Code 000 when it spans more than one district."""
        ua = build_cities(records(), agglomerations=1, towns=1)[0]
        self.assertEqual(ua["district_codes"], ["517", "518"])

    def test_the_components_are_the_groups_the_agglomeration_is_made_of(self):
        ua = build_cities(records(), agglomerations=1, towns=1)[0]
        self.assertEqual([c["name"] for c in ua["components"]],
                         ["Greater Mumbai (M Corp.)", "Mira Bhayandar (M corp.)"])
        self.assertEqual([c["population"] for c in ua["components"]], [60, 40])

    def test_a_wards_are_not_components_of_the_agglomeration(self):
        """The wards inside a group belong to the group, not to the agglomeration."""
        groups = direct_children("501300000", [
            row(**{"UA Code": "501300100", "Level": "1"}),
            row(**{"UA Code": "501300101", "Level": "2"}),
            row(**{"UA Code": "501300200", "Level": "1"}),
        ])
        self.assertEqual([g["UA Code"] for g in groups], ["501300100", "501300200"])

    def test_the_district_zero_is_not_a_district(self):
        self.assertEqual(districts_of([row(**{"DT Code": "000"})]), [])
        self.assertEqual(districts_of([row(**{"DT Code": "517"})]), ["517"])

    def test_the_names_the_map_shows(self):
        self.assertEqual(city_name("Greater Mumbai UA"), "Greater Mumbai")
        self.assertEqual(city_name("Ludhiana (M Corp.)"), "Ludhiana")
        self.assertEqual(city_name("S.A.S. Nagar UA"), "S.A.S. Nagar")
        self.assertEqual(full_name("(a) Greater Mumbai (M Corp.)"), "Greater Mumbai (M Corp.)")

    def test_the_counts_the_census_published(self):
        self.assertEqual(AGGLOMERATION_COUNT, 298)
        self.assertEqual(TOWN_COUNT, 170)
        self.assertEqual(CITY_COUNT, 468)

    def test_the_workbook_that_does_not_hold_the_census_counts_fails(self):
        with self.assertRaises(RuntimeError):
            build_cities(records()[:1])


class BuilderTest(unittest.TestCase):
    def test_the_census_tags_are_not_part_of_the_place_name(self):
        self.assertEqual(place_key("Pathankot (M Cl+OG)"), place_key("Pathankot"))
        self.assertEqual(place_key("Bandlaguda (Jagir) (CT)"), place_key("Bandlaguda"))
        self.assertEqual(place_key("(a) Greater Mumbai (M Corp.)"), place_key("Greater Mumbai"))

    def test_a_mangled_name_is_put_right(self):
        """The extract wrote some names as UTF-8 and read them as Latin-1."""
        self.assertEqual(place_key("HaridwÄ\x81r"), place_key("Haridwar"))

    def test_the_yields_the_workers_support(self):
        yields = worker_yields({"cultivators": 3, "agricultural_labourers": 2, "other_workers": 24})
        self.assertEqual(set(yields), set(YIELD_KEYS))
        self.assertEqual(yields["food"], 5)
        self.assertEqual(yields["production"], 24)
        self.assertIsNone(yields["gold"])
        self.assertIsNone(yields["science"])
        self.assertIsNone(yields["culture"])

    def test_a_missing_worker_leaves_the_yield_null(self):
        yields = worker_yields({"cultivators": None, "agricultural_labourers": 2, "other_workers": 24})
        self.assertIsNone(yields["food"])

    def test_the_cities_own_name_comes_first_then_its_towns(self):
        city = {"full": "Pune UA", "name": "Pune", "components": [
            {"name": "Pimpri (CT)", "population": 8400},
            {"name": "Yelahanka (CT)", "population": 200},
        ]}
        self.assertEqual(candidate_names(city)[0], "Pune UA")
        self.assertEqual(candidate_names(city)[1:],
                         ["Pimpri (CT)", "Yelahanka (CT)"])

    def test_a_town_that_is_the_same_place_as_the_city_is_not_tried_twice(self):
        """`Bengaluru Urban` and `Bengaluru (M Corp.)` are one place, so one candidate."""
        city = {"full": "Bengaluru Urban UA", "name": "Bengaluru Urban", "components": [
            {"name": "Bengaluru (M Corp.)", "population": 8400},
            {"name": "Yelahanka (CT)", "population": 200},
        ]}
        self.assertEqual(candidate_names(city),
                         ["Bengaluru Urban UA", "Yelahanka (CT)"])

    def test_the_place_of_that_name_in_that_state(self):
        index = {"GANGAPUR": [
            {"name": "Gangapur", "population": 119000, "lon": 75, "lat": 20, "state": "MH"},
            {"name": "Gangapur", "population": 27700, "lon": 85, "lat": 25, "state": "OD"},
        ]}
        self.assertEqual(pick_place(index, "Gangapur", "OD")["lon"], 85)
        self.assertEqual(pick_place(index, "Gangapur", "MH")["lon"], 75)

    def test_the_centre_of_some_places(self):
        self.assertIsNone(centroid([]))
        middle = centroid([{"lon": 70, "lat": 10}, {"lon": 80, "lat": 20}])
        self.assertEqual(middle, (75, 15))

    def test_the_ranks_are_null_where_the_value_is_null(self):
        cities = [
            {"id": "a", "population": 100, "gdp": None, "growth": None,
             "yields": {k: None for k in YIELD_KEYS}},
            {"id": "b", "population": 50, "gdp": None, "growth": None,
             "yields": {k: None for k in YIELD_KEYS}},
        ]
        add_ranks(cities)
        self.assertEqual(cities[0]["ranks"]["population"], 1)
        self.assertEqual(cities[1]["ranks"]["population"], 2)
        self.assertIsNone(cities[0]["ranks"]["gdp"])
        self.assertIsNone(cities[0]["ranks"]["gold"])

    def test_the_peers_are_the_five_closest_in_population(self):
        cities = [{"id": f"c{i}", "population": 10 * (i + 1), "gdp": None, "growth": None,
                   "yields": {k: None for k in YIELD_KEYS}} for i in range(8)]
        add_ranks(cities)
        self.assertEqual(len(cities[0]["peers"]), PEERS)
        self.assertNotIn("c0", cities[0]["peers"])
        self.assertEqual(len(set(cities[0]["peers"])), PEERS)

    def test_a_cell_goes_to_the_city_that_holds_most_of_its_samples(self):
        world = {"districts": ["0001", "0002"], "owner": [0, 0, 0, 0],
                 "district_samples": [[0, 0, 0, 0, 1, -1, -1], [1, 1, 1, 1, 0, -1, -1],
                                      [0, 0, 1, 1, 1, -1, -1], []]}
        grid = type("G", (), {"center": staticmethod(lambda col, row: (col * 10.0, row * 10.0)),
                              "col_row": staticmethod(lambda cell: (cell, 0))})()
        cells = {"a": 0, "b": 1}
        feet = footprints(world, grid, {"a": ["0001"], "b": ["0002"]},
                          {"a": (0.0, 0.0), "b": (10.0, 0.0)}, cells)
        self.assertEqual(feet["a"], [0])
        self.assertEqual(feet["b"], [1])

    def test_a_city_keeps_its_own_cell(self):
        world = {"districts": [], "owner": [0], "district_samples": [[]]}
        grid = type("G", (), {"center": staticmethod(lambda col, row: (0.0, 0.0)),
                              "col_row": staticmethod(lambda cell: (cell, 0))})()
        feet = footprints(world, grid, {}, {"a": (0.0, 0.0)}, {"a": 0})
        self.assertEqual(feet["a"], [0])

    def test_the_override_table_names_cities_the_census_and_osm_spell_differently(self):
        self.assertEqual(POSITION_OVERRIDES["Delhi UA"], "New Delhi")
        self.assertEqual(POSITION_OVERRIDES["Greater Mumbai UA"], "Mumbai")
        self.assertEqual(POSITION_OVERRIDES["Gurgaon UA"], "Gurugram")


class InterimTest(unittest.TestCase):
    """The interim the source wrote, when the workbook has been fetched."""

    def interim(self):
        path = INTERIM / "census_ua.json"
        if not path.exists():
            self.skipTest("data/interim/census_ua.json not built yet")
        return json.loads(path.read_text(encoding="utf-8"))["data"]

    def test_the_census_counts_are_the_class_i_cities(self):
        cities = self.interim()["cities"]
        self.assertEqual(len(cities), CITY_COUNT)
        self.assertEqual(sum(1 for c in cities if c["class"] == "UA"), AGGLOMERATION_COUNT)
        self.assertEqual(sum(1 for c in cities if c["class"] == "Town"), TOWN_COUNT)

    def test_the_people_are_the_census_class_i_total(self):
        cities = self.interim()["cities"]
        total = sum(c["population"] for c in cities if c["population"] is not None)
        self.assertEqual(total, CLASS_I_POPULATION)

    def test_the_ids_are_unique(self):
        ids = [c["id"] for c in self.interim()["cities"]]
        self.assertEqual(len(set(ids)), len(ids))


class FileTest(unittest.TestCase):
    """The file the browser reads, when the builder has run."""

    def cities(self):
        path = WEB_DATA / "cities.json"
        if not path.exists():
            self.skipTest("web/data/cities.json not built yet")
        return json.loads(path.read_text(encoding="utf-8"))

    def test_the_cities_are_sorted_by_population(self):
        cities = self.cities()
        populations = [c["population"] for c in cities]
        self.assertEqual(populations, sorted(populations, reverse=True))
        self.assertTrue(all(p > 0 for p in populations))

    def test_the_ids_are_unique_and_not_the_us_shape(self):
        ids = [c["id"] for c in self.cities()]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertFalse(all(i.isdigit() and len(i) == 5 for i in ids),
                         "the cities still carry the US CBSA id shape")

    def test_one_capital(self):
        capitals = [c for c in self.cities() if c["capital"]]
        self.assertEqual(len(capitals), 1)
        self.assertEqual(capitals[0]["states"], ["DL"])

    def test_no_city_is_drawn_at_the_origin(self):
        for city in self.cities():
            self.assertNotEqual((city["x"], city["y"]), (0, 0), city["id"])

    def test_the_footprint_holds_the_city_own_cell(self):
        for city in self.cities():
            footprint = city["footprint"]
            self.assertTrue(footprint)
            self.assertEqual(footprint, sorted(set(footprint)))
            self.assertIn(city["cell"], footprint)

    def test_the_districts_are_the_maps_own_four_digit_codes(self):
        for city in self.cities():
            for code in city["districts"]:
                self.assertRegex(code, r"^\d{4}$")

    def test_there_is_no_metro_layer(self):
        """The Census publishes no metropolitan-region table, so no metro is published."""
        for city in self.cities():
            self.assertIs(city["metro"], False)
            self.assertIsNone(city["mr"])

    def test_the_yields_are_exactly_the_five_keys(self):
        for city in self.cities():
            self.assertEqual(set(city["yields"]), set(YIELD_KEYS))

    def test_the_ranks_are_a_permutation_where_the_value_is_not_null(self):
        cities = self.cities()
        for key in ("population", "gdp", "gdp_per_capita", "growth"):
            ranks = sorted(c["ranks"][key] for c in cities if c["ranks"][key] is not None)
            self.assertEqual(ranks, list(range(1, len(ranks) + 1)), key)

    def test_the_peers_are_other_cities(self):
        cities = self.cities()
        ids = {c["id"] for c in cities}
        for city in cities:
            self.assertEqual(len(city["peers"]), PEERS)
            self.assertEqual(len(set(city["peers"])), PEERS)
            self.assertNotIn(city["id"], city["peers"])
            self.assertTrue(set(city["peers"]) <= ids)


if __name__ == "__main__":
    unittest.main()
