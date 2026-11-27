"""The browser's own pages speak about India.

`web/js/ui/` holds the top bar, the yield reports, the city and state panels and the Almanac;
`web/js/app/` holds the shell's help and search. The data behind them is India's, so the copy
must be India's: no US vocabulary may survive, the measures the US build carried and India does
not publish are gone, money is in rupees, and every figure names the publisher it came from.

"rent" is matched on word boundaries: the substring inside "current" is English, the word is not.
"""

import json
import re
import unittest

from pipeline.core.paths import WEB, WEB_DATA
from pipeline.sources import RETIRED, SOURCES

UI = WEB / "js" / "ui"
APP = WEB / "js" / "app"

# The files the browser's own pages live in. The extensions (web/js/ext/) are the City View and
# the advisors, which have their own gate.
OWNED = sorted(UI.glob("*.js")) + sorted(APP.glob("*.js")) + [WEB / "js" / "main.js"]

# The tokens that would betray a US build: its statistical agencies, its geography and its
# housing measures.
FORBIDDEN = [
    r"\bacs\b",
    r"\bBEA\b",
    r"\brent\b",
    r"\bhouse price\b",
    r"\bhome value\b",
    r"United States",
    r"U\.S\.",
]

# The measures the US build carried and India does not publish. The data files carry them as
# null; nothing in the browser may compute them.
DROPPED = ["median_rent", "home_value", "rent_burden", "median_income"]


def read(path):
    return path.read_text(encoding="utf-8")


def all_text():
    return "\n".join(read(p) for p in OWNED)


class IndiaCopyTest(unittest.TestCase):
    def test_no_us_token_survives(self):
        found = []
        for path in OWNED:
            text = read(path)
            for pattern in FORBIDDEN:
                for m in re.finditer(pattern, text, re.IGNORECASE):
                    line = text[: m.start()].count("\n") + 1
                    found.append(f"{path.relative_to(WEB)}:{line}: {m.group(0)!r}")
        self.assertEqual(found, [], "US tokens in the browser's own pages:\n" + "\n".join(found))

    def test_the_measures_india_does_not_publish_are_not_computed(self):
        text = all_text()
        for gone in DROPPED:
            self.assertNotIn(gone, text, f"{gone} is still computed in the browser")

    def test_money_is_in_rupees(self):
        text = all_text()
        self.assertIn("₹", text, "the browser shows no rupee")
        self.assertNotIn("money(", text, "the browser still formats money in dollars")
        self.assertNotIn("dollars", text, "the browser still says dollars")

    def test_the_lenses_the_build_dropped_are_not_offered(self):
        # The Indian lens set has no median-rent and no house-price lens; a report may not point
        # at a lens that does not exist.
        text = read(UI / "yieldReport.js")
        for gone in ("income", "farmland"):
            self.assertNotRegex(text, rf'LENS_FOR\s*=\s*\{{[^}}]*"{gone}"', f"the {gone} lens is gone")


class CensusVintageTest(unittest.TestCase):
    """A 2011 population must never read as a current one."""

    def test_the_population_card_names_the_census_year(self):
        text = read(UI / "yieldReport.js")
        m = re.search(r'key: "population".*?description:\s*"([^"]*)"', text, re.S)
        self.assertIsNotNone(m, "the population card has no description")
        self.assertIn("2011", m.group(1), "the population does not name the census year")

    def test_the_panel_population_line_names_the_census_year(self):
        text = read(UI / "infoPanel.js")
        self.assertRegex(text, r"(?s)cp-pop.*?censusYear\} census",
                         "the panel's population line does not name the census year")

    def test_the_almanac_says_the_census_is_2011(self):
        self.assertIn("2011", read(UI / "pedia.js"))


class VintageTest(unittest.TestCase):
    """Every figure names the publisher it came from, and that publisher is one of India's."""

    def test_the_population_and_the_unemployment_carry_their_own_vintage(self):
        text = read(UI / "yieldReport.js")
        # The population is the Census of India's; the unemployment rate is the PLFS's. Neither
        # may borrow the other's vintage.
        pop = re.search(r'key: "population".*?source: (.+?), value:', text, re.S)
        self.assertIsNotNone(pop, "the population carries no vintage")
        self.assertIn("vintage", pop.group(1))
        un = re.search(r'key: "unemployment".*?source: (.+?), value:', text, re.S)
        self.assertIsNotNone(un, "the unemployment rate carries no vintage")
        self.assertIn("PLFS", un.group(1))

    def test_the_lens_vintage_comes_from_the_source_that_built_the_lens(self):
        # The US build's check looked for the American survey, which no Indian lens source carries,
        # so it suppressed the vintage of every lens. A lens now carries the vintage of the
        # publisher it was built from, looked up by the source's id.
        text = read(UI / "yieldReport.js")
        self.assertNotRegex(text, r"\bacs\b", "the lens vintage still looks for the US survey")
        self.assertIn("sourceVintage(sources, lens.source)", text)

    @unittest.skipUnless((WEB_DATA / "lenses.json").exists(), "lenses.json is not built yet")
    def test_every_lens_names_a_source_the_bibliography_cites(self):
        # The browser looks the lens's vintage up by that id, so a source the bibliography does
        # not cite is a lens whose vintage goes missing.
        lenses = json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))
        cited = {s["id"] for s in json.loads((WEB_DATA / "sources.json").read_text(encoding="utf-8"))}
        for lens in lenses.get("lenses", []):
            self.assertIn(lens.get("source"), cited, f"{lens.get('id')}: its source is not cited")

    def test_the_unemployment_vintage_names_a_live_source(self):
        text = read(UI / "yieldReport.js")
        m = re.search(r'SOURCE\s*=\s*"([a-z0-9_]+)"', text)
        self.assertIsNotNone(m, "the unemployment report names no source")
        self.assertIn(m.group(1), {s.id for s in SOURCES})
        self.assertNotIn(m.group(1), RETIRED)


class AlmanacTest(unittest.TestCase):
    """The Almanac describes India's measures, and keeps the notes that are still true."""

    def test_the_yields_page_explains_indias_measures(self):
        text = read(UI / "pedia.js")
        for measure in ("GSDP", "cultivators", "Literacy", "sector mix"):
            self.assertIn(measure, text, f"the Almanac does not explain {measure}")

    def test_the_almanac_keeps_the_notes_that_are_still_true(self):
        text = read(UI / "pedia.js")
        self.assertIn("district GDP", text, "the Almanac no longer says there is no district GDP")
        self.assertIn("Military advisor", text, "the Almanac no longer says the Military advisor is gone")
        self.assertIn("2011", text)

    def test_the_almanac_does_not_claim_the_build_lacks_what_it_has(self):
        text = read(UI / "pedia.js")
        for gone in ("no nation.json yet", "no states.json yet", "no lenses yet"):
            self.assertNotIn(gone, text, gone)


if __name__ == "__main__":
    unittest.main()
