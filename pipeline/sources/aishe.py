"""India's higher education, as the All India Survey on Higher Education counted it.

AISHE is the Ministry of Education's own survey of every university, college and
stand-alone institution in the country. It is the source of the **Science** yield: the
number of higher-education institutions, and the students in them.

**The report is a PDF.** The Ministry publishes the final report as a PDF on its
content CDN, linked from `https://aishe.gov.in/aishe-final-report/`; the survey's
own dashboard is a web application whose tables are not a file that can be cited. The
PDF's fonts are subsetted, so the tables are read through each font's `ToUnicode` map
(`pipeline/sources/_pdf_text.py`).

The table this source reads is **Table 1(a)**: the number of institutions registered
and responded to the survey in each state and union territory — universities,
colleges, stand-alone institutions and all institutions together — and, in its
All-India row, the country's own total.
"""

from __future__ import annotations

import re

from ..core.source import Source, SourceInfo
from ._pdf_text import Pdf
from ._resource_util import download_checked

FILE = "AISHE_2023-24_final_report.pdf"

# The Ministry's content CDN, where the AISHE final report 2023-24 lives. It is the
# file the report page links to, and it is a PDF.
URLS = (
    "https://cdnbbsr.s3waas.gov.in/s392049debbe566ca5782a3045cf300a3c/uploads/2026/07/202607131602421770.pdf",
)

VINTAGE = "AISHE 2023-24"

# The table's columns: universities, colleges, stand-alone institutions and all
# institutions, each with the number registered, the number responded and the response
# rate. The last two numbers of a row are the all-institutions count.
_NUMBER = re.compile(r"^-?[\d,]+(?:\.\d+)?%?$")
# The executive summary's own sentence on the enrolment.
_ENROLMENT = re.compile(r"[Ss]tudent enrolment reached ([\d.]+) crores?")


def _number(text: str) -> float | None:
    """A number the table prints: "1,289" or "99%"."""
    if not _NUMBER.match(text):
        return None
    try:
        return float(text.rstrip("%").replace(",", ""))
    except ValueError:
        return None


def _page_text(pdf: Pdf, index: int) -> str:
    """A page's text as one string."""
    return " ".join(t for line in pdf.page_text(index) for _, t in line)


def _find_page(pdf: Pdf, needle: str) -> int:
    """The first page whose text holds `needle`; -1 when there is none."""
    for index in range(len(pdf.pages())):
        if needle in _page_text(pdf, index):
            return index
    return -1


def _rows(lines: list[list[tuple[float, str]]]) -> list[tuple[str, list[float]]]:
    """The table's rows: (state name, the numbers of the row).

    A row starts with its serial number, then its name, then its numbers. A name too
    long for the column is set above and below its row, so a row without a name of its
    own borrows the text of the lines around it. The country's own row carries no
    serial number: it is the row whose name is the country.
    """
    out = []
    for i, line in enumerate(lines):
        if not line:
            continue
        label = [(x, t) for x, t in line if x < 155]
        if not label:
            continue
        serial = label[0][0] <= 50 and label[0][1].isdigit()
        country = not serial and "all-india" in " ".join(t for _, t in label).lower()
        if not serial and not country:
            continue
        name = " ".join(t for x, t in label if x > 50)
        numbers = [_number(t) for x, t in line if x >= 155]
        numbers = [n for n in numbers if n is not None]
        if not name:
            name = _borrowed_name(lines, i)
        name = name.strip().rstrip("*").strip()
        if not name or name.isdigit():
            continue  # the header's column numbers are not a row
        out.append((name, numbers))
    return out


def _borrowed_name(lines: list[list[tuple[float, str]]], index: int) -> str:
    """The name of a row whose name is set around it, not in it."""
    parts = []
    for j in (index - 1, index + 1):
        if not 0 <= j < len(lines) or not lines[j]:
            continue
        if lines[j][0][0] <= 50:  # another row's serial number: not part of the name
            continue
        text = " ".join(t for x, t in lines[j] if 50 <= x < 155)
        if text:
            parts.append(text)
    return " ".join(parts)


def institution_counts(pdf: Pdf) -> tuple[dict[str, int], dict[str, int], int, int]:
    """The institution counts: (responded per state, registered per state, national
    responded, national registered).

    The counts are the institutions that **responded** to the survey — the ones the
    report's analysis is based on — with the registered count alongside them.
    """
    index = _find_page(pdf, "States/UTs-wiseTotal Number")
    if index == -1:
        index = _find_page(pdf, "Total Number of Institutions Registered")
    if index == -1:
        raise RuntimeError("Table 1(a), the state-wise institution counts, is not in the report")
    responded: dict[str, int] = {}
    registered: dict[str, int] = {}
    national = None
    for name, numbers in _rows(pdf.page_text(index)):
        if len(numbers) < 4:
            continue
        reg, resp = int(numbers[-3]), int(numbers[-2])
        if name.lower().startswith("all-india"):
            national = (resp, reg)
            continue
        responded[name] = resp
        registered[name] = reg
    if national is None:
        raise RuntimeError("Table 1(a) has no All-India row")
    return responded, registered, national[0], national[1]


def enrolment(pdf: Pdf) -> int | None:
    """The students enrolled in higher education, from the report's own summary."""
    for index in range(len(pdf.pages())):
        match = _ENROLMENT.search(_page_text(pdf, index))
        if match:
            return int(round(float(match.group(1)) * 10_000_000))
    return None


class Aishe(Source):
    info = SourceInfo(
        id="aishe",
        title="All India Survey on Higher Education 2023-24: the final report",
        publisher="Ministry of Education, Government of India",
        homepage="https://aishe.gov.in/aishe-final-report/",
        license="Government work (Ministry of Education); no use restrictions stated",
        description="The Ministry of Education's own survey of every university, college "
                    "and stand-alone institution in India for 2023-24: how many are "
                    "registered, how many responded to the survey, and how many students "
                    "are enrolled in them. The report is published as a PDF whose fonts "
                    "are subsetted, so the tables are read through each font's ToUnicode map.",
        used_for=["Higher-education institutions (the Science yield)", "Higher-education enrolment"],
    )

    def fetch(self, force=False):
        for url in URLS:
            if download_checked(self, url, FILE, force=force, magic=b"%PDF", binary=True, skip_errors=True):
                return
        raise RuntimeError(f"the AISHE final report is not available from any of: {', '.join(URLS)}")

    def process(self):
        path = self.raw_dir / FILE
        if not path.exists():
            raise FileNotFoundError(f"{FILE} is not cached – run: uv run python -m pipeline fetch aishe")
        pdf = Pdf(path.read_bytes())
        responded, registered, national, national_registered = institution_counts(pdf)
        students = enrolment(pdf)
        total = sum(responded.values())
        print(f"    {len(responded)} states and union territories, {national} institutions responded"
              f" ({national_registered} registered)")
        if total != national:
            print(f"    ! the states hold {total} institutions, the All-India row says {national}"
                  f" — a difference of {total - national:+d}")
        if students is not None:
            print(f"    {students:,} students enrolled")
        return {
            "vintage": VINTAGE,
            "_files": [FILE],
            "institutions": national,
            "institutions_registered": national_registered,
            "enrolment": students,
            "by_state": responded,
            "registered_by_state": registered,
        }
