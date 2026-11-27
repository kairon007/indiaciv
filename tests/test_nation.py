"""The nation file: India's people, its work, its money, and its NIC-2008 industries.

Three things are tested here, and none of them needs the network:

* the **PDF reader** — against a small synthetic PDF built here, whose font is
  subsetted the way MoSPI's and the Ministry of Education's reports are: the glyph
  codes are meaningless on their own and only the font's `ToUnicode` map says what
  they stand for;
* the **sources** — the PLFS tables (the NIC-2008 divisions, the share of workers in
  each, the unemployment rate) and the AISHE table of institutions per state, with
  the real reports checked too when they have been fetched;
* the **nation file** — its shape, the census year, the five yields and their units,
  the industries map, and the reconciliation of the national population with the
  states and with today's districts.

The gate's own rule about the units of a yield is tested too: India's units
(`inr`, `institutions`, `people`) have to pass `check_nation` beside the inherited
`workers` and `usd`.
"""

import json
import unittest
import zlib

from pipeline import check
from pipeline.build import nation
from pipeline.core.paths import RAW, WEB_DATA
from pipeline.sources import BY_ID
from pipeline.sources._pdf_text import Pdf
from pipeline.sources.aishe import _rows as aishe_rows
from pipeline.sources.plfs import (
    DIVISIONS,
    FILE as PLFS_FILE,
    JOBS_NOTE,
    JOBS_UNIT,
    URLS as PLFS_URLS,
    VINTAGE as PLFS_VINTAGE,
    division_names,
    division_shares,
    unemployment_rate,
)

NATION_POPULATION = 1210854977  # the Census of India's own national total for 2011


# ---------------------------------------------------------------- the PDF reader


def build_pdf(pages: list[bytes]) -> bytes:
    """A minimal PDF: the given content streams, one font with a ToUnicode map.

    The font is a simple one whose codes are 1, 2, 3 … and whose `ToUnicode` map
    says what each of them stands for — which is exactly what a subsetted font in a
    government report looks like to a text extractor.
    """
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog = add(b"")  # 1, filled in below
    pages_obj = add(b"")  # 2
    font = add(b"")  # 3
    tounicode = add(b"")  # 4
    page_ids = []
    for content in pages:
        page_ids.append(add(b""))
    contents = [add(b"") for _ in pages]

    objects[pages_obj - 1] = (
        b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % p for p in page_ids) +
        b"] /Count %d >>" % len(page_ids)
    )
    for i, page_id in enumerate(page_ids):
        objects[page_id - 1] = (
            b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 400 300] /Resources "
            b"<< /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>" % (pages_obj, font, contents[i])
        )
    for i, content in enumerate(pages):
        body = zlib.compress(content)
        objects[contents[i] - 1] = (
            b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(body) + body + b"\nendstream"
        )
    objects[font - 1] = (
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Fake /FirstChar 1 /LastChar 3 "
        b"/Widths [500 500 500] /Encoding /WinAnsiEncoding /ToUnicode %d 0 R >>" % tounicode
    )
    cmap = (
        b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
        b"1 begincodespacerange <00> <FF> endcodespacerange\n"
        b"3 beginbfchar <01> <0041> <02> <0042> <03> <0043> endbfchar\n"
        b"endcmap CMapName currentdict /CMap defineresource pop end end"
    )
    objects[tounicode - 1] = (
        b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream"
    )
    objects[catalog - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages_obj

    out = bytearray(b"%PDF-1.7\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    start = len(out)
    out += b"xref\n0 %d\n" % (len(objects) + 1)
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1, catalog, start)
    return bytes(out)


def text_pdf(lines: list[list[tuple[int, str]]]) -> bytes:
    """A content stream that writes each line's codes at the given x positions."""
    parts = [b"BT /F1 12 Tf"]
    for line in lines:
        for x, code in line:
            parts.append(b"1 0 0 1 %d 280 Tm <%02X> Tj" % (x, code))
    parts.append(b"ET")
    return b"\n".join(parts)


class PdfReaderTest(unittest.TestCase):
    """The reader, against a synthetic PDF built here."""

    def setUp(self):
        self.pdf = Pdf(build_pdf([text_pdf([[(20, 1), (60, 2), (100, 3)]])]))

    def test_the_codes_become_the_characters_the_font_says(self):
        lines = self.pdf.page_text(0)
        self.assertEqual(len(lines), 1)
        self.assertEqual("".join(text for _, text in lines[0]), "ABC")

    def test_the_positions_are_kept_so_a_table_s_columns_show(self):
        lines = self.pdf.page_text(0)
        self.assertEqual([x for x, _ in lines[0]], [20.0, 60.0, 100.0])

    def test_a_page_without_text_has_no_lines(self):
        pdf = Pdf(build_pdf([b""]))
        self.assertEqual(pdf.page_text(0), [])

    def test_the_pages_come_out_in_the_order_the_book_reads(self):
        pdf = Pdf(build_pdf([text_pdf([[(20, 1)]]), text_pdf([[(20, 2)]])]))
        self.assertEqual("".join(t for _, t in pdf.page_text(0)[0]), "A")
        self.assertEqual("".join(t for _, t in pdf.page_text(1)[0]), "B")


class AisheRowTest(unittest.TestCase):
    """The AISHE table: a row's name, and a name set around the row."""

    def test_a_row_is_read_with_its_numbers(self):
        lines = [[(44, "1"), (57, "Goa"), (163, "4"), (196, "4"), (230, "100%"),
                  (268, "66"), (302, "66"), (340, "100%"), (382, "18"), (415, "18"),
                  (450, "100%"), (489, "88"), (522, "88"), (560, "100%")]]
        rows = aishe_rows(lines)
        self.assertEqual(len(rows), 1)
        name, numbers = rows[0]
        self.assertEqual(name, "Goa")
        self.assertEqual(numbers[-3:], [88.0, 88.0, 100.0])

    def test_a_name_set_around_the_row_is_borrowed(self):
        lines = [
            [(42, "31"), (57, "Telangana"), (494, "2664")],
            [(57, "D & N Haveli and Daman")],
            [(42, "32"), (494, "20")],
            [(57, "& Diu")],
        ]
        rows = aishe_rows(lines)
        names = [name for name, _ in rows]
        self.assertIn("D & N Haveli and Daman & Diu", names)
        self.assertIn("Telangana", names)


class NationSourceTest(unittest.TestCase):
    """The two sources the nation file is built from."""

    def test_plfs_is_registered_and_names_its_publisher(self):
        self.assertIn("plfs", BY_ID)
        info = BY_ID["plfs"].info
        self.assertIn("MoSPI", info.publisher)
        self.assertIn("mospi.gov.in", info.homepage)
        for field in ("title", "publisher", "homepage", "license", "description"):
            self.assertTrue(getattr(info, field).strip(), field)
        self.assertTrue(info.used_for)

    def test_the_plfs_url_is_the_publisher_s_own(self):
        self.assertTrue(PLFS_URLS)
        for url in PLFS_URLS:
            self.assertIn("mospi.gov.in", url)

    def test_aishe_is_registered_and_names_its_publisher(self):
        self.assertIn("aishe", BY_ID)
        info = BY_ID["aishe"].info
        self.assertIn("Ministry of Education", info.publisher)
        self.assertIn("aishe.gov.in", info.homepage)
        for field in ("title", "publisher", "homepage", "license", "description"):
            self.assertTrue(getattr(info, field).strip(), field)

    def test_the_plfs_vintage_names_the_survey_year(self):
        self.assertEqual(PLFS_VINTAGE, "PLFS 2023-24")

    def test_the_jobs_note_says_what_the_numbers_are(self):
        self.assertIn("percentage distribution", JOBS_NOTE)
        self.assertIn("percent", JOBS_UNIT)


class RealPlfsTest(unittest.TestCase):
    """The real PLFS report, when it has been fetched."""

    @classmethod
    def setUpClass(cls):
        path = RAW / "plfs" / PLFS_FILE
        if not path.exists():
            raise unittest.SkipTest("the PLFS annual report is not fetched yet")
        cls.pdf = Pdf(path.read_bytes())

    def test_the_report_names_all_twenty_one_nic_divisions(self):
        names = division_names(self.pdf)
        self.assertEqual(list(names), list(DIVISIONS))
        self.assertEqual(names["A"], "Agriculture, forestry and fishing")
        self.assertEqual(names["U"], "Activities of extraterritorial organizations and bodies")

    def test_the_shares_add_up_to_a_hundred(self):
        shares = division_shares(self.pdf)
        self.assertEqual(len(shares), 21)
        total = sum(v for v in shares.values() if v is not None)
        self.assertAlmostEqual(total, 100, places=1)

    def test_a_division_without_a_sample_is_missing_not_zero(self):
        shares = division_shares(self.pdf)
        self.assertIsNone(shares["U"])
        self.assertIsNotNone(shares["A"])

    def test_the_unemployment_rate_is_the_reports_own(self):
        self.assertEqual(unemployment_rate(self.pdf), 0.032)


class RealAisheTest(unittest.TestCase):
    """The real AISHE report, when it has been fetched."""

    @classmethod
    def setUpClass(cls):
        path = RAW / "aishe" / "AISHE_2023-24_final_report.pdf"
        if not path.exists():
            raise unittest.SkipTest("the AISHE report is not fetched yet")
        from pipeline.sources.aishe import enrolment, institution_counts
        cls.pdf = Pdf(path.read_bytes())
        cls.responded, cls.registered, cls.national, cls.national_registered = institution_counts(cls.pdf)
        cls.enrolment = enrolment(cls.pdf)

    def test_every_state_and_union_territory_is_in_the_table(self):
        self.assertEqual(len(self.responded), 36)
        self.assertIn("Maharashtra", self.responded)
        self.assertIn("Uttar Pradesh", self.responded)

    def test_the_states_add_up_to_the_all_india_row(self):
        # The cross-check: the thirty-six rows are the country's own figure, split.
        self.assertEqual(sum(self.responded.values()), self.national)
        self.assertEqual(sum(self.registered.values()), self.national_registered)

    def test_no_state_reports_more_institutions_than_it_registered(self):
        for name, count in self.responded.items():
            self.assertLessEqual(count, self.registered[name], name)

    def test_the_country_s_own_count_is_the_number_of_institutions(self):
        self.assertEqual(self.national, 59533)
        self.assertEqual(self.national_registered, 64756)

    def test_the_enrolment_is_the_reports_own(self):
        self.assertEqual(self.enrolment, 45000000)


class NationBuilderTest(unittest.TestCase):
    """The builder's own arithmetic."""

    def test_the_census_totals_add_the_districts_up(self):
        districts = [
            {"population": 10, "population_workers": 4, "population_main_workers": 3,
             "population_cultivators": 1, "population_agricultural_labourers": 1,
             "population_household_workers": 0, "population_other_workers": 1,
             "population_marginal_workers": 1, "population_marginal_cultivators": 0,
             "population_marginal_agricultural_labourers": 0,
             "population_marginal_household_workers": 0, "population_marginal_other_workers": 1,
             "population_non_workers": 6},
            {"population": 20, "population_workers": 8, "population_main_workers": 6,
             "population_cultivators": 2, "population_agricultural_labourers": 2,
             "population_household_workers": 1, "population_other_workers": 1,
             "population_marginal_workers": 2, "population_marginal_cultivators": 1,
             "population_marginal_agricultural_labourers": 0,
             "population_marginal_household_workers": 0, "population_marginal_other_workers": 1,
             "population_non_workers": 12},
        ]
        totals = nation._census_totals(districts)
        self.assertEqual(totals["population"], 30)
        self.assertEqual(totals["population_main_workers"], 9)
        self.assertEqual(totals["population_cultivators"], 3)
        self.assertEqual(totals["population_other_workers"], 2)

    def test_a_missing_figure_does_not_become_a_zero(self):
        totals = nation._census_totals([{"population": 10}])
        self.assertEqual(totals["population"], 10)
        self.assertEqual(totals["population_cultivators"], 0)

    def test_with_no_growth_window_there_is_no_growth(self):
        growth, years = nation._growth([{"population": 10, "growth": None, "growth_years": None}])
        self.assertIsNone(growth)
        self.assertIsNone(years)

    def test_the_nation_follows_the_one_window_the_states_report(self):
        states = [
            {"population": 100, "growth": 0.1, "growth_years": [2001, 2011]},
            {"population": 300, "growth": 0.3, "growth_years": [2001, 2011]},
        ]
        growth, years = nation._growth(states)
        self.assertEqual(years, [2001, 2011])
        self.assertAlmostEqual(growth, 0.25, places=4)

    def test_the_five_yields_carry_indias_units(self):
        yields = nation.yields_definitions()
        self.assertEqual([y["key"] for y in yields],
                         ["food", "production", "gold", "science", "culture"])
        self.assertEqual([y["unit"] for y in yields],
                         ["workers", "workers", "inr", "institutions", "people"])
        for y in yields:
            self.assertTrue(y["description"].strip(), y["key"])
            self.assertTrue(y["icon"].strip(), y["key"])
            self.assertTrue(y["color"].startswith("#"), y["key"])


class NationFileTest(unittest.TestCase):
    """The nation file itself, when it has been built."""

    @classmethod
    def setUpClass(cls):
        path = WEB_DATA / "nation.json"
        if not path.exists():
            raise unittest.SkipTest("nation.json is not built yet")
        cls.doc = json.loads(path.read_text())

    def test_it_has_the_keys_the_contract_asks_for(self):
        for key in ("vintage", "year", "gdp_vintage", "nation", "yields", "industries"):
            self.assertIn(key, self.doc)

    def test_the_year_is_the_census_year_and_never_a_turn(self):
        self.assertEqual(self.doc["year"], 2011)
        self.assertIsInstance(self.doc["year"], int)

    def test_the_vintage_names_the_census(self):
        self.assertIn("2011 census", self.doc["vintage"])
        self.assertIn("Census of India", self.doc["vintage"])

    def test_the_five_yields_are_declared_with_their_units(self):
        yields = self.doc["yields"]
        self.assertEqual([y["key"] for y in yields],
                         ["food", "production", "gold", "science", "culture"])
        for y in yields:
            for key in ("key", "icon", "emoji", "label", "color", "unit", "description"):
                self.assertIn(key, y)
            self.assertTrue(y["description"].strip(), y["key"])

    def test_the_industries_are_the_nic_2008_divisions(self):
        industries = self.doc["industries"]
        self.assertEqual(len(industries), 21)
        self.assertEqual(sorted(industries), sorted(DIVISIONS))
        self.assertEqual(industries["A"], "Agriculture, forestry and fishing")

    def test_the_population_is_the_census_s_own_total(self):
        self.assertEqual(self.doc["nation"]["population"], NATION_POPULATION)

    def test_the_growth_window_is_the_one_the_states_report(self):
        states = json.loads((WEB_DATA / "states.json").read_text())
        windows = {tuple(s["growth_years"]) for s in states if s.get("growth_years")}
        self.assertEqual(len(windows) <= 1, True)
        if windows:
            self.assertEqual(tuple(self.doc["nation"]["growth_years"]), list(windows.pop()))
            self.assertIsNotNone(self.doc["nation"]["growth"])

    def test_it_passes_the_gate(self):
        report = check.Report(quiet=True)
        check.check_nation(report, self.doc)
        self.assertEqual([m for lv, m in report.lines if lv == "FAIL"], [])

    def test_the_population_reconciles_with_the_states_and_the_districts(self):
        states = json.loads((WEB_DATA / "states.json").read_text())
        self.assertEqual(sum(s["population"] or 0 for s in states), NATION_POPULATION)
        districts = json.loads((WEB_DATA / "districts.json").read_text())
        at = districts["columns"].index("population")
        self.assertEqual(sum(row[at] or 0 for row in districts["rows"]), NATION_POPULATION)


class NationGateTest(unittest.TestCase):
    """The gate's rule about the unit of a yield."""

    def _nation(self, unit: str) -> dict:
        return {
            "vintage": "2011 census · Census of India", "year": 2011, "gdp_vintage": None,
            "nation": {"population": NATION_POPULATION, "employed": 1, "yields": {"gold": 1},
                       "jobs": {},
                       "median_income": None, "median_rent": None, "home_value": None,
                       "unemployment": 0.032, "rent_burden": None, "gdp": None, "gdp_year": None,
                       "growth": None, "growth_years": None},
            "yields": [{"key": "gold", "icon": "y-gold", "emoji": "💰", "label": "Gold",
                        "color": "#f2c94c", "unit": unit, "description": "GDP."}],
            "industries": {},
        }

    def test_the_us_units_still_pass(self):
        for unit in ("workers", "usd"):
            report = check.Report(quiet=True)
            check.check_nation(report, self._nation(unit))
            self.assertEqual([m for lv, m in report.lines if lv == "FAIL"], [], unit)

    def test_indias_units_pass_too(self):
        for unit in ("inr", "institutions", "people"):
            report = check.Report(quiet=True)
            check.check_nation(report, self._nation(unit))
            self.assertEqual([m for lv, m in report.lines if lv == "FAIL"], [], unit)

    def test_a_unit_that_is_not_one_of_them_fails(self):
        report = check.Report(quiet=True)
        check.check_nation(report, self._nation("bananas"))
        self.assertTrue(any("unit" in m for lv, m in report.lines if lv == "FAIL"))


if __name__ == "__main__":
    unittest.main()
