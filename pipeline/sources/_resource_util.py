"""Helpers shared by the resource sources (EIA, MSHA): a tiny xlsx reader, a tiny xls
reader and checked downloads.

Not a source itself (no Source subclass), so the registry ignores it.
"""

from __future__ import annotations

import http.client
import re
import struct
import urllib.error
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Iterator

from ..core import fetch

_M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


# --- downloads ----------------------------------------------------------------


def download_checked(source, url: str, rel_path: str, *, force: bool = False, magic: bytes | None = None,
                     binary: bool = False, skip_errors: bool = False) -> Path | None:
    """GET `url` via source.download (which already retries 5xx and network errors).

    Returns None when the file is not there: a 403/404/410, an HTML page instead of a file, or a
    body that does not start with `magic` (EIA redirects missing files to an HTML page, which would
    otherwise be cached as a "spreadsheet"); `binary` also rejects a text/html response up front.
    With `skip_errors`, a failure that outlasted the retries also returns None, so callers can
    move on to their next candidate URL.
    """
    try:
        path = source.download(url, rel_path, force=force, expect_binary=binary)
    except fetch.UnexpectedContentError:
        return None
    except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
        if isinstance(e, urllib.error.HTTPError) and e.code in (403, 404, 410):
            return None
        if not skip_errors:
            raise
        print(f"      {e} – skipping {url}")
        return None
    if magic is not None:
        with open(path, "rb") as f:
            if f.read(len(magic)) != magic:
                print(f"      not a {magic!r} file, discarding {rel_path}")
                fetch.discard(source.id, rel_path)
                return None
    return path


# --- xlsx -----------------------------------------------------------------------


def _col(ref: str) -> str:
    return re.match(r"[A-Z]+", ref).group()


def _sheet_path(z: zipfile.ZipFile, sheet: str | None) -> str:
    """Archive path of the named worksheet (first sheet if None)."""
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    sheets = wb.find(_M + "sheets")
    el = sheets[0] if sheet is None else next((s for s in sheets if s.get("name") == sheet), None)
    if el is None:
        raise KeyError(f"sheet {sheet!r} not found")
    rid = el.get(_R + "id")
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    target = next(r.get("Target") for r in rels.iter(_PKG_REL + "Relationship") if r.get("Id") == rid)
    return target.lstrip("/") if target.startswith("/xl/") else "xl/" + target


def xlsx_rows(path: Path, sheet: str | None = None) -> Iterator[dict[str, str]]:
    """Yield each row as {column letter: text}. Streams the sheet, so big files are fine.

    Empty cells are simply absent (xlsx omits them), which is why columns are keyed by letter.
    """
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(_M + "si"):
                shared.append("".join(t.text or "" for t in si.iter(_M + "t")))
        with z.open(_sheet_path(z, sheet)) as f:
            for _, el in ET.iterparse(f):
                if el.tag != _M + "row":
                    continue
                row = {}
                for c in el.iter(_M + "c"):
                    v = c.find(_M + "v")
                    t = c.get("t")
                    if t == "s" and v is not None:
                        val = shared[int(v.text)]
                    elif t == "inlineStr":
                        val = "".join(x.text or "" for x in c.iter(_M + "t"))
                    else:
                        val = v.text if v is not None else ""
                    row[_col(c.get("r"))] = (val or "").strip()
                yield row
                el.clear()


def xlsx_records(path: Path, header_cell: str, sheet: str | None = None) -> Iterator[dict[str, str]]:
    """Yield rows as {header: text}. The header is the first row containing `header_cell`
    (title rows above it vary between releases, so no fixed row number)."""
    header = None
    for row in xlsx_rows(path, sheet):
        if header is None and header_cell in row.values():
            header = row
        elif header is not None:
            yield {name: row.get(col, "") for col, name in header.items()}


def num(text: str) -> float | None:
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


# --- xls (BIFF) ---------------------------------------------------------------------------------
#
# An `.xls` file is an OLE2 compound file: a small FAT-like filesystem whose streams hold
# the spreadsheet's records. MoSPI publishes its state-wise SDP in this format (the
# eSankhyiki catalogue's OOXML release is preferred, this is the fallback), the Census of
# India publishes its C-01 religion table in it, and the Ministry of Ports publishes its
# cargo table in it — so the reader is built once, here, and used by all three.
#
# The two parts are small and independent: `_Cfb` reads the compound file (its header, its
# FAT and its directory), and the functions below walk a workbook stream's records.

#: The OLE2 compound-file signature every .xls starts with.
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

# BIFF8 record ids. Only the ones this reader acts on are named.
_BOF = 0x0809
_BOUNDSHEET = 0x0085
_SST = 0x00FC
_CONTINUE = 0x003C
_LABELSST = 0x00FD
_LABEL = 0x0204
_NUMBER = 0x0203
_RK = 0x027E
_MULRK = 0x00BD
_FORMULA = 0x0006
_STRING = 0x0207
_BOOLERR = 0x0205
_DIMENSIONS = 0x0200
_EOF = 0x000A

_FATSECT = 0xFFFFFFFD
_ENDOFCHAIN = 0xFFFFFFFE
_NOSTREAM = 0xFFFFFFFF


class BiffError(RuntimeError):
    """The file is not a BIFF workbook this reader can read."""


def _column_letter(index: int) -> str:
    """The spreadsheet column letter for a 0-based column index (0 → A, 26 → AA)."""
    out = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        out = chr(65 + rest) + out
    return out


def _number_text(value: float) -> str:
    """A cell's number as text, the way a spreadsheet shows it.

    Whole numbers lose the ".0" a float would print; the rest keep every digit the double
    holds, so the text reads back as the same number.
    """
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    return repr(value)


class _Cfb:
    """An OLE2 compound file: its sectors, its FAT and its directory."""

    def __init__(self, data: bytes):
        if data[:8] != OLE_MAGIC:
            raise BiffError("not an OLE2 compound file (no D0CF11E0 signature)")
        self.data = data
        self.sector_size = 1 << struct.unpack_from("<H", data, 30)[0]
        self.mini_size = 1 << struct.unpack_from("<H", data, 32)[0]
        self.mini_cutoff = struct.unpack_from("<I", data, 56)[0]
        self.fat = self._read_fat()
        self.entries = self._read_directory()

    def sector(self, index: int) -> bytes:
        """The bytes of one sector."""
        start = 512 + index * self.sector_size
        return self.data[start:start + self.sector_size]

    def _read_fat(self) -> list[int]:
        """The file allocation table: sector → the sector that follows it."""
        count = struct.unpack_from("<I", self.data, 44)[0]
        difat = list(struct.unpack_from("<109I", self.data, 76))
        nxt = struct.unpack_from("<I", self.data, 68)[0]
        while nxt not in (_ENDOFCHAIN, _NOSTREAM):
            block = self.sector(nxt)
            entries = struct.unpack("<%dI" % (self.sector_size // 4), block)
            difat.extend(entries[:-1])
            nxt = entries[-1]
        fat: list[int] = []
        for index in difat[:count]:
            fat.extend(struct.unpack("<%dI" % (self.sector_size // 4), self.sector(index)))
        return fat

    def chain(self, start: int) -> list[int]:
        """The sectors of a chain, in order."""
        out: list[int] = []
        index = start
        while index not in (_ENDOFCHAIN, _NOSTREAM) and index < len(self.fat):
            out.append(index)
            index = self.fat[index]
        return out

    def _read_directory(self) -> list[dict]:
        """The directory entries: the streams and storages the file holds."""
        first = struct.unpack_from("<I", self.data, 48)[0]
        entries = []
        for sector in self.chain(first):
            block = self.sector(sector)
            for offset in range(0, len(block), 128):
                entry = block[offset:offset + 128]
                length = struct.unpack_from("<H", entry, 64)[0]
                entries.append({
                    "name": entry[:max(0, length - 2)].decode("utf-16-le"),
                    "type": entry[66],
                    "start": struct.unpack_from("<I", entry, 116)[0],
                    "size": struct.unpack_from("<Q", entry, 120)[0],
                })
        return entries

    def _mini_fat(self) -> list[int]:
        """The mini FAT: mini sector → the mini sector that follows it."""
        first = struct.unpack_from("<I", self.data, 60)[0]
        out: list[int] = []
        for sector in self.chain(first):
            out.extend(struct.unpack("<%dI" % (self.sector_size // 4), self.sector(sector)))
        return out

    def stream(self, name: str) -> bytes:
        """The bytes of the named stream."""
        entry = next((e for e in self.entries if e["type"] == 2 and e["name"] == name), None)
        if entry is None:
            raise BiffError(f"the file has no stream named {name!r}")
        size = entry["size"]
        if size < self.mini_cutoff:
            root = next(e for e in self.entries if e["type"] == 5)
            mini = b"".join(self.sector(s) for s in self.chain(root["start"]))
            minifat = self._mini_fat()
            out = b""
            index = entry["start"]
            while index not in (_ENDOFCHAIN, _NOSTREAM) and index < len(minifat):
                start = index * self.mini_size
                out += mini[start:start + self.mini_size]
                index = minifat[index]
            return out[:size]
        return b"".join(self.sector(s) for s in self.chain(entry["start"]))[:size]


def _records(stream: bytes) -> list[tuple[int, int, bytes]]:
    """The stream's records: (offset, id, body)."""
    out = []
    offset = 0
    while offset + 4 <= len(stream):
        rid, size = struct.unpack_from("<HH", stream, offset)
        out.append((offset, rid, stream[offset + 4:offset + 4 + size]))
        offset += 4 + size
    return out


def _sheet_names(records: list[tuple[int, int, bytes]]) -> list[str]:
    """The workbook's sheet names, in the order the sheets appear."""
    names = []
    for _, rid, body in records:
        if rid != _BOUNDSHEET:
            continue
        length, flags = body[6], body[7]
        if flags & 0x01:
            names.append(body[8:8 + length * 2].decode("utf-16-le"))
        else:
            names.append(body[8:8 + length].decode("latin-1"))
    return names


def _sheet_starts(records: list[tuple[int, int, bytes]]) -> list[int]:
    """The offset of each sheet's first record, as its BOUNDSHEET record says."""
    return [struct.unpack_from("<I", body, 0)[0] for _, rid, body in records if rid == _BOUNDSHEET]


def _sst(records: list[tuple[int, int, bytes]]) -> list[str]:
    """The shared string table: every string the workbook reuses.

    A long table is split over several records; the CONTINUE records that follow it carry
    the rest of a string, and each starts with its own flags byte, because a string may
    switch between compressed and wide characters half way through.
    """
    blocks: list[bytes] = []
    for _, rid, body in records:
        if rid == _SST:
            blocks.append(body)
        elif rid == _CONTINUE and blocks:
            blocks.append(body)
        elif blocks:
            break
    if not blocks:
        return []
    total = struct.unpack_from("<I", blocks[0], 4)[0]
    strings: list[str] = []
    index, offset = 0, 8
    while len(strings) < total:
        if offset + 3 > len(blocks[index]):
            index, offset = index + 1, 0
        block = blocks[index]
        count, flags = struct.unpack_from("<H", block, offset)[0], block[offset + 2]
        offset += 3
        parts: list[str] = []
        left = count
        while left:
            block = blocks[index]
            if offset >= len(block):  # the string continues in the next record
                index, offset = index + 1, 0
                block = blocks[index]
                flags = block[offset]
                offset += 1
            wide = flags & 0x01
            step = 2 if wide else 1
            take = min(left, (len(block) - offset) // step)
            raw = block[offset:offset + take * step]
            offset += take * step
            parts.append(raw.decode("utf-16-le") if wide else raw.decode("latin-1"))
            left -= take
        if flags & 0x08:  # East Asian phonetic data
            offset += 4
        if flags & 0x04:  # rich-text runs
            offset += 2 + 4 * struct.unpack_from("<H", block, offset)[0]
        strings.append("".join(parts))
    return strings


def _rk_value(raw: int) -> float:
    """A RK number: a compressed float or a whole number in the top 30 bits.

    A float is stored as the top 32 bits of a double, with the two lowest bits of the
    record used as flags; a whole number is stored in the 30 bits above them.
    """
    if raw & 0x02:
        value = raw >> 2
        if value & 0x20000000:  # the 30 bits are signed
            value -= 0x40000000
        number = float(value)
    else:
        number = struct.unpack("<d", struct.pack("<Q", (raw & 0xFFFFFFFC) << 32))[0]
    return number / 100 if raw & 0x01 else number


def _error_text(code: int) -> str:
    """A spreadsheet error code as its text."""
    return {
        0x00: "#NULL!", 0x07: "#DIV/0!", 0x0F: "#VALUE!", 0x17: "#REF!",
        0x1D: "#NAME?", 0x24: "#NUM!", 0x2A: "#N/A",
    }.get(code, "#ERROR!")


def _rows_of(records: list[tuple[int, int, bytes]], strings: list[str]) -> Iterator[dict[str, str]]:
    """The sheet's rows as {column letter: text}."""
    rows: dict[int, dict[int, str]] = {}
    pending: tuple[int, int] | None = None  # the cell a formula's string result belongs to
    for _, rid, body in records:
        if rid == _LABELSST:
            row, col, _, index = struct.unpack_from("<HHHI", body, 0)
            rows.setdefault(row, {})[col] = strings[index] if index < len(strings) else ""
        elif rid == _LABEL:
            row, col = struct.unpack_from("<HH", body, 0)
            length, flags = struct.unpack_from("<H", body, 6)[0], body[8]
            wide = flags & 0x01
            raw = body[9:9 + length * (2 if wide else 1)]
            rows.setdefault(row, {})[col] = raw.decode("utf-16-le") if wide else raw.decode("latin-1")
        elif rid == _NUMBER:
            row, col = struct.unpack_from("<HH", body, 0)
            rows.setdefault(row, {})[col] = _number_text(struct.unpack_from("<d", body, 6)[0])
        elif rid == _RK:
            row, col = struct.unpack_from("<HH", body, 0)
            rows.setdefault(row, {})[col] = _number_text(_rk_value(struct.unpack_from("<I", body, 6)[0]))
        elif rid == _MULRK:
            row, first = struct.unpack_from("<HH", body, 0)
            for index in range((len(body) - 6) // 6):
                raw = struct.unpack_from("<I", body, 4 + index * 6 + 2)[0]
                rows.setdefault(row, {})[first + index] = _number_text(_rk_value(raw))
        elif rid == _FORMULA:
            row, col = struct.unpack_from("<HH", body, 0)
            value = body[6:14]
            if value[6:8] == b"\xff\xff":
                kind = value[0]
                if kind == 0:  # a string result: the STRING record that follows carries it
                    pending = (row, col)
                    continue
                if kind == 1:
                    rows.setdefault(row, {})[col] = "TRUE" if value[2] else "FALSE"
                elif kind == 2:
                    rows.setdefault(row, {})[col] = _error_text(value[2])
                continue
            rows.setdefault(row, {})[col] = _number_text(struct.unpack("<d", value)[0])
        elif rid == _STRING and pending is not None:
            length, flags = struct.unpack_from("<H", body, 0)[0], body[2]
            wide = flags & 0x01
            raw = body[3:3 + length * (2 if wide else 1)]
            rows.setdefault(pending[0], {})[pending[1]] = raw.decode("utf-16-le") if wide else raw.decode("latin-1")
            pending = None
        elif rid == _BOOLERR:
            row, col = struct.unpack_from("<HH", body, 0)
            value, is_error = body[6], body[7]
            rows.setdefault(row, {})[col] = _error_text(value) if is_error else ("TRUE" if value else "FALSE")
    for row in sorted(rows):
        yield {_column_letter(col): text.strip() for col, text in sorted(rows[row].items())}


def biff_rows(path: Path, sheet: str | None = None) -> Iterator[dict[str, str]]:
    """Yield each row of a BIFF8 sheet as {column letter: text}.

    The counterpart of `xlsx_rows`, and a drop-in for it: empty cells are simply absent,
    which is why the rows are keyed by column letter.
    """
    cfb = _Cfb(Path(path).read_bytes())
    records = _records(cfb.stream("Workbook"))
    names = _sheet_names(records)
    if not names:
        raise BiffError("the workbook stream holds no sheets")
    wanted = names[0] if sheet is None else sheet
    if wanted not in names:
        raise KeyError(f"sheet {sheet!r} not found (the workbook has {names})")
    strings = _sst(records)
    # Each sheet's records run from the position its BOUNDSHEET record gives to the sheet's end.
    starts = _sheet_starts(records)
    start = starts[names.index(wanted)]
    body = [(rid, record) for offset, rid, record in records if offset >= start]
    trimmed: list[tuple[int, bytes]] = []
    for rid, record in body:
        trimmed.append((rid, record))
        if rid == _EOF:
            break
    yield from _rows_of([(0, rid, record) for rid, record in trimmed], strings)


def biff_records(path: Path, header_cell: str, sheet: str | None = None) -> Iterator[dict[str, str]]:
    """Yield rows as {header: text}. The header is the first row containing `header_cell`.

    The counterpart of `xlsx_records`: title rows above the header vary between releases,
    so the header is found by its content and not by its row number.
    """
    header = None
    for row in biff_rows(path, sheet):
        if header is None and header_cell in row.values():
            header = row
        elif header is not None:
            yield {name: row.get(col, "") for col, name in header.items()}
