"""The shapefile/DBF reader, against a shapefile written by the test itself."""

import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.core.shapefile import read_dbf, read_shapefile


def _write_dbf(path: Path, fields: list[tuple[str, str, int]], rows: list[list], deleted=()) -> None:
    """A minimal dBase III file: field (name, type, length) and rows of values.

    A row whose index is in `deleted` is flagged as deleted, the way a real .dbf flags one:
    the flag sits in place of the row rather than removing it.
    """
    deleted = set(deleted)
    rec_len = 1 + sum(f[2] for f in fields)
    out = bytearray()
    out += struct.pack("<BBBB", 0x03, 26, 1, 1)          # version, YY, MM, DD
    out += struct.pack("<IHH", len(rows), 32 + 32 * len(fields) + 1, rec_len)
    out += b"\0" * 20
    for name, ftype, flen in fields:
        out += name.encode("latin-1").ljust(11, b"\0")
        out += ftype.encode("latin-1")
        out += b"\0" * 4
        out += bytes([flen, 0])
        out += b"\0" * 14
    out += b"\r"
    for index, row in enumerate(rows):
        out += b"*" if index in deleted else b" "
        for (name, ftype, flen), val in zip(fields, row):
            if ftype in "NF":
                text = "" if val is None else f"{val:.6f}"
            else:
                text = "" if val is None else str(val)
            out += text.encode("latin-1").ljust(flen)[:flen]
    out += b"\x1a"
    path.write_bytes(bytes(out))


def _write_shp(path: Path, shapes: list[tuple[int, list]], multi_table: bool = True) -> None:
    """shapes: list of (shape_type, parts) where parts is a list of point lists.

    The records follow the ESRI layout: a Point has no bounding box (type at byte 0, X at
    byte 4, Y at byte 12, 20 bytes in all), a Null Shape (type 0) has no content at all,
    and a multi-part polygon (type 31) ends with the geometry table unless multi_table is
    False, which is how some writers leave it.
    """
    body = bytearray()
    for index, (stype, parts) in enumerate(shapes, start=1):
        rec = bytearray()
        if stype == 0:  # a Null Shape record carries no content
            body += struct.pack(">II", index, 0)
            continue
        rec += struct.pack("<i", stype)
        if stype == 1:  # a Point record carries no bounding box
            x, y = parts[0][0]
            rec += struct.pack("<2d", x, y)
        else:
            rec += struct.pack("<4d", 0.0, 0.0, 0.0, 0.0)
            n_points = sum(len(part) for part in parts)
            rec += struct.pack("<ii", len(parts), n_points)
            start = 0
            for part in parts:
                rec += struct.pack("<i", start)
                start += len(part)
            for x, y in [p for part in parts for p in part]:
                rec += struct.pack("<2d", x, y)
            if stype == 31 and multi_table:
                # MultiPolygon tail: numGeometries, then (part count, first part) per geometry
                rec += struct.pack("<i", len(parts))
                for i in range(len(parts)):
                    rec += struct.pack("<ii", 1, i)
        body += struct.pack(">II", index, len(rec) // 2) + rec
    header = bytearray()
    header += struct.pack(">i", 9994)
    header += b"\0" * 20
    header += struct.pack(">i", (len(body) + 100) // 2)
    header += struct.pack("<ii", 1000, 5)
    header += struct.pack("<4d", 0.0, 0.0, 0.0, 0.0)
    header += struct.pack("<4d", 0.0, 0.0, 0.0, 0.0)
    path.write_bytes(bytes(header) + bytes(body))


class TestShapefile(unittest.TestCase):
    def test_reads_polygon_with_attributes(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            ring = [(77.0, 28.0), (77.5, 28.0), (77.5, 28.5), (77.0, 28.0)]
            _write_shp(d / "t.shp", [(5, [ring])])
            _write_dbf(d / "t.dbf", [("NAME", "C", 16), ("CODE", "C", 4)], [["Bihar", "BR"]])
            rows = list(read_shapefile(d / "t.shp", d / "t.dbf"))
        self.assertEqual(len(rows), 1)
        props, geom = rows[0]
        self.assertEqual(props["NAME"], "Bihar")
        self.assertEqual(props["CODE"], "BR")
        self.assertEqual(geom["type"], "Polygon")
        self.assertEqual(len(geom["coordinates"]), 1)
        self.assertEqual(len(geom["coordinates"][0]), 4)

    def test_reads_multipolygon_split_into_two(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            a = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 0.0)]
            b = [(5.0, 5.0), (6.0, 5.0), (6.0, 6.0), (5.0, 5.0)]
            _write_shp(d / "t.shp", [(31, [a, b])])
            _write_dbf(d / "t.dbf", [("NAME", "C", 8)], [["x"]])
            rows = list(read_shapefile(d / "t.shp", d / "t.dbf"))
        props, geom = rows[0]
        self.assertEqual(geom["type"], "MultiPolygon")
        self.assertEqual(len(geom["coordinates"]), 2)

    def test_reads_polyline(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            line = [(10.0, 20.0), (10.5, 20.5)]
            _write_shp(d / "t.shp", [(3, [line])])
            _write_dbf(d / "t.dbf", [("NAME", "C", 8)], [["NH"]])
            rows = list(read_shapefile(d / "t.shp", d / "t.dbf"))
        props, geom = rows[0]
        self.assertEqual(geom["type"], "LineString")
        self.assertEqual(geom["coordinates"], [[10.0, 20.0], [10.5, 20.5]])

    def test_dbf_numeric_field_is_a_float(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            p = Path(d) / "t.dbf"
            _write_dbf(p, [("AREA", "N", 12)], [[1234.5]])
            names, rows = read_dbf(p)
        self.assertEqual(names, ["AREA"])
        self.assertAlmostEqual(rows[0]["AREA"], 1234.5)

    def test_reads_point(self):
        # A Point record has no bounding box: type at byte 0, X at byte 4, Y at byte 12.
        with TemporaryDirectory() as d:
            d = Path(d)
            _write_shp(d / "t.shp", [(1, [[(77.0, 28.0)]])])
            _write_dbf(d / "t.dbf", [("NAME", "C", 8)], [["Delhi"]])
            rows = list(read_shapefile(d / "t.shp", d / "t.dbf"))
        props, geom = rows[0]
        self.assertEqual(props["NAME"], "Delhi")
        self.assertEqual(geom["type"], "Point")
        self.assertEqual(geom["coordinates"], [77.0, 28.0])

    def test_multipolygon_without_a_geometry_table_groups_by_ring_orientation(self):
        # With no geometry table, a clockwise ring opens a polygon and a counter-clockwise
        # ring is a hole in it.
        with TemporaryDirectory() as d:
            d = Path(d)
            cw = [(0.0, 0.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
            ccw = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 0.0)]
            cw2 = [(5.0, 5.0), (6.0, 6.0), (6.0, 5.0), (5.0, 5.0)]
            _write_shp(d / "t.shp", [(31, [cw, ccw, cw2])], multi_table=False)
            _write_dbf(d / "t.dbf", [("NAME", "C", 8)], [["x"]])
            rows = list(read_shapefile(d / "t.shp", d / "t.dbf"))
        geom = rows[0][1]
        self.assertEqual(geom["type"], "MultiPolygon")
        self.assertEqual(len(geom["coordinates"]), 2)
        self.assertEqual(len(geom["coordinates"][0]), 2)   # the exterior ring and its hole
        self.assertEqual(len(geom["coordinates"][1]), 1)   # the second polygon
        self.assertEqual(geom["coordinates"][0][0], [[0.0, 0.0], [1.0, 1.0], [1.0, 0.0], [0.0, 0.0]])
        self.assertEqual(geom["coordinates"][1][0], [[5.0, 5.0], [6.0, 6.0], [6.0, 5.0], [5.0, 5.0]])

    def test_deleted_dbf_row_keeps_the_following_attributes_aligned(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            ring = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 0.0)]
            _write_shp(d / "t.shp", [(5, [ring]), (5, [ring]), (5, [ring])])
            _write_dbf(d / "t.dbf", [("NAME", "C", 8)], [["first"], ["second"], ["third"]], deleted={1})
            rows = list(read_shapefile(d / "t.shp", d / "t.dbf"))
        names = [props.get("NAME") for props, _ in rows]
        self.assertEqual(names, ["first", "second", "third"])
        self.assertTrue(rows[1][0].get("__deleted__"))

    def test_read_dbf_keeps_a_deleted_row_in_place(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            p = Path(d) / "t.dbf"
            _write_dbf(p, [("NAME", "C", 8)], [["first"], ["second"], ["third"]], deleted={1})
            names, rows = read_dbf(p)
        self.assertEqual(names, ["NAME"])
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[1]["NAME"], "second")
        self.assertTrue(rows[1]["__deleted__"])

    def test_skipped_record_still_consumes_its_dbf_row(self):
        # A Null Shape record has no content, so it is skipped -- but it must not shift the
        # attributes of the records that follow it.
        with TemporaryDirectory() as d:
            d = Path(d)
            ring = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 0.0)]
            _write_shp(d / "t.shp", [(5, [ring]), (0, []), (5, [ring])])
            _write_dbf(d / "t.dbf", [("NAME", "C", 8)], [["first"], ["second"], ["third"]])
            rows = list(read_shapefile(d / "t.shp", d / "t.dbf"))
        self.assertEqual(len(rows), 2)
        self.assertEqual([props.get("NAME") for props, _ in rows], ["first", "third"])

    def test_a_truncated_record_does_not_abort_the_file(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            ring = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 0.0)]
            _write_shp(d / "t.shp", [(5, [ring]), (5, [ring])])
            blob = (d / "t.shp").read_bytes()
            (d / "t.shp").write_bytes(blob[:len(blob) - 60])   # the last record is cut short
            rows = list(read_shapefile(d / "t.shp", d / "t.dbf"))
        self.assertEqual(len(rows), 1)

    def test_stops_at_the_file_length_the_header_declares(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            ring = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 0.0)]
            _write_shp(d / "t.shp", [(5, [ring]), (5, [ring])])
            blob = bytearray((d / "t.shp").read_bytes())
            # Declare only the first record: the header plus its 8-byte record header.
            content_words = struct.unpack_from(">I", blob, 104)[0]
            struct.pack_into(">i", blob, 24, (100 + 8 + content_words * 2) // 2)
            (d / "t.shp").write_bytes(bytes(blob))
            rows = list(read_shapefile(d / "t.shp", d / "t.dbf"))
        self.assertEqual(len(rows), 1)


if __name__ == "__main__":
    unittest.main()
