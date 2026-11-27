"""The district crosswalk: how today's districts are reconciled to the 2011 map.

The rules are pure functions, so they are tested here with small hand-built
fixtures — no download and no cached data needed. The built table is checked
too, when it has been built (`uv run python -m pipeline build districts`).
"""

import json
import unittest
from collections import defaultdict
from pathlib import Path

from pipeline.build.districts import (
    CROSSWALK_TOLERANCE,
    NATIONAL_POPULATION,
    _attribute,
    _check_state_totals,
    _mint_codes,
    _resolve_mandal_codes,
    _states_of,
    names_close,
    names_match,
    normalise,
    spherical_area_km2,
)
from pipeline.core.names import normalise_state, same_state
from pipeline.core.paths import WEB_DATA

INTERIM = Path(__file__).resolve().parents[1] / "data" / "interim"


def _mandal(name, code="", area=100.0):
    return {"sdtname": name, "sdtcode11": code, "area_km2": area}


def _district(state, lgd_code, name, mandals):
    return {"state_code": state, "state_name": state, "lgd_code": lgd_code, "name": name,
            "mandals": mandals}


def _row(state, district, code, name, population):
    return {"state_code": state, "district_code": district, "subdistrict_code": code,
            "name": name, "population": population}


class NameRuleTest(unittest.TestCase):
    def test_the_tags_the_directory_adds_are_dropped(self):
        self.assertEqual(normalise("Khenawa Circle"), "KHENAWA")
        self.assertEqual(normalise("Bajali (Pt)"), "BAJALI")
        self.assertEqual(normalise("NAZUL"), "NAZUL")
        self.assertEqual(normalise("Area not under any Sub-district"), "")

    def test_one_character_of_spelling_drift_is_the_same_place(self):
        self.assertTrue(names_match("KHENEWA", "KHENAWA"))
        self.assertTrue(names_match("SEONI", "SONI"))
        self.assertFalse(names_match("GANGTOK", "EAST DISTRICT"))

    def test_a_name_the_census_truncated_still_matches(self):
        self.assertTrue(names_match("KAROL BAGH", "KAROL BAGH DELHI"))

    def test_the_strict_comparison_refuses_a_prefix(self):
        self.assertTrue(names_close("KALYANPUR", "KALYANPUR"))
        self.assertFalse(names_close("KALYANPUR", "KALYANPUR CHAM PARA"))
        self.assertFalse(names_close("RAJNAGAR", "RAJNAGAR EAST"))


class AttributionRuleTest(unittest.TestCase):
    """A tehsil finds the district that holds it, and nothing is averaged away."""

    def _fixture(self):
        alpha_mandal = _mandal("Alpha North", "00001")
        beta_mandal = _mandal("Beta South", "00002")
        current = {
            ("01", "001"): _district("01", "001", "Alpha", [alpha_mandal]),
            ("01", "002"): _district("01", "002", "Beta", [beta_mandal]),
        }
        tehsils = {
            ("tehsil", "00001"): {"population": 100, "name": "Alpha North",
                                  "rows": [_row("01", "001", "00001", "Alpha North", 100)],
                                  "districts": {"001"}},
            ("tehsil", "00002"): {"population": 70, "name": "Beta South",
                                  "rows": [_row("01", "002", "00002", "Beta South", 70)],
                                  "districts": {"002"}},
            ("tehsil", "00003"): {"population": 30, "name": "Gamma",
                                  "rows": [_row("01", "001", "00003", "Gamma", 30)],
                                  "districts": {"001"}},
        }
        claims = {"00001": [(("01", "001"), alpha_mandal)],
                  "00002": [(("01", "002"), beta_mandal)]}
        successors = {"001": {("01", "001")}, "002": {("01", "002")}}
        inherited = {("01", "001"): {"001"}, ("01", "002"): {"002"}}
        mandals_by_name = {"ALPHA NORTH": [(("01", "001"), alpha_mandal)],
                           "BETA SOUTH": [(("01", "002"), beta_mandal)]}
        mandals = [(("01", "001"), alpha_mandal), (("01", "002"), beta_mandal)]
        keeping_codes = {"001": {("01", "001")}, "002": {("01", "002")}}
        state_of = {"001": "01", "002": "01"}
        return (current, tehsils, claims, successors, mandals_by_name, inherited,
                mandals, keeping_codes, state_of)

    def test_a_tehsil_claimed_by_code_goes_to_that_district(self):
        allocation, unplaced, merged, shared = _attribute(*self._fixture())
        self.assertEqual(allocation[("tehsil", "00001")], [(("01", "001"), 100)])
        self.assertEqual(unplaced, [])

    def test_a_tehsil_nobody_names_merges_into_the_district_that_kept_the_code(self):
        fixture = list(self._fixture())
        current, tehsils, claims, successors, mandals_by_name, inherited, mandals, keeping, state_of = fixture
        # A second district now inherits part of the 2011 district, so no rule can
        # place "Gamma" on its name; it belongs to the district that kept the code.
        current[("01", "003")] = _district("01", "003", "Gamma East", [])
        successors["001"].add(("01", "003"))
        allocation, unplaced, merged, shared = _attribute(*fixture)
        self.assertEqual(allocation[("tehsil", "00003")], [(("01", "001"), 30)])
        self.assertEqual([item["tehsil"] for item in merged], ["00003"])
        self.assertEqual(unplaced, [])

    def test_a_tehsil_two_districts_share_is_split_by_the_censuss_own_parts(self):
        fixture = list(self._fixture())
        current, tehsils, claims, successors, mandals_by_name, inherited, mandals, keeping, state_of = fixture
        gamma = _mandal("Gamma", "00003")
        current[("01", "002")]["mandals"].append(gamma)
        tehsils[("tehsil", "00003")]["rows"].append(_row("01", "002", "00003", "Gamma", 20))
        tehsils[("tehsil", "00003")]["population"] = 50
        tehsils[("tehsil", "00003")]["districts"] = {"001", "002"}
        claims["00003"] = [(("01", "001"), current[("01", "001")]["mandals"][0]),
                           (("01", "002"), gamma)]
        inherited[("01", "002")].add("002")
        mandals_by_name["GAMMA"] = [(("01", "002"), gamma)]
        mandals.append((("01", "002"), gamma))
        allocation, unplaced, merged, shared = _attribute(*fixture)
        parts = dict(allocation[("tehsil", "00003")])
        self.assertEqual(parts[("01", "001")], 30)
        self.assertEqual(parts[("01", "002")], 20)
        self.assertEqual(sum(parts.values()), 50)

    def test_a_shared_tehsil_is_never_claimed_twice(self):
        allocation, unplaced, merged, shared = _attribute(*self._fixture())
        counted = {}
        for parts in allocation.values():
            for holder, share in parts:
                counted[holder] = counted.get(holder, 0) + share
        self.assertEqual(sum(counted.values()), 200)


class DistrictCodeTest(unittest.TestCase):
    """A district that continues a 2011 district keeps its map code."""

    def test_a_continuing_district_keeps_its_2011_map_code(self):
        current = {("01", "001"): _district("01", "001", "Alpha", [])}
        self.assertEqual(_mint_codes(current, {"001": "0101"}), {("01", "001"): "0101"})

    def test_a_new_district_takes_the_next_free_number_in_its_state(self):
        current = {("01", "001"): _district("01", "001", "Alpha", []),
                   ("01", "701"): _district("01", "701", "New", [])}
        codes = _mint_codes(current, {"001": "0101", "002": "0102"})
        self.assertEqual(codes[("01", "001")], "0101")
        self.assertEqual(codes[("01", "701")], "0103")

    def test_a_reorganised_state_numbers_its_districts_from_scratch(self):
        current = {("36", "532"): _district("36", "532", "Adilabad", []),
                   ("36", "733"): _district("36", "733", "Kumuram Bheem", [])}
        codes = _mint_codes(current, {"532": "2801"})
        self.assertEqual(codes[("36", "532")], "3601")
        self.assertEqual(codes[("36", "733")], "3602")

    def test_no_current_code_can_be_read_as_another_districts_2011_code(self):
        current = {("01", "001"): _district("01", "001", "Alpha", []),
                   ("01", "701"): _district("01", "701", "New", [])}
        codes = _mint_codes(current, {"001": "0101", "002": "0102"})
        self.assertNotIn(codes[("01", "701")], {"0101", "0102"})


class CrossStateJoinTest(unittest.TestCase):
    """A code that points at another state's tehsil is not a join."""

    def _fixture(self, holder_state="09"):
        mandal = _mandal("Piprasi", "01020")
        current = {(holder_state, "189"): _district(holder_state, "189", "Kushi Nagar", [mandal])}
        rows_by_code = {"1020": [_row("10", "203", "1020", "Piprasi", 38592)]}
        return current, rows_by_code, {}

    def test_a_code_of_another_state_is_rejected(self):
        current, rows_by_code, rows_by_district = self._fixture()
        codes, corrections, rejected = _resolve_mandal_codes(current, rows_by_code, rows_by_district)
        mandal = current[("09", "189")]["mandals"][0]
        self.assertIsNone(codes[id(mandal)], "a Bihar tehsil must not be claimed by a Uttar Pradesh mandal")
        self.assertEqual(corrections, [])
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0]["code"], "1020")
        self.assertEqual(rejected[0]["held_states"], ["10"])
        self.assertEqual(rejected[0]["holder_state"], "09")

    def test_a_code_of_the_mandals_own_state_is_kept(self):
        current, rows_by_code, rows_by_district = self._fixture(holder_state="10")
        codes, corrections, rejected = _resolve_mandal_codes(current, rows_by_code, rows_by_district)
        mandal = current[("10", "189")]["mandals"][0]
        self.assertEqual(codes[id(mandal)], "1020")
        self.assertEqual(rejected, [])

    def test_the_reorganised_states_map_to_their_2011_states(self):
        self.assertEqual(_states_of("36"), ("28",))
        self.assertEqual(_states_of("37"), ("28",))
        self.assertEqual(_states_of("38"), ("01",))
        self.assertEqual(_states_of("39"), ("25", "26"))
        self.assertEqual(_states_of("09"), ("09",))


class StateTotalTest(unittest.TestCase):
    """Today's districts of a state must add up to the 2011 total of their state."""

    def test_a_state_that_does_not_add_up_fails_the_build(self):
        current = {("09", "189"): _district("09", "189", "Kushi Nagar", [])}
        with self.assertRaises(RuntimeError) as caught:
            _check_state_totals(current, {("09", "189"): 100}, {"09": 200})
        self.assertIn("09", str(caught.exception))

    def test_the_states_that_do_add_up_pass(self):
        current = {("01", "001"): _district("01", "001", "Kupwara", []),
                   ("38", "001"): _district("38", "001", "Leh", [])}
        _check_state_totals(current, {("01", "001"): 60, ("38", "001"): 40}, {"01": 100})

    def test_the_whole_country_is_one_group_of_states(self):
        current = {("09", "189"): _district("09", "189", "Kushi Nagar", [])}
        _check_state_totals(current, {("09", "189"): 100}, {"09": 100, "02": 50})


class SharedTehsilTest(unittest.TestCase):
    """A tehsil today's districts share publishes who holds how much of it."""

    def _fixture(self):
        alpha = _mandal("Alpha North", "00001")
        beta = _mandal("Beta South", "00002")
        gamma = _mandal("Gamma", "00003")
        current = {
            ("01", "001"): _district("01", "001", "Alpha", [alpha]),
            ("01", "002"): _district("01", "002", "Beta", [beta, gamma]),
        }
        tehsils = {
            ("tehsil", "00003"): {"population": 50, "name": "Gamma",
                                  "rows": [_row("01", "001", "00003", "Gamma", 30),
                                           _row("01", "002", "00003", "Gamma", 20)],
                                  "districts": {"001", "002"}},
        }
        claims = {"00003": [(("01", "001"), alpha), (("01", "002"), gamma)]}
        successors = {"001": {("01", "001")}, "002": {("01", "002")}}
        inherited = {("01", "001"): {"001"}, ("01", "002"): {"002"}}
        mandals_by_name = {"GAMMA": [(("01", "002"), gamma)]}
        mandals = [(("01", "001"), alpha), (("01", "002"), beta), (("01", "002"), gamma)]
        keeping_codes = {"001": {("01", "001")}, "002": {("01", "002")}}
        state_of = {"001": "01", "002": "01"}
        return current, tehsils, claims, successors, mandals_by_name, inherited, mandals, keeping_codes, state_of

    def test_a_tehsil_shared_by_the_censuss_own_parts_is_exact(self):
        allocation, unplaced, merged, shared = _attribute(*self._fixture())
        self.assertEqual(len(shared), 1)
        item = shared[0]
        self.assertEqual(item["rule"], "split by the Census's own parts")
        self.assertFalse(item["approximate"])
        self.assertEqual(sum(share for _, share in item["holders"]), item["population"])

    def test_a_tehsil_shared_without_the_censuss_parts_is_approximate(self):
        fixture = list(self._fixture())
        current, tehsils, claims, successors, mandals_by_name, inherited, mandals, keeping, state_of = fixture
        # Without a second row for the Census's own parts, the split can only be
        # made in proportion to the claimants' mapped area.
        tehsils[("tehsil", "00003")]["rows"] = [_row("01", "001", "00003", "Gamma", 50)]
        allocation, unplaced, merged, shared = _attribute(*fixture)
        item = shared[0]
        self.assertEqual(item["rule"], "split by mapped area")
        self.assertTrue(item["approximate"])
        self.assertEqual(sum(share for _, share in item["holders"]), item["population"])


class StateNameTest(unittest.TestCase):
    """A state is the same state by name, not by substring."""

    def test_the_two_publishers_spellings_are_the_same_state(self):
        self.assertTrue(same_state("Jammu and Kashmir", "JAMMU & KASHMIR"))
        self.assertTrue(same_state("Dadra and Nagar Haveli", "DADRA,NAGAR HAVELI,DAMAN & DIU"))
        self.assertTrue(same_state("Daman and Diu", "DADRA,NAGAR HAVELI,DAMAN & DIU"))
        self.assertTrue(same_state("Andaman and Nicobar Islands", "ANDAMAN & NICOBAR"))

    def test_a_substring_is_not_a_state(self):
        self.assertFalse(same_state("Goa", "Goa and Daman"))
        self.assertFalse(same_state("Assam", "Assam Pradesh"))

    def test_the_alias_table_resolves_the_spelling(self):
        self.assertEqual(normalise_state("Jammu and Kashmir"), "JAMMU KASHMIR")
        self.assertEqual(normalise_state("JAMMU & KASHMIR"), "JAMMU KASHMIR")


class OneImplementationTest(unittest.TestCase):
    """The area formula and the name rules each live in exactly one place."""

    def test_the_builders_use_the_shared_implementations(self):
        from pipeline.core import geo, names

        self.assertIs(geo.spherical_area_km2, spherical_area_km2)
        self.assertIs(names.normalise, normalise)
        self.assertIs(names.names_match, names_match)
        self.assertIs(names.names_close, names_close)


class BuiltTableTest(unittest.TestCase):
    """The published table: today's districts, the national total, and the crosswalk."""

    def setUp(self):
        path = WEB_DATA / "districts.json"
        if not path.exists():
            self.skipTest("web/data/districts.json not built")
        self.doc = json.loads(path.read_text())
        self.columns = self.doc["columns"]
        self.rows = [dict(zip(self.columns, row)) for row in self.doc["rows"]]

    def test_the_table_carries_todays_districts_not_the_2011_baseline(self):
        self.assertGreater(len(self.rows), 640)
        self.assertEqual(len({row["district_code"] for row in self.rows}), len(self.rows))
        for row in self.rows:
            self.assertRegex(row["district_code"], r"^\d{4}$")

    def test_every_population_is_a_number_or_null_never_zero(self):
        for row in self.rows:
            if row["population"] is not None:
                self.assertGreater(row["population"], 0)

    def test_the_districts_add_up_to_the_census_national_total(self):
        total = sum(row["population"] or 0 for row in self.rows)
        self.assertEqual(total, NATIONAL_POPULATION)

    def test_a_district_without_a_population_has_no_2011_source(self):
        for row in self.rows:
            if row["population"] is None:
                self.assertIsNone(row["population_2011"])

    def test_the_crosswalk_names_the_tehsils_of_every_district(self):
        populations = {row["district_code"]: row["population"] for row in self.rows}
        for row in self.doc["crosswalk"]["rows"]:
            if populations.get(row["current_code"]) is not None:
                self.assertTrue(row["tehsils"], row["current_name"])
            for tehsil in row["tehsils"]:
                self.assertEqual(len(tehsil), 3, tehsil)
                self.assertTrue(all(isinstance(part, str) for part in tehsil), tehsil)

    def test_every_2011_map_district_resolves_through_the_crosswalk(self):
        reverse = self.doc["crosswalk"]["reverse"]
        current = {row["district_code"] for row in self.rows}
        self.assertEqual(len(reverse), 640)
        for code, targets in reverse.items():
            self.assertTrue(targets)
            for target in targets:
                self.assertIn(target, current)

    def test_the_tehsils_of_a_district_are_listed_once(self):
        for row in self.doc["crosswalk"]["rows"]:
            codes = [tehsil[2] for tehsil in row["tehsils"]]
            self.assertEqual(len(codes), len(set(codes)), row["current_name"])

    def test_a_shared_tehsil_publishes_who_holds_how_much_of_it(self):
        current = {row["district_code"] for row in self.rows}
        for item in self.doc["crosswalk"]["shared_tehsils"]:
            self.assertTrue(item["districts"])
            self.assertEqual(set(item["shares"]), set(item["districts"]))
            self.assertEqual(sum(item["shares"].values()), item["population"])
            for code in item["districts"]:
                self.assertIn(code, current)
            self.assertIn(item["rule"], ("split by the Census's own parts", "split by mapped area"))
            self.assertEqual(item["approximate"], item["rule"] == "split by mapped area")

    def test_a_district_marks_the_tehsils_it_holds_only_in_part(self):
        shared = {item["tehsil"]: item for item in self.doc["crosswalk"]["shared_tehsils"]}
        for row in self.doc["crosswalk"]["rows"]:
            for tehsil in row["approximate_tehsils"]:
                self.assertTrue(shared[tehsil]["approximate"])
                self.assertIn(row["current_code"], shared[tehsil]["shares"])

    def test_every_state_adds_up_to_the_censuss_own_2011_state_total(self):
        path = INTERIM / "census_pca_sub.json"
        if not path.exists():
            self.skipTest("data/interim/census_pca_sub.json not built")
        states = {row["state_code"]: row["population"]
                  for row in json.loads(path.read_text())["data"]["states"]}
        held: dict = defaultdict(int)
        groups: dict = defaultdict(set)
        for row in self.rows:
            held[row["state_code"]] += row["population"] or 0
            groups[_states_of(row["state_code"])].add(row["state_code"])
        for census_states, lgd_states in groups.items():
            actual = sum(held.get(state, 0) for state in lgd_states)
            published = sum(states.get(code, 0) for code in census_states)
            self.assertEqual(actual, published, f"{sorted(lgd_states)} against {census_states}")

    def test_a_rejected_cross_state_code_is_published(self):
        rejected = self.doc["crosswalk"]["rejected_tehsil_codes"]
        for item in rejected:
            self.assertTrue(item["code"])
            self.assertNotEqual(item["held_states"], [item["holder_state"]])


class CrosswalkRuleTest(BuiltTableTest):
    """`null` means unchanged — and only unchanged.

    A district can keep its 2011 code and its 2011 name and still not hold what it
    held in 2011: part of the 2011 district may have moved to a district created
    after 2011, or one of its tehsils may now be shared. Those rows used to carry no
    rule at all, so a reader could not tell an unchanged district from a reconstructed
    one whose population no longer matches the Census's published figure.
    """

    def crosswalk_rows(self):
        return {row["current_code"]: row for row in self.doc["crosswalk"]["rows"]}

    def test_a_null_rule_means_an_unchanged_district(self):
        cw = self.crosswalk_rows()
        for row in self.rows:
            if row["crosswalk"] is not None:
                continue
            sources = cw[row["district_code"]]["sources_2011"]
            self.assertEqual(len(sources), 1,
                             f"{row['district_code']} {row['name']} has no rule but {len(sources)} 2011 sources")
            self.assertEqual(row["population"], row["population_2011"],
                             f"{row['district_code']} {row['name']} has no rule but its population differs from "
                             f"the Census's published figure")

    def test_a_district_that_is_not_unchanged_says_so(self):
        cw = self.crosswalk_rows()
        for row in self.rows:
            sources = cw[row["district_code"]]["sources_2011"]
            reconstructed = len(sources) > 1 or (row["population_2011"] is not None
                                                 and row["population"] != row["population_2011"])
            if not reconstructed:
                continue
            self.assertIsNotNone(row["crosswalk"],
                                 f"{row['district_code']} {row['name']} must say how it was reconciled")

    def test_the_rule_is_published_the_same_way_in_both_places(self):
        cw = self.crosswalk_rows()
        for row in self.rows:
            self.assertEqual(row["crosswalk"], cw[row["district_code"]]["rule"],
                             f"{row['district_code']} {row['name']}")


class RuleTest(unittest.TestCase):
    def test_spherical_area_handles_a_one_degree_equatorial_square(self):
        area = spherical_area_km2([[(0, 0), (1, 0), (1, 1), (0, 1)]])
        self.assertAlmostEqual(area, 12364, delta=100)

    def test_reconciliation_tolerance_is_exact_people(self):
        self.assertEqual(CROSSWALK_TOLERANCE, 0)


if __name__ == "__main__":
    unittest.main()
