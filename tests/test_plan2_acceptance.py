"""Plan 2's acceptance: the gate is green, the cross-checks are real, and the docs match the data.

This file pins the three things "India in numbers" is accepted on:

* the gate (`uv run python -m pipeline check`) reports **0 FAILs** against the data this
  build ships, and it carries the eight cross-checks of the design's §15.2;
* those cross-checks **fail** when the data is broken — a check that cannot fail is
  not a check, so each one is run against a deliberately damaged copy of `web/data/`;
* the README and the data contract quote the numbers the files actually hold, and
  the Almanac states the gaps the build has.

The numbers in the docs are re-derived here from `web/data/` rather than remembered,
so a data change that the docs have not caught up with fails this test.
"""

import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path

from pipeline import check as gate
from pipeline.build import crosschecks

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"
INTERIM = ROOT / "data" / "interim"
README = ROOT / "README.md"
CONTRACT = ROOT / "docs" / "DATA_CONTRACTS.md"
ALMANAC = ROOT / "web" / "js" / "ui" / "pedia.js"


def read(name):
    """A shipped data file."""
    return json.loads((WEB_DATA / name).read_text())


def rows(doc):
    """A column-oriented file as a list of dicts."""
    columns = doc.get("columns") or []
    return [dict(zip(columns, r)) for r in doc.get("rows") or [] if isinstance(r, list)]


class GateIsGreenTest(unittest.TestCase):
    """The gate is the acceptance: it must pass on what this build ships."""

    def test_the_gate_reports_no_failures(self):
        report = gate.run(WEB_DATA, INTERIM, quiet=True)
        fails = [m for lv, m in report.lines if lv == "FAIL"]
        self.assertEqual(fails, [], f"the gate must report 0 FAILs, got {len(fails)}: {fails[:5]}")

    def test_the_gate_runs_the_cross_checks(self):
        names = [name for name, _ in gate.builder_checks()]
        self.assertIn("crosschecks", names, "the cross-checks must be a builder check, not an edit of check.py")

    def test_the_cross_check_lines_are_in_the_gate(self):
        """The eight cross-checks of §15.2 each have to be a line of their own."""
        report = gate.run(WEB_DATA, INTERIM, quiet=True)
        text = " ".join(m for _, m in report.lines if m.startswith("crosschecks:"))
        for what in ("1.21 billion", "states' own totals", "domestic product sums",
                     "Class-I urban entities", "Census's", "finite number", "written as 0"):
            self.assertIn(what, text, f"the gate must carry a line about {what!r}")

    def test_the_cross_checks_pass_on_the_shipped_data(self):
        lines = crosschecks.check(WEB_DATA)
        self.assertTrue(lines)
        self.assertEqual([m for lv, m in lines if lv == "FAIL"], [])


class CrossCheckFailsOnBrokenDataTest(unittest.TestCase):
    """A check that cannot fail is not a check: each one is run against broken data."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="indiaciv-crosscheck-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        for name in ("world.json", "districts.json", "states.json", "nation.json",
                     "cities.json", "lenses.json"):
            shutil.copy(WEB_DATA / name, self.dir / name)

    def write(self, name, doc):
        (self.dir / name).write_text(json.dumps(doc))

    def fails(self):
        return [m for lv, m in crosschecks.check(self.dir) if lv == "FAIL"]

    def test_a_state_that_loses_people_fails(self):
        states = read("states.json")
        states[0]["population"] += 10
        self.write("states.json", states)
        self.assertTrue(self.fails(), "a state whose population is off must fail the reconciliation")

    def test_a_city_that_goes_missing_fails(self):
        """The nine the OSM extract cannot place are accounted for; one more is a hole."""
        cities = read("cities.json")
        self.write("cities.json", cities[:-1])
        self.assertTrue(self.fails(), "a city that is not in the Census's table must fail the urban total")

    def test_a_lens_value_that_is_not_a_number_fails(self):
        lenses = read("lenses.json")
        lenses["lenses"][0]["values"][0] = float("nan")
        self.write("lenses.json", lenses)
        self.assertTrue(self.fails(), "a lens value that is not a finite number must fail")

    def test_a_zero_written_for_an_unknown_fails(self):
        districts = read("districts.json")
        doc = {"columns": districts["columns"], "rows": districts["rows"], "crosswalk": districts["crosswalk"]}
        first = doc["rows"][0]
        doc["rows"][0] = list(first)
        doc["rows"][0][doc["columns"].index("population_2011")] = 0
        self.write("districts.json", doc)
        self.assertTrue(self.fails(), "a 0 where the contract says null must fail")

    def test_a_district_the_map_names_that_is_not_in_todays_districts_fails(self):
        districts = read("districts.json")
        districts["crosswalk"]["reverse"] = {}
        self.write("districts.json", districts)
        self.assertTrue(self.fails(), "a district that resolves to nothing must fail")

    def test_a_missing_file_is_a_note_and_not_a_fail(self):
        (self.dir / "states.json").unlink()
        lines = crosschecks.check(self.dir)
        self.assertEqual([m for lv, m in lines if lv == "FAIL"], [])
        self.assertTrue(any(lv == "NOTE" for lv, _ in lines))


class CrossCheckGuardTest(unittest.TestCase):
    """The eight checks key on the data's content, not on the grid's geometry.

    The guard used to be the grid itself, so a change to the hex grid switched all eight
    cross-checks off and the gate still exited 0. It now keys on the data's own content
    markers, and a build that has lost them fails loudly instead of going quiet.
    """

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="indiaciv-crosscheck-guard-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        for name in ("world.json", "districts.json", "states.json", "nation.json",
                     "cities.json", "lenses.json"):
            shutil.copy(WEB_DATA / name, self.dir / name)

    def write(self, name, doc):
        (self.dir / name).write_text(json.dumps(doc))

    def test_a_changed_grid_does_not_switch_the_checks_off(self):
        """Plan 3 contemplates a 20 km grid; the checks must still run against it."""
        world = read("world.json")
        world["grid"]["radius"] = 26.0
        self.write("world.json", world)
        lines = crosschecks.check(self.dir)
        self.assertFalse([m for lv, m in lines if lv == "NOTE" and "skipped" in m],
                         "a changed grid must not skip the cross-checks")
        self.assertTrue([m for lv, m in lines if lv == "FAIL" and "km² of land" in m],
                        "a grid whose hexes no longer measure the Census's areas must fail the area check")
        self.assertGreater(len(lines), 5, "the eight checks must still run against a changed grid")

    def test_this_builds_grid_without_its_data_fails_loudly(self):
        """The data is broken but the grid is this build's: that is a FAIL, not a NOTE."""
        nation = read("nation.json")
        nation["nation"]["population"] = None
        self.write("nation.json", nation)
        lines = crosschecks.check(self.dir)
        fails = [m for lv, m in lines if lv == "FAIL"]
        self.assertTrue(fails, "a build that lost the census's national total must fail, not go quiet")
        self.assertTrue(any("cannot run" in m for m in fails), fails)

    def test_another_datasets_grid_and_data_are_a_note(self):
        """Somebody else's data: the checks do not apply to it, so they say so and stop."""
        world = read("world.json")
        world["grid"] = {"radius": 25.0, "cols": 3, "rows": 2}
        world["districts"] = []
        self.write("world.json", world)
        nation = read("nation.json")
        nation["nation"]["population"] = 1000
        self.write("nation.json", nation)
        lines = crosschecks.check(self.dir)
        self.assertEqual([m for lv, m in lines if lv == "FAIL"], [])
        self.assertTrue([m for lv, m in lines if lv == "NOTE" and "skipped" in m], lines)

    def test_a_new_grid_with_broken_data_fails_loudly(self):
        """Plan 3's 20 km grid is not this build's grid, but the data is still this build's."""
        world = read("world.json")
        world["grid"] = {"radius": 20.0, "cols": 90, "rows": 120}
        self.write("world.json", world)
        nation = read("nation.json")
        nation["nation"]["population"] = None
        self.write("nation.json", nation)
        fails = [m for lv, m in crosschecks.check(self.dir) if lv == "FAIL"]
        self.assertTrue(fails, "a build that lost the census's national total must fail, not go quiet")
        self.assertTrue(any("this build's data with something missing" in m for m in fails), fails)


class CrossCheckLabelsTest(unittest.TestCase):
    """A line has to say what it is: two of the eight are not independent comparisons."""

    def line(self, needle):
        text = " ".join(m for lv, m in crosschecks.check(WEB_DATA) if needle in m)
        self.assertTrue(text, f"the gate must carry a line about {needle!r}")
        return text

    def test_the_gsdp_line_says_it_is_the_states_own_sum(self):
        text = self.line("domestic product")
        self.assertIn("no independent national total", text)
        self.assertIn("is what the", text)

    def test_the_area_line_says_the_tolerance_is_a_national_aggregate(self):
        text = self.line("km² of land")
        self.assertIn("the tolerance is on the national total, not on each district", text)

    def test_the_gsdp_line_can_still_fail(self):
        """It is a consistency check between two of this build's own files, and it can fail."""
        with tempfile.TemporaryDirectory() as tmp:
            wd = Path(tmp)
            for name in ("world.json", "districts.json", "states.json", "nation.json",
                         "cities.json", "lenses.json"):
                shutil.copy(WEB_DATA / name, wd / name)
            states = read("states.json")
            biggest = max(states, key=lambda s: s.get("gsdp") or 0)
            biggest["gsdp"] = biggest["gsdp"] * 1.2
            (wd / "states.json").write_text(json.dumps(states))
            fails = [m for lv, m in crosschecks.check(wd) if lv == "FAIL"]
            self.assertTrue(any("domestic product" in m for m in fails), fails)


class DistrictsGateTest(unittest.TestCase):
    """The districts gate is bidirectional: every map district resolves, and every row is reachable."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="indiaciv-districts-gate-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        for name in ("world.json", "districts.json", "states.json", "nation.json",
                     "cities.json", "lenses.json", "sources.json"):
            shutil.copy(WEB_DATA / name, self.dir / name)

    def fails(self):
        report = gate.run(self.dir, INTERIM, quiet=True)
        return [m for lv, m in report.lines if lv == "FAIL"]

    def test_the_shipped_districts_all_pass(self):
        self.assertEqual(self.fails(), [])

    def test_a_district_the_crosswalk_never_reaches_fails(self):
        """A well-formed orphan row — a valid code, a valid state, a null population — is a hole."""
        districts = read("districts.json")
        row = list(districts["rows"][0])
        row[districts["columns"].index("district_code")] = "0999"
        row[districts["columns"].index("name")] = "An Orphan"
        row[districts["columns"].index("population")] = None
        row[districts["columns"].index("population_2011")] = None
        row[districts["columns"].index("crosswalk")] = None
        districts["rows"].append(row)
        (self.dir / "districts.json").write_text(json.dumps(districts))
        fails = self.fails()
        self.assertTrue(any("reachable" in m for m in fails),
                        f"an orphan district must fail the gate, got {fails}")

    def test_a_district_with_no_2011_ancestor_is_not_an_orphan(self):
        """Mirpur and Muzaffarabad have no 2011 district behind them, and say so."""
        districts = read("districts.json")
        codes = {r[districts["columns"].index("district_code")] for r in districts["rows"]}
        rows = {r["current_code"]: r for r in districts["crosswalk"]["rows"]}
        without = [c for c in codes if not rows.get(c, {}).get("sources_2011")]
        self.assertTrue(without, "this build publishes districts with no 2011 ancestor")
        self.assertEqual(self.fails(), [])


class DocumentationClaimsTest(unittest.TestCase):
    """The README and the contract name what the build actually publishes."""

    def setUp(self):
        self.readme = " ".join(README.read_text().split())
        self.contract = " ".join(CONTRACT.read_text().split())

    def placed(self):
        """The districts the grid cannot resolve, as the build publishes them."""
        interim = INTERIM / "_world.json"
        if not interim.exists():
            self.skipTest("the _world interim is not built")
        data = json.loads(interim.read_text()).get("data") or {}
        return data.get("placed_districts") or []

    def test_the_docs_name_every_placed_district(self):
        placed = self.placed()
        self.assertEqual(len(placed), 14, "this build places fourteen districts")
        for row in placed:
            name = row["name"]
            self.assertIn(name, self.readme, f"the README must name the placed district {name!r}")
            self.assertIn(name, self.contract, f"the contract must name the placed district {name!r}")

    def test_the_docs_name_delhis_four_and_not_its_three(self):
        self.assertIn("Delhi's four", self.readme)
        self.assertIn("Delhi's four", self.contract)
        self.assertNotIn("Delhi's three", self.readme)
        self.assertNotIn("Delhi's three", self.contract)

    def test_the_docs_name_the_placed_districts_that_were_missing(self):
        """Chennai and Sheohar are placed districts too; the lists used to leave them out."""
        for name in ("Chennai", "Sheohar"):
            self.assertIn(name, self.readme)
            self.assertIn(name, self.contract)

    def test_the_hex_less_districts_have_two_causes_and_the_docs_say_so(self):
        """52 own no hex: 48 because a neighbour wins the samples, 4 because a placement took the last hex."""
        world = read("world.json")
        owning = {world["district"][i] for i, o in enumerate(world["owner"])
                  if o >= 0 and world["district"][i] >= 0}
        hexless = [d for i, d in enumerate(world["districts"]) if i not in owning]
        self.assertEqual(len(hexless), 52)
        displaced = {row["displaced"] for row in self.placed()}
        by_placement = [d for d in hexless if d["district_code"] in displaced]
        by_sample = [d for d in hexless if d["district_code"] not in displaced]
        self.assertEqual(len(by_placement), 4, "a placement took the last hex of four districts")
        self.assertEqual(len(by_sample), 48, "a neighbouring district won the samples of 48 districts")
        for district in by_placement:
            self.assertIn(district["name"], self.readme,
                          f"the README must name {district['name']!r}: a placement took its last hex")
            self.assertIn(district["name"], self.contract,
                          f"the contract must name {district['name']!r}: a placement took its last hex")
        self.assertIn("placement", self.readme)
        self.assertIn("placement", self.contract)

    def test_the_docs_say_the_area_tolerance_is_a_national_aggregate(self):
        for text, what in ((self.readme, "README"), (self.contract, "contract")):
            self.assertIn("national total", text, f"the {what} must say the ±2 % is on the national total")
            self.assertIn("6.0 %", text, f"the {what} must give the per-district median deviation")

    def test_the_docs_say_the_national_output_is_the_states_own_sum(self):
        for text, what in ((self.readme, "README"), (self.contract, "contract")):
            self.assertIn("no independent", text, f"the {what} must say the national total is not corroborated")

    def test_the_docs_scope_the_identical_population_claim_to_the_map(self):
        """The two keys carry one number only on the map's 2011 districts."""
        for text, what in ((self.readme, "README"), (self.contract, "contract")):
            self.assertIn("277 of the 767 rows", text,
                          f"the {what} must say how many of today's districts carry two figures")
        readme = self.readme.replace("**", "")
        contract = self.contract.replace("**", "")
        self.assertIn("the map's 640 districts carry the same number", readme,
                      "the README must scope the identical claim to the map's districts")
        self.assertIn("carry the same number on purpose — in `world.json`", contract,
                      "the contract must scope the identical claim to world.json")


class ReadmeTest(unittest.TestCase):
    """The README's numbers are re-derived from web/data/, not remembered."""

    def setUp(self):
        self.text = README.read_text()

    def test_the_readme_quotes_the_numbers_the_data_holds(self):
        world = read("world.json")
        states = read("states.json")
        districts = read("districts.json")
        cities = read("cities.json")
        nation = read("nation.json")
        lenses = read("lenses.json")
        sources = read("sources.json")
        gsdp = sum(s["gsdp"] for s in states if s.get("gsdp") is not None)
        drawn = sum(c["population"] for c in cities)
        land = sum(1 for o in world["owner"] if o >= 0)
        owning = {world["district"][i] for i, o in enumerate(world["owner"]) if o >= 0}
        expected = [
            f"{nation['nation']['population']:,}",       # 1,210,854,977 people
            f"{len(states)} states and union territories",
            f"{len(rows(districts))} districts",         # today's districts
            f"{len(world['districts'])} Census-2011 districts",
            f"{len(cities)} cities",
            f"{drawn:,}",                                # the people in the cities this build draws
            "264,745,519",                              # the Census's own Class-I total
            "377,106,125",                              # the people the census counted as urban
            f"{gsdp:,.0f}",                              # rupees crore
            f"{len(lenses['lenses'])} lenses",
            f"{len(sources)} sources",
            f"{len(world['rivers'])} rivers",
            f"{land:,}",                                 # Indian land hexes
            f"{len(owning)}",                            # districts that own at least one hex
        ]
        for value in expected:
            self.assertIn(value, self.text, f"the README must quote {value!r}")

    def test_the_readme_says_what_the_build_does_not_have(self):
        lowered = self.text.lower()
        for what in ("2011 census", "no district gdp", "military advisor", "metro",
                     "sector mix", "growth"):
            self.assertTrue(what in lowered, f"the README must say what is missing: {what!r}")

    def test_the_readme_does_not_claim_the_old_city_count(self):
        self.assertNotIn("393 cities", self.text)


class ContractTest(unittest.TestCase):
    """The contract describes India's files, not the US shapes they were inherited with."""

    def setUp(self):
        self.text = CONTRACT.read_text()

    def test_the_contract_lists_the_files_this_build_ships(self):
        for name in ("world.json", "districts.json", "states.json", "nation.json",
                     "cities.json", "lenses.json", "sources.json"):
            self.assertIn(name, self.text, f"the contract must describe {name}")

    def test_the_contract_names_every_source_the_build_cites(self):
        for source in read("sources.json"):
            self.assertIn(source["id"], self.text,
                          f"the contract must name the source {source['id']!r} and its licence")

    def test_the_contract_describes_the_india_shapes(self):
        for what in ("placed_districts", "population_2011", "crosswalk", "area_km2",
                     "sector_mix", "gsdp", "Class-I", "rejected_tehsil_codes"):
            self.assertIn(what, self.text, f"the contract must describe {what!r}")

    def test_the_contract_states_the_gaps(self):
        for what in ("2011", "district GDP", "Military", "metro", "sector_mix", "growth",
                     "sdg_score", "poverty", "per_capita", "degrees", "veterans", "amenities", "income"):
            self.assertIn(what, self.text, f"the contract must state the gap: {what!r}")

    def test_the_map_carries_the_census_population_on_both_keys(self):
        """The contract says population and population_2011 are the same number on purpose."""
        districts = read("world.json")["districts"]
        self.assertEqual(len(districts), 640, "the map is cut on the 640 Census-2011 districts")
        for district in districts:
            self.assertEqual(district["population"], district["population_2011"],
                             "the map is cut on the 2011 boundaries, so both keys carry the census's figure")

    def test_todays_districts_carry_two_different_populations(self):
        """districts.json is today's districts, so the two keys differ there — by design."""
        districts = rows(read("districts.json"))
        self.assertEqual(len(districts), 767, "this build publishes today's 767 districts")
        differ = [d for d in districts
                  if d.get("population") != d.get("population_2011")]
        self.assertEqual(len(differ), 277,
                         "277 of today's districts carry a population that differs from the 2011 figure")
        both = [d for d in differ
                if d.get("population") is not None and d.get("population_2011") is not None]
        without = [d for d in differ if d.get("population_2011") is None]
        self.assertEqual(len(both), 206,
                         "206 differ because the two are measured on different units")
        self.assertEqual(len(without), 71,
                         "71 have no published 2011 figure to differ from")
        for district in differ:
            self.assertIsNotNone(district.get("crosswalk"),
                                 f"{district.get('name')} differs, so it must say which rule applies")


class AlmanacTest(unittest.TestCase):
    """The Almanac is where a reader learns what the build does not have."""

    def setUp(self):
        self.text = ALMANAC.read_text()

    def test_the_almanac_states_the_gaps(self):
        for what in ("2011 census", "district GDP", "Military advisor", "sector mix",
                     "growth", "Class-I"):
            self.assertIn(what, self.text, f"the Almanac must state: {what!r}")


if __name__ == "__main__":
    unittest.main()
