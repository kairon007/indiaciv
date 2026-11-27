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
        for district in read("world.json")["districts"]:
            self.assertEqual(district["population"], district["population_2011"],
                             "the map is cut on the 2011 boundaries, so both keys carry the census's figure")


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
