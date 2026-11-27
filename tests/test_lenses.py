"""India's lenses: the district numbers spread over the hexes, the state-level
figures, and the sources they come from.

Nothing here touches the network: the sources are tested against rows they would
read, and the builder against the hexes and the districts it would be given.
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import lenses
from pipeline.sources import census_religion, nfhs5, niti_sdg


# ---------------------------------------------------------------- the builder's arithmetic


class DomainTest(unittest.TestCase):
    def test_domain_spans_the_second_to_the_ninety_eighth_percentile(self):
        values = [float(v) for v in range(1, 101)]
        domain = lenses.percentile_domain(values, log=False)
        self.assertEqual(domain, [2.0, 98.0])

    def test_domain_is_rounded_outward(self):
        self.assertEqual(lenses.nice(1234, up=True), 1300)
        self.assertEqual(lenses.nice(1234, up=False), 1200)
        self.assertEqual(lenses.nice(0, up=True), 0)

    def test_log_scale_ignores_the_values_it_cannot_show(self):
        values = [-5.0, 0.0, 10.0, 20.0, 30.0]
        self.assertEqual(lenses.percentile_domain(values, log=True), [10.0, 20.0])
        self.assertEqual(lenses.percentile_domain(values, log=False), [-5.0, 20.0])

    def test_no_values_means_no_domain(self):
        self.assertIsNone(lenses.percentile_domain([None, None], log=False))


class SpreadTest(unittest.TestCase):
    def test_weighted_mean_over_a_hex_s_districts(self):
        weights = [[(0, 10.0), (1, 30.0)], [(2, 5.0)], []]
        values = [100.0, 200.0, 400.0]
        self.assertEqual(lenses.spread(weights, values, 1), [175.0, 400.0, None])

    def test_a_part_without_a_value_is_left_out(self):
        weights = [[(0, 10.0), (1, 30.0)]]
        # The part with no value does not count, and the part that has one does.
        self.assertEqual(lenses.spread(weights, [100.0, None], 1)[0], 100.0)
        self.assertEqual(lenses.spread(weights, [100.0, 200.0], 1)[0], 175.0)
        self.assertIsNone(lenses.spread(weights, [None, None], 1)[0])


class StateValueTest(unittest.TestCase):
    def test_a_state_value_reaches_its_own_hexes_only(self):
        owner = [0, 0, 1, -1, -2]
        values = lenses.state_values({0: 10.0, 1: 20.0}, owner)
        self.assertEqual(values, [10.0, 10.0, 20.0, None, None])


class StateNameTest(unittest.TestCase):
    meta = [{"code": "IN-DL", "abbr": "DL", "name": "Delhi"},
            {"code": "IN-AN", "abbr": "AN", "name": "Andaman & Nicobar"},
            {"code": "IN-DH", "abbr": "DH", "name": "Dadra and Nagar Haveli and Daman and Diu"},
            {"code": "IN-TS", "abbr": "TS", "name": "Telangana"}]

    def setUp(self):
        self.by_key = lenses.state_lookup(self.meta)

    def test_a_publishers_name_finds_the_map_s_state(self):
        self.assertEqual(lenses.resolve_state("Bihar", self.by_key), None)
        self.assertEqual(lenses.resolve_state("Delhi", self.by_key), 0)

    def test_the_aliases_settle_the_two_publishers_spellings(self):
        self.assertEqual(lenses.resolve_state("NCT OF DELHI", self.by_key), 0)
        self.assertEqual(lenses.resolve_state("ANDAMAN & NICOBAR ISLANDS", self.by_key), 1)
        self.assertEqual(lenses.resolve_state("DADRA & NAGAR HAVELI", self.by_key), 2)
        self.assertEqual(lenses.resolve_state("DAMAN & DIU", self.by_key), 2)

    def test_a_name_that_is_no_state_finds_nothing(self):
        self.assertIsNone(lenses.resolve_state("Atlantis", self.by_key))
        self.assertIsNone(lenses.resolve_state("", self.by_key))

    def test_a_publisher_that_names_more_of_the_unit_still_finds_it(self):
        self.assertEqual(lenses.resolve_state("Andaman & Nicobar Island", self.by_key), 1)


class DistrictJoinTest(unittest.TestCase):
    map_districts = [
        {"code": "0101", "name": "Kupwara", "state_code": "01"},
        {"code": "0206", "name": "Hamirpur", "state_code": "02"},
        {"code": "0937", "name": "Hamirpur", "state_code": "09"},
        {"code": "0203", "name": "Lahul & Spiti", "state_code": "02"},
    ]
    states = {"01": "Jammu & Kashmir", "02": "Himachal Pradesh", "09": "Uttar Pradesh"}

    def test_a_district_is_joined_by_its_name(self):
        joined = lenses.join_districts(self.map_districts,
                                       [{"state": "Jammu & Kashmir", "name": "Kupwara"}], self.states)
        self.assertEqual(sorted(joined), ["0101"])

    def test_a_name_several_districts_share_is_settled_by_the_state(self):
        joined = lenses.join_districts(self.map_districts,
                                       [{"state": "Uttar Pradesh", "name": "Hamirpur"}], self.states)
        self.assertEqual(sorted(joined), ["0937"])

    def test_a_name_one_character_apart_is_accepted_when_it_is_the_only_one(self):
        joined = lenses.join_districts(self.map_districts,
                                       [{"state": "Himachal Pradesh", "name": "Lahaul & Spiti"}], self.states)
        self.assertEqual(sorted(joined), ["0203"])

    def test_a_district_the_survey_does_not_carry_keeps_no_value(self):
        joined = lenses.join_districts(self.map_districts,
                                       [{"state": "Bihar", "name": "Nowhere"}], self.states)
        self.assertEqual(joined, {})


class HealthIndexTest(unittest.TestCase):
    def test_the_index_is_hundred_at_the_average_and_higher_where_it_is_better(self):
        districts = [
            {"code": "a", "indicators": {"x": 10.0, "y": 20.0}},
            {"code": "b", "indicators": {"x": 20.0, "y": 40.0}},
            {"code": "c", "indicators": {"x": 30.0, "y": 60.0}},
        ]
        index = lenses.health_index(districts, ("x", "y"))
        self.assertAlmostEqual(index["b"], 100.0)
        self.assertGreater(index["c"], index["a"])  # the indicators read "higher is better"

    def test_a_district_that_is_alone_scores_the_average(self):
        index = lenses.health_index([{"code": "a", "indicators": {"x": 10.0}}], ("x",))
        self.assertEqual(index["a"], 100.0)

    def test_a_missing_indicator_is_never_imputed(self):
        districts = [
            {"code": "a", "indicators": {"x": 10.0, "y": 20.0}},
            {"code": "b", "indicators": {"x": 20.0}},
        ]
        index = lenses.health_index(districts, ("x", "y"))
        self.assertIsNone(index["b"])
        self.assertIsNotNone(index["a"])


class TraditionTest(unittest.TestCase):
    def test_the_largest_community_wins(self):
        counts = {"hindu": 10, "muslim": 30, "christian": 5}
        self.assertEqual(lenses.dominant_tradition(counts),
                         [c["id"] for c in lenses.FAITH_CATEGORIES].index("muslim"))

    def test_nobody_counted_has_no_tradition(self):
        self.assertIsNone(lenses.dominant_tradition({c["id"]: 0 for c in lenses.FAITH_CATEGORIES}))


class LandcoverTest(unittest.TestCase):
    def test_a_covered_hex_carries_its_class_and_the_rest_carry_nothing(self):
        world = {"owner": [0, 0, -1, 0], "cover": [7, 0, 3, 9]}
        lens = lenses.landcover_lens(world)
        self.assertEqual(lens["values"], [6, None, None, 8])
        self.assertEqual(lens["domain"], [0, len(lens["categories"]) - 1])
        self.assertEqual(lens["ramp"], [c["color"] for c in lens["categories"]])
        self.assertEqual(lens["source"], "worldcover")


class BuilderCheckTest(unittest.TestCase):
    def lens(self, **kw):
        base = {"id": "density", "group": "people", "name": "Population", "icon": "l-people", "emoji": "👥",
                "unit": "people / km²", "format": "int", "scale": "log", "domain": [1.0, 100.0],
                "ramp": ["#000000", "#ffffff"], "higher_is": "neutral", "source": "census_pca",
                "note": "A caveat.", "description": "A description.", "values": [1, None, 2]}
        return {**base, **kw}

    def write(self, doc):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "lenses.json"
        path.write_text(json.dumps(doc))
        return tmp.name

    def test_a_lens_without_a_caveat_fails(self):
        web = self.write({"vintage": "2011 census", "groups": [], "lenses": [self.lens(note=None)]})
        levels = dict(lenses.check(web))
        self.assertIn("FAIL", levels)

    def test_the_lenses_this_build_drops_are_reported_with_their_reason(self):
        web = self.write({"vintage": "2011 census", "groups": [], "lenses": [self.lens()]})
        notes = [msg for level, msg in lenses.check(web) if level == "NOTE"]
        self.assertTrue(any("sdg_score" in msg for msg in notes))
        self.assertTrue(any("disasters" in msg for msg in notes))
        self.assertTrue(any("income" in msg for msg in notes))


class BuiltFileTest(unittest.TestCase):
    """The lenses in the built file (skipped when web/data has not been built)."""

    def doc(self):
        path = Path(__file__).resolve().parents[1] / "web" / "data" / "lenses.json"
        if not path.exists():
            self.skipTest("web/data/lenses.json not built")
        return json.loads(path.read_text())

    def test_every_lens_keeps_the_contract(self):
        for lens in self.doc()["lenses"]:
            self.assertTrue(lens.get("note"), lens["id"])
            self.assertTrue(lens.get("domain"), lens["id"])
            self.assertIn(lens["higher_is"], ("good", "bad", "neutral"), lens["id"])
            self.assertTrue(lens.get("source"), lens["id"])
            if lens["format"] == "pct":
                self.assertTrue(all(v is None or 0 <= v <= 1 for v in lens["values"]), lens["id"])
            if lens["format"] == "category":
                self.assertTrue(all(v is None or 0 <= v < len(lens["categories"]) for v in lens["values"]),
                                lens["id"])

    def test_the_faith_lenses_are_clamped_to_a_hundred_and_categorical(self):
        by_id = {lens["id"]: lens for lens in self.doc()["lenses"]}
        self.assertEqual(by_id["faith"]["domain"], [0, 100])
        self.assertEqual(by_id["faith_tradition"]["format"], "category")
        self.assertEqual(by_id["faith_tradition"]["ramp"],
                         [c["color"] for c in by_id["faith_tradition"]["categories"]])

    def test_the_density_lens_conserves_the_census_population(self):
        root = Path(__file__).resolve().parents[1]
        world = json.loads((root / "web" / "data" / "world.json").read_text())
        interim = root / "data" / "interim" / "_world.json"
        if not interim.exists():
            self.skipTest("the _world interim is not built")
        samples = json.loads(interim.read_text())["data"]["district_samples"]
        density = {lens["id"]: lens for lens in self.doc()["lenses"]}["density"]["values"]
        area = 1.5 * (3 ** 0.5) * world["grid"]["radius"] ** 2
        owner = world["owner"]
        total = 0.0
        for i, value in enumerate(density):
            if value is None or owner[i] < 0:
                continue
            sample = samples[i]
            land = sum(1 for k in sample if k >= 0) / len(sample)
            total += value * area * land
        census = sum(d["population"] for d in world["districts"] if d.get("population"))
        self.assertAlmostEqual(total / census, 1.0, delta=0.005)


# ---------------------------------------------------------------- the sources


class CensusReligionTest(unittest.TestCase):
    place_header = {"A": "Table", "B": "State", "C": "Distt.", "F": "Area Name", "G": "Total/",
                    "K": "Religious communities"}
    community_header = {"A": "Name", "B": "Code", "C": "Code", "G": "Rural/", "H": "Total",
                         "K": "Hindu", "N": "Muslim", "Q": "Christian", "T": "Sikh", "W": "Buddhist",
                         "Z": "Jain", "AC": "Other religions and persuasions (incl.Unclassified Sect.)",
                         "AF": "Religion not stated"}
    india = {"A": "C0100", "B": "00", "C": "000", "F": "INDIA", "G": "Total", "H": "1210854977",
             "K": "966257353", "N": "172245158", "Q": "27819588", "T": "20833116", "W": "8442972",
             "Z": "4451753", "AC": "7937734", "AF": "2867303"}
    jammu = {"A": "C0101", "B": "01", "C": "000", "F": "State - JAMMU & KASHMIR", "G": "Total",
             "H": "12541302", "K": "3566674", "N": "8567485", "Q": "35631", "T": "234848", "W": "112584",
             "Z": "2490", "AC": "1508", "AF": "20082"}

    def rows(self, *data):
        return [self.place_header, self.community_header, *data]

    def test_the_states_and_india_are_read(self):
        states, india = census_religion.parse_states(self.rows(self.india, self.jammu))
        self.assertEqual([row["name"] for row in states], ["State - JAMMU & KASHMIR"])
        self.assertEqual(states[0]["communities"]["muslim"], 8567485)
        self.assertEqual(india["persons"], 1210854977)

    def test_the_rural_and_urban_halves_are_not_counted_twice(self):
        rural = {**self.jammu, "G": "Rural", "H": "9108060"}
        urban = {**self.jammu, "G": "Urban", "H": "3433242"}
        states, _india = census_religion.parse_states(self.rows(self.india, self.jammu, rural, urban))
        self.assertEqual(len(states), 1)
        self.assertEqual(states[0]["persons"], 12541302)

    def test_a_row_whose_communities_do_not_add_up_is_refused(self):
        broken = {**self.jammu, "K": "3566675"}
        with self.assertRaises(RuntimeError):
            census_religion.parse_states(self.rows(self.india, broken))

    def test_the_states_are_checked_against_india_s_own_row(self):
        states, india = census_religion.parse_states(self.rows(self.india, self.jammu))
        with contextlib.redirect_stdout(io.StringIO()):
            difference = census_religion.check_against_india(states, india)
        self.assertEqual(difference, 12541302 - 1210854977)


class NitiTest(unittest.TestCase):
    def test_the_state_name_is_the_one_after_the_snapshot_line(self):
        text = "A snapshot of multidimensional poverty in BiharDrinking Water: 0.27%Overview"
        self.assertEqual(niti_sdg._state_name(text), "Bihar")

    def test_a_page_without_the_line_names_no_state(self):
        self.assertIsNone(niti_sdg._state_name("Headcount Ratio, Intensity and MPI"))

    def test_a_sentence_that_runs_on_is_not_a_state_name(self):
        text = "poverty in " + "and" * 20
        self.assertIsNone(niti_sdg._state_name(text))

    def test_the_headline_figures_are_read_and_the_rural_table_is_not(self):
        lines = [
            [(91.5, "2019-21"), (310.7, "33.76%"), (510.1, "47.40%"), (611.0, "0.160")],
            [(72.4, "2019-21"), (417.3, "36.95%"), (522.5, "47.52%"), (547.1, "0.176"), (730.5, "16.67%")],
            [(125.8, "2015-16"), (395.4, "51.89%"), (594.8, "51.01%"), (695.7, "0.265")],
        ]
        figures = niti_sdg._figures(lines)
        self.assertEqual(figures["2019-21"], [33.76, 47.4, 0.16])
        self.assertEqual(figures["2015-16"], [51.89, 51.01, 0.265])


class Nfhs5Test(unittest.TestCase):
    def write(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "nfhs.csv"
        path.write_text(text)
        return path

    def test_the_districts_and_their_indicators_are_read(self):
        path = self.write(
            "State,ST_CEN_CD,District,DISTRICT,DT_CEN_CD,Category,Indicator,NFHS 5,NFHS 4\n"
            "Bihar,10,Nicobar,Nicobar_1,1,Population and Household Profile,"
            "Population living in households with electricity (%),96.5,90.2\n"
            "Bihar,10,Nicobar,Nicobar_1,1,Population and Household Profile,"
            "Households using clean fuel for cooking (%),,\n")
        districts = nfhs5.read_districts(path)
        self.assertEqual(len(districts), 1)
        self.assertEqual(districts[0]["state"], "Bihar")
        self.assertEqual(districts[0]["indicators"]["Population living in households with electricity (%)"], 96.5)
        self.assertNotIn("Households using clean fuel for cooking (%)", districts[0]["indicators"])
