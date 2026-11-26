"""The district crosswalk: how today's districts are reconciled to the 2011 map.

The rules are pure functions, so they are tested here with small hand-built
fixtures — no download and no cached data needed. The built table is checked
too, when it has been built (`uv run python -m pipeline build districts`).
"""

import json
import unittest

from pipeline.build.districts import (
    CROSSWALK_TOLERANCE,
    NATIONAL_POPULATION,
    _attribute,
    _mint_codes,
    names_close,
    names_match,
    normalise,
    spherical_area_km2,
)
from pipeline.core.paths import WEB_DATA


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


class RuleTest(unittest.TestCase):
    def test_spherical_area_handles_a_one_degree_equatorial_square(self):
        area = spherical_area_km2([[(0, 0), (1, 0), (1, 1), (0, 1)]])
        self.assertAlmostEqual(area, 12364, delta=100)

    def test_reconciliation_tolerance_is_exact_people(self):
        self.assertEqual(CROSSWALK_TOLERANCE, 0)


if __name__ == "__main__":
    unittest.main()
