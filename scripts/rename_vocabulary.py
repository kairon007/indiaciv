"""One-shot rename of the usaciv vocabulary to indiaciv's.

Run once, from the repository root:  python scripts/rename_vocabulary.py

Order matters: the City View's industry "districts" move to "sector districts"
BEFORE the map's "counties" become "districts", so the two never collide.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Safety guard. This script rewrites files in place, so a wrong ROOT would rewrite the
# whole filesystem. Refuse to run unless ROOT really is the project root.
for marker in ("pyproject.toml", "pipeline", "web", "tests"):
    if not (ROOT / marker).exists():
        raise SystemExit(
            f"refusing to run: {ROOT} does not look like the project root "
            f"(missing {marker!r}). This script must live at <project>/scripts/rename_vocabulary.py."
        )

SKIP_DIRS = {".git", ".venv", "__pycache__", "node_modules", "scripts", ".superpowers"}
# The plan and spec describe the rename, so the mechanical rules would corrupt them
# (Task 11 would read "city_sectors.json" where it means the map's "districts.json").
SKIP_PATHS = {("docs", "superpowers")}
ROOT_SKIP = {"data"}          # the raw/interim caches, at the top level only
WRITE_SKIP = {"web/data"}     # generated output: files are renamed, never edited
TEXT_SUFFIXES = {".py", ".js", ".md", ".html", ".css", ".json", ".txt"}

# Phase 1: the City View's industry-district files move aside, so that "district" can
# mean the map unit without colliding with them. Only file names and the references to
# them are touched here.
PHASE1_FILE_STEMS = {
    "districts": "city_sectors",      # build/districts.py, cityView/districts.js, web/data/districts.json
    "test_districts": "test_city_sectors",
}
PHASE1_CONTENT = [
    (r"\bdistricts\.json\b", "city_sectors.json"),
    (r"\bdistricts\.js\b", "city_sectors.js"),
    (r"\bfrom pipeline\.build import districts\b", "from pipeline.build import city_sectors"),
    (r"\bfrom pipeline\.build import cities, districts\b", "from pipeline.build import cities, city_sectors"),
    (r"\bpipeline\.build\.districts\b", "pipeline.build.city_sectors"),
]

# Phase 2: the map's counties become districts, and the US-specific names go.
#
# `county`/`counties` and `cbsa` are renamed as bare identifiers, because they are
# data keys and field names. `fips` and `geoid` are renamed ONLY as string literals:
# `fips` is a local variable in a dozen modules and `code` is already a live variable
# in several of them (NAICS industry codes in the City View, for one), so renaming the
# bare identifier would shadow a parameter and break every lookup it feeds.
PHASE2_CONTENT = [
    (r"\bcounties\b", "districts"),
    (r"\bcounty\b", "district"),
    (r"\bCounties\b", "Districts"),
    (r"\bCounty\b", "District"),
    (r"\bCOUNTIES\b", "DISTRICTS"),
    (r"\bCOUNTY\b", "DISTRICT"),
    (r"\bcbsa\b", "mr"),
    (r"\bCBSA\b", "MR"),
    (r"\bmetropolitan area\b", "metropolitan region"),
    (r"\bMetropolitan Area\b", "Metropolitan Region"),
    (r"(['\"])fips\1", r"\1code\1"),
    (r"(['\"])geoid\1", r"\1district_code\1"),
]


def file_targets() -> list[Path]:
    out = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        parts = path.relative_to(ROOT).parts
        if parts[0] in ROOT_SKIP:
            continue
        if any(part in SKIP_DIRS for part in parts):
            continue
        if parts[:2] in SKIP_PATHS:
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        out.append(path)
    return out


def _is_writable(path: Path) -> bool:
    """Generated output (web/data) is renamed but never edited: it is rebuilt from scratch."""
    return not any(part == "data" for part in path.relative_to(ROOT).parts[1:])


def rename_files() -> list[tuple[Path, Path]]:
    """Two ordered passes.

    Pass A moves the City View's industry-district files aside (districts.* ->
    city_sectors.*). Pass B renames the map's counties.py to districts.py, which is only
    free once pass A has taken districts.py away. Doing them in one pass would collide.
    """
    targets = file_targets()
    pass_a, pass_b = [], []
    for path in targets:
        stem = path.stem
        if stem in PHASE1_FILE_STEMS:
            pass_a.append((path, path.with_name(PHASE1_FILE_STEMS[stem] + path.suffix)))
        elif stem == "counties":
            pass_b.append((path, path.with_name("districts" + path.suffix)))
        elif stem == "test_county_lenses":
            pass_b.append((path, path.with_name("test_district_lenses" + path.suffix)))
    for moves in (pass_a, pass_b):
        for old, new in moves:
            if new.exists():
                raise SystemExit(f"refusing to rename {old} -> {new}: {new} already exists")
            old.rename(new)
            print(f"renamed {old.relative_to(ROOT)} -> {new.relative_to(ROOT)}")
    return pass_a + pass_b


def rewrite_contents() -> int:
    changed = 0
    for path in file_targets():
        if not _is_writable(path):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        original = text
        for pattern, repl in PHASE1_CONTENT:
            text = re.sub(pattern, repl, text)
        for pattern, repl in PHASE2_CONTENT:
            text = re.sub(pattern, repl, text)
        if text != original:
            path.write_text(text, encoding="utf-8")
            changed += 1
    return changed


if __name__ == "__main__":
    moved = rename_files()
    n = rewrite_contents()
    print(f"renamed {len(moved)} files, rewrote {n} files")
