"""A tiny reader for ESRI shapefiles (.shp) and their attribute tables (.dbf).

Standard library only, like the KML reader in core/geo.py. Geometry comes back GeoJSON-shaped,
so the existing geojson_rings()/geojson_lines() helpers work on it unchanged.

Supported shapes: Point (1), PolyLine (3), Polygon (5), PolyLineZ (13, read as its XY part)
and multi-part polygons (31). Anything else is skipped -- but the .dbf row belonging to a
skipped or corrupt record is still consumed, so the attributes of the records that follow
stay aligned with their geometries.
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Iterator

SHAPE_POINT = 1
SHAPE_POLYLINE = 3
SHAPE_POLYGON = 5
SHAPE_POLYLINE_Z = 13    # officially PolyLineZ, not MultiPolyLine; only its XY part is read
SHAPE_MULTIPOLYGON = 31  # officially MultiPatch, but this is the layout writers use for multi-part polygons

DELETED_KEY = "__deleted__"  # set on a .dbf row whose record was deleted


def _ring_area(ring: list[list[float]]) -> float:
    """Shoelace area. Negative means clockwise, which in a shapefile marks an exterior ring."""
    s = 0.0
    for i in range(len(ring)):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % len(ring)]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def read_dbf(dbf_path: Path) -> tuple[list[str], list[dict]]:
    """(field names, rows) from a dBase III file. Values: float for N/F, bool for L, else str;
    a blank character value reads as None.

    A deleted record is flagged in place rather than removed, so its row is kept here too:
    it keeps its (stale) values and gains a "__deleted__" marker. That way a row's position
    in this list still matches the position of its record in the .shp.
    """
    data = Path(dbf_path).read_bytes()
    n_records = struct.unpack_from("<I", data, 4)[0]
    header_len = struct.unpack_from("<H", data, 8)[0]
    record_len = struct.unpack_from("<H", data, 10)[0]

    fields: list[tuple[str, str, int]] = []
    pos = 32
    while pos < len(data) and data[pos] != 0x0D:
        raw = data[pos:pos + 32]
        if len(raw) < 32:
            break
        name = raw[:11].split(b"\0")[0].decode("latin-1").strip()
        ftype = chr(raw[11])
        flen = raw[16]
        fields.append((name, ftype, flen))
        pos += 32

    names = [f[0] for f in fields]
    rows: list[dict] = []
    off = header_len
    for _ in range(n_records):
        rec = data[off:off + record_len]
        off += record_len
        if len(rec) < record_len:
            break
        row: dict = {}
        p = 1
        for name, ftype, flen in fields:
            text = rec[p:p + flen].decode("latin-1", "replace").strip()
            p += flen
            if ftype in ("N", "F"):
                try:
                    row[name] = float(text) if text else None
                except ValueError:
                    row[name] = None
            elif ftype == "L":
                row[name] = {"T": True, "Y": True, "F": False, "N": False}.get(text.upper())
            else:
                row[name] = text or None
        if rec[:1] == b"*":  # a deleted record keeps its place in the list, marked as deleted
            row[DELETED_KEY] = True
        rows.append(row)
    return names, rows


def _parts_of(body: bytes) -> tuple[list[list[list[float]]], int]:
    """The point rings of a Polyline/Polygon body (type 3, 5 or 31), and the offset
    just past the points (where a MultiPolygon's geometry table starts)."""
    n_parts, n_points = struct.unpack_from("<ii", body, 36)
    starts = list(struct.unpack_from(f"<{n_parts}i", body, 44))
    base = 44 + 4 * n_parts
    flat = struct.unpack_from(f"<{2 * n_points}d", body, base)
    out = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else n_points
        # GeoJSON positions are [lon, lat] arrays, not tuples.
        out.append([[flat[2 * j], flat[2 * j + 1]] for j in range(start, end)])
    return out, base + 16 * n_points


def _multi_polygon(body: bytes, rings: list[list[list[float]]], tail: int) -> list:
    """Group a MultiPolygon's rings into polygons.

    A well-formed record ends with numGeometries and, per polygon, its part count and the
    index of its first part. When that table is absent or truncated (some writers omit it),
    fall back to the shapefile convention that an exterior ring is clockwise.
    """
    groups: list[tuple[int, int]] = []
    try:
        n_geoms = struct.unpack_from("<i", body, tail)[0]
        off = tail + 4
        for _ in range(n_geoms):
            n_g_parts, first = struct.unpack_from("<ii", body, off)
            off += 8
            groups.append((first, n_g_parts))
    except struct.error:
        groups = []
    if groups:
        polys = []
        for first, n_g_parts in groups:
            chunk = rings[first:first + n_g_parts]
            if chunk:
                polys.append(chunk)
        if polys:
            return polys
    polys = []
    for ring in rings:
        if not polys or _ring_area(ring) < 0:
            polys.append([ring])          # a clockwise ring opens a new polygon
        else:
            polys[-1].append(ring)        # a counter-clockwise ring is a hole
    return polys


def _geometry(stype: int, body: bytes) -> dict | None:
    if stype == SHAPE_POLYGON:
        rings, _ = _parts_of(body)
        # GeoJSON Polygon: coordinates is a list of rings.
        return {"type": "Polygon", "coordinates": rings}
    if stype == SHAPE_MULTIPOLYGON:
        rings, tail = _parts_of(body)
        # GeoJSON MultiPolygon: coordinates is a list of polygons, each a list of rings.
        return {"type": "MultiPolygon", "coordinates": _multi_polygon(body, rings, tail)}
    if stype == SHAPE_POLYLINE:
        lines, _ = _parts_of(body)
        if len(lines) == 1:
            # GeoJSON LineString: coordinates is a list of positions.
            return {"type": "LineString", "coordinates": lines[0]}
        return {"type": "MultiLineString", "coordinates": lines}
    if stype == SHAPE_POLYLINE_Z:
        lines, _ = _parts_of(body)
        return {"type": "MultiLineString", "coordinates": lines}
    if stype == SHAPE_POINT:
        # A Point record carries no bounding box: the type is at byte 0, X at byte 4
        # and Y at byte 12, so the record is 20 bytes long.
        if len(body) < 20:
            return None
        x, y = struct.unpack_from("<2d", body, 4)
        return {"type": "Point", "coordinates": [x, y]}
    return None


def _data_end(blob: bytes) -> int:
    """Where the records stop: the file length the header declares, or the real end of the file.

    The header's file length (bytes 24..27, in 16-bit words) is what tells us the file is
    not longer than it says, so a truncated or padded file ends cleanly instead of raising.
    """
    end = len(blob)
    if len(blob) >= 28:
        declared = struct.unpack_from(">i", blob, 24)[0] * 2
        if 100 < declared < end:
            end = declared
    return end


def read_shapefile(shp_path: Path, dbf_path: Path) -> Iterator[tuple[dict, dict]]:
    """Yield (properties, geometry) for every record, in file order.

    geometry is GeoJSON-shaped: {"type": ..., "coordinates": ...}. Unsupported shape
    types, and records too short to hold a shape type, are skipped -- but the .dbf row
    belonging to them is still consumed, so the attributes of the records that follow stay
    aligned with their geometries. A .dbf is optional: without it every properties dict
    is empty. A deleted .dbf row keeps its place and is marked with "__deleted__".
    """
    blob = Path(shp_path).read_bytes()
    _, rows = (read_dbf(dbf_path) if dbf_path and Path(dbf_path).exists() else ([], []))
    row_iter = iter(rows)
    pos, end = 100, _data_end(blob)
    while pos + 8 <= end:
        _, content_words = struct.unpack_from(">II", blob, pos)
        pos += 8
        length = content_words * 2
        body = blob[pos:pos + length]
        pos += length
        # The .dbf row for this record is consumed even when the record is corrupt or its
        # shape type is unsupported, so that attributes stay aligned with the geometries.
        props = next(row_iter, {})
        if len(body) < 4:
            continue
        stype = struct.unpack_from("<I", body, 0)[0]
        try:
            geom = _geometry(stype, body)
        except struct.error:
            geom = None  # a truncated record: skip it, but keep reading the file
        if geom is None:
            continue
        yield props, geom
