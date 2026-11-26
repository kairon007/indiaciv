"""A tiny reader for ESRI shapefiles (.shp) and their attribute tables (.dbf).

Standard library only, like the KML reader in core/geo.py. Geometry comes back GeoJSON-shaped,
so the existing geojson_rings()/geojson_lines() helpers work on it unchanged.

Only the shapes this project uses are supported: Polygon (5), Polyline (3),
MultiPolygon (31) and MultiPolyLine (13). Anything else yields None.
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Iterator

SHAPE_POINT = 1
SHAPE_POLYLINE = 3
SHAPE_POLYGON = 5
SHAPE_MULTIPOLYLINE = 13
SHAPE_MULTIPOLYGON = 31


def _ring_area(ring: list[list[float]]) -> float:
    """Shoelace area. Negative means clockwise, which in a shapefile marks an exterior ring."""
    s = 0.0
    for i in range(len(ring)):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % len(ring)]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def read_dbf(dbf_path: Path) -> tuple[list[str], list[dict]]:
    """(field names, rows) from a dBase III file. Values: float for N/F, bool for L, else str."""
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
        if rec[:1] == b"*":  # deleted record
            continue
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
    if stype == SHAPE_MULTIPOLYLINE:
        lines, _ = _parts_of(body)
        return {"type": "MultiLineString", "coordinates": lines}
    if stype == SHAPE_POINT:
        x, y = struct.unpack_from("<2d", body, 36)
        return {"type": "Point", "coordinates": [x, y]}
    return None


def read_shapefile(shp_path: Path, dbf_path: Path) -> Iterator[tuple[dict, dict]]:
    """Yield (properties, geometry) for every record, in file order.

    geometry is GeoJSON-shaped: {"type": ..., "coordinates": ...}. Unsupported shape
    types are skipped. A .dbf is optional: without it every properties dict is empty.
    """
    blob = Path(shp_path).read_bytes()
    _, rows = (read_dbf(dbf_path) if dbf_path and Path(dbf_path).exists() else ([], []))
    pos, n = 100, len(blob)
    while pos + 8 <= n:
        _, content_words = struct.unpack_from(">II", blob, pos)
        pos += 8
        length = content_words * 2
        body = blob[pos:pos + length]
        pos += length
        if len(body) < 4:
            continue
        stype = struct.unpack_from("<I", body, 0)[0]
        # The .dbf row for this record is consumed even when the shape is unsupported,
        # so that attributes stay aligned with the geometries that follow.
        props = rows.pop(0) if rows else {}
        geom = _geometry(stype, body)
        if geom is None:
            continue
        yield props, geom
