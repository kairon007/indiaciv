"""India's work, as the Periodic Labour Force Survey counted it.

The PLFS annual report is MoSPI's own account of the labour market: the unemployment
rate, and the share of India's workers in each NIC-2008 division of the economy.

**The report is a PDF, and its fonts are subsetted.** Every state-wise XLSX path
404s, so the annual report is the only way in. A subsetted font encodes each character
as its own glyph code, so reading the file as text finds nothing at all — not even the
string "NIC". The way out is the font's own `ToUnicode` CMap, which maps every glyph
code back to the character it stands for; `pipeline/sources/_pdf_text.py` walks the
content streams and does that mapping.

The tables this source reads:

* **Statement 14** (Summary of Findings) — the unemployment rate, for rural, urban and
  rural+urban, by sex, from the three survey years the report compares. India's own
  figure is the rural+urban "persons" column of 2023-24.
* **Appendix A, Table 26** — the NIC-2008 hierarchy (division, section, group, class)
  and the share of usually working persons in each, all India.
* **Appendix A, Table 27** — the NIC-2008 sections for each state and union territory.
* **Appendix B, "Description of Industry Sections"** — the names of the twenty-one
  NIC-2008 divisions.

**The report publishes shares, not counts.** Every industry table in it is a
*percentage distribution* of usually working persons; it publishes no number of
workers for an industry, and none is invented here. `jobs` therefore carries the
share, and `jobs_unit` says so. The division `U` has no sample at all (the report
says so), and it is `null` — never `0`.
"""

from __future__ import annotations

import re

from ..core.source import Source, SourceInfo
from ._pdf_text import Pdf
from ._resource_util import download_checked

FILE = "AnnualReport_PLFS2023-24L2.pdf"

# The MoSPI host answers on "www."; the bare host answers for the SDP workbook but not
# for this one. The report is a PDF and the publisher serves it as one, so the file is
# checked for its PDF magic before it is kept.
URLS = (
    "https://www.mospi.gov.in/sites/default/files/publication_reports/AnnualReport_PLFS2023-24L2.pdf",
)

VINTAGE = "PLFS 2023-24"

# The NIC-2008 divisions, A to U. There are twenty-one: every division has exactly
# one section, so the report's "Section A: …" description names the divisions too.
DIVISIONS = "ABCDEFGHIJKLMNOPQRSTU"

# The share of India's usually working persons (usual status ps+ss, rural+urban,
# persons) that PLFS 2023-24 records in each NIC-2008 division.
JOBS_UNIT = ("percent of India's usually working persons (usual status ps+ss, "
             "rural+urban, persons) in the division")
JOBS_NOTE = ("PLFS publishes the percentage distribution of usually working persons by "
             "NIC-2008 division, not a number of workers for each; the shares are "
             "published here as they stand. Division U (Activities of "
             "extraterritorial organizations and bodies) had no sample in 2023-24 and "
             "is left empty.")

_NUMBER = re.compile(r"^-?\d+(?:\.\d+)?$")


def _numbers(line: list[tuple[float, str]]) -> list[float]:
    """The numbers of a line, in the order they are printed."""
    out = []
    for _, text in line:
        if _NUMBER.match(text):
            out.append(float(text))
    return out


def _page_text(pdf: Pdf, index: int) -> str:
    """A page's text as one string."""
    return " ".join(t for line in pdf.page_text(index) for _, t in line)


def _find_page(pdf: Pdf, needle: str) -> int:
    """The first page whose text holds `needle`; -1 when there is none."""
    for index in range(len(pdf.pages())):
        if needle in _page_text(pdf, index):
            return index
    return -1


def _find_pages(pdf: Pdf, needle: str) -> list[int]:
    """Every page whose text holds `needle`."""
    return [i for i in range(len(pdf.pages())) if needle in _page_text(pdf, i)]


# ---------------------------------------------------------------- the tables


def division_names(pdf: Pdf) -> dict[str, str]:
    """The name of each NIC-2008 division, from the report's own description.

    The description is a paragraph in Appendix B, laid out on a page that also carries
    a table, and the two run in opposite directions on it. The paragraph is therefore
    read in whichever direction makes it read continuously, and the parse is only
    accepted when it yields all twenty-one divisions in order.
    """
    for index in _find_pages(pdf, "Description of Industry Sections"):
        lines = pdf.page_text(index)
        start = next((n for n, line in enumerate(lines)
                      if "Description of Industry Sections:" in " ".join(t for _, t in line)), None)
        if start is None:
            continue
        for step in (-1, 1):
            names = _parse_sections(_paragraph(lines, start, step))
            if list(names) == list(DIVISIONS):
                return names
    raise RuntimeError("the report's description of the NIC-2008 sections could not be read")


def _paragraph(lines: list, start: int, step: int) -> str:
    """The description paragraph, read from `start` in the given direction.

    The paragraph ends where a note begins, so the walk stops at the first line that
    starts with "Note".
    """
    out = []
    n = start
    while 0 <= n < len(lines):
        text = " ".join(t for _, t in lines[n])
        if n != start and text.startswith("Note"):
            break
        out.append(text)
        n += step
    return " ".join(out)


def _parse_sections(text: str) -> dict[str, str]:
    """`Section A: … Section B: …` → {A: name, B: name}."""
    marks = [(m.group(1), m.start(), m.end()) for m in re.finditer(r"Section ([A-U]):", text)]
    names = {}
    for i, (letter, _, start) in enumerate(marks):
        end = marks[i + 1][1] if i + 1 < len(marks) else len(text)
        name = text[start:end].strip().rstrip(",.").strip()
        if name and letter not in names:
            names[letter] = name
    return names


def division_shares(pdf: Pdf) -> dict[str, float | None]:
    """The share of usually working persons in each NIC-2008 division, all India.

    Appendix A's Table 26 prints the whole NIC-2008 hierarchy; the division rows are
    the ones whose code is a single letter. The share taken is the last column: the
    rural+urban "persons" share.
    """
    pages = _find_pages(pdf, "Table (26):")
    if not pages:
        raise RuntimeError("Appendix A's Table 26 is not in the report")
    shares: dict[str, float | None] = {}
    for index in pages:
        for line in pdf.page_text(index):
            if not line:
                continue
            label = line[0][1]
            if len(label) != 1 or label not in DIVISIONS or label in shares:
                continue
            numbers = _numbers(line[1:])
            if len(numbers) != 9:
                raise RuntimeError(
                    f"Table 26's row for division {label} holds {len(numbers)} values, not 9")
            shares[label] = numbers[-1]
    # A division the report leaves out had no sample: it stays missing, never zero.
    missing = [d for d in DIVISIONS if d not in shares]
    for division in missing:
        shares[division] = None
    return {d: shares[d] for d in DIVISIONS}


def unemployment_rate(pdf: Pdf) -> float | None:
    """India's unemployment rate, PLFS 2023-24, usual status (ps+ss).

    Statement 14 gives the rate for rural, urban and rural+urban, by sex, for the
    three survey years the report compares. India's own figure is the rural+urban
    "persons" column of 2023-24 — the third value of that row.
    """
    for index in _find_pages(pdf, "Statement"):
        lines = pdf.page_text(index)
        text = [" ".join(t for _, t in line) for line in lines]
        if not any("Unemployment" in t and "rate" in t for t in text):
            continue
        try:
            start = next(n for n, t in enumerate(text) if t.strip() == "rural+urban")
        except StopIteration:
            continue
        for t in text[start:start + 12]:
            if t.startswith("usual") and "status" in t:
                numbers = _numbers([(0, w) for w in t.split()])
                if len(numbers) == 9:
                    return numbers[2] / 100
    raise RuntimeError("Statement 14's unemployment rate could not be read")


class Plfs(Source):
    info = SourceInfo(
        id="plfs",
        title="Periodic Labour Force Survey annual report 2023-24",
        publisher="Ministry of Statistics & Programme Implementation (MoSPI), Government of India",
        homepage="https://www.mospi.gov.in/statistical-year-book-india/periodic-labour-force-survey-publication",
        license="Government work (MoSPI); no use restrictions stated",
        description="MoSPI's Periodic Labour Force Survey annual report: the unemployment rate "
                    "and the share of India's workers in each NIC-2008 division of the economy, "
                    "for rural and urban India and for each state and union territory. The report "
                    "is published as a PDF whose fonts are subsetted, so the tables are read "
                    "through each font's ToUnicode map.",
        used_for=["National unemployment rate", "Workers by NIC-2008 division", "NIC-2008 industry list"],
    )

    def fetch(self, force=False):
        for url in URLS:
            if download_checked(self, url, FILE, force=force, magic=b"%PDF", binary=True, skip_errors=True):
                return
        raise RuntimeError(f"the PLFS annual report is not available from any of: {', '.join(URLS)}")

    def process(self):
        path = self.raw_dir / FILE
        if not path.exists():
            raise FileNotFoundError(f"{FILE} is not cached – run: uv run python -m pipeline fetch plfs")
        pdf = Pdf(path.read_bytes())
        names = division_names(pdf)
        shares = division_shares(pdf)
        rate = unemployment_rate(pdf)
        total = sum(v for v in shares.values() if v is not None)
        print(f"    {len(names)} NIC-2008 divisions, {len(shares) - sum(1 for v in shares.values() if v is None)} "
              f"with a sample; the shares add up to {total:.2f} %")
        print(f"    the unemployment rate is {rate * 100:.1f} % (PLFS 2023-24, usual status, rural+urban)")
        return {
            "vintage": VINTAGE,
            "_files": [FILE],
            "unemployment": rate,
            "industries": names,
            "jobs": shares,
            "jobs_unit": JOBS_UNIT,
            "jobs_note": JOBS_NOTE,
        }
