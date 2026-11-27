"""States: MoSPI's state domestic product, the census workers behind the yields, and the
file the map reads.

The BIFF reader is tested against a tiny `.xls` built here — a compound file with a
workbook stream, written byte by byte — so no network and no cached download is needed.
The source and the builder are tested against the same kind of synthetic data.
"""

import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.build.india_yields import YIELD_KEYS, YIELDS
from pipeline.build.states import (
    JOBS,
    STATE_COUNT,
    attribute_counts,
    build_states,
    per_capita,
    state_owners,
    state_population,
)
from pipeline.sources._resource_util import biff_records, biff_rows
from pipeline.sources.mospi_gsdp import (
    STATE_NAMES,
    build_interim,
    common_year,
    parse_states,
    release_vintage,
)

# --- a tiny .xls, written here ------------------------------------------------------------------

SECTOR = 512
MINI = 64

# BIFF8 record ids the fixture uses.
BOF = 0x0809
BOUNDSHEET = 0x0085
SST = 0x00FC
LABELSST = 0x00FD
LABEL = 0x0204
NUMBER = 0x0203
RK = 0x027E
MULRK = 0x00BD
FORMULA = 0x0006
STRING = 0x0207
BOOLERR = 0x0205
DIMENSIONS = 0x0200
EOF = 0x000A

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
FATSECT = 0xFFFFFFFD
ENDOFCHAIN = 0xFFFFFFFE
NOSTREAM = 0xFFFFFFFF


def record(rid: int, body: bytes) -> bytes:
    """One BIFF record: its id, its length and its body."""
    return struct.pack("<HH", rid, len(body)) + body


def unicode_string(text: str) -> bytes:
    """A BIFF8 string: its character count, its flags and its characters."""
    try:
        return struct.pack("<HB", len(text), 0) + text.encode("latin-1")
    except UnicodeEncodeError:
        return struct.pack("<HB", len(text), 1) + text.encode("utf-16-le")


def write_cfb(path: Path, streams: dict[str, bytes], cutoff: int = 4096) -> None:
    """A minimal OLE2 compound file holding `streams`.

    A stream shorter than `cutoff` goes into the mini stream (the root entry's own stream,
    addressed through the mini FAT); a longer one gets sectors of its own.
    """
    sectors: list[bytes] = []
    mini_stream = bytearray()
    minifat: list[int] = []

    def alloc(payload: bytes) -> list[int]:
        ids = []
        for i in range(0, len(payload), SECTOR):
            ids.append(len(sectors))
            sectors.append(payload[i:i + SECTOR].ljust(SECTOR, b"\0"))
        return ids

    def alloc_mini(payload: bytes) -> list[int]:
        ids = []
        for i in range(0, len(payload), MINI):
            ids.append(len(mini_stream) // MINI)
            mini_stream.extend(payload[i:i + MINI].ljust(MINI, b"\0"))
            minifat.append(ENDOFCHAIN)
        for position, index in enumerate(ids):
            minifat[index] = ids[position + 1] if position + 1 < len(ids) else ENDOFCHAIN
        return ids

    layout = {}
    chains = []
    for name, payload in streams.items():
        if len(payload) < cutoff:
            layout[name] = alloc_mini(payload)
        else:
            layout[name] = alloc(payload)
            chains.append(layout[name])

    minifat_ids = alloc(b"".join(struct.pack("<I", x) for x in minifat)) if minifat else []
    root_ids = alloc(bytes(mini_stream)) if mini_stream else []

    def entry(name: str, kind: int, start: int, size: int, child: int = NOSTREAM,
              right: int = NOSTREAM) -> bytes:
        raw = name.encode("utf-16-le") + b"\0\0"
        out = bytearray(128)
        out[:len(raw)] = raw
        struct.pack_into("<H", out, 64, len(raw))
        out[66] = kind
        out[67] = 1  # black
        struct.pack_into("<III", out, 68, NOSTREAM, right, child)
        struct.pack_into("<I", out, 116, start)
        struct.pack_into("<Q", out, 120, size)
        return bytes(out)

    # The directory: the root entry, then one entry per stream, chained by right sibling.
    names = sorted(streams, key=lambda n: (len(n), n.upper()))
    directory = bytearray(entry("Root Entry", 5, root_ids[0] if root_ids else ENDOFCHAIN,
                                len(mini_stream), child=1 if names else NOSTREAM))
    for index, name in enumerate(names):
        right = index + 2 if index + 1 < len(names) else NOSTREAM
        directory += entry(name, 2, layout[name][0] if layout[name] else ENDOFCHAIN,
                           len(streams[name]), right=right)
    directory_ids = alloc(bytes(directory))

    fat_ids = alloc(b"\0" * SECTOR)  # the FAT's own sector, filled in below
    fat = [NOSTREAM] * len(sectors)
    for ids in chains + [root_ids, minifat_ids, directory_ids]:
        for position, index in enumerate(ids):
            fat[index] = ids[position + 1] if position + 1 < len(ids) else ENDOFCHAIN
    for index in fat_ids:
        fat[index] = FATSECT
    packed = b"".join(struct.pack("<I", x) for x in fat).ljust(SECTOR, b"\xff")
    sectors[fat_ids[0]] = packed[:SECTOR]

    header = bytearray(512)
    header[:8] = OLE_MAGIC
    struct.pack_into("<HH", header, 24, 0x003E, 3)
    struct.pack_into("<H", header, 28, 0xFFFE)
    struct.pack_into("<H", header, 30, 9)  # 512-byte sectors
    struct.pack_into("<H", header, 32, 6)  # 64-byte mini sectors
    struct.pack_into("<I", header, 44, 1)  # one FAT sector
    struct.pack_into("<I", header, 48, directory_ids[0])
    struct.pack_into("<I", header, 56, cutoff)
    struct.pack_into("<I", header, 60, minifat_ids[0] if minifat_ids else ENDOFCHAIN)
    struct.pack_into("<I", header, 64, len(minifat_ids))
    struct.pack_into("<I", header, 68, ENDOFCHAIN)
    struct.pack_into("<I", header, 72, 0)
    struct.pack_into("<109I", header, 76, *([fat_ids[0]] + [NOSTREAM] * 108))

    path.write_bytes(bytes(header) + b"".join(sectors))


def workbook_bytes(sheets: list[tuple[str, list[list]]]) -> bytes:
    """A BIFF8 workbook: the globals, then each sheet's records.

    A sheet is a name and its rows; a row is a list of cells. A cell is a plain string (a
    shared string), or a tuple naming the record that carries it: ("num", value),
    ("rk", value), ("mulrk", [values]), ("formula", value), ("label", text),
    ("bool", True) or ("error", code).
    """
    strings: list[str] = []
    for _, rows in sheets:
        for row in rows:
            for cell in row:
                if isinstance(cell, str) and cell not in strings:
                    strings.append(cell)

    def sheet_records(rows: list[list]) -> bytes:
        out = [record(BOF, struct.pack("<HHHHII", 0x0600, 0x0010, 0x0DBB, 0x07CC, 0, 0)),
               record(DIMENSIONS, struct.pack("<IIHHH", 0, len(rows) + 1, 0, 12, 0))]
        for r, row in enumerate(rows):
            c = 0  # the column; a MULRK record carries several columns at once
            for cell in row:
                if isinstance(cell, str):
                    out.append(record(LABELSST, struct.pack("<HHHI", r, c, 0, strings.index(cell))))
                    c += 1
                elif cell[0] == "num":
                    out.append(record(NUMBER, struct.pack("<HHHd", r, c, 0, float(cell[1]))))
                    c += 1
                elif cell[0] == "rk":
                    value = float(cell[1])
                    out.append(record(RK, struct.pack("<HHHI", r, c, 0, (int(value) << 2) | 0x02)))
                    c += 1
                elif cell[0] == "rkfloat":
                    # the float form of an RK: the top 32 bits of the double, flags in the
                    # two lowest bits
                    value = float(cell[1])
                    raw = struct.unpack("<I", struct.pack("<d", value)[4:8])[0]
                    out.append(record(RK, struct.pack("<HHHI", r, c, 0, raw & 0xFFFFFFFC)))
                    c += 1
                elif cell[0] == "mulrk":
                    values = cell[1]
                    body = struct.pack("<HH", r, c)
                    for value in values:
                        body += struct.pack("<HI", 0, (int(value) << 2) | 0x02)
                    body += struct.pack("<H", c + len(values) - 1)
                    out.append(record(MULRK, body))
                    c += len(values)
                elif cell[0] == "formula":
                    out.append(record(FORMULA, struct.pack("<HHH", r, c, 0) + struct.pack("<d", float(cell[1]))
                                    + struct.pack("<H", 0) + struct.pack("<I", 0)))
                    c += 1
                elif cell[0] == "label":
                    out.append(record(LABEL, struct.pack("<HHH", r, c, 0) + unicode_string(cell[1])))
                    c += 1
                elif cell[0] == "bool":
                    out.append(record(BOOLERR, struct.pack("<HHHBB", r, c, 0, 1 if cell[1] else 0, 0)))
                    c += 1
                elif cell[0] == "error":
                    out.append(record(BOOLERR, struct.pack("<HHHBB", r, c, 0, cell[1], 1)))
                    c += 1
                else:
                    raise ValueError(f"unknown cell {cell!r}")
        out.append(record(EOF, b""))
        return b"".join(out)

    def globals_bytes(positions: list[int]) -> bytes:
        out = [record(BOF, struct.pack("<HHHHII", 0x0600, 0x0005, 0x0DBB, 0x07CC, 0, 0))]
        if strings:
            body = struct.pack("<II", len(strings), len(strings))
            for text in strings:
                body += unicode_string(text)
            out.append(record(SST, body))
        for (name, _), position in zip(sheets, positions):
            body = struct.pack("<IBB", position, 0, 0) + struct.pack("<BB", len(name), 0)
            body += name.encode("latin-1")
            out.append(record(BOUNDSHEET, body))
        out.append(record(EOF, b""))
        return b"".join(out)

    bodies = [sheet_records(rows) for _, rows in sheets]
    positions, cursor = [], len(globals_bytes([0] * len(sheets)))
    for body in bodies:
        positions.append(cursor)
        cursor += len(body)
    return globals_bytes(positions) + b"".join(bodies)


def write_xls(path: Path, sheets: list[tuple[str, list[list]]], cutoff: int = 4096) -> None:
    """A `.xls` file holding the given sheets."""
    write_cfb(path, {"Workbook": workbook_bytes(sheets)}, cutoff=cutoff)


# --- the reader ------------------------------------------------------------------------------------


class BiffReader(unittest.TestCase):
    """The BIFF reader, against a workbook built in the test."""

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "book.xls"
        self.sheets = [
            ("First", [["name", "value"], ["alpha", ("num", 12.5)]]),
            ("Second", [["x"], [("formula", 3.25)]]),
        ]
        write_xls(self.path, self.sheets)

    def test_rows_are_keyed_by_column_letter(self):
        rows = list(biff_rows(self.path, "First"))
        self.assertEqual(rows[0], {"A": "name", "B": "value"})
        self.assertEqual(rows[1], {"A": "alpha", "B": "12.5"})

    def test_the_first_sheet_is_the_default(self):
        rows = list(biff_rows(self.path))
        self.assertEqual(rows[0]["A"], "name")

    def test_an_unknown_sheet_is_an_error(self):
        with self.assertRaises(KeyError):
            list(biff_rows(self.path, "Third"))

    def test_records_use_the_header_row(self):
        records = list(biff_records(self.path, "name", "First"))
        self.assertEqual(records, [{"name": "alpha", "value": "12.5"}])

    def test_a_workbook_in_the_mini_stream_reads_the_same(self):
        # A small workbook lives in the compound file's mini stream, addressed through the
        # mini FAT; a big one gets sectors of its own. Both must read the same.
        big = Path(self.tmp.name) / "big.xls"
        write_xls(big, self.sheets, cutoff=0)
        self.assertEqual(list(biff_rows(big, "First")), list(biff_rows(self.path, "First")))

    def test_every_cell_record_is_read(self):
        path = Path(self.tmp.name) / "cells.xls"
        write_xls(path, [("S", [[
            "text",
            ("num", 42),
            ("rk", 7),
            ("rkfloat", 18509.16),
            ("mulrk", [1, 2]),
            ("formula", 3.5),
            ("label", "plain"),
            ("bool", True),
            ("error", 0x07),
        ]])])
        row = next(iter(biff_rows(path, "S")))
        self.assertEqual(row["A"], "text")
        self.assertEqual(row["B"], "42")
        self.assertEqual(row["C"], "7")
        # an RK float keeps only the top 30 bits of the double: the two lowest bits of
        # the record are its own flags
        self.assertEqual(row["D"], "18509.125")
        self.assertEqual(row["E"], "1")
        self.assertEqual(row["F"], "2")
        self.assertEqual(row["G"], "3.5")
        self.assertEqual(row["H"], "plain")
        self.assertEqual(row["I"], "TRUE")
        self.assertEqual(row["J"], "#DIV/0!")

    def test_the_sheets_are_named(self):
        rows = list(biff_rows(self.path, "Second"))
        self.assertEqual(rows[0], {"A": "x"})
        self.assertEqual(rows[1], {"A": "3.25"})


class BiffRealFile(unittest.TestCase):
    """The reader against MoSPI's own workbook, when it has been fetched."""

    def setUp(self):
        from pipeline.core.paths import RAW

        self.path = RAW / "mospi_gsdp" / "Statewise_SDP.xls"
        if not self.path.exists():
            self.skipTest("Statewise_SDP.xls is not cached (run: uv run python -m pipeline fetch mospi_gsdp)")

    def test_the_table_is_read(self):
        rows = list(biff_rows(self.path, "SDP-Curr."))
        self.assertIn("State\\UT", rows[3].values())
        self.assertTrue(any(row.get("B") == "Maharashtra" for row in rows))


# --- the source ------------------------------------------------------------------------------------


def sdp_rows(states: list[tuple[str, dict[str, str]]], vintage: str = "As on 17.03.2025") -> list[dict[str, str]]:
    """The workbook's rows as {column letter: text}: the title, the header, the states."""
    rows = [{"A": "GROSS STATE DOMESTIC PRODUCT AT CURRENT PRICES; BASE YEAR 2011-12"},
            {"T": vintage},
            {"C": "GSDP - CURRENT PRICES (` in Crore)", "Q": "(% Growth over previous year)"},
            {"A": "S. No.", "B": "State\\UT", "C": "2011-12", "D": "2012-13", "E": "2022-23",
             "F": "2023-24"}]
    for index, (name, values) in enumerate(states, start=1):
        row = {"A": str(index), "B": name}
        for letter, year in (("C", "2011-12"), ("D", "2012-13"), ("E", "2022-23"), ("F", "2023-24")):
            if year in values:
                row[letter] = values[year]
        rows.append(row)
    return rows


class MospiGsdp(unittest.TestCase):
    """The state-wise SDP table."""

    def test_the_state_names_are_mapped_to_the_map_s_units(self):
        states = parse_states(sdp_rows([
            ("Andhra Pradesh", {"2011-12": "1", "2012-13": "2", "2022-23": "3"}),
            ("Uttaranchal", {"2011-12": "4", "2012-13": "5", "2022-23": "6"}),
        ]))
        self.assertEqual([s["name"] for s in states], ["Andhra Pradesh", "Uttarakhand"])

    def test_an_unmatched_name_fails_loudly(self):
        with self.assertRaises(RuntimeError) as caught:
            parse_states(sdp_rows([("Freedonia", {"2011-12": "1"})]))
        self.assertIn("Freedonia", str(caught.exception))

    def test_the_values_are_the_workbook_s_own(self):
        states = parse_states(sdp_rows([
            ("Goa", {"2011-12": "42366.65807303397", "2012-13": "38120.017077150958",
                     "2022-23": "93672.378765629866"}),
        ]))
        self.assertEqual(states[0]["values"]["2022-23"], 93672.378765629866)

    def test_a_missing_value_is_null_not_zero(self):
        states = parse_states(sdp_rows([("Goa", {"2011-12": "1", "2022-23": ""})]))
        self.assertIsNone(states[0]["values"]["2022-23"])

    def test_the_year_is_the_latest_every_state_has(self):
        states = parse_states(sdp_rows([
            ("Goa", {"2011-12": "1", "2022-23": "3", "2023-24": "4"}),
            ("Kerala", {"2011-12": "1", "2022-23": "3"}),
        ]))
        self.assertEqual(common_year(states), "2022-23")

    def test_the_vintage_names_the_release(self):
        self.assertEqual(release_vintage(sdp_rows([])), "MoSPI SDP 2025")

    def test_the_interim_carries_the_vintage_and_the_files(self):
        interim = build_interim(sdp_rows([("Goa", {"2011-12": "1", "2022-23": "3"})]), ["a.xlsx"])
        self.assertEqual(interim["vintage"], "MoSPI SDP 2025")
        self.assertEqual(interim["_files"], ["a.xlsx"])
        self.assertEqual(interim["year"], "2022-23")
        self.assertEqual(interim["states"][0]["gsdp"], 3.0)

    def test_every_publisher_spelling_is_in_the_table(self):
        for name in STATE_NAMES:
            self.assertIsInstance(name, str)


# --- the builder ------------------------------------------------------------------------------------


class StatesBuilder(unittest.TestCase):
    """The states file: the money, the workers and the ranks."""

    def test_the_per_capita_income_is_the_gsdp_over_the_population(self):
        # 100 crore is a billion rupees; over a million people that is 1,000 rupees a head.
        self.assertEqual(per_capita(100.0, 1_000_000), 1000.0)

    def test_the_per_capita_income_of_a_state_without_a_population_is_null(self):
        self.assertIsNone(per_capita(100.0, None))

    def test_a_state_with_no_state_domestic_product_has_null_not_zero(self):
        states = build_states([{"code": "IN-LD", "abbr": "LD", "name": "Lakshadweep"}],
                              {"LD": 64473}, {}, {}, "MoSPI SDP 2025", 2023, "2022-23")
        self.assertIsNone(states[0]["gsdp"])
        self.assertIsNone(states[0]["per_capita"])
        self.assertIsNone(states[0]["yields"]["gold"])

    def test_the_workers_are_the_census_s_own_main_worker_categories(self):
        counts = {"001": {"population_cultivators": 10, "population_agricultural_labourers": 5,
                          "population_household_workers": 2, "population_other_workers": 30,
                          "population_workers": 50}}
        workers = attribute_counts(counts, {"001": ["JK"]}, {})
        self.assertEqual(workers["JK"]["population_cultivators"], 10)
        self.assertEqual(workers["JK"]["population_other_workers"], 30)

    def test_a_district_that_today_spans_two_states_is_split_by_weight(self):
        counts = {"001": {"population_other_workers": 100}}
        workers = attribute_counts(counts, {"001": ["BR", "UP"]}, {"001": {"BR": 75, "UP": 25}})
        self.assertEqual(workers["BR"]["population_other_workers"], 75)
        self.assertEqual(workers["UP"]["population_other_workers"], 25)

    def test_the_states_are_the_ones_the_map_draws(self):
        districts = [{"district_code": "0101", "state": "JK", "population": 100},
                     {"district_code": "0102", "state": "JK", "population": 50},
                     {"district_code": "3701", "state": "AP", "population": 25}]
        self.assertEqual(state_population(districts), {"JK": 150, "AP": 25})

    def test_the_owners_are_the_states_of_todays_districts(self):
        districts = {"0101": {"state": "JK"}, "0102": {"state": "UP"}}
        crosswalk = [{"current_code": "0101", "sources_2011": ["0101"]},
                     {"current_code": "0102", "sources_2011": ["0101"]}]
        owners = state_owners(districts, crosswalk, {"0101": "001"})
        self.assertEqual(owners["001"], ["JK", "UP"])

    def test_the_five_yields_are_the_indian_ones(self):
        self.assertEqual(YIELD_KEYS, ["food", "production", "gold", "science", "culture"])
        self.assertEqual([y["key"] for y in YIELDS], YIELD_KEYS)

    def test_the_rows_carry_the_economic_shape_the_gate_wants(self):
        states = build_states(
            [{"code": "IN-MH", "abbr": "MH", "name": "Maharashtra"}],
            {"MH": 1000},
            {"MH": {field: 10 for field in set(JOBS.values())} | {"population_workers": 40}},
            {"MH": {"gsdp": 100.0}},
            "MoSPI SDP 2025", 2023, "2022-23")
        row = states[0]
        for key in ("code", "abbr", "name", "ranks", "population", "employed", "yields", "jobs",
                    "median_income", "median_rent", "home_value", "unemployment", "rent_burden",
                    "gdp", "gdp_year", "growth", "growth_years"):
            self.assertIn(key, row)
        self.assertEqual(set(row["yields"]), set(YIELD_KEYS))
        self.assertEqual(row["yields"]["food"], 20)
        self.assertEqual(row["yields"]["production"], 10)
        self.assertEqual(row["yields"]["gold"], 100.0)
        self.assertEqual(row["gdp"], 100.0)
        self.assertEqual(row["gdp_year"], 2023)
        self.assertEqual(row["per_capita"], 1000000.0)

    def test_there_is_no_growth_rate_and_no_window(self):
        states = build_states([{"code": "IN-MH", "abbr": "MH", "name": "Maharashtra"}],
                              {"MH": 1000}, {}, {}, "MoSPI SDP 2025", 2023, "2022-23")
        self.assertIsNone(states[0]["growth"])
        self.assertIsNone(states[0]["growth_years"])

    def test_the_ranks_are_one_to_n_by_yield(self):
        states = build_states(
            [{"code": "IN-MH", "abbr": "MH", "name": "Maharashtra"},
             {"code": "IN-UP", "abbr": "UP", "name": "Uttar Pradesh"}],
            {"MH": 1000, "UP": 2000},
            {"MH": {field: 10 for field in set(JOBS.values())},
             "UP": {field: 20 for field in set(JOBS.values())}},
            {"MH": {"gsdp": 100.0}, "UP": {"gsdp": 200.0}},
            "MoSPI SDP 2025", 2023, "2022-23")
        self.assertEqual(states[1]["ranks"]["gold"], 1)
        self.assertEqual(states[0]["ranks"]["gold"], 2)
        self.assertEqual(set(states[0]["ranks"]), set(YIELD_KEYS))


if __name__ == "__main__":
    unittest.main()
