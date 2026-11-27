"""NITI Aayog's SDG-framework publications: the SDG India Index and the National MPI.

Two files, one publisher, and they answer two different questions.

**The SDG India Index 2023-24** carries the composite score of each of the 36 states
and union territories on the 17 goals and 113 indicators. It is fetched here, and it
is read here — and it yields nothing: the published file is 356 pages of images with
no text layer at all (23,920,880 bytes, HTTP 200, checked on 2026-11-27), and NITI
publishes no machine-readable file beside it (the dashboard's own data endpoints
answer 404). So the source reports **no** score rather than inventing one, and the
`sdg_score` lens is not built. The file is fetched anyway: the Almanac can then say
that the publisher's own file was fetched and read, and not merely that one was not
found.

**The National Multidimensional Poverty Index 2023** (the MPI Progress Review) has a
text layer, and it is read here. Each state's snapshot page carries the state's own
headcount ratio (the share of its people who are poor on three or more of the ten
indicators), the intensity of their poverty and the MPI value, for 2019-21 (NFHS-5)
and 2015-16 (NFHS-4). It is a **state-level** table: the report estimates the MPI
for the states and union territories and publishes the district figures as maps
rather than as numbers, so a district's MPI is not a number this build can carry.

**The poverty lens may and may not show.** The lens colours the states, and a
district reads `null` with the lens's caveat. A state's figure is never spread over
a district, and a state that the report leaves out is never given a neighbour's
figure.
"""

from __future__ import annotations

import re

from ..core.source import Source, SourceInfo
from ._pdf_text import Pdf
from ._resource_util import download_checked

# The index the composite score comes from, and the MPI report the poverty figures
# come from. Both are fetched from the publisher's own site.
SDG_FILE = "SDG_India_Index_2023-24.pdf"
MPI_FILE = "India-National-Multidimentional-Poverty-Index-2023.pdf"

URLS = {
    SDG_FILE: ("https://www.niti.gov.in/sites/default/files/2024-07/SDG_India_Index_2023-24.pdf",),
    MPI_FILE: ("https://www.niti.gov.in/sites/default/files/2023-08/India-National-Multidimentional-Poverty-Index-2023.pdf",),
}

VINTAGE = "NITI National MPI 2023"
SDG_VINTAGE = "NITI SDG India Index 2023-24"

# The two survey rounds the report compares. The lens shows the newer one.
LATEST_YEAR = "2019-21"
EARLIER_YEAR = "2015-16"

# A number in the report's tables: a percentage or a plain figure.
_NUMBER = re.compile(r"^-?\d+(?:\.\d+)?%?$")

# The labels a state's snapshot page prints around its headline table. The state's
# name runs up to the first of them.
LABELS = ("Bank Account", "Drinking Water", "Sanitation", "Housing", "Electricity",
           "Cooking Fuel", "School Attendance", "Assets", "Nutrition", "Maternal Health",
           "Child & Adolescent", "Years of Schooling", "Overview")

# The report's headline table: the year, then the headcount ratio, the intensity and
# the MPI value.
COLUMNS = ("headcount_ratio", "intensity", "mpi")


def _page_text(pdf: Pdf, index: int) -> str:
    """A page's text as one string, its pieces joined as the page prints them."""
    return "".join("".join(text for _, text in line) for line in pdf.page_text(index))


def _state_name(text: str) -> str | None:
    """The state a snapshot page is about: the name that follows "poverty in"."""
    marker = text.find("poverty in")
    if marker < 0:
        return None
    tail = text[marker + len("poverty in"):]
    cut = len(tail)
    for label in LABELS:
        found = tail.find(label)
        if found >= 0:
            cut = min(cut, found)
    name = tail[:cut].strip()
    if not name or len(name) > 40 or any(c.isdigit() or c == "%" for c in name):
        return None  # not a state's name: the sentence ran on into the text around it
    return name


def _figures(lines: list[list[tuple[float, str]]]) -> dict[str, list[float]] | None:
    """The report's headline figures: {year: [headcount ratio, intensity, MPI]}."""
    out = {}
    for line in lines:
        texts = [text.strip() for _, text in line]
        if not texts or not texts[0] in (LATEST_YEAR, EARLIER_YEAR):
            continue
        numbers = [text for text in texts[1:] if _NUMBER.match(text)]
        if len(numbers) != 3:
            continue  # the rural/urban table of the same page, which has six numbers
        out[texts[0]] = [float(number.rstrip("%")) for number in numbers]
    return out or None


def parse_states(pdf: Pdf) -> tuple[list[dict], dict | None]:
    """The states' figures, and India's own row.

    A page that carries the headline table but no readable state name is skipped and
    reported by the caller: a figure nobody can attribute to a state is not a figure
    this build may publish.
    """
    states, india, skipped = [], None, []
    for index in range(len(pdf.pages())):
        lines = pdf.page_text(index)
        figures = _figures(lines)
        if not figures or LATEST_YEAR not in figures:
            continue
        name = _state_name(_page_text(pdf, index))
        if not name:
            skipped.append(index)
            continue
        row = {"name": name, "year": LATEST_YEAR}
        row.update(dict(zip(COLUMNS, figures[LATEST_YEAR])))
        if EARLIER_YEAR in figures:
            row["earlier"] = dict(zip(COLUMNS, figures[EARLIER_YEAR]))
        if name == "India":
            india = row
        else:
            states.append(row)
    if skipped:
        print(f"    {len(skipped)} page(s) with a figure but no readable state name were skipped: {skipped}")
    return sorted(states, key=lambda row: row["name"]), india


def has_text(pdf: Pdf) -> bool:
    """True when the PDF carries a text layer at all."""
    for index in range(len(pdf.pages())):
        if pdf.page_text(index):
            return True
    return False


class NitiSdg(Source):
    info = SourceInfo(
        id="niti_sdg",
        title="NITI Aayog: the SDG India Index and the National Multidimensional Poverty Index",
        publisher="NITI Aayog (National Institution for Transforming India), Government of India",
        homepage="https://www.niti.gov.in/divisions/division/sustainable-development-goal",
        license="Government work (NITI Aayog); no use restrictions stated",
        description="NITI Aayog's own SDG-framework publications. The SDG India Index "
                    "2023-24 is fetched and read, and it carries no text layer (its 356 "
                    "pages are images), so no composite score is published; the National "
                    "Multidimensional Poverty Index 2023 is read for each state's headcount "
                    "ratio, intensity and MPI value.",
        used_for=["Multidimensional poverty by state", "SDG composite score (not machine-readable)"],
    )

    def fetch(self, force=False):
        for name, urls in URLS.items():
            for url in urls:
                if download_checked(self, url, name, force=force, magic=b"%PDF", binary=True, skip_errors=True):
                    break
            else:
                raise RuntimeError(f"{name} is not available from any of: {', '.join(urls)}")

    def process(self):
        index_path = self.raw_dir / SDG_FILE
        if not index_path.exists():
            raise FileNotFoundError(f"{SDG_FILE} is not cached – run: uv run python -m pipeline fetch niti_sdg")
        mpi_path = self.raw_dir / MPI_FILE
        if not mpi_path.exists():
            raise FileNotFoundError(f"{MPI_FILE} is not cached – run: uv run python -m pipeline fetch niti_sdg")

        index = Pdf(index_path.read_bytes())
        readable = has_text(index)
        print(f"    the SDG India Index carries {'a text layer' if readable else 'no text layer'}"
              + ("" if readable else ": its pages are images, so no composite score is published"))

        pdf = Pdf(mpi_path.read_bytes())
        states, india = parse_states(pdf)
        if not states:
            raise RuntimeError("the MPI report's state figures could not be read")
        headcounts = [row["headcount_ratio"] for row in states]
        print(f"    {len(states)} states, headcount ratios from {min(headcounts):.2f} % to {max(headcounts):.2f} %"
              + (f"; India {india['headcount_ratio']:.2f} %" if india else ""))
        return {
            "vintage": VINTAGE,
            "_files": [MPI_FILE, SDG_FILE],
            "states": states,
            "india": india,
            "sdg": {
                "vintage": SDG_VINTAGE,
                "readable": readable,
                "states": [],
                "note": ("the SDG India Index 2023-24 carries a text layer" if readable else
                         "the SDG India Index 2023-24 is published as 356 page images with no text layer, "
                         "and NITI publishes no machine-readable file beside it, so no composite score is "
                         "published here"),
            },
        }
