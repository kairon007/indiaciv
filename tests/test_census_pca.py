"""The 2011 Primary Census Abstract: one row per district, keyed by the Census code.

The workbook is a spreadsheet, so the reading is tested against a small synthetic
workbook built here — no network and no cached download needed. The real workbook's
own numbers are checked too, when it has been fetched
(`uv run python -m pipeline fetch census_pca`).
"""

import contextlib
import io
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock
from xml.sax.saxutils import escape

from pipeline.core.paths import RAW
from pipeline.core.shapefile import read_dbf
from pipeline.sources import BY_ID
from pipeline.sources.census_pca import (
    DISTRICT_COUNT,
    FILE,
    URLS,
    VINTAGE,
    CensusPca,
    build_districts,
    check_populations,
    population_total,
    read_records,
)

# The fields the source reads, in the workbook's own order.
FIELDS = [
    "State", "District", "Level", "Name", "TRU", "No_HH", "TOT_P", "TOT_M", "TOT_F",
    "P_06", "P_LIT", "TOT_WORK_P", "MAINWORK_P", "MAIN_CL_P", "MAIN_AL_P", "MAIN_HH_P",
    "MAIN_OT_P", "MARGWORK_P", "MARG_CL_P", "MARG_AL_P", "MARG_HH_P", "MARG_OT_P", "NON_WORK_P",
]

STATES = ("01", "09", "27")


def _column(index: int) -> str:
    """The spreadsheet column letter for the nth column (0-based)."""
    out = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        out = chr(65 + rest) + out
    return out


def write_workbook(path: Path, rows: list[dict]) -> None:
    """A minimal OOXML workbook: one sheet, every cell an inline string.

    Enough for the project's stdlib reader — a workbook part, its relationships and
    the sheet — and it lets a test make the data wrong in one particular way.
    """
    body = []
    for number, row in enumerate(rows, start=1):
        cells = "".join(
            f'<c r="{_column(i)}{number}" t="inlineStr"><is><t>{escape(str(row[name]))}</t></is></c>'
            for i, name in enumerate(FIELDS) if row.get(name) is not None
        )
        body.append(f'<row r="{number}">{cells}</row>')
    sheet = ('<?xml version="1.0" encoding="UTF-8"?>'
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             f'<sheetData>{"".join(body)}</sheetData></worksheet>')
    workbook = ('<?xml version="1.0" encoding="UTF-8"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                '<sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", rels)
        z.writestr("xl/worksheets/sheet1.xml", sheet)


def _figures(state: str, code: str, name: str, pop: int) -> dict:
    """A unit's figures, built so the derived rates have values worth asserting."""
    male = pop // 2
    female = pop - male
    children = pop // 10
    literate = (pop - children) * 3 // 4
    workers = pop // 4
    main = workers - workers // 4
    marginal = workers // 4
    return {
        "State": state, "District": code, "Level": "DISTRICT", "Name": name,
        "No_HH": pop // 5, "TOT_P": pop, "TOT_M": male, "TOT_F": female,
        "P_06": children, "P_LIT": literate,
        "TOT_WORK_P": workers, "MAINWORK_P": main,
        "MAIN_CL_P": main // 2, "MAIN_AL_P": main // 4, "MAIN_HH_P": main // 8,
        "MAIN_OT_P": main - main // 2 - main // 4 - main // 8,
        "MARGWORK_P": marginal, "MARG_CL_P": marginal // 2, "MARG_AL_P": marginal // 4,
        "MARG_HH_P": marginal // 8, "MARG_OT_P": marginal - marginal // 2 - marginal // 4 - marginal // 8,
        "NON_WORK_P": pop - workers,
    }


def district_rows(count: int = DISTRICT_COUNT) -> list[dict]:
    """The rows of `count` districts: each one three times, total, rural and urban."""
    rows = []
    for i in range(1, count + 1):
        # A population of 1,040 keeps the rates exact: a quarter of it is workers,
        # a tenth are children and three quarters of the rest can read and write.
        total = _figures(STATES[(i - 1) % len(STATES)], f"{i:03d}", f"District {i}", 1000 + i * 40)
        for tru, share in (("Total", 1), ("Rural", 2), ("Urban", 3)):
            row = dict(total, TRU=tru)
            if tru != "Total":
                for field in ("No_HH", "TOT_P", "TOT_M", "TOT_F", "P_06", "P_LIT", "TOT_WORK_P",
                              "MAINWORK_P", "MAIN_CL_P", "MAIN_AL_P", "MAIN_HH_P", "MAIN_OT_P",
                              "MARGWORK_P", "MARG_CL_P", "MARG_AL_P", "MARG_HH_P", "MARG_OT_P",
                              "NON_WORK_P"):
                    row[field] = int(int(total[field]) / share)
            rows.append(row)
    return rows


def workbook_rows(districts: list[dict] | None = None) -> list[dict]:
    """A whole workbook's rows: the header, India, the states, and the districts."""
    districts = district_rows() if districts is None else districts
    totals = [d for d in districts if d["TRU"] == "Total"]
    header = {name: name for name in FIELDS}
    states = []
    for state in sorted({d["State"] for d in totals}):
        members = [d for d in totals if d["State"] == state]
        row = _figures(state, "000", f"State {state}", sum(d["TOT_P"] for d in members))
        row.update(Level="STATE", TRU="Total")
        states.append(row)
    india = _figures("00", "000", "India", sum(d["TOT_P"] for d in totals))
    india.update(Level="India", TRU="Total")
    return [header, india] + states + districts


class SyntheticWorkbook(unittest.TestCase):
    """The reading, against a workbook built in the test."""

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "pca.xlsx"
        self.rows = workbook_rows()
        write_workbook(self.path, self.rows)
        self.records = read_records(self.path)

    def test_the_header_row_is_not_a_record(self):
        # India, three states and 640 districts, each with its rural and urban rows.
        self.assertEqual(len(self.records), 1 + 3 + DISTRICT_COUNT * 3)

    def test_only_the_total_rows_become_districts(self):
        districts = build_districts(self.records)
        self.assertEqual(len(districts), DISTRICT_COUNT)
        self.assertEqual(districts[0]["name"], "District 1")

    def test_the_key_is_the_national_census_district_code(self):
        districts = build_districts(self.records)
        self.assertEqual([d["code"] for d in districts[:3]], ["001", "002", "003"])
        self.assertEqual(districts[-1]["code"], "640")
        self.assertEqual(districts[0]["state_code"], "01")

    def test_the_figures_are_the_workbook_s_own(self):
        first = build_districts(self.records)[0]
        self.assertEqual(first["population"], 1040)
        self.assertEqual(first["households"], 208)
        self.assertEqual(first["population_workers"], 260)
        self.assertEqual(first["population_main_workers"], 195)
        self.assertEqual(first["population_marginal_workers"], 65)
        self.assertEqual(first["population_non_workers"], 780)

    def test_the_worker_categories_add_up_to_the_workers(self):
        for district in build_districts(self.records):
            main = (district["population_cultivators"] + district["population_agricultural_labourers"]
                    + district["population_household_workers"] + district["population_other_workers"])
            self.assertEqual(main, district["population_main_workers"], district["code"])
            marginal = (district["population_marginal_cultivators"]
                        + district["population_marginal_agricultural_labourers"]
                        + district["population_marginal_household_workers"]
                        + district["population_marginal_other_workers"])
            self.assertEqual(marginal, district["population_marginal_workers"], district["code"])

    def test_the_rates_are_the_census_s_own(self):
        # The effective literacy rate: literates aged 7 and above over the population
        # aged 7 and above. The sex ratio: females per 1,000 males.
        district = build_districts(self.records)[0]
        self.assertEqual(district["literacy_rate"], 75.0)
        self.assertEqual(district["sex_ratio"], 1000)

    def test_the_area_is_null_not_zero(self):
        # The Primary Census Abstract counts people; it does not measure ground.
        for district in build_districts(self.records):
            self.assertIsNone(district["area_km2"], district["code"])

    def test_every_row_carries_its_vintage(self):
        for district in build_districts(self.records):
            self.assertEqual(district["vintage"], VINTAGE)

    def test_a_missing_cell_is_missing_not_zero(self):
        rows = workbook_rows()
        for row in rows:
            if row["District"] == "007" and row["TRU"] == "Total":
                del row["TOT_P"]
                del row["P_LIT"]
        write_workbook(self.path, rows)
        district = {d["code"]: d for d in build_districts(read_records(self.path))}["007"]
        self.assertIsNone(district["population"])
        self.assertIsNone(district["literacy_rate"])
        self.assertIsNotNone(district["households"])


class LoudFailureTest(unittest.TestCase):
    """A partial census must fail the build, not the map."""

    def _records(self, rows):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "pca.xlsx"
        write_workbook(path, rows)
        return read_records(path)

    def test_fewer_than_640_districts_fails(self):
        records = self._records(workbook_rows(district_rows(639)))
        with self.assertRaises(RuntimeError) as cm:
            build_districts(records)
        self.assertIn("639", str(cm.exception))

    def test_a_code_outside_001_640_fails(self):
        rows = workbook_rows()
        for row in rows:
            if row["District"] == "500" and row["TRU"] == "Total":
                row["District"] = "900"
        with self.assertRaises(RuntimeError) as cm:
            build_districts(self._records(rows))
        self.assertIn("900", str(cm.exception))

    def test_a_repeated_code_fails(self):
        rows = workbook_rows()
        for row in rows:
            if row["District"] == "500" and row["TRU"] == "Total":
                row["District"] = "499"
        with self.assertRaises(RuntimeError) as cm:
            build_districts(self._records(rows))
        self.assertIn("499", str(cm.exception))


class PopulationCheckTest(unittest.TestCase):
    """The districts are checked against the workbook's own totals."""

    def _records(self, rows):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "pca.xlsx"
        write_workbook(path, rows)
        return read_records(path)

    def test_the_districts_add_up_to_the_national_row(self):
        records = self._records(workbook_rows())
        districts = build_districts(records)
        self.assertEqual(check_populations(districts, records), 0)

    def test_a_difference_from_the_national_total_is_reported(self):
        rows = workbook_rows()
        for row in rows:
            if row["Level"] == "India":
                row["TOT_P"] = str(int(row["TOT_P"]) - 7)
        records = self._records(rows)
        districts = build_districts(records)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            difference = check_populations(districts, records)
        # The districts hold seven people more than the workbook's India row says.
        self.assertEqual(difference, 7)
        self.assertIn("+7", buf.getvalue())

    def test_a_state_that_does_not_add_up_is_reported(self):
        rows = workbook_rows()
        for row in rows:
            if row["Level"] == "STATE" and row["State"] == "09":
                row["TOT_P"] = str(int(row["TOT_P"]) - 3)
        records = self._records(rows)
        districts = build_districts(records)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            check_populations(districts, records)
        self.assertIn("09", buf.getvalue())

    def test_the_population_total_leaves_out_what_is_missing(self):
        districts = [{"population": 10}, {"population": None}, {"population": 5}]
        self.assertEqual(population_total(districts), 15)


class SourceTest(unittest.TestCase):
    """The source itself: how it is registered and how it fetches."""

    def test_the_source_is_registered(self):
        self.assertIn("census_pca", BY_ID)
        self.assertEqual(BY_ID["census_pca"].id, "census_pca")

    def test_the_publisher_is_the_census_of_india_not_the_mirror(self):
        publisher = BY_ID["census_pca"].info.publisher
        self.assertIn("Census of India", publisher)
        self.assertNotIn("github", publisher.lower())

    def test_the_source_info_is_complete(self):
        info = BY_ID["census_pca"].info
        for field in ("title", "publisher", "homepage", "license", "description"):
            self.assertTrue(getattr(info, field).strip(), field)
        self.assertTrue(info.used_for)

    def test_the_official_catalogue_comes_first(self):
        self.assertGreaterEqual(len(URLS), 2)
        self.assertIn("censusindia.gov.in", URLS[0])
        self.assertNotIn("www.censusindia.gov.in", URLS[0])

    def test_the_fetch_falls_back_to_the_next_candidate(self):
        with mock.patch("pipeline.sources.census_pca.download_checked") as dl:
            dl.side_effect = [None, Path("/tmp/pca.xlsx")]
            CensusPca().fetch()
        self.assertEqual([c.args[1] for c in dl.call_args_list], list(URLS))
        # A dead candidate must not fail the fetch, so the errors are skipped.
        for call in dl.call_args_list:
            self.assertTrue(call.kwargs["skip_errors"], call)

    def test_the_fetch_fails_loudly_when_no_candidate_answers(self):
        with mock.patch("pipeline.sources.census_pca.download_checked") as dl:
            dl.side_effect = [None] * len(URLS)
            with self.assertRaises(RuntimeError):
                CensusPca().fetch()


class RealWorkbookTest(unittest.TestCase):
    """The real workbook, when it has been fetched."""

    @classmethod
    def setUpClass(cls):
        cls.path = RAW / "census_pca" / FILE
        if not cls.path.exists():
            raise unittest.SkipTest("the census workbook is not fetched yet")
        cls.records = read_records(cls.path)
        cls.districts = build_districts(cls.records)
        cls.by_code = {d["code"]: d for d in cls.districts}

    def test_the_workbook_holds_the_640_districts_of_2011(self):
        self.assertEqual(len(self.districts), DISTRICT_COUNT)
        self.assertEqual(sorted(self.by_code), [f"{i:03d}" for i in range(1, 641)])

    def test_the_districts_add_up_to_the_workbook_s_national_row(self):
        self.assertEqual(check_populations(self.districts, self.records), 0)

    def test_three_districts_match_the_workbook_cell_for_cell(self):
        # Kupwara (Jammu & Kashmir), Agra (Uttar Pradesh) and Chennai (Tamil Nadu).
        pins = {
            "001": {"name": "Kupwara", "state_code": "01", "population": 870354, "households": 113929,
                    "population_workers": 229064, "population_main_workers": 123837,
                    "population_cultivators": 14585, "population_agricultural_labourers": 9834,
                    "population_household_workers": 2571, "population_other_workers": 96847,
                    "population_marginal_workers": 105227, "population_non_workers": 641290,
                    "literacy_rate": 64.51, "sex_ratio": 835},
            "146": {"name": "Agra", "state_code": "09", "population": 4418797, "households": 710566,
                    "population_workers": 1389844, "population_main_workers": 1050562,
                    "population_cultivators": 248151, "population_agricultural_labourers": 136468,
                    "population_household_workers": 65866, "population_other_workers": 600077,
                    "population_marginal_workers": 339282, "population_non_workers": 3028953,
                    "literacy_rate": 71.58, "sex_ratio": 868},
            "603": {"name": "Chennai", "state_code": "33", "population": 4646732, "households": 1154982,
                    "population_workers": 1817297, "population_main_workers": 1619554,
                    "population_cultivators": 10210, "population_agricultural_labourers": 10251,
                    "population_household_workers": 29143, "population_other_workers": 1569950,
                    "population_marginal_workers": 197743, "population_non_workers": 2829435,
                    "literacy_rate": 90.18, "sex_ratio": 989},
        }
        self.assertEqual(sorted(pins), ["001", "146", "603"])
        for code, expected in pins.items():
            district = self.by_code[code]
            for field, value in expected.items():
                self.assertEqual(district[field], value, f"{code}: {field}")


class MapLayerTest(unittest.TestCase):
    """The key is the one Plan 1's district layer already uses.

    The 2011 polygons are keyed by `censuscode`, the national running number. If this
    source's key were anything else, the two would have to be joined by name — and
    twenty of the districts are spelled differently in the two files ("Mahrajganj" and
    "Maharajganj"), so a name join would be a trap.
    """

    @classmethod
    def setUpClass(cls):
        dbf = RAW / "india_districts" / "2011_Dist.dbf"
        if not dbf.exists():
            raise unittest.SkipTest("the district layer is not fetched yet")
        _, rows = read_dbf(dbf)
        cls.layer = {int(r["censuscode"]): r for r in rows if r.get("DISTRICT")}
        cls.districts = build_districts(read_records(RAW / "census_pca" / FILE))

    def test_every_district_has_the_same_code_and_state_in_the_layer(self):
        for district in self.districts:
            layer = self.layer.get(int(district["code"]))
            self.assertIsNotNone(layer, f"{district['code']}: no district in the layer")
            self.assertEqual(f"{int(layer['ST_CEN_CD']):02d}", district["state_code"], district["code"])

    def test_the_layer_holds_no_other_district(self):
        # The layer's 641st row is the census's "Data Not Available" placeholder, which
        # is not a district and carries no census code of its own.
        codes = {int(d["code"]) for d in self.districts}
        self.assertEqual(sorted(set(self.layer) - codes), [0])


if __name__ == "__main__":
    unittest.main()
