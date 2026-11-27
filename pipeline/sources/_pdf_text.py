"""Reading the text out of a PDF, with the standard library alone.

Some of India's statistics are published only as PDF — MoSPI's Periodic Labour Force
Survey annual report among them — and their fonts are **subsetted**: every character is
encoded as its own glyph code, so reading the file as text finds nothing at all (not
even the string "NIC"). The way out is the font's own `ToUnicode` CMap, which maps every
glyph code the subsetted font uses back to the character it stands for.

This module does that, and nothing more:

* the PDF's indirect objects are parsed (including the ones packed into object
  streams), and their streams inflated with `zlib`;
* the page tree is walked, so the pages come out in the order the book reads;
* each page's content stream is walked for the text-showing operators, and every
  string is mapped through the current font's CMap;
* the text is returned as **lines**, each a list of `(x, text)` pieces ordered left to
  right, with the y of the line. A table is then a list of lines whose pieces are the
  columns — which is how the PLFS tables are read.

The pieces carry an x, because a table's numbers have to be told apart from its
labels. The x is computed from the font's own widths (`/Widths` for a simple font,
`/W` for a CID one), so the columns land where the book puts them; a font with no
widths falls back to half an em per character.

Not a source itself (no Source subclass), so the registry ignores it.
"""

from __future__ import annotations

import re
import zlib
from dataclasses import dataclass

# A PDF header, an object header, a stream keyword and the end of a stream.
_OBJ_RE = re.compile(rb"(\d+)[\x00\t\r\n\x0c ]+(\d+)[\x00\t\r\n\x0c ]+obj\b")
_WS = b"\x00\t\r\n\x0c "
_DELIM = b"()<>[]{}/%"


class Name(str):
    """A PDF name (`/Foo`), kept apart from a string so a dict key stays a name."""

    __slots__ = ()


class Ref:
    """An indirect reference: `12 0 R`."""

    __slots__ = ("num", "gen")

    def __init__(self, num: int, gen: int = 0):
        self.num, self.gen = num, gen

    def __eq__(self, other):
        return isinstance(other, Ref) and (self.num, self.gen) == (other.num, other.gen)

    def __hash__(self):
        return hash((self.num, self.gen))

    def __repr__(self):
        return f"Ref({self.num}, {self.gen})"


class Keyword(str):
    """A bare keyword in the file (`obj`, `endobj`, `R`, `true`, …)."""

    __slots__ = ()


class Stream:
    """A stream object: its dictionary and its raw (still encoded) bytes."""

    __slots__ = ("dict", "raw")

    def __init__(self, d: dict, raw: bytes):
        self.dict, self.raw = d, raw


# --------------------------------------------------------------------------------------
# the lexer


class Lexer:
    """A tokeniser over a PDF's bytes.

    Tokens are `(kind, value)` with kind one of: num, name, str, hex, kw, dict_open,
    dict_close, array_open, array_close, eof.
    """

    def __init__(self, buf: bytes, pos: int = 0):
        self.buf, self.pos = buf, pos
        self._pending: list[tuple[str, object]] = []

    def mark(self) -> tuple[int, list]:
        return self.pos, list(self._pending)

    def reset(self, mark: tuple[int, list]) -> None:
        self.pos, self._pending = mark[0], list(mark[1])

    def _skip(self) -> None:
        buf, n = self.buf, len(self.buf)
        while self.pos < n:
            c = buf[self.pos]
            if c in _WS:
                self.pos += 1
            elif c == 0x25:  # '%' — a comment to the end of the line
                while self.pos < n and buf[self.pos] not in (10, 13):
                    self.pos += 1
            else:
                break

    def next(self) -> tuple[str, object]:
        if self._pending:
            return self._pending.pop()
        self._skip()
        buf, n = self.buf, len(self.buf)
        if self.pos >= n:
            return ("eof", None)
        c = buf[self.pos]
        if c == 0x2F:  # '/'
            return ("name", self._name())
        if c == 0x28:  # '('
            return ("str", self._literal_string())
        if c == 0x3C:  # '<'
            if self.pos + 1 < n and buf[self.pos + 1] == 0x3C:
                self.pos += 2
                return ("dict_open", None)
            return ("hex", self._hex_string())
        if c == 0x3E:  # '>'
            if self.pos + 1 < n and buf[self.pos + 1] == 0x3E:
                self.pos += 2
                return ("dict_close", None)
            # A stray '>' (inside an inline image's data, say): read it as a keyword.
            self.pos += 1
            return ("kw", ">")
        if c == 0x5B:
            self.pos += 1
            return ("array_open", None)
        if c == 0x5D:
            self.pos += 1
            return ("array_close", None)
        if c in b"{}":
            self.pos += 1
            return ("kw", chr(c))
        if c in b"+-.0123456789":
            return ("num", self._number())
        start = self.pos
        while self.pos < n and buf[self.pos] not in _WS and buf[self.pos] not in _DELIM:
            self.pos += 1
        if self.pos == start:
            self.pos += 1
            return ("kw", chr(c))
        return ("kw", buf[start:self.pos].decode("latin-1"))

    def push(self, token: tuple[str, object]) -> None:
        self._pending.append(token)

    def _name(self) -> Name:
        buf, n = self.buf, len(self.buf)
        self.pos += 1  # the '/'
        start = self.pos
        while self.pos < n and buf[self.pos] not in _WS and buf[self.pos] not in _DELIM:
            self.pos += 1
        raw = buf[start:self.pos]
        if b"#" in raw:  # '#xx' is an escaped byte
            raw = re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), raw)
        return Name(raw.decode("latin-1"))

    def _literal_string(self) -> bytes:
        buf, n = self.buf, len(self.buf)
        self.pos += 1  # the '('
        out = bytearray()
        depth = 1
        while self.pos < n:
            c = buf[self.pos]
            self.pos += 1
            if c == 0x5C:  # backslash
                if self.pos >= n:
                    break
                e = buf[self.pos]
                self.pos += 1
                if e in b"nrtbf":
                    out.append({0x6E: 10, 0x72: 13, 0x74: 9, 0x62: 8, 0x66: 12}[e])
                elif e in b"01234567":
                    octal = chr(e)
                    for _ in range(2):
                        if self.pos < n and buf[self.pos] in b"01234567":
                            octal += chr(buf[self.pos])
                            self.pos += 1
                    out.append(int(octal, 8) & 0xFF)
                elif e == 0x0A:  # a line continuation
                    pass
                elif e == 0x0D:
                    if self.pos < n and buf[self.pos] == 0x0A:
                        self.pos += 1
                else:
                    out.append(e)
            elif c == 0x28:
                depth += 1
                out.append(c)
            elif c == 0x29:
                depth -= 1
                if depth == 0:
                    break
                out.append(c)
            else:
                out.append(c)
        return bytes(out)

    def _hex_string(self) -> bytes:
        buf, n = self.buf, len(self.buf)
        self.pos += 1  # the '<'
        digits = bytearray()
        while self.pos < n and buf[self.pos] != 0x3E:
            c = buf[self.pos]
            if c not in _WS:
                digits.append(c)
            self.pos += 1
        self.pos += 1  # the '>'
        if len(digits) % 2:
            digits.append(0x30)
        try:
            return bytes.fromhex(digits.decode("latin-1"))
        except ValueError:
            return b""

    def _number(self) -> int | float:
        buf, n = self.buf, len(self.buf)
        start = self.pos
        while self.pos < n and buf[self.pos] in b"+-.0123456789eE":
            self.pos += 1
        raw = buf[start:self.pos].decode("latin-1")
        try:
            if re.fullmatch(r"[+-]?\d+", raw):
                return int(raw)
            return float(raw)
        except ValueError:
            return 0


def parse_value(lexer: Lexer):
    """One object out of the lexer: a dict, an array, a name, a number, a string …"""
    kind, val = lexer.next()
    if kind == "dict_open":
        out: dict[str, object] = {}
        while True:
            k, v = lexer.next()
            if k == "dict_close" or k == "eof":
                break
            if k != "name":
                continue
            out[str(v)] = parse_value(lexer)
        return out
    if kind == "array_open":
        out = []
        while True:
            k, v = lexer.next()
            if k == "array_close" or k == "eof":
                break
            lexer.push((k, v))
            out.append(parse_value(lexer))
        return out
    if kind == "num":
        if isinstance(val, int):
            mark = lexer.mark()
            k2, v2 = lexer.next()
            if k2 == "num" and isinstance(v2, int):
                k3, v3 = lexer.next()
                if k3 == "kw" and v3 == "R":
                    return Ref(val, v2)
            lexer.reset(mark)
        return val
    if kind == "name":
        return Name(val)
    if kind in ("str", "hex"):
        return val
    if kind == "kw":
        if val == "true":
            return True
        if val == "false":
            return False
        if val == "null":
            return None
        return Keyword(val)
    return None


# --------------------------------------------------------------------------------------
# the document


class Pdf:
    """A PDF file, parsed into objects, with its pages' text available."""

    def __init__(self, data: bytes):
        self.data = data
        self.objects: dict[int, object] = {}
        self._scan()
        self._expand_object_streams()
        self._pages: list[dict] | None = None

    # -- objects -----------------------------------------------------------------

    def _scan(self) -> None:
        """Find every indirect object in the file and parse it.

        The objects are found by their headers rather than through the cross-reference
        table: a file with incremental updates carries several of those, and the last
        definition of an object number is the one in force.
        """
        data = self.data
        for match in _OBJ_RE.finditer(data):
            num = int(match.group(1))
            lexer = Lexer(data, match.end())
            value = parse_value(lexer)
            if isinstance(value, dict):
                # A stream? The keyword follows the dictionary, then the bytes.
                mark = lexer.mark()
                kind, val = lexer.next()
                if kind == "kw" and val == "stream":
                    value = self._read_stream(lexer, value)
                else:
                    lexer.reset(mark)
            self.objects[num] = value

    def _read_stream(self, lexer: Lexer, d: dict) -> Stream:
        """The raw bytes of a stream: from just after the keyword to /Length."""
        data = self.data
        # The keyword is followed by CRLF or LF.
        pos = lexer.pos
        if data[pos:pos + 2] == b"\r\n":
            pos += 2
        elif data[pos:pos + 1] in (b"\n", b"\r"):
            pos += 1
        length = d.get("Length")
        end = None
        if isinstance(length, int) and length >= 0:
            end = pos + length
        if end is None or end > len(data):
            # The length is an indirect reference (or lies): find the end keyword.
            close = data.find(b"endstream", pos)
            end = close if close != -1 else len(data)
        raw = data[pos:end]
        # Trim the EOL that precedes "endstream".
        if raw.endswith(b"\r\n"):
            raw = raw[:-2]
        elif raw.endswith(b"\n") or raw.endswith(b"\r"):
            raw = raw[:-1]
        lexer.pos = end
        return Stream(d, raw)

    def _expand_object_streams(self) -> None:
        """The objects packed inside an /ObjStm are objects too."""
        for num in list(self.objects):
            obj = self.objects[num]
            if not isinstance(obj, Stream) or obj.dict.get("Type") != "ObjStm":
                continue
            body = self.decode(obj)
            if not body:
                continue
            count = obj.dict.get("N")
            first = obj.dict.get("First")
            if not isinstance(count, int) or not isinstance(first, int):
                continue
            head = Lexer(body, 0)
            numbers = []
            for _ in range(count):
                k1, v1 = head.next()
                k2, v2 = head.next()
                if k1 != "num" or k2 != "num":
                    break
                numbers.append((int(v1), int(v2)))
            for obj_num, offset in numbers:
                if obj_num in self.objects and not isinstance(self.objects[obj_num], Stream):
                    continue  # a later definition wins
                lexer = Lexer(body, first + offset)
                self.objects[obj_num] = parse_value(lexer)

    # -- access ------------------------------------------------------------------

    def resolve(self, value):
        """Follow an indirect reference until a direct object comes out."""
        seen = 0
        while isinstance(value, Ref) and seen < 32:
            value = self.objects.get(value.num)
            seen += 1
        return value

    def get(self, d: dict, key: str):
        if not isinstance(d, dict):
            return None
        return self.resolve(d.get(key))

    def decode(self, stream) -> bytes:
        """A stream's bytes, inflated: FlateDecode, with the PNG/TIFF predictors."""
        if not isinstance(stream, Stream):
            return b""
        data = stream.raw
        filters = self.get(stream.dict, "Filter")
        if filters is None:
            return data
        if isinstance(filters, (Name, str)):
            filters = [filters]
        parms = self.get(stream.dict, "DecodeParms") or self.get(stream.dict, "DP")
        if not isinstance(parms, list):
            parms = [parms]
        for i, filt in enumerate(filters):
            filt = str(self.resolve(filt))
            parm = self.resolve(parms[i]) if i < len(parms) else None
            if filt in ("FlateDecode", "Fl"):
                try:
                    data = zlib.decompress(data)
                except zlib.error:
                    try:  # a truncated or slightly damaged stream
                        data = zlib.decompressobj().decompress(data)
                    except zlib.error:
                        return b""
            elif filt in ("ASCIIHexDecode", "AHx"):
                hexed = re.sub(rb"[^0-9A-Fa-f]", b"", data.split(b">")[0])
                if len(hexed) % 2:
                    hexed += b"0"
                data = bytes.fromhex(hexed.decode("ascii"))
            elif filt == "ASCII85Decode":
                import base64
                try:
                    data = base64.a85decode(data, adobe=True)
                except ValueError:
                    return b""
            else:  # DCTDecode, JPXDecode, CCITTFaxDecode: an image, not text
                return b""
            if isinstance(parm, dict):
                data = _unpredict(data, parm)
        return data

    # -- pages -------------------------------------------------------------------

    def pages(self) -> list[dict]:
        """The pages, in the order the book reads: {index, width, height, fonts}."""
        if self._pages is not None:
            return self._pages
        root = self._catalog()
        pages = []
        if root is not None:
            node = self.get(root, "Pages")
            self._walk_pages(node, pages, set())
        if not pages:  # no page tree: every /Type /Page object, in object order
            for num in sorted(self.objects):
                obj = self.objects[num]
                if isinstance(obj, dict) and obj.get("Type") == "Page":
                    pages.append(self._page(obj, len(pages)))
        self._pages = pages
        return pages

    def _catalog(self):
        for num in sorted(self.objects):
            obj = self.objects[num]
            if isinstance(obj, dict) and obj.get("Type") == "Catalog":
                return obj
        return None

    def _walk_pages(self, node, out: list, seen: set) -> None:
        node = self.resolve(node)
        if not isinstance(node, dict) or id(node) in seen:
            return
        seen.add(id(node))
        kids = self.get(node, "Kids")
        if isinstance(kids, list):
            for kid in kids:
                self._walk_pages(kid, out, seen)
            return
        if node.get("Type") == "Page" or "Contents" in node:
            out.append(self._page(node, len(out)))

    def _page(self, page: dict, index: int) -> dict:
        box = self.get(page, "MediaBox") or [0, 0, 612, 792]
        try:
            x0, y0, x1, y1 = (float(v) for v in box)
        except (TypeError, ValueError):
            x0, y0, x1, y1 = 0.0, 0.0, 612.0, 792.0
        resources = self.get(page, "Resources") or {}
        fonts = self._fonts_of(resources)
        xobjects = self._xobjects_of(resources)
        contents = self.get(page, "Contents")
        chunks = []
        for part in (contents if isinstance(contents, list) else [contents]):
            stream = self.resolve(part)
            if isinstance(stream, Stream):
                data = self.decode(stream)
                if data:
                    chunks.append(data)
        return {
            "index": index,
            "x0": x0, "y0": y0,
            "width": abs(x1 - x0), "height": abs(y1 - y0),
            "rotate": self.get(page, "Rotate") or 0,
            "fonts": fonts,
            "xobjects": xobjects,
            "pdf": self,
            "content": b"\n".join(chunks),
        }

    def _fonts_of(self, resources) -> dict:
        """The fonts a resource dictionary names: name → Font."""
        fonts = {}
        font_dict = self.get(resources, "Font") or {}
        if isinstance(font_dict, dict):
            for name, ref in font_dict.items():
                font = self.resolve(ref)
                if isinstance(font, dict):
                    fonts[str(name)] = Font(self, font)
        return fonts

    def _xobjects_of(self, resources) -> dict:
        """The form XObjects a resource dictionary names: name → the form."""
        out = {}
        xobjects = self.get(resources, "XObject") or {}
        if isinstance(xobjects, dict):
            for name, ref in xobjects.items():
                obj = self.resolve(ref)
                if isinstance(obj, Stream) and obj.dict.get("Subtype") == "Form":
                    out[str(name)] = obj
        return out

    def page_text(self, index: int) -> list[list[tuple[float, str]]]:
        """One page's text as lines: each line is [(x, text), …] left to right."""
        pages = self.pages()
        if index < 0 or index >= len(pages):
            return []
        return page_lines(pages[index])


def _unpredict(data: bytes, parm: dict) -> bytes:
    """Undo a PNG (or TIFF) predictor, which the cross-reference streams use."""
    predictor = parm.get("Predictor", 1)
    if not isinstance(predictor, int) or predictor < 2:
        return data
    colors = int(parm.get("Colors", 1) or 1)
    bpc = int(parm.get("BitsPerComponent", 8) or 8)
    columns = int(parm.get("Columns", 1) or 1)
    bpp = max(1, (colors * bpc + 7) // 8)
    row_len = (columns * colors * bpc + 7) // 8
    if predictor == 2:
        return data
    out = bytearray()
    prev = bytearray(row_len)
    for i in range(0, len(data) - row_len + 1, row_len):
        row = bytearray(data[i:i + row_len])
        filt = row[0]
        row = row[1:]
        for j in range(len(row)):
            left = row[j - bpp] if j >= bpp else 0
            up = prev[j]
            upleft = prev[j - bpp] if j >= bpp else 0
            if filt == 1:
                row[j] = (row[j] + left) & 0xFF
            elif filt == 2:
                row[j] = (row[j] + up) & 0xFF
            elif filt == 3:
                row[j] = (row[j] + ((left + up) >> 1)) & 0xFF
            elif filt == 4:
                p = left + up - upleft
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - upleft)
                pred = left if (pa <= pb and pa <= pc) else (up if pb <= pc else upleft)
                row[j] = (row[j] + pred) & 0xFF
        out += row
        prev = row
    return bytes(out)


# --------------------------------------------------------------------------------------
# fonts


class Font:
    """One font of a page: how its codes become characters, and how wide they are."""

    def __init__(self, pdf: "Pdf", d: dict):
        self.pdf = pdf
        self.dict = d
        self.subtype = str(pdf.get(d, "Subtype") or "")
        self.two_byte = self.subtype == "Type0"
        self.cmap = self._read_cmap()
        self.widths = self._read_widths()
        self.default_width = 500.0
        desc = pdf.get(d, "DescendantFonts")
        if isinstance(desc, list) and desc:
            child = pdf.resolve(desc[0])
            if isinstance(child, dict):
                self.dict = child
                self.default_width = float(pdf.get(child, "DW") or 1000.0)
                self.widths = self._read_cid_widths(child)
                if not self.cmap:
                    self.cmap = self._read_cmap_from(d)

    def _read_cmap(self) -> dict[int, str]:
        """The font's /ToUnicode map: glyph code → text."""
        stream = self.pdf.get(self.dict, "ToUnicode")
        if not isinstance(stream, Stream):
            return {}
        body = self.pdf.decode(stream)
        return parse_cmap(body)

    def _read_cmap_from(self, d: dict) -> dict[int, str]:
        stream = self.pdf.get(d, "ToUnicode")
        if not isinstance(stream, Stream):
            return {}
        return parse_cmap(self.pdf.decode(stream))

    def _read_widths(self) -> dict[int, float]:
        """A simple font's /Widths: character code → width in 1/1000 em."""
        widths = self.pdf.get(self.dict, "Widths")
        first = self.pdf.get(self.dict, "FirstChar")
        if not isinstance(widths, list) or not isinstance(first, int):
            return {}
        out = {}
        for i, w in enumerate(widths):
            w = self.pdf.resolve(w)
            if isinstance(w, (int, float)):
                out[first + i] = float(w)
        return out

    def _read_cid_widths(self, d: dict) -> dict[int, float]:
        """A CID font's /W: an array of (first code, last code, width) and (code, width)."""
        w = self.pdf.get(d, "W")
        if not isinstance(w, list):
            return {}
        out: dict[int, float] = {}
        i = 0
        while i < len(w):
            first = self.pdf.resolve(w[i])
            if i + 1 < len(w) and isinstance(self.pdf.resolve(w[i + 1]), list):
                items = self.pdf.resolve(w[i + 1])
                for j, width in enumerate(items):
                    width = self.pdf.resolve(width)
                    if isinstance(width, (int, float)) and isinstance(first, int):
                        out[first + j] = float(width)
                i += 2
            elif i + 2 < len(w):
                last = self.pdf.resolve(w[i + 1])
                width = self.pdf.resolve(w[i + 2])
                if isinstance(first, int) and isinstance(last, int) and isinstance(width, (int, float)):
                    for code in range(first, last + 1):
                        out[code] = float(width)
                i += 3
            else:
                break
        return out

    def decode(self, raw: bytes) -> str:
        """The characters of a shown string."""
        out = []
        if self.two_byte:
            for i in range(0, len(raw) - 1, 2):
                code = (raw[i] << 8) | raw[i + 1]
                out.append(self.cmap.get(code, ""))
        else:
            for byte in raw:
                out.append(self.cmap.get(byte, chr(byte) if 32 <= byte < 127 else ""))
        return "".join(out)

    def width(self, raw: bytes, size: float) -> float:
        """How wide a shown string is, in points."""
        total = 0.0
        if self.two_byte:
            for i in range(0, len(raw) - 1, 2):
                code = (raw[i] << 8) | raw[i + 1]
                total += self.widths.get(code, self.default_width)
        else:
            for byte in raw:
                total += self.widths.get(byte, self.default_width)
        return total * size / 1000.0


def parse_cmap(body: bytes) -> dict[int, str]:
    """A CMap's bfchar and bfrange sections: code → text."""
    out: dict[int, str] = {}
    if not body:
        return out
    text = body.decode("latin-1", "replace")
    for block in re.findall(r"beginbfchar(.*?)endbfchar", text, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", block):
            out[int(src, 16)] = _utf16be(dst)
    for block in re.findall(r"beginbfrange(.*?)endbfrange", text, re.S):
        for lo, hi, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            lo_i, hi_i = int(lo, 16), int(hi, 16)
            base = int(dst, 16)
            for step in range(min(hi_i - lo_i + 1, 65536)):
                out[lo_i + step] = chr(base + step) if base + step < 0x110000 else ""
        for lo, hi, items in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[(.*?)\]", block, re.S):
            lo_i = int(lo, 16)
            for step, dst in enumerate(re.findall(r"<([0-9A-Fa-f]*)>", items)):
                out[lo_i + step] = _utf16be(dst)
    return out


def _utf16be(hex_digits: str) -> str:
    """A CMap's UTF-16BE destination string."""
    if not hex_digits:
        return ""
    if len(hex_digits) % 4:
        hex_digits = hex_digits.ljust(len(hex_digits) + (4 - len(hex_digits) % 4), "0")
    out = []
    for i in range(0, len(hex_digits), 4):
        code = int(hex_digits[i:i + 4], 16)
        if 0xD800 <= code <= 0xDBFF and i + 4 < len(hex_digits):
            low = int(hex_digits[i + 4:i + 8], 16)
            out.append(chr(0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00)))
            i += 4
            continue
        out.append(chr(code))
    return "".join(out)


# --------------------------------------------------------------------------------------
# the content stream


@dataclass
class Item:
    """One piece of shown text: where it is on the page and what it says."""

    x: float
    y: float
    text: str
    width: float = 0.0   # how wide the piece is, in points
    size: float = 0.0    # the font size it was set in


def page_lines(page: dict, tolerance: float = 2.5) -> list[list[tuple[float, str]]]:
    """A page's text as lines, ordered top to bottom.

    A book that sets every letter on its own (as these reports do) comes out of the
    content stream as one piece per letter; the pieces of a line are therefore joined
    into runs, and a gap wide enough to be a space becomes one. Each run keeps its x,
    so a table's columns can be told apart.
    """
    items = page_items(page)
    lines: list[list[Item]] = []
    for item in items:
        if not item.text:
            continue
        for line in lines:
            if abs(line[0].y - item.y) <= tolerance:
                line.append(item)
                break
        else:
            lines.append([item])
    out = []
    for line in sorted(lines, key=lambda group: group[0].y):
        runs = _runs(sorted(line, key=lambda i: i.x))
        if runs:
            out.append(runs)
    return out


def _runs(pieces: list[Item]) -> list[tuple[float, str]]:
    """The pieces of one line as runs of text, each with the x it starts at.

    A piece that follows another closely is part of the same run (a word, a number);
    a piece that starts further along than a space's width opens a new one.
    """
    runs: list[list] = []
    end = None
    for piece in pieces:
        if not piece.text.strip():
            # A space the book spelled out as its own glyph.
            if runs and not runs[-1][1].endswith(" "):
                runs[-1][1] += " "
            end = piece.x + piece.width
            continue
        gap = piece.x - end if end is not None else 0.0
        if runs and piece.size and gap > 0.18 * piece.size:
            runs.append([piece.x, piece.text])
        elif runs:
            runs[-1][1] += piece.text
        else:
            runs.append([piece.x, piece.text])
        end = piece.x + piece.width
    return [(round(x, 1), t.strip()) for x, t in runs if t.strip()]


def page_items(page: dict) -> list[Item]:
    """Every piece of text on a page, with its position.

    The page's transformation matrix is followed, so the positions are where the text
    actually lands on the page: a book laid out with a flipped y (as most Indian
    government PDFs are) reads top to bottom like an ordinary page, and the columns of
    a table keep their order.
    """
    content = page.get("content") or b""
    if not content:
        return []
    fonts: dict[str, Font] = page.get("fonts") or {}
    items: list[Item] = []
    x0, y0 = page.get("x0", 0.0), page.get("y0", 0.0)
    height = page.get("height", 0.0)
    _walk(content, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0), fonts, page.get("xobjects") or {},
          page.get("pdf"), x0, y0, height, items, 0)
    return items


def _walk(content: bytes, ctm: tuple, fonts: dict, xobjects: dict, pdf, x0: float,
          y0: float, height: float, items: list[Item], depth: int) -> None:
    """Walk one content stream, recording the text it shows.

    A form XObject (a 'Do' operator) is walked too, with its own matrix applied: a
    report that lays a note out as a form flips it, and without the form's matrix the
    note's lines come out in the wrong order.
    """
    if depth > 6:
        return
    font: Font | None = None
    size = 12.0
    leading = 0.0
    tm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    saved: list = []

    lexer = Lexer(content, 0)
    stack: list = []
    while True:
        kind, value = lexer.next()
        if kind == "eof":
            break
        if kind != "kw":
            if kind in ("array_open", "dict_open"):
                lexer.push((kind, value))
                stack.append(parse_value(lexer))
            else:
                stack.append(value)
            continue
        op = str(value)
        if op == "q":
            saved.append(ctm)
        elif op == "Q":
            if saved:
                ctm = saved.pop()
        elif op == "cm" and len(stack) >= 6:
            ctm = _multiply(tuple(float(v or 0) for v in stack[-6:]), ctm)
        elif op == "Tf" and len(stack) >= 2:
            font = fonts.get(str(stack[-2]))
            size = float(stack[-1] or 0)
        elif op == "BT":
            tm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        elif op in ("Td", "TD") and len(stack) >= 2:
            tx, ty = float(stack[-2] or 0), float(stack[-1] or 0)
            tm = _multiply((1.0, 0.0, 0.0, 1.0, tx, ty), tm)
            if op == "TD":
                leading = -ty
        elif op == "Tm" and len(stack) >= 6:
            tm = tuple(float(v or 0) for v in stack[-6:])
        elif op == "TL" and stack:
            leading = float(stack[-1] or 0)
        elif op == "T*":
            tm = _multiply((1.0, 0.0, 0.0, 1.0, 0.0, -leading), tm)
        elif op == "Tj" and stack and isinstance(stack[-1], bytes):
            tm = _show(stack[-1], font, size, tm, ctm, x0, y0, height, items)
        elif op == "TJ" and stack and isinstance(stack[-1], list):
            for part in stack[-1]:
                if isinstance(part, bytes):
                    tm = _show(part, font, size, tm, ctm, x0, y0, height, items)
                elif isinstance(part, (int, float)):
                    tm = _multiply((1.0, 0.0, 0.0, 1.0, -part * size / 1000.0, 0.0), tm)
        elif op == "'" and stack and isinstance(stack[-1], bytes):
            tm = _multiply((1.0, 0.0, 0.0, 1.0, 0.0, -leading), tm)
            tm = _show(stack[-1], font, size, tm, ctm, x0, y0, height, items)
        elif op == "Do" and stack:
            _walk_form(str(stack[-1]), ctm, fonts, xobjects, pdf, x0, y0, height, items, depth)
        elif op == "BI":
            # An inline image: its binary data is not text. Skip to the end of it.
            _skip_inline_image(lexer)
        stack.clear()


def _walk_form(name: str, ctm: tuple, fonts: dict, xobjects: dict, pdf, x0: float,
               y0: float, height: float, items: list[Item], depth: int) -> None:
    """Walk a form XObject, with its own matrix applied."""
    form = xobjects.get(name)
    if form is None or pdf is None:
        return
    matrix = pdf.get(form.dict, "Matrix")
    if isinstance(matrix, list) and len(matrix) == 6:
        try:
            ctm = _multiply(tuple(float(v) for v in matrix), ctm)
        except (TypeError, ValueError):
            pass
    own = pdf._fonts_of(pdf.get(form.dict, "Resources") or {})
    merged = dict(fonts)
    merged.update(own)
    body = pdf.decode(form)
    if body:
        _walk(body, ctm, merged, xobjects, pdf, x0, y0, height, items, depth + 1)


def _multiply(m: tuple, n: tuple) -> tuple:
    """Two 2-D affine matrices, m × n (PDF's convention)."""
    a, b, c, d, e, f = m
    a2, b2, c2, d2, e2, f2 = n
    return (
        a * a2 + b * c2,
        a * b2 + b * d2,
        c * a2 + d * c2,
        c * b2 + d * d2,
        e * a2 + f * c2 + e2,
        e * b2 + f * d2 + f2,
    )


def _skip_inline_image(lexer: Lexer) -> None:
    """Jump past an inline image's binary data, up to its 'EI'."""
    data = lexer.buf
    start = lexer.pos
    marker = data.find(b"ID", start)
    if marker == -1:
        lexer.pos = len(data)
        return
    pos = marker + 2
    while True:
        end = data.find(b"EI", pos)
        if end == -1:
            lexer.pos = len(data)
            return
        before = data[end - 1] if end else 0
        after = data[end + 2:end + 3]
        if before in _WS and (not after or after in _WS or after in b"/[]<>("):
            lexer.pos = end + 2
            return
        pos = end + 2


def _show(raw: bytes, font: Font | None, size: float, tm: tuple, ctm: tuple,
          x0: float, y0: float, height: float, items: list[Item]) -> tuple:
    """Record a shown string and return the text matrix moved on by its width."""
    text = font.decode(raw) if font else raw.decode("latin-1", "replace")
    dev_x = tm[4] * ctm[0] + tm[5] * ctm[2] + ctm[4]
    dev_y = tm[4] * ctm[1] + tm[5] * ctm[3] + ctm[5]
    advance = font.width(raw, size) if font else len(raw) * size * 0.5
    # The advance is in text space; the page's matrix scales it.
    scale = (ctm[0] ** 2 + ctm[1] ** 2) ** 0.5 or 1.0
    if text.strip():
        # A y that grows downwards (a flipped matrix) is already the reading order.
        flipped = (ctm[0] * ctm[3] - ctm[1] * ctm[2]) < 0
        px = dev_x - x0
        py = (dev_y - y0) if flipped else height - (dev_y - y0)
        items.append(Item(px, py, text, advance * scale, size * scale))
    return _multiply((1.0, 0.0, 0.0, 1.0, advance, 0.0), tm)
