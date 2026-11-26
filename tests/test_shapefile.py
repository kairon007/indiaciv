"""The shapefile/DBF reader, against a shapefile written by the test itself."""

import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.core.shapefile import read_dbf, read_shapefile


def _write_dbf(path: Path, fields: list[tuple[str, str, int]], rows: list[list]) -> None:
    """A minimal dBase III file: field (name, type, length) and rows of values."""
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
    for row in rows:
        out += b" "
        for (name, ftype, flen), val in zip(fields, row):
            if ftype in "NF":
                text = "" if val is None else f"{val:.6f}"
            else:
                text = "" if val is None else str(val)
            out += text.encode("latin-1").ljust(flen)[:flen]
    out += b"\x1a"
    path.write_bytes(bytes(out))


def _write_shp(path: Path, shapes: list[tuple[int, list]]) -> None:
    """shapes: list of (shape_type, parts) where parts is a list of point lists."""
    body = bytearray()
    for index, (stype, parts) in enumerate(shapes, start=1):
        rec = bytearray()
        rec += struct.pack("<i", stype)
        rec += struct.pack("<4d", 0.0, 0.0, 0.0, 0.0)
        n_points = sum(len(part) for part in parts)
        rec += struct.pack("<ii", len(parts), n_points)
        start = 0
        for part in parts:
            rec += struct.pack("<i", start)
            start += len(part)
        for x, y in [p for part in parts for p in part]:
            rec += struct.pack("<2d", x, y)
        if stype == 31:  # MultiPolygon tail: numGeometries, then (part count, first part) per geometry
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


if __name__ == "__main__":
    unittest.main()
