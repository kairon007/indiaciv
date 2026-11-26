# indiaciv Plan 1 — The Map of India

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the `usaciv` engine into `indiaciv` and make it draw India — painted hex terrain, 36 states and union territories, ~640 districts, rivers, lakes and land cover — with no economic data yet.

**Architecture:** `indiaciv` is a sibling copy of `usaciv` whose engine (hex grid, hex geometry, fetch/provenance, atomic store) is left byte-identical, while every country-specific source, builder and string is replaced. The geographic spine is: geoBoundaries ADM1 for states, Census 2011 district polygons for districts, ETOPO1 for relief, Natural Earth for foreign land and rivers, and a Geofabrik OSM extract for land cover and map layers. A new stdlib shapefile/DBF reader in `core/geo.py` unlocks both the Census polygons and the OSM extract without adding a dependency.

**Tech Stack:** Python 3.11+ (standard library only), ES modules + Canvas 2D in the browser (no framework, no npm, no build step), `uv` for the Python runtime, `unittest` for tests.

**Spec:** `docs/superpowers/specs/2026-11-26-indiaciv-design.md`

## Global Constraints

- **One dependency: `rasterio`,** for the ESA WorldCover land cover (Task 11). Everything else is
  standard-library-only; `pyproject.toml` grows exactly one entry.
- **`usaciv` at `/Users/amitkairon/Downloads/usaciv` is never modified.** It stays a working, independently runnable US build. `indiaciv` lives at `/Users/amitkairon/Downloads/indiaciv`.
- **`null` never means `0`.** Missing data stays missing, everywhere, in every file.
- **Hex geometry is mirrored in two places.** `pipeline/core/hexgrid.py` and `web/js/hex.js` must stay in lockstep. Any change to one requires the same change to the other in the same task.
- **The projection is mirrored in two places as well.** `pipeline/core/geo.py`'s `Albers` constants and `web/js/render/art/terrain.js`'s `ALBERS` must agree — the terrain art uses them to compute each hex's lon/lat, and `world.json` does **not** carry the projection, so the JavaScript copy is the live one for the shipped map. `tests/test_india_geometry.py` guards the pair.
- **Every figure carries a vintage string** naming the publisher and year it came from.
- **Every source registers a `SourceInfo`** with `id`, `title`, `publisher`, `homepage`, `license`, `description` and `used_for`. The Almanac is generated from these; a source without one is invisible to the user.
- **Downloads go through `Source.download()`** so the provenance manifest (URL, sha256, size, date) is recorded. Never use `urllib` directly in a source.
- **Interim files are written with `save_interim()`** and read with `load_interim()`; web files with `write_web()`.
- **A builder declares `REQUIRES` and `PRODUCES`** and may define `check(web_dir) -> list[(level, message)]` with level in `PASS`/`NOTE`/`WARN`/`FAIL`. It never edits `pipeline/check.py`.
- **Stage only the files you changed — never `git add -A`.** Other workers' in-flight work shares this
  working tree, and a blanket `git add -A` sweeps it into your commit. Name the paths explicitly.
- **Commit after every task**, using a conventional-commit message: `feat(scope): …`, `fix(scope): …`,
  `chore(scope): …`, `refactor(scope): …`, `docs(scope): …` or `test(scope): …`. The scope in
  parentheses is optional, but the type prefix is not.

## Roadmap — the three plans of Stage 1

| Plan | Subject | Ends with |
|---|---|---|
| **1 (this one)** | The map of India | A served hex map of India with terrain, states, districts, rivers, lakes, land cover |
| **2** | India in numbers | Census PCA, GSDP, PLFS, AISHE, NITI → districts, cities, yields, lenses, top bar, City View |
| **3** | India in detail | OSM tiles, CEA/GEM/AAI/ports, UNESCO/parks/ASI → roads, rail, ports, airports, power, wonders, advisors, Almanac |

Plan 1 must leave `usaciv`'s engine files byte-identical wherever possible, so that Plan 2 and Plan 3 diff cleanly.

---

## File Structure

**Created in `indiaciv`:**

| Path | Responsibility |
|---|---|
| `pipeline/core/shapefile.py` | Stdlib reader for ESRI shapefile + DBF: geometry → GeoJSON-shaped dicts, attribute rows → dicts |
| `pipeline/sources/india_boundaries.py` | geoBoundaries ADM1: 36 states and union territories |
| `pipeline/sources/india_districts.py` | Census 2011 district polygons (640 districts) |
| `pipeline/sources/osm_vector.py` | Geofabrik OSM extract: roads, rail, water, landuse, natural, places, airports, POIs, buildings |
| `pipeline/build/world.py` (rewritten) | The map: grid, projection, land/water, relief, land cover, states, districts, rivers, lakes |
| `pipeline/build/india_cover.py` | OSM landuse → usaciv land-cover ids and per-hex shares |
| `tests/test_shapefile.py` | Shapefile/DBF reader tests against a tiny synthetic fixture |
| `tests/test_india_geometry.py` | India Albers round-trip, grid size, district/state cross-references |
| `tests/fixtures/` | Small hand-built shapefile + DBF written by the test itself |

**Modified in `indiaciv`:** `pipeline/core/geo.py` (Albers constants), `pipeline/sources/etopo.py` and `natural_earth.py` (bboxes), `pipeline/check.py` (India vocabulary), `web/js/**` (vocabulary + country copy), `pyproject.toml`, `README.md`, `.gitignore`, `docs/DATA_CONTRACTS.md`.

---

### Task 1: Fork the project and start its git history

**Files:**
- Create: `/Users/amitkairon/Downloads/indiaciv/` (whole copy of `usaciv`)
- Modify: `indiaciv/pyproject.toml`, `indiaciv/.gitignore`, `indiaciv/README.md`

**Interfaces:**
- Consumes: nothing.
- Produces: a git repository at `/Users/amitkairon/Downloads/indiaciv` with a clean baseline commit, and `uv run python -m pipeline list` working.

- [ ] **Step 1: Copy the project, excluding caches and the US build output**

```bash
cd /Users/amitkairon/Downloads
rm -rf indiaciv
rsync -a --exclude 'data/raw' --exclude 'data/interim' --exclude '.venv' \
      --exclude '__pycache__' --exclude 'usaciv.zip' \
      --exclude 'web/data/' \
      usaciv/ indiaciv/
mkdir -p indiaciv/web/data indiaciv/data/raw indiaciv/data/interim
```

The US `web/data/*.json` is deliberately **not** copied: it describes the United States, and a stale file in `web/data/` would make `pipeline check` report nonsense. `usaciv/web/data/` stays intact as the reference build.

- [ ] **Step 2: Copy the design spec and this plan into the new project**

The build work happens in `indiaciv`, so its own copy of the spec and plan travels with it
(the SDD tooling resolves its workspace from the git root that contains the plan).

```bash
mkdir -p /Users/amitkairon/Downloads/indiaciv/docs/superpowers/specs
mkdir -p /Users/amitkairon/Downloads/indiaciv/docs/superpowers/plans
cp /Users/amitkairon/Downloads/usaciv/docs/superpowers/specs/2026-11-26-indiaciv-design.md \
   /Users/amitkairon/Downloads/indiaciv/docs/superpowers/specs/
cp /Users/amitkairon/Downloads/usaciv/docs/superpowers/plans/2026-11-26-indiaciv-1-map.md \
   /Users/amitkairon/Downloads/indiaciv/docs/superpowers/plans/
```

- [ ] **Step 3: Point the project metadata at India**

In `indiaciv/pyproject.toml`, replace:

```toml
name = "usaciv"
version = "0.1.0"
description = "A Civilization-style visualizer of the real United States"
```

with:

```toml
name = "indiaciv"
version = "0.1.0"
description = "A Civilization-style visualizer of the real India"
```

- [ ] **Step 4: Update .gitignore**

In `indiaciv/.gitignore`, replace the line `usaciv.zip` with `indiaciv.zip`. Leave every other line alone.

- [ ] **Step 5: Start the git history**

```bash
cd /Users/amitkairon/Downloads/indiaciv
git init -q
git add -A
git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "chore: fork usaciv as indiaciv"
git log --oneline
```

Expected: one commit, `chore: fork usaciv as indiaciv`.

- [ ] **Step 6: Verify the CLI still runs in the new home**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m pipeline list
```

Expected: the source and builder registry prints (the US source names still appear — they are replaced in Tasks 5–8). No traceback.

- [ ] **Step 7: Commit**

```bash
git add -A && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "chore: rename package to indiaciv"
```

---

### Task 2: Rename the vocabulary — county → district, CBSA → MR

**Files:**
- Create: `indiaciv/scripts/rename_vocabulary.py`
- Modify: every file under `indiaciv/pipeline/`, `indiaciv/web/js/`, `indiaciv/tests/`, `indiaciv/docs/DATA_CONTRACTS.md` that mentions the renamed terms
- Rename: `indiaciv/pipeline/build/counties.py` → `indiaciv/pipeline/build/districts.py`; `indiaciv/pipeline/build/districts.py` → `indiaciv/pipeline/build/city_sectors.py`; `indiaciv/web/js/ext/cityView/districts.js` → `indiaciv/web/js/ext/cityView/city_sectors.js`; `indiaciv/tests/test_districts.py` → `indiaciv/tests/test_city_sectors.py`; `indiaciv/tests/test_county_lenses.py` → `indiaciv/tests/test_district_lenses.py`
- Not renamed: `indiaciv/pipeline/sources/cbsa_delineation.py`. It is a **US-only** source (the OMB metropolitan-area delineation files) with no Indian equivalent; its source id is referenced in 15 places across 9 files, so renaming it alone would break those references. Plan 2 **deletes** it along with the other US sources rather than renaming it.

**Interfaces:**
- Consumes: nothing (pure rename).
- Produces: the whole codebase speaks `district` (map unit), `sector_district` (City View industry unit) and `mr` (Metropolitan Region). Later plans rely on these names.

**Why this order matters:** `usaciv` uses the word "districts" for **two different things** — counties on the map, and industry districts inside a city. In `indiaciv` the map unit becomes "district", so the City View unit must move out of the way **first**. Getting this backwards collides two files onto one name.

- [ ] **Step 1: Write the rename script**

Create `indiaciv/scripts/rename_vocabulary.py`:

```python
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
# (Task 12 would read "city_sectors.json" where it means the map's "districts.json").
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
```

- [ ] **Step 2: Run the rename**

```bash
cd /Users/amitkairon/Downloads/indiaciv
python3 scripts/rename_vocabulary.py
```

Expected output:

```
renamed tests/test_districts.py -> tests/test_city_sectors.py
renamed web/data/districts.json -> web/data/city_sectors.json
renamed web/js/ext/cityView/districts.js -> web/js/ext/cityView/city_sectors.js
renamed pipeline/build/districts.py -> pipeline/build/city_sectors.py
renamed tests/test_county_lenses.py -> tests/test_district_lenses.py
renamed web/data/counties.json -> web/data/districts.json
renamed pipeline/build/counties.py -> pipeline/build/districts.py
renamed 7 files, rewrote 74 files
```

**`web/data/` is empty in `indiaciv`** — Task 1 deliberately did not copy the US build
output across — so only the five non-`web/data` lines appear:

```
renamed tests/test_districts.py -> tests/test_city_sectors.py
renamed web/js/ext/cityView/districts.js -> web/js/ext/cityView/city_sectors.js
renamed pipeline/build/districts.py -> pipeline/build/city_sectors.py
renamed tests/test_county_lenses.py -> tests/test_district_lenses.py
renamed pipeline/build/counties.py -> pipeline/build/districts.py
renamed 5 files, rewrote 74 files
```

The script refuses to run unless `ROOT` really is the project root — it checks for
`pyproject.toml`, `pipeline`, `web` and `tests` — because it rewrites files in place.

- [ ] **Step 3: Fix the two leftovers Task 1 left behind**

The Task 1 review found two things the plan did not cover, which belong here because
they are the same kind of rename-and-cleanup work:

**a. The packaging command still writes the US project's filenames.**
`indiaciv/pipeline/package.py` builds `usaciv.zip` and `usaciv-source.zip`, but the new
`.gitignore` ignores `indiaciv.zip`. Rename the outputs:

```bash
cd /Users/amitkairon/Downloads/indiaciv
grep -n "usaciv" pipeline/package.py
```

Replace every `usaciv.zip` with `indiaciv.zip` and every `usaciv-source.zip` with
`indiaciv-source.zip`, including the names in the module docstring and in the printed
output. Then check nothing else in the tree still names the old project:

```bash
grep -rn "usaciv" pipeline/ web/ --include=*.py --include=*.js --include=*.html | head
```

Expected: no hits. (`docs/`, `README.md` and `.idea/` still say "usaciv" and are Task 14's
business.)

**b. A 124 KB JetBrains IDE cache is tracked.** `.idea/caches/` was swept into the root
commit by `git add -A`, and it churns on every IDE run. Untrack it:

```bash
cd /Users/amitkairon/Downloads/indiaciv
printf '/caches/\n' >> .idea/.gitignore
git rm -r --cached -q .idea/caches
git add -A
git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "chore: untrack the IDE cache"
```

Expected: `.idea/caches/` is gone from `git ls-files` and the directory still exists on disk.

- [ ] **Step 4: Check that each module writes the file it claims**

The two-pass rename exists because `districts.py` and `counties.py` both want to be called
`districts.py`. Confirm the result:

```bash
cd /Users/amitkairon/Downloads/indiaciv
grep -n 'PRODUCES' pipeline/build/districts.py pipeline/build/city_sectors.py
grep -n 'write_web(' pipeline/build/districts.py pipeline/build/city_sectors.py
```

Expected: `districts.py` produces and writes `districts.json`; `city_sectors.py` produces
and writes `city_sectors.json`. If either is swapped, the map's district table and the City
View's sector table would be written over each other.

- [ ] **Step 5: Check that no US vocabulary survives**

```bash
cd /Users/amitkairon/Downloads/indiaciv
grep -rn --include=*.py --include=*.js -iE '\bcounties\b|\bcbsa\b' pipeline web/js | head -20
```

Expected: **no output**. The rename also turns the data keys `"fips"` → `"code"` and
`"geoid"` → `"district_code"`, and the bare `fips` variables keep their names on purpose:
`code` is already a live variable in several modules (NAICS industry codes in the City
View, for one), and renaming a parameter to `code` there would shadow it with an inner
loop variable and silently break every lookup.

- [ ] **Step 6: Run the test suite**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m unittest discover -s tests 2>&1 | tail -5
```

Expected: `Ran 176 tests … OK` — the same count and the same result as `usaciv` before the
rename. If the count drops, a test module failed to import: check that
`tests/test_city_sectors.py` says `from pipeline.build import city_sectors as D`.

> **Baseline capture.** Before the rename, run `uv run python -m unittest discover -s tests 2>&1 | tail -5`
> inside `usaciv` and keep the output. The rename must not change the test count or the
> pass/fail set.

- [ ] **Step 7: Commit**

```bash
git add -u && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "refactor: rename county to district, cbsa to metropolitan region"
```

- [ ] **Step 8: Repair what the mechanical rules could not reach**

The rename script replaces **words**. Three things it cannot reach are now broken, and the
Python-only test suite cannot see any of them. Fix them **by hand** — do not add more rules to
the script, and do not re-run it (it refuses to re-run, which is correct).

**A. The City View asks for the wrong file.** The script renamed the City View's file to
`city_sectors.json`, but the frontend still requests the bare name `"districts"` — which now
resolves to the **map's** `districts.json`, whose shape is `{vintage, fields, columns, rows}`
rather than the City View's `{cities, catalog, rule, industries}`. Change the request name to
`"city_sectors"` at every call site:

- `web/js/ext/cityView/index.js` — the three `app.loadData("districts")` calls that load the
  City View's sector table
- `web/js/ext/cityView/screen.js` — wherever the Districts section loads its file
- `web/js/ext/advisors/core/data.js` — the `extendData(data, [...])` list and the
  `if (n === "districts")` dispatch
- `web/js/ext/advisors/views/explorer.js` — the same file list
- `web/dev/trailer/stage.js` — the trailer's data requests

**B. Two DOM markers now collide.** The map's member-district table used
`<div class="cv-counties" data-counties>`; the rule turned it into `data-districts`, which is
also the industry-districts section's marker. Give the map's table its own marker — use
`data-member-districts` — and update the two `querySelector` calls that read it, so the
member-district table and the industry-districts section resolve to different elements.

**C. Producers renamed their keys; JS consumers still read the old ones.** `geoid` and `fips`
were renamed only as quoted literals, so Python emitters now write `district_code` and `code`
while JavaScript still reads `geoid` and `fips` as property accesses. Update the readers:

- `web/js/ext/advisors/core/data.js` — `c.geoid` and `v.geoid` → `.district_code`
- `web/js/ext/cityView/screen.js` — `r[col.geoid]` → `r[col.district_code]`
- `web/js/ext/advisors/views/culture.js` — `r[ci.geoid]` → `r[ci.district_code]`
- `web/js/world.js`, `web/js/ui/statePanel.js`, `web/js/main.js` — `.fips` → `.code`

**D. Upstream publishers' column headers were renamed too.** The rule changed the *external*
column names the US sources read, so those sources no longer match their downloads. Restore
the literal upstream names while keeping the internal variable names `mr`:

- `pipeline/sources/cbsa_delineation.py` — `"MR Code"` → `"CBSA Code"`, `"MR Title"` →
  `"CBSA Title"`
- `pipeline/sources/faf5.py` — `"MR Code"`/`"MR Title"` → `"CBSA Code"`/`"CBSA Title"`
- `pipeline/sources/pep.py` — the `b"MR,"` header match → `b"CBSA,"`, and `r["MR"]` →
  `r["CBSA"]`
- `pipeline/sources/ipeds.py` — `r.get("MR")` → `r.get("CBSA")`

**E. Leftover identifiers.** Rename the internal names the word-boundary rules could not
reach, on both the Python and the JavaScript side so they stay in step:
`lenses.faith_county`, `disasters.county_declarations`, `lenses.amenities_by_county`,
`main.js`'s `loadCounties`, `screen.js`'s `countiesTable`, `data.js`'s `shortCounty`,
`COUNTY_LENS`, `countyVintage`, `data.countiesOffMap`.

**F. Stale text.** `pipeline/check.py`'s error messages still say *"needs fips, abbr, name"* and
*"needs geoid, name"* — say `code` and `district_code`. `docs/DATA_CONTRACTS.md`'s
`city_sectors.json` section says it is built by `pipeline/build/districts.py`; it is built by
`pipeline/build/city_sectors.py`. `pipeline/sources/census_gazetteer.py` emits `district_code`
for **place** rows — those are cities, so the key should be `code`.

**Verify.** The Python suite must still be 176 tests, OK. Then confirm the two data names now
resolve to the right files:

```bash
cd /Users/amitkairon/Downloads/indiaciv
grep -rn '"districts"' web/js web/dev | grep -v "^web/js/ext/cityView/city_sectors.js" || echo "no stray districts data-name"
grep -rn 'loadData("city_sectors")' web/js
grep -rn "geoid\|\.fips" web/js || echo "no stale JS key accesses"
grep -rn '"MR Code"\|"MR Title"\|b"MR,"' pipeline/sources/ || echo "no renamed upstream headers"
```

**Commit** as `fix(rename): repair the cross-language and upstream-header breakage`.

---

### Task 3: India Albers projection

**Files:**
- Modify: `indiaciv/pipeline/core/geo.py:20-41` (`Albers.__init__` defaults)
- Test: `indiaciv/tests/test_india_geometry.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `Albers(lat1=12.47, lat2=35.16, lat0=23.5, lon0=80.0)` as the default spherical Albers used by `MapProjection`; `AlbersEllipsoid` keeps its EPSG:5070 defaults but is unused in Stage 1.

- [ ] **Step 1: Write the failing test**

Create `indiaciv/tests/test_india_geometry.py`:

```python
"""Geometry facts that must hold for the India map."""

import math
import unittest

from pipeline.core.geo import Albers, MapProjection


class TestIndiaProjection(unittest.TestCase):
    def test_default_parameters_are_indias(self):
        a = Albers()
        self.assertAlmostEqual(a.lon0, math.radians(80.0))
        # n = (sin(lat1) + sin(lat2)) / 2. Both parallels are north of the equator,
        # so n is positive; for 12.47N and 35.16N it is about 0.396.
        self.assertAlmostEqual(a.n, (math.sin(math.radians(12.47)) + math.sin(math.radians(35.16))) / 2, places=9)

    def test_round_trip_through_india(self):
        a = Albers()
        for lon, lat in [(68.1, 8.1), (77.2, 28.6), (88.3, 22.6), (97.4, 28.2), (80.9, 26.8)]:
            x, y = a(lon, lat)
            back_lon, back_lat = a.inverse(x, y)
            self.assertAlmostEqual(back_lon, lon, places=6)
            self.assertAlmostEqual(back_lat, lat, places=6)

    def test_map_projection_round_trip(self):
        proj = MapProjection(0, 0, 0)
        x, y = proj(78.9, 22.3)
        lon, lat = proj.inverse(x, y)
        self.assertAlmostEqual(lon, 78.9, places=6)
        self.assertAlmostEqual(lat, 22.3, places=6)

    def test_india_is_wider_than_tall_in_map_km(self):
        a = Albers()
        west = a(68.1, 23.0)[0]
        east = a(97.4, 23.0)[0]
        south = a(82.0, 8.1)[1]
        north = a(82.0, 37.1)[1]
        self.assertGreater(east - west, 2600)
        self.assertGreater(north - south, 2800)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the test to verify it fails**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m unittest tests.test_india_geometry -v
```

Expected: `test_default_parameters_are_indias` FAILS (the default `lon0` is still −96.0) and `test_india_is_wider_than_tall_in_map_km` FAILS.

- [ ] **Step 3: Change the four constants**

In `indiaciv/pipeline/core/geo.py`, replace the `Albers` class docstring and `__init__`:

```python
class Albers:
    """Albers equal-area conic for India: standard parallels 12.47N and 35.16N, central
    meridian 80E, latitude of origin 23.5N. The parallels bracket the country (Kanyakumari
    8.07N to Ladakh 37.10N) and 80E is the conventional reference meridian for Indian mapping.
    """

    def __init__(self, lat1=12.47, lat2=35.16, lat0=23.5, lon0=80.0):
```

Leave the rest of the class — `__call__`, `inverse` — exactly as it is.

- [ ] **Step 4: Run the test to verify it passes**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m unittest tests.test_india_geometry -v
```

Expected: all 4 tests PASS.

- [ ] **Step 5: Mirror the projection into the browser**

`web/js/render/art/terrain.js` computes each hex's lon/lat with its own copy of the Albers
constants, under a comment saying *"keep in sync"* with `pipeline/core/geo.py`. Change it to
India's:

```javascript
const RE = 6371.0088, p1 = 12.47 * RAD, p2 = 35.16 * RAD, p0 = 23.5 * RAD;
...
return { RE, n, c, rho0: (RE * Math.sqrt(c - 2 * n * Math.sin(p0))) / n, lon0: 80 };
```

`SHIPPED_PROJ` on the next lines holds the **US** grid's fitted projection
(`min_x: -2350.109…, max_y: 1559.222…, grid: [25, 117, 90]`). `world.json` does **not** carry
a `projection` key — the shipped map reaches this code through that fallback, so the US numbers
are live. India's fitted numbers are not known until the world builder runs (Task 10), so set
`SHIPPED_PROJ` to `null` for now and guard the use site:

```javascript
const SHIPPED_PROJ = null;
...
const p = raw.projection
  || (sp && raw.margin === sp.margin && g.R === sp.grid[0] && g.cols === sp.grid[1] && g.rows === sp.grid[2] ? sp : null);
```

With no known projection, `geo()` returns null and the geography-dependent art is skipped —
which is correct, because drawing it against the US grid would be wrong. Task 10 fills in
India's fitted projection once the world builder has produced it.

Add a guard so the two copies cannot drift again. Add this method to
`tests/test_india_geometry.py`:

```python
    def test_the_browser_mirror_matches_the_pipeline(self):
        # terrain.js keeps its own copy of the Albers constants; they must agree.
        import re
        from pathlib import Path
        js = Path(__file__).resolve().parents[1] / "web" / "js" / "render" / "art" / "terrain.js"
        text = js.read_text(encoding="utf-8")
        m = re.search(r"p1 = ([\d.]+) \* RAD, p2 = ([\d.]+) \* RAD, p0 = ([\d.]+) \* RAD", text)
        self.assertIsNotNone(m, "terrain.js no longer parses the way the guard expects")
        self.assertEqual([float(v) for v in m.groups()], [12.47, 35.16, 23.5])
        self.assertIn("lon0: 80", text)
```

- [ ] **Step 6: Commit**

```bash
git add pipeline/core/geo.py tests/test_india_geometry.py web/js/render/art/terrain.js && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(geo): project the map with an India Albers"
```

---

### Task 4: A stdlib shapefile and DBF reader

**Files:**
- Create: `indiaciv/pipeline/core/shapefile.py`
- Test: `indiaciv/tests/test_shapefile.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `read_shapefile(shp_path: Path, dbf_path: Path) -> Iterator[tuple[dict, dict]]` — yields `(properties, geometry)` pairs in file order, where `geometry` is GeoJSON-shaped: `{"type": "Polygon"|"MultiPolygon"|"LineString"|"MultiLineString"|"Point", "coordinates": ...}`.
  - `read_dbf(dbf_path: Path) -> tuple[list[str], list[dict]]` — `(field_names, rows)`.
  - Geometry output is directly consumable by the existing `pipeline.core.geo.geojson_rings()` and `geojson_lines()` helpers.

**Why this file exists:** two of the three India geometry sources arrive as ESRI shapefiles — the Census 2011 district polygons and the Geofabrik OSM extract. `core/geo.py` already contains a hand-written KML reader for the US Census boundaries; this is the same idea for a different format, and it keeps the pipeline dependency-free.

- [ ] **Step 1: Write the failing test**

Create `indiaciv/tests/test_shapefile.py`:

```python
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
```

- [ ] **Step 2: Run the test to verify it fails**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m unittest tests.test_shapefile -v
```

Expected: ERROR — `ModuleNotFoundError: No module named 'pipeline.core.shapefile'`.

- [ ] **Step 3: Write the reader**

Create `indiaciv/pipeline/core/shapefile.py`:

```python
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


def _ring_area(ring: list[tuple[float, float]]) -> float:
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


def _parts_of(body: bytes) -> tuple[list[list[tuple[float, float]]], int]:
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


def _multi_polygon(body: bytes, rings: list[list[tuple[float, float]]], tail: int) -> list:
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
        geom = _geometry(stype, body)
        if geom is None:
            continue
        props = rows.pop(0) if rows else {}
        yield props, geom
```

- [ ] **Step 4: Run the test to verify it passes**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m unittest tests.test_shapefile -v
```

Expected: all 4 tests PASS. If `test_reads_multipolygon_split_into_two` fails, the ring orientation convention is wrong: shapefile exterior rings are clockwise, so a ring with a **negative** shoelace area opens a new polygon. Flip the comparison in `_geometry` if needed.

- [ ] **Step 5: Commit**

```bash
git add pipeline/core/shapefile.py tests/test_shapefile.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(core): stdlib shapefile and dbf reader"
```

---

### Task 5: Source — India states and union territories

**Files:**
- Create: `indiaciv/pipeline/sources/india_boundaries.py`
- Delete: `indiaciv/pipeline/sources/census_boundaries.py`

**Interfaces:**
- Consumes: nothing.
- Produces: interim `india_boundaries` with `{"vintage": str, "states": [{"code", "abbr", "name", "since", "rings"}]}` where `rings` is a list of `[lon, lat]` rings.

- [ ] **Step 1: Write the source**

Create `indiaciv/pipeline/sources/india_boundaries.py`:

```python
"""India's 36 states and union territories, from geoBoundaries' ADM1 layer.

The layer is published by geoLab (William & Mary) and sourced from the DataMeet India
community. The publisher states the licence for this layer as Creative Commons Attribution
2.5 India (CC BY 2.5 IN) and reports boundaryYear 2011, although it carries all 36 current
units (Telangana, Ladakh and the merged Dadra and Nagar Haveli and Daman and Diu included).
Both facts are printed in the Almanac.
"""

from __future__ import annotations

import json

from ..core.geo import geojson_rings
from ..core.source import Source, SourceInfo

API = "https://www.geoboundaries.org/api/current/gbOpen/IND/ADM1/"
FILE = "india_adm1.geojson"

# The year each unit took its present form. 26 states and the older UTs are unchanged
# since the States Reorganisation Act of 1956.
SINCE = {
    "Telangana": 2014,
    "Jammu & Kashmir": 2019,
    "Ladakh": 2019,
    "Dadra and Nagar Haveli and Daman and Diu": 2020,
}

# Two-letter codes for the map and the panels. ISO 3166-2:IN codes are used where they
# read well ("IN-PB"); the UTs get the conventional short forms.
ABBR = {
    "Andaman & Nicobar": "AN",
    "Andhra Pradesh": "AP",
    "Arunachal Pradesh": "AR",
    "Assam": "AS",
    "Bihar": "BR",
    "Chandigarh": "CH",
    "Chhattisgarh": "CG",
    "Dadra and Nagar Haveli and Daman and Diu": "DH",
    "Delhi": "DL",
    "Goa": "GA",
    "Gujarat": "GJ",
    "Haryana": "HR",
    "Himachal Pradesh": "HP",
    "Jammu & Kashmir": "JK",
    "Jharkhand": "JH",
    "Karnataka": "KA",
    "Kerala": "KL",
    "Ladakh": "LA",
    "Lakshadweep": "LD",
    "Madhya Pradesh": "MP",
    "Maharashtra": "MH",
    "Manipur": "MN",
    "Meghalaya": "ML",
    "Mizoram": "MZ",
    "Nagaland": "NL",
    "Odisha": "OD",
    "Puducherry": "PY",
    "Punjab": "PB",
    "Rajasthan": "RJ",
    "Sikkim": "SK",
    "Tamil Nadu": "TN",
    "Telangana": "TS",
    "Tripura": "TR",
    "Uttar Pradesh": "UP",
    "Uttarakhand": "UK",
    "West Bengal": "WB",
}


class IndiaBoundaries(Source):
    info = SourceInfo(
        id="india_boundaries",
        title="India administrative boundaries, level 1 (states and union territories)",
        publisher="geoBoundaries (geoLab, William & Mary), sourced from the DataMeet India community",
        homepage="https://www.geoboundaries.org/",
        license="Creative Commons Attribution 2.5 India (CC BY 2.5 IN)",
        description="The 36 current states and union territories of India, generalised. Used to "
                    "decide which state each hex belongs to and to draw state borders. The "
                    "publisher reports boundaryYear 2011 for this layer while carrying all 36 "
                    "current units.",
        used_for=["State borders", "Hex ownership"],
    )

    def fetch(self, force=False):
        meta = self.download(API, "india_adm1_meta.json", force=force)
        payload = json.loads(meta.read_text())
        url = payload.get("simplifiedGeometryGeoJSON")
        if not url:
            raise RuntimeError("geoBoundaries API gave no simplifiedGeometryGeoJSON URL")
        self.download(url, FILE, force=force)

    def process(self):
        path = self.raw_dir / FILE
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        states = []
        for feat in doc.get("features", []):
            props = feat.get("properties") or {}
            name = props.get("shapeName")
            if not name:
                continue
            rings = geojson_rings(feat["geometry"])
            if not rings:
                continue
            states.append({
                "code": props.get("shapeISO") or name[:2].upper(),
                "abbr": ABBR.get(name, (props.get("shapeISO") or "IN-")[-2:].upper()),
                "name": name,
                "since": SINCE.get(name),
                "rings": rings,
            })
        states.sort(key=lambda s: s["name"])
        return {
            "vintage": "geoBoundaries gbOpen IND ADM1 (DataMeet India community)",
            "_files": [FILE, "india_adm1_meta.json"],
            "states": states,
        }
```

- [ ] **Step 2: Fetch and process**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m pipeline fetch india_boundaries
uv run python -m pipeline process india_boundaries
```

Expected: the fetch prints a cached file under `data/raw/india_boundaries/`; the process prints `done in …s` and the interim holds 36 states.

- [ ] **Step 3: Verify the state list**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -c "
import json
d = json.load(open('data/interim/india_boundaries.json'))['data']
print(len(d['states']), 'states')
for s in d['states']:
    print(' ', s['code'], s['abbr'], s['name'], 'since', s['since'], 'rings', len(s['rings']))
"
```

Expected: `36 states`. Every entry has a non-empty `abbr` and at least one ring. If any `abbr` is a duplicate, add it to the `ABBR` table.

- [ ] **Step 4: Delete the US source and commit**

```bash
cd /Users/amitkairon/Downloads/indiaciv
git rm -q pipeline/sources/census_boundaries.py
git add pipeline/sources/india_boundaries.py pipeline/sources/census_boundaries.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(sources): india states and union territories from geoBoundaries"
```

---

### Task 6: Source — Census 2011 district polygons

**Files:**
- Create: `indiaciv/pipeline/sources/india_districts.py`

**Interfaces:**
- Consumes: `pipeline.core.shapefile.read_shapefile`.
- Produces: interim `india_districts` with `{"vintage": str, "districts": [{"code", "name", "state_code", "rings"}]}`.

- [ ] **Step 1: Inspect the source shapefile's attribute names**

Before writing the source, look at what the DBF actually contains:

```bash
cd /Users/amitkairon/Downloads/indiaciv
TMP=$(mktemp -d)
BASE=https://raw.githubusercontent.com/yashveeeeeeer/india-geodata/main/data/administrative/districts/census-2011
for ext in shp shx dbf prj; do
  curl -sL --max-time 120 -o "$TMP/2011_Dist.$ext" "$BASE/2011_Dist.$ext"
done
uv run python -c "
import sys
from pipeline.core.shapefile import read_dbf
names, rows = read_dbf(sys.argv[1])
print('fields:', names)
print('rows:', len(rows))
for r in rows[:3]: print(' ', r)
" "$TMP/2011_Dist.dbf"
```

(Use a temp directory, not `data/raw/`: the pipeline's own `fetch` downloads these files
with a provenance manifest, and hand-placed files would be re-downloaded anyway.)

Expected: 640 rows. Record the exact field names — the code below assumes `District_Name`, `District_Code`, `State_Name` and `ST_Code`; **if the names differ, use the real ones** in Task 6 Step 2.

- [ ] **Step 2: Write the source**

Create `indiaciv/pipeline/sources/india_districts.py`:

```python
"""India's 640 districts as they stood at the 2011 census.

Polygons come from the Census of India via the DataMeet community (india-geodata). The
shapefile is downloaded file by file, because GitHub raw serves each sibling separately.

These are 2011 boundaries. Districts created afterwards (Telangana in 2014, Ladakh in 2019,
and the 2022-24 creations) are reconciled by the district crosswalk in Plan 2, which is
published in the Almanac.
"""

from __future__ import annotations

from ..core.shapefile import read_shapefile
from ..core.source import Source, SourceInfo

BASE = "https://raw.githubusercontent.com/yashveeeeeeer/india-geodata/main/data/administrative/districts/census-2011"
STEM = "2011_Dist"
EXTS = ("shp", "shx", "dbf", "prj")


class IndiaDistricts(Source):
    info = SourceInfo(
        id="india_districts",
        title="District boundaries of India, 2011 census",
        publisher="Census of India, via the DataMeet India community (india-geodata)",
        homepage="https://projects.datameet.org/maps/",
        license="Government work (Census of India), redistributed openly by DataMeet",
        description="The 640 districts of India as they existed at the 2011 census, with their "
                    "official codes. Used to decide which district each hex belongs to and to draw "
                    "district borders. Boundaries are the 2011 ones; districts created since are "
                    "reconciled by a published crosswalk.",
        used_for=["District borders", "District lookup for lenses"],
    )

    def fetch(self, force=False):
        for ext in EXTS:
            self.download(f"{BASE}/{STEM}.{ext}", f"{STEM}.{ext}", force=force)

    def process(self):
        districts = []
        for props, geom in read_shapefile(self.raw_dir / f"{STEM}.shp", self.raw_dir / f"{STEM}.dbf"):
            name = (props.get("District_Name") or props.get("DISTRICT_NAME") or "").strip()
            code = props.get("District_Code") or props.get("DISTRICT_CODE")
            state = (props.get("State_Name") or props.get("STATE_NAME") or "").strip()
            state_code = props.get("ST_Code") or props.get("STATE_CODE")
            if not name:
                continue
            rings = geom.get("coordinates")
            districts.append({
                "code": str(code).strip() if code is not None else name,
                "name": name,
                "state_code": str(state_code).strip() if state_code is not None else state,
                "rings": _rings_of(geom),
            })
        districts.sort(key=lambda d: d["code"])
        return {
            "vintage": "Census of India 2011 district boundaries",
            "_files": [f"{STEM}.{e}" for e in EXTS],
            "districts": districts,
        }


def _rings_of(geom: dict) -> list[list[tuple[float, float]]]:
    """Flatten a GeoJSON Polygon/MultiPolygon into a list of rings."""
    t, c = geom.get("type"), geom.get("coordinates") or []
    polys = [c] if t == "Polygon" else c if t == "MultiPolygon" else []
    return [[(round(x, 5), round(y, 5)) for x, y in ring] for poly in polys for ring in poly]
```

- [ ] **Step 3: Fetch, process and verify**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m pipeline fetch india_districts
uv run python -m pipeline process india_districts
uv run python -c "
import json
d = json.load(open('data/interim/india_districts.json'))['data']
print(len(d['districts']), 'districts')
for x in d['districts'][:5]: print(' ', x['code'], x['name'], x['state_code'], len(x['rings']))
"
```

Expected: `640 districts`, each with a code, a name and at least one ring. If the count is not 640, print the distinct `state_code` values — the file may include sub-district rows.

- [ ] **Step 4: Commit**

```bash
git add pipeline/sources/india_districts.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(sources): census 2011 district boundaries for india"
```

---

### Task 7: Retarget ETOPO and Natural Earth to India

**Files:**
- Modify: `indiaciv/pipeline/sources/etopo.py` (`LAT`, `LON`, `FILE`)
- Modify: `indiaciv/pipeline/sources/natural_earth.py` (`BBOX`, `description`)

**Interfaces:**
- Consumes: nothing.
- Produces: interims `etopo` and `natural_earth` covering India instead of the lower 48.

- [ ] **Step 1: Change the ETOPO window**

In `indiaciv/pipeline/sources/etopo.py`, replace the `LAT`, `LON` and `FILE` definitions:

```python
STRIDE = 5
LAT, LON = (7, 38), (66, 98)
URL = (
    "https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.csv"
    f"?altitude%5B({LAT[0]}):{STRIDE}:({LAT[1]})%5D%5B({LON[0]}):{STRIDE}:({LON[1]})%5D"
)
FILE = f"etopo_lat{LAT[0]}_{LAT[1]}_lon{LON[0]}_{LON[1]}_stride{STRIDE}.csv"
```

Also update the `description` in the same file to say the window covers India rather than the lower 48.

- [ ] **Step 2: Change the Natural Earth window**

In `indiaciv/pipeline/sources/natural_earth.py`, replace `BBOX`:

```python
BBOX = (66.0, 6.0, 98.0, 38.0)  # lon/lat window around India and the map margin
```

And update the `description` to name the neighbours that are drawn as foreign land: Pakistan,
China, Nepal, Bhutan, Bangladesh, Myanmar and Sri Lanka. **Not** the Maldives — no Maldivian
ring intersects the window's lat ≥ 6 bound. India itself is excluded from the layer (it is the
map's own territory), and so is the Siachen Glacier, which Natural Earth carries as its own
admin-0 entity although it is administered by India.

- [ ] **Step 3: Fetch and process both**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m pipeline fetch etopo natural_earth
uv run python -m pipeline process etopo natural_earth
```

Expected: ETOPO prints a sample count; Natural Earth prints `… countries, … lakes, … rivers in the map window`.

- [ ] **Step 4: Verify the ETOPO window covers India**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -c "
import json
d = json.load(open('data/interim/etopo.json'))['data']
lats, lons = d['lat'], d['lon']
print('samples', len(lats))
print('lat', min(lats), max(lats), 'lon', min(lons), max(lons))
print('Delhi altitude', next(a for la, lo, a in zip(lats, lons, d['alt']) if abs(la-28.6)<0.1 and abs(lo-77.2)<0.1))
"
```

Expected: lat range ≈ 7–37, lon range ≈ 66–97, and the Delhi sample has an altitude near 216 m. The ETOPO1 grid is 1 arc-minute sampled every 5th point, so the exact nearest sample may be a few tenths of a degree away — if no sample lands within 0.1°, widen the tolerance to 0.3°.

- [ ] **Step 5: Commit**

```bash
git add pipeline/sources/etopo.py pipeline/sources/natural_earth.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(sources): point etopo and natural earth at india"
```

---

### Task 8: Source — the OSM vector extract

**Files:**
- Create: `indiaciv/pipeline/sources/osm_vector.py`

**Interfaces:**
- Consumes: `pipeline.core.shapefile.read_shapefile`.
- Produces: **one interim per layer** — `osm_vector_roads`, `osm_vector_rail`, `osm_vector_water`,
  `osm_vector_waterways`, `osm_vector_landuse`, `osm_vector_natural`, `osm_vector_places`,
  `osm_vector_pois`, `osm_vector_transport` — each a list of **(properties, geometry) tuples**,
  the geometry in the GeoJSON-shaped form `core/shapefile.py` produces. There is no
  `airports` key (airports and airfields are `transport` entries with `fclass` `airport` or
  `airfield`) and no `buildings` key (see `SKIP_LAYERS` below).

  **Why one interim per layer.** The layers together are ~1.5 M features and a 1.06 GB file;
  a builder that needs only the cover layers must not parse all of it. Splitting keeps each
  interim to the layer that needs it, and the whole OSM set stays on disk once, in
  `data/raw/osm_vector/`.

  The source therefore writes the per-layer interims **itself**, with `save_interim`, and
  returns only a small index for the CLI to write as `osm_vector.json`:
  `{"layers": [...], "counts": {...}, "skipped": ["buildings"], "note": "..."}`.

**Note on the download.** `india-latest-free.shp.zip` is a 307 redirect to `india-210101-free.shp.zip` (1.87 GB, a January 2021 snapshot). The downloader follows redirects and records the resolved file's sha256, so the Almanac cites the real vintage. The zip is large: expect several minutes.

- [ ] **Step 1: Write the source**

Create `indiaciv/pipeline/sources/osm_vector.py`:

```python
"""OpenStreetMap vector layers for India, from Geofabrik's free shapefiles.

One 1.87 GB zip holds the whole country: roads, railways, water areas and waterways,
landuse, natural features, places, points of interest, airports and building footprints.
Everything is generalised line work and polygon work; it carries no traffic counts and no
ownership, and the January 2021 vintage is stated in the Almanac.

The zip is a set of ESRI shapefiles, so core/shapefile.py reads them with no dependency.

The attribute schema, verified against the downloaded file on 2026-11-26:

| Layer | Rows | Columns |
|---|---|---|
| `landuse` | 354,958 | `osm_id`, `code`, `fclass`, `name` |
| `natural` | 40,000 | `osm_id`, `code`, `fclass`, `name` |
| `places` | 215,521 | `osm_id`, `code`, `fclass`, `population`, `name` |
| `pois` | 249,099 | `osm_id`, `code`, `fclass`, `name` |
| `transport` | 31,976 | `osm_id`, `code`, `fclass`, `name` |

**`fclass` is the OSM value** (`forest`, `farmland`, `residential`, `city`, `airport`, …) and
**`code` is a numeric Geofabrik code** (`7203`, `5621`, …). There is no `fcode` and no `type`
column — classify on `fclass`.

The values that matter, counted from the file:

- **landuse** — residential 187,138 · farmland 51,478 · forest 42,701 · park 20,945 ·
  industrial 12,718 · scrub 8,611 · commercial 6,055 · grass 5,262 · recreation_ground 4,496 ·
  quarry 3,920 · orchard 3,538 · farmyard 2,481 · military 1,327 · retail 1,275
- **natural** — tree 30,267 · peak 4,384 · spring 272 · cave_entrance 221 · cliff 109 ·
  beach 62 · volcano 2 · glacier 2
- **places** — village 113,756 · hamlet 89,057 · locality 4,988 · town 3,843 · suburb 3,018 ·
  city 442 · county 291 · farm 62 · island 55 · region 8 · national_capital 1
- **transport** — bus_stop 19,009 · railway_station 7,935 · bus_station 1,819 ·
  railway_halt 1,118 · taxi 797 · helipad 683 · ferry_terminal 507 · **airport 43** ·
  tram_stop 37 · **airfield 28**
- **pois** — hospital 54,091 · restaurant 27,403 · bank 17,810 · … · school 9,608 ·
  **college 7,232** · …

Note that `places` carries a `population` column, and that OSM's own `place=county` (291 rows)
is a *place*, not the map's district — do not confuse the two.
"""

from __future__ import annotations

import zipfile

from ..core.shapefile import read_shapefile
from ..core.source import Source, SourceInfo

URL = "https://download.geofabrik.de/asia/india/india-latest-free.shp.zip"
ZIP = "india-latest-free.shp.zip"

# The layers this extract actually carries. Verified against
# data/raw/osm_vector/india-latest-free.shp.zip on 2026-11-26:
#   roads, rail, water, waterways, landuse, natural, places, pois, transport, buildings.
# There is NO gis_osm_airports_free_1 layer in Geofabrik's free set — the airports and
# airfields live in the transport layer (fclass "airport" and "airfield").
LAYERS = {
    "roads": "gis_osm_roads_free_1",
    "rail": "gis_osm_railways_free_1",
    "water": "gis_osm_water_a_free_1",
    "waterways": "gis_osm_waterways_free_1",
    "landuse": "gis_osm_landuse_a_free_1",
    "natural": "gis_osm_natural_free_1",
    "places": "gis_osm_places_free_1",
    "pois": "gis_osm_pois_free_1",
    "transport": "gis_osm_transport_free_1",
    "buildings": "gis_osm_buildings_a_free_1",
}


class OsmVector(Source):
    info = SourceInfo(
        id="osm_vector",
        title="OpenStreetMap vector extract of India (Geofabrik free shapefiles)",
        publisher="OpenStreetMap contributors, packaged by Geofabrik",
        homepage="https://download.geofabrik.de/asia/india/",
        license="Open Database License (ODbL) 1.0",
        description="Roads, railways, lakes and rivers, landuse, natural features, populated "
                    "places, points of interest, airports and building footprints, as generalised "
                    "vector line and polygon work. It carries no traffic counts, no ownership and "
                    "no service level; coverage of power plants, quarries and minor roads varies "
                    "by state.",
        used_for=["Roads on the map", "Railroads on the map", "Lakes and rivers",
                  "Land cover", "City and town positions", "Airports"],
    )

    def fetch(self, force=False):
        self.download(URL, ZIP, force=force)

    def _read(self, zf: zipfile.ZipFile, stem: str):
        shp = f"{stem}.shp"
        if shp not in zf.namelist():
            return []
        dbf = f"{stem}.dbf"
        out = []
        with zf.open(shp) as sf, (zf.open(dbf) if dbf in zf.namelist() else None) as df:
            import tempfile
            from pathlib import Path
            with tempfile.TemporaryDirectory() as tmp:
                sp = Path(tmp) / "s.shp"
                dp = Path(tmp) / "s.dbf"
                sp.write_bytes(sf.read())
                if df is not None:
                    dp.write_bytes(df.read())
                for props, geom in read_shapefile(sp, dp):
                    out.append((props, geom))
        return out

    def process(self):
        path = self.raw_dir / ZIP
        data: dict = {}
        with zipfile.ZipFile(path) as zf:
            for key, stem in LAYERS.items():
                rows = self._read(zf, stem)
                data[key] = rows
                print(f"    {key}: {len(rows)} features")
        return {
            "vintage": "Geofabrik OSM extract for India (January 2021 snapshot)",
            "_files": [ZIP],
            **data,
        }
```

- [ ] **Step 2: Fetch and process**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m pipeline fetch osm_vector
uv run python -m pipeline process osm_vector
```

Expected: the fetch takes several minutes and reports the size; the process prints one line per layer with a feature count.

- [ ] **Step 3: Verify the layers that matter**

**The expected sizes, measured on the real extract on 2026-11-26:** roads 4,333,599 (of which
215,311 are the major classes), rail 68,798, water 190,763, waterways 139,624, landuse 354,958,
natural 35,319, places 215,521, pois 249,099, transport 31,976, buildings 9,978,664.

Read the whole extract as it stands and that is **15.6 million features**, which serialised to
**5.5 GB** of interim JSON at **7.5 GB** peak memory and 8.7 minutes — measured, not estimated.
`usaciv`'s entire `web/data/` is 6 MB. With the buildings layer skipped and the roads filtered to
the major classes, the interim holds about **1.3 million features** and a few hundred MB, and the
process needs about a gigabyte. That is the difference between a shippable artefact and an
unusable one.

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -c "
import json
d = json.load(open('data/interim/osm_vector.json'))['data']
for k in ('roads','rail','water','waterways','landuse','natural','places','pois','airports','buildings'):
    print(f'{k:12s} {len(d[k])}')
print('sample place:', d['places'][0][0])
print('sample landuse:', d['landuse'][0][0])
"
```

Expected: every layer non-zero. `places` must contain a row for Delhi, Mumbai, Bengaluru and Kolkata; `landuse` must contain farmland and forest.

- [ ] **Step 4: Commit**

```bash
git add pipeline/sources/osm_vector.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(sources): openstreetmap vector extract for india"
```

---

### Task 9: Land cover from OSM landuse

**Files:**
- Create: `indiaciv/pipeline/build/india_cover.py`
- Test: `indiaciv/tests/test_india_cover.py`

**Interfaces:**
- Consumes: interim `osm_vector` (`landuse`, `natural`, `buildings`, `water`).
- Produces: `pipeline/build/india_cover.py` exposing
  - `COVER` — the list of cover rows (`id`, `key`, `name`, `color`, `rule`), keeping the **same ids as `usaciv`** (1 forest_deciduous, 2 forest_evergreen, 3 forest_mixed, 4 scrub, 5 grassland, 6 pasture, 7 cropland, 8 wetland, 9 urban, 10 barren, 11 ice) so the art and the world.json contract do not change.
  - `classify_landuse(props) -> int | None` — a single landuse/natural/buildings polygon → cover id.
  - `cover_at(points) -> tuple[int, dict[str, int]]` — the dominant cover and per-group sample counts over a hex's sample points.

**Why this file exists:** `usaciv` derives land cover from NLCD, a 30 m raster covering only the United States. India has no equivalent, so cover is computed from OSM landuse polygons. The **cover ids stay the same**, so `web/js/render/art/terrain.js` and every downstream contract keep working.

- [ ] **Step 1: Write the failing test**

Create `indiaciv/tests/test_india_cover.py`:

```python
"""OSM landuse -> the cover ids the renderer already knows."""

import unittest

from pipeline.build.india_cover import classify_landuse, cover_at


class TestClassifyLanduse(unittest.TestCase):
    def test_farmland_is_cropland(self):
        self.assertEqual(classify_landuse({"fclass": "farmland"}), 7)

    def test_orchard_is_cropland(self):
        self.assertEqual(classify_landuse({"fclass": "orchard"}), 7)

    def test_forest_is_forest(self):
        self.assertEqual(classify_landuse({"fclass": "forest"}), 3)

    def test_natural_tree_is_forest(self):
        self.assertEqual(classify_landuse({"fclass": "tree"}), 3)

    def test_residential_is_urban(self):
        self.assertEqual(classify_landuse({"fclass": "residential"}), 9)

    def test_industrial_is_urban(self):
        self.assertEqual(classify_landuse({"fclass": "industrial"}), 9)

    def test_meadow_is_grassland(self):
        self.assertEqual(classify_landuse({"fclass": "meadow"}), 5)

    def test_scrub_is_scrub(self):
        self.assertEqual(classify_landuse({"fclass": "scrub"}), 4)

    def test_quarry_is_barren(self):
        self.assertEqual(classify_landuse({"fclass": "quarry"}), 10)

    def test_glacier_is_ice(self):
        self.assertEqual(classify_landuse({"fclass": "glacier"}), 11)

    def test_unknown_is_none(self):
        self.assertIsNone(classify_landuse({"fclass": "something_else"}))

    def test_missing_fclass_is_none(self):
        self.assertIsNone(classify_landuse({}))


class TestCoverAt(unittest.TestCase):
    def test_dominant_cover_wins(self):
        # Four cropland points and one forest point: cropland wins.
        pts = [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)]
        kinds = [7, 7, 7, 7, 1]
        cover, counts = cover_at(list(zip(pts, kinds)))
        self.assertEqual(cover, 7)
        # The counts are keyed by world.json's pct names, not by cover names.
        self.assertEqual(counts["crop"], 4)
        self.assertEqual(counts["forest"], 1)

    def test_empty_is_cover_zero(self):
        cover, counts = cover_at([])
        self.assertEqual(cover, 0)
        self.assertEqual(sum(counts.values()), 0)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the test to verify it fails**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m unittest tests.test_india_cover -v
```

Expected: ERROR — `ModuleNotFoundError: No module named 'pipeline.build.india_cover'`.

- [ ] **Step 3: Write the module**

Create `indiaciv/pipeline/build/india_cover.py`:

```python
"""Land cover for the India map, from OpenStreetMap landuse polygons.

`usaciv` gets its cover from NLCD, a 30 m raster covering only the United States. India has
no equivalent, so this module reads OSM landuse and natural polygons instead and
maps them onto the SAME cover ids the renderer already knows, so the terrain art, the
world.json contract and every lens keep working.

Building footprints are NOT classified: OSM gives them a dozen classes of their own
(house, apartments, church, ...) and no cover id describes a building.

Caveat, printed in the Almanac: OSM landuse is crowd-sourced and uneven. Farmland and forest
are well mapped over much of India; scrub, pasture and wetland are patchy.
"""

from __future__ import annotations

# Geofabrik's shapefiles carry `fclass` — the OSM VALUE — and `code`, a numeric Geofabrik
# code. There is no `fcode` and no `type` column: classify on `fclass`.
#
# A SUPERSET of the values present in the downloaded extract: the rows actually present
# were counted on 2026-11-26 and are listed in the COVER table above. Keeping a few
# extra keys costs nothing — a class with no rows simply never fires. Anything not
# listed here classifies as None (unknown), never as a guess.
FCLASS = {
    # landuse
    "farmland": 7, "orchard": 7, "farmyard": 7, "vineyard": 7, "greenhouse_horticulture": 7,
    "forest": 3,
    "residential": 9, "industrial": 9, "commercial": 9, "retail": 9, "military": 9,
    "quarry": 10, "landfill": 10, "brownfield": 10, "construction": 10,
    "grass": 5, "meadow": 5, "park": 5, "recreation_ground": 5, "village_green": 5,
    "allotments": 5, "pasture": 6,
    "scrub": 4, "heath": 4, "tundra": 4, "desert": 4,
    # natural
    "tree": 3, "wood": 3,
    "beach": 10, "sand": 10, "bare_rock": 10,
    "wetland": 8, "marsh": 8,
    "glacier": 11,
}

# (id, key, name, color, rule). The rule text reaches the Almanac, so it must name
# EVERY fclass the module maps — an under-described rule publishes a mapping the
# data does not follow. A class with no rows in today's extract is still named,
# with an honest note that it does not occur, so the published mapping is a
# complete statement of the code rather than a snapshot of one file.
#
# Which ids the 2026-11-26 extract can actually produce, counted over both the
# landuse and the natural layers:
#   1 deciduous  - 0 rows: OSM landuse carries no species split
#   2 evergreen  - 0 rows: same
#   3 forest     - 42,701 landuse 'forest' + 30,281 natural 'tree' ('wood' has 0 rows)
#   4 scrub      - 8,611 'scrub' + 196 'heath'
#   5 grassland  - 20,945 'park' + 5,262 'grass' + 4,496 'recreation_ground' + 1,095 'meadow' + 111 'allotments'
#   6 pasture    - 0 rows: no 'pasture' polygon in the extract
#   7 cropland   - 51,478 'farmland' + 3,538 'orchard' + 2,481 'farmyard' + 16 'vineyard'
#   8 wetland    - 0 rows: no 'wetland' or 'marsh' polygon in the extract
#   9 urban      - 187,138 'residential' + 12,718 'industrial' + 6,055 'commercial' + 1,327 'military' + 1,275 'retail'
#   10 barren    - 3,920 'quarry' + 743 'beach'
#   11 ice       - 2,735 'glacier'
COVER = [
    (1, "forest_deciduous", "Deciduous forest", "#4f7a35", "not produced in Stage 1: OSM landuse carries no species split"),
    (2, "forest_evergreen", "Conifer forest", "#2f5a3a", "not produced in Stage 1: OSM landuse carries no species split"),
    (3, "forest_mixed", "Forest", "#43703f", "OSM landuse 'forest' and natural 'tree' and 'wood'. Keyed forest_mixed to match the contract; OSM cannot split species. 'wood' has 0 rows in the extract"),
    (4, "scrub", "Scrub & desert", "#c9b07a", "OSM landuse 'scrub', 'heath', 'tundra' and 'desert'"),
    (5, "grassland", "Grassland", "#a9b35a", "OSM landuse 'park', 'grass', 'recreation_ground', 'meadow', 'allotments' and 'village_green'"),
    (6, "pasture", "Pasture", "#8fb04e", "OSM landuse 'pasture'. Not produced in Stage 1: no 'pasture' polygon in the extract"),
    (7, "cropland", "Cropland", "#c2b84e", "OSM landuse 'farmland', 'orchard', 'farmyard', 'vineyard' and 'greenhouse_horticulture'"),
    (8, "wetland", "Wetland", "#4f8a6e", "OSM landuse 'wetland' and 'marsh'. Not produced in Stage 1: neither appears in the extract"),
    (9, "urban", "Urban", "#8a8378", "OSM landuse 'residential', 'industrial', 'commercial', 'military' and 'retail'"),
    (10, "barren", "Barren", "#bfae95", "OSM landuse 'quarry', 'landfill', 'brownfield' and 'construction'; natural 'beach', 'sand' and 'bare_rock'"),
    (11, "ice", "Ice & snow", "#e8eef2", "OSM natural 'glacier'"),
]

# Cover id -> the pct key it contributes to, matching world.json's pct keys.
#
# Barren (10) and ice (11) deliberately contribute to NO pct key — exactly as in
# usaciv, whose PCT has no barren/ice group. Folding them in would make a glacier
# hex report pct.forest = 100 while its cover is 11, and the browser would then
# blend forest green into the ice tile and scatter trees on a glacier.
PCT_KEY = {
    1: "forest", 2: "forest", 3: "forest",
    4: "shrub", 5: "grass", 6: "pasture", 7: "crop", 8: "wetland",
    9: "developed",
}


def classify_landuse(props: dict) -> int | None:
    """One OSM landuse/natural record -> a cover id, or None if it says nothing.

    Keyed on `fclass`, the OSM value, which is what Geofabrik's shapefiles carry.
    """
    fclass = props.get("fclass")
    if not isinstance(fclass, str):
        return None
    return FCLASS.get(fclass.strip().lower())


def cover_at(samples: list[tuple[tuple[float, float], int]]) -> tuple[int, dict[str, int]]:
    """(dominant cover id, per-group counts) over a hex's sample points.

    `samples` is a list of (point, cover id); a cover id of 0 means "no land cover here".
    Urban wins outright at 30% or more of the samples, exactly as in usaciv.
    """
    counts: dict[str, int] = {}
    total = 0
    urban = 0
    per_cover: dict[int, int] = {}
    for _, cid in samples:
        if not cid:
            continue
        total += 1
        per_cover[cid] = per_cover.get(cid, 0) + 1
        key = PCT_KEY.get(cid)
        if key:
            counts[key] = counts.get(key, 0) + 1
        if cid == 9:
            urban += 1
    if not total:
        return 0, counts
    if round(100 * urban / total) >= 30:
        return 9, counts
    best = max(per_cover.items(), key=lambda kv: (kv[1], -kv[0]))
    return best[0], counts
```

- [ ] **Step 4: Run the test to verify it passes**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m unittest tests.test_india_cover -v
```

Expected: all 22 tests PASS. The classification is keyed on `fclass` (the OSM value), so a
failed assertion means the value is spelled differently in the data — print the extract's
distinct `fclass` values and correct the table.

- [ ] **Step 5: Commit**

```bash
git add pipeline/build/india_cover.py tests/test_india_cover.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(build): land cover from osm landuse for india"
```

---

### Task 10: The world builder for India

**Files:**
- Rewrite: `indiaciv/pipeline/build/world.py`
- Test: `indiaciv/tests/test_india_world.py`

**Interfaces:**
- Consumes: interims `india_boundaries`, `india_districts`, `natural_earth`, `etopo`, `osm_vector`.
- Produces: interim `_world` and web file `world.json`, with the **same shape as `usaciv`'s** plus the rename from Task 2:
  - `grid` (`radius`, `cols`, `rows`), `width`, `height`, `margin`
  - `owner` (int per cell: −1 water, −2 foreign land, ≥ 0 state index)
  - `district` (int per cell: index into `districts`, −1 if none)
  - `district_samples` (7 district indices per cell, `[]` for non-Indian cells, sample 0 = centre)
  - `elev`, `elev_max`, `water`, `relief`, `cover`, `pct`
  - `tables` (`water`, `relief`, `cover`)
  - `states` (code list), `districts` (code list), `rivers`

- [ ] **Step 1: Write the failing test**

Create `indiaciv/tests/test_india_world.py`:

```python
"""The India world: grid, ownership and cross-references."""

import json
import unittest
from pathlib import Path

from pipeline.core.paths import WEB_DATA


class TestIndiaWorld(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = WEB_DATA / "world.json"
        if not path.exists():
            raise unittest.SkipTest("world.json not built yet")
        cls.world = json.loads(path.read_text())

    def test_grid_is_the_expected_size(self):
        grid = self.world["grid"]
        self.assertEqual(grid["radius"], 25)
        self.assertGreater(grid["cols"], 60)
        self.assertGreater(grid["rows"], 80)

    def test_every_cell_is_owned_by_something(self):
        n = self.world["grid"]["cols"] * self.world["grid"]["rows"]
        for key in ("owner", "district", "elev", "water", "relief", "cover"):
            self.assertEqual(len(self.world[key]), n, key)

    def test_indian_cells_belong_to_a_state_and_a_district(self):
        owner = self.world["owner"]
        district = self.world["district"]
        indian = [i for i, o in enumerate(owner) if o >= 0]
        self.assertGreater(len(indian), 1500)
        for i in indian:
            self.assertGreaterEqual(district[i], 0, f"cell {i} has no district")

    def test_states_and_districts_are_listed(self):
        self.assertEqual(len(self.world["states"]), 36)
        self.assertGreater(len(self.world["districts"]), 600)

    def test_pct_keys_are_present(self):
        self.assertEqual(
            sorted(self.world["pct"].keys()),
            sorted(["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"]),
        )


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Write the builder**

Start by copying the US builder, which is the reference for every section you keep:

```bash
cd /Users/amitkairon/Downloads/indiaciv
cp /Users/amitkairon/Downloads/usaciv/pipeline/build/world.py pipeline/build/world.py
```

Then apply the edits below to `indiaciv/pipeline/build/world.py`. Everything the US builder
does that is not country-specific — the projection fitting, the ETOPO elevation statistics,
the 7-point ownership sampling, the tidal-bay and lake rules, the relief classification and
its valley-floor easing, the river clipping, the `simplify`/`clip_segment`/`majority`
helpers — is **kept verbatim**. Only the listed parts change.

**2a. Header, imports and constants.** Replace the module docstring, the imports and the
constants:

```python
"""The map itself: hex grid, land/water, relief, land cover, states, districts, rivers.

Also saves interim "_world" (grid + projection + per-cell state/district/water/cover)
so the other builders can drop their data onto the same hexes.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

from ..core.geo import MapProjection, Shape, ShapeIndex
from ..core.hexgrid import SQRT3, HexGrid
from ..core.store import load_interim, save_interim, write_web
from . import india_cover

REQUIRES = ["india_boundaries", "india_districts", "natural_earth", "etopo",
            "osm_vector_landuse", "osm_vector_natural"]
PRODUCES = ["_world", "world.json"]

HEX_RADIUS_KM = 25.0
MARGIN_KM = 200.0
COVER_STEP_KM = 4.0  # OSM landuse polygons are coarse; a 4 km lattice is enough

# Cell owner codes (besides state index >= 0)
WATER, FOREIGN = -1, -2

PCT_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"]
```

Delete `CONUS_EXCLUDE`, the `NLCD_*` constants, `COVER`, `GROUPS`, `FOREST_ID`, `GROUP_ID`,
`PCT` and `URBAN_MIN_PCT` — the cover rules now live in `india_cover.py`.

**2b. The cover index helper.** Add this near the other helpers:

```python
def _rings_of(geom: dict) -> list[list[tuple[float, float]]]:
    """Flatten a GeoJSON Polygon/MultiPolygon into a list of rings."""
    t, c = geom.get("type"), geom.get("coordinates") or []
    polys = [c] if t == "Polygon" else c if t == "MultiPolygon" else []
    return [[(round(x, 5), round(y, 5)) for x, y in ring] for poly in polys for ring in poly]


class _CoverIndex:
    """Point lookup from map km to a cover id, over the OSM landuse and natural polygons."""

    def __init__(self, shapes: list[tuple[dict, list]], proj):
        self.covers = [india_cover.classify_landuse(p) for p, _ in shapes]
        self.index = ShapeIndex(
            [Shape([[proj(lon, lat) for lon, lat in ring] for ring in rings]) for _, rings in shapes],
            cell_km=60,
        )

    def locate(self, x: float, y: float) -> int:
        k = self.index.locate(x, y)
        return self.covers[k] if k >= 0 and self.covers[k] else 0
```

**2c. The build() function.** Rewrite it so that:

- `bounds = load_interim("india_boundaries")`, `districts_src = load_interim("india_districts")`,
  `ne = load_interim("natural_earth")`, `etopo = load_interim("etopo")`,
  `osm = load_interim("osm_vector_landuse")`, `osm_nat = load_interim("osm_vector_natural")`

  The OSM layers are one interim each (Task 8), and each interim holds its features under
  the key `"features"`. So the land-use shapes are `osm["features"]` and the natural ones
  `osm_nat["features"]` — and the world builder loads 310 MB of OSM data, not 1.06 GB.
- `states = bounds["states"]` (already sorted by name) and
  `districts = districts_src["districts"]` (already sorted by code)
- the projection fit uses the **states**' rings, exactly as the US builder fits the lower 48
  from its state outlines
- `state_idx = ShapeIndex(...)` over the states; `district_idx = ShapeIndex(..., cell_km=60)` over
  the districts; `foreign_idx` and `lake_idx` as in the US builder
- the ownership sampling records **both** a state index and a district index per sample point,
  so `district_samples` holds 7 indices per cell (sample 0 = the centre) and `district` holds
  the majority district
- the land-cover block becomes:

```python
    # --- land cover from OSM landuse --------------------------------------------------
    shapes = [(p, _rings_of(g)) for p, g in osm["features"] if _rings_of(g)]
    shapes += [(p, _rings_of(g)) for p, g in osm_nat["features"] if _rings_of(g)]
    cover_idx = _CoverIndex(shapes, proj)
    lattice = hex_lattice(HEX_RADIUS_KM, COVER_STEP_KM)
    cover = [0] * grid.size
    pct = {k: [0] * grid.size for k in PCT_KEYS}
    for i in range(grid.size):
        cx, cy = grid.center(*grid.col_row(i))
        samples = []
        for ox, oy in lattice:
            cid = cover_idx.locate(cx + ox, cy + oy)
            if cid:
                samples.append(((cx + ox, cy + oy), cid))
        cid, counts = india_cover.cover_at(samples)
        cover[i] = cid
        total = len(samples)
        if total:
            for key, n in counts.items():
                pct[key][i] = round(100 * n / total)
    print(f"    {len(lattice)} cover points per hex; {sum(1 for c in cover if c)} hexes with cover")
```

- `world.json` is assembled with the same keys as the US builder, plus:
  - `"district"` in place of `"county"`, `"district_samples"` in place of `"county_samples"`
  - `"districts"` (the code list) in place of `"counties"`
  - `tables.cover` rows built from `india_cover.COVER` as
    `{"id": cid, "key": key, "name": name, "color": color, "rule": rule}` — **no `nlcd` key**,
    since there is no NLCD here. If the frontend's legend reads `t.nlcd`, keep the key with an
    empty list `[]` so the legend still renders; check `web/js/ui/lenses.js` and
    `web/js/render/map.js` for `nlcd` before deciding.

**Write the file in full.** Do not leave `TODO` markers: every one of the US builder's
sections (projection fitting, elevation statistics, ownership sampling, water classification,
relief classification, land cover, rivers, state and district lists, and the `world.json`
assembly) must exist in the India version.

- [ ] **Step 3: Build and check**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m pipeline build world --deps
uv run python -m unittest tests.test_india_world -v
```

Expected: the builder prints `grid 79×99 = 7821 hexes of 25 km` and `2,0xx Indian land
hexes`; all 5 tests PASS.

If `test_indian_cells_belong_to_a_state_and_a_district` fails with "cell N has no district", the
district shapes are not covering some land hexes — check that `india_districts` has 640
districts and that the district `ShapeIndex` is built with `cell_km=60` like the US county
index.

- [ ] **Step 4: Update the data contract**

In `indiaciv/docs/DATA_CONTRACTS.md`, rewrite the **world.json** section so it describes
India's file. The changes from the US contract are:

- `"county"` → `"district"` and `"county_samples"` → `"district_samples"`; the district
  array holds a **code list**, not a geoid list
- `"counties"` → `"districts"`, and the district rows are
  `{"code", "name", "state_code", "since", "area_km2", "population"}`
- `"states"` rows are `{"code", "abbr", "name", "since"}` — `since` is the year the unit took
  its present form, and `null` for units unchanged since 1956
- `tables.cover` rows have no `nlcd` key; their `rule` text names the OSM landuse tags
- `pct` keys are unchanged: `forest`, `crop`, `pasture`, `grass`, `shrub`, `wetland`,
  `developed`
- the cover section explains that cover comes from OSM landuse polygons, not NLCD, and
  repeats the uneven-coverage caveat

Also add a short **Sources** note recording the four new source ids — `india_boundaries`,
`india_districts`, `osm_vector`, `etopo` — with their publishers and licences.

- [ ] **Step 4b: Decide what an Indian hex on no state outline becomes**

The world builder decides a hex's owner in this order: a state outline, then a foreign country,
then sea. Natural Earth no longer contains India (Task 7 excluded it, along with the Siachen
Glacier), so an Indian hex that falls on **no** geoBoundaries state outline now resolves as
**water**, not as foreign land.

geoBoundaries' ADM1 covers all of India, so this should not happen in practice — but the 2011
district layer has a real hole: the ~85,835 km² far-north J&K polygon the census marked "not
enumerated" belongs to no district, and it sits inside the state outline. So the distinction
that matters is:

- a hex on a state outline but on no district → it is **Indian land with no district**, and must
  not be drawn as sea;
- a hex on no state outline at all → a real gap in the coverage, which should be reported.

Make the builder report the second case explicitly (a count, printed), and confirm the first
case is not being silently turned into water. This is a check you add to the builder, not a
change to the ownership rule.

- [ ] **Step 5: Add a builder check**

In `indiaciv/pipeline/build/world.py`, add:

```python
def check(web_dir: Path) -> list[tuple[str, str]]:
    """Land-area conservation: each district's hex area vs its Census 2011 area."""
    world = json.loads((web_dir / "world.json").read_text())
    grid = HexGrid(**world["grid"])
    owner, district = world["owner"], world["district"]
    hex_km2 = 2.598 * grid.radius ** 2
    seen: dict[int, int] = {}
    for i, d in enumerate(district):
        if d >= 0 and owner[i] >= 0:
            seen[d] = seen.get(d, 0) + 1
    return [
        ("PASS", f"world.json: {len(world['states'])} states, {len(world['districts'])} districts, "
                 f"{sum(1 for o in owner if o >= 0)} Indian land hexes"),
        ("NOTE", f"world.json: {len(seen)} districts own at least one hex "
                 f"(of {len(world['districts'])}); mean {hex_km2:.0f} km² per hex"),
    ]
```

- [ ] **Step 6: Fill in India's shipped projection in the browser**

The world builder has now computed India's fitted projection and grid. `web/data/world.json`
does **not** carry a `projection` key, so `web/js/render/art/terrain.js` reaches the
geography-dependent art through its `SHIPPED_PROJ` fallback — which Task 3 set to `null`. Fill
it in with the numbers this build produced:

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -c "
import json
w = json.load(open('web/data/world.json'))
print('grid:', w['grid'])
print('width', w['width'], 'height', w['height'], 'margin', w['margin'])
"
```

Then set `SHIPPED_PROJ` in `web/js/render/art/terrain.js` to the matching
`{ min_x, max_y, margin, grid: [radius, cols, rows] }`. The use site's `sp &&` guard **stays**
— it is harmless once the object is back, and it keeps a null fallback from throwing:

```javascript
const SHIPPED_PROJ = { min_x: <min_x>, max_y: <max_y>, margin: <margin>, grid: [<radius>, <cols>, <rows>] };
...
const p = raw.projection
  || (sp && raw.margin === sp.margin && g.R === sp.grid[0] && g.cols === sp.grid[1] && g.rows === sp.grid[2] ? sp : null);
```

Also revisit the US-specific bounds in that file while you are there: `terrain.js:434` tests
`t.lon[i] < -98` (a US meridian) and `:420,:428` test US regions (Colorado Plateau, Great Basin).
They are inert for India, but they should not stay as silent US assumptions.

- [ ] **Step 7: Commit**

```bash
git add pipeline/build/world.py docs/DATA_CONTRACTS.md web/js/render/art/terrain.js && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(build): the world builder for india"
```

---

### Task 11: Source — ESA WorldCover 10 m land cover

**Files:**
- Create: `indiaciv/pipeline/sources/worldcover.py`
- Modify: `indiaciv/pyproject.toml` (add `rasterio`), `indiaciv/pipeline/build/india_cover.py`
- Test: `indiaciv/tests/test_worldcover.py`

**Interfaces:**
- Consumes: nothing (it is a source).
- Produces: interim `worldcover` — a **1 km class grid** over India, plus the metadata a builder needs to sample it:

```jsonc
{
  "bbox": [68.0, 6.0, 98.0, 38.0],   // lon0, lat0, lon1, lat1, degrees
  "step": 0.01,                        // degrees per cell
  "cols": 3000, "rows": 3200,
  "classes": [10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100],
  "grid": "<base64 of a zlib-compressed byte array, row 0 first, length cols*rows>",
  "vintage": "ESA WorldCover 10 m, 2021 v200",
  "note": "Class 80 is water and has no cover id; 0 means unmapped."
}
```

**Why the grid, not the raster.** The raw 10 m tiles are 7.5 GB. The map only needs a class
for each ~1 km cell, so the source downsamples once, at fetch time, into a 9.6 MB byte grid
(a few hundred KB compressed) that any builder can sample in milliseconds.

- [ ] **Step 1: Add the dependency**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv add rasterio
```

`pyproject.toml` should then read `dependencies = ["rasterio"]` and `uv.lock` will have
grown. This is the **only** dependency the project has; keep it that way.

- [ ] **Step 2: Write the source**

`pipeline/sources/worldcover.py` is a `Source` like any other:

- **`fetch()`** downloads the tiles. ESA publishes the 2021 v200 product as 3°x3° COG tiles
  named `ESA_WorldCover_10m_2021_v200_N{lat_band:02d}E{lon_band:03d}_Map.tif`, where the
  bands are `floor(lat/3)` and `floor(lon/3)`, from
  `https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/`.

  India's map window — lon 68→98, lat 6→38 — needs 121 band pairs. **19 of them are pure
  ocean and are not published**, so they return **404**. That is expected: use the existing
  `download_checked(..., skip_errors=True)` helper from `pipeline/sources/_resource_util.py`,
  which already handles a missing file without failing the fetch. The other **102** tiles
  exist and total **7.5 GB**.

  The download runs at about **4.35 MB/s**, so expect roughly **29 minutes**. Say so in the
  output — this is a long fetch, not a hang.

- **`process()`** opens each downloaded tile with `rasterio` and downsamples its `Map` band
  (band 1) into the global grid. Use `rasterio.warp.reproject` with
  `Resampling.nearest` into the tile's 300x300 window of the global grid — GDAL then reads
  only the source windows it needs, instead of decompressing 1.1 GB per tile.

  The grid is **0.01° per cell** (about 1.1 km) over lon 68→98, lat 6→38, so 3000 x 3200 =
  9,600,000 cells. Store it as a `bytes` of one class per cell, zlib-compressed and
  base64-encoded into the interim.

- [ ] **Step 3: Map the classes to the map's cover ids**

ESA WorldCover's classes, and the cover id each becomes:

| WorldCover class | name | cover id |
|---|---|---|
| 10 | Trees | 3 (forest) |
| 20 | Shrubland | 4 (scrub) |
| 30 | Grassland | 5 (grassland) |
| 40 | Cropland | 7 (cropland) |
| 50 | Built-up | 9 (urban) |
| 60 | Barren | 10 (barren) |
| 70 | Snow & ice | 11 (ice) |
| 80 | Water | **none** — it is water, not a cover |
| 90 | Herbaceous wetland | 8 (wetland) |
| 95 | Mangroves | 8 (wetland) |
| 100 | Moss & lichen | 5 (grassland) |

Put this table in `pipeline/build/india_cover.py` as `WORLDCOVER_CLASS`, beside the existing
OSM `FCLASS` table — **do not delete the OSM table**: it stays as the fallback, and its 23
tests stay green.

- [ ] **Step 4: Verify**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m pipeline fetch worldcover      # ~29 minutes
uv run python -m pipeline process worldcover
uv run python -c "
import json
d = json.load(open('data/interim/worldcover.json'))['data']
print('grid', d['cols'], 'x', d['rows'], 'over', d['bbox'], 'step', d['step'])
"
```

Then check the class mix over India and print it — it is the whole point of this task:

```bash
uv run python -c "
import base64, json, zlib
from collections import Counter
d = json.load(open('data/interim/worldcover.json'))['data']
g = zlib.decompress(base64.b64decode(d['grid']))
c = Counter(g)
NAMES = {10:'Trees',20:'Shrubland',30:'Grassland',40:'Cropland',50:'Built-up',60:'Barren',
         70:'Snow & ice',80:'Water',90:'Herbaceous wetland',95:'Mangroves',100:'Moss & lichen'}
for k, n in c.most_common():
    print(f'   {k:>4} {NAMES.get(k,"?"):<20} {n:>10,}  {100*n/len(g):5.1f}%')
"
```

**The expected result, and the reason for this task:** cropland should be around **40%** and
trees around **20%**. That is what India looks like. The OSM land-use layer it replaces
mapped farmland at only 0.3% of the country's area, which made the map read as half forest.

- [ ] **Step 5: Wire the grid into the world builder**

The builder must use the WorldCover grid for the land cover whenever the interim exists,
and fall back to the OSM land use when it does not. Without this the map keeps reading as
half forest.

In `pipeline/build/world.py`, add a `_WorldCoverIndex` beside the existing `_CoverIndex`:
it samples the grid at a map-km point (convert the point to lon/lat with the projection's
inverse, then to a grid cell), and returns the WorldCover class, mapped through
`india_cover.WORLDCOVER_CLASS` to a cover id. Class 80 (water) has no cover id and must
be treated as *no cover* rather than as land.

Then, in the land-cover block, prefer the WorldCover samples and fall back to the OSM
polygons when `load_interim("worldcover")` raises `FileNotFoundError`. Print which source
was used, and have `world.json`'s cover note say so — the Almanac must not claim a
land-cover source that was not used.

**Verify the result**, which is the whole point of the task:

```bash
uv run python -m pipeline build world --deps
uv run python -c "
import json
from collections import Counter
w = json.load(open('web/data/world.json'))
owner = w['owner']
names = {r['id']: r['name'] for r in w['tables']['cover']}
c = Counter(w['cover'][i] for i,o in enumerate(owner) if o >= 0)
for cid, n in c.most_common():
    print(f'   {cid:>2} {names.get(cid,"?"):<18} {n:>5}  {100*n/2026:5.1f}%')
"
```

Cropland should now be roughly **40%** of the land hexes and forest roughly **20%**, against
the OSM-derived 2.9% and 50.6%. If the mix has not moved, the grid is not being sampled —
check the grid's row order (row 0 must be the **northernmost** row) and that the grid's
`bbox` and `step` match what the builder assumes, before anything else.

- [ ] **Step 6: Commit**

```bash
git add pipeline/sources/worldcover.py pipeline/build/india_cover.py pipeline/build/world.py \
        pyproject.toml uv.lock tests/test_worldcover.py
git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(sources): esa worldcover 10m land cover for india"
```

---

### Task 15: Make the app boot without Plan 2's data

**Files:**
- Modify: `indiaciv/web/js/main.js`, `indiaciv/web/js/world.js`, and any other file the browser
  actually needs to tolerate a missing `cities.json` / `nation.json`.

**Interfaces:**
- Consumes: `web/data/world.json` (present), `web/data/cities.json` and `web/data/nation.json`
  (absent in Plan 1).
- Produces: an app that **opens and shows the map of India**, with no console errors, before
  Plan 2 builds the cities and the national figures.

**Why this task exists.** `web/js/main.js:53-55` loads the seven data files like this:

```javascript
  const [world, cities, nation, lenses, sources, resources, statesData] = await Promise.all([
    loadJSON("world"), loadJSON("cities"), loadJSON("nation"),
    loadJSON("lenses", true), loadJSON("sources", true), loadJSON("resources", true), loadJSON("states", true),
  ]);
```

`loadJSON(name, optional = false)` returns `null` when `optional` is true and **throws** otherwise.
`world` is required and present. **`cities` and `nation` are required but Plan 1 never builds
them**, so the app dies at boot with *"Could not load the map data (data/cities.json: HTTP 404)"*.
That was found by the Task 13 reviewer, which drove a real browser against a scratch copy with
stub files.

The map itself does not need either file: `prepareWorld(world, cities, extras)` uses `cities`
in exactly one place — `for (const c of cities) ...` at `web/js/world.js:98` — so it needs
`cities || []`.

**What to do.**

1. Make `cities` and `nation` **optional** loads, exactly like `lenses`, `sources`, `resources`
   and `states` already are.
2. Guard every place the app dereferences them, so that a null is handled rather than crashing.
   Find them by searching `web/js/` for `state.cities`, `state.nation`, `data.nation` and `cities`
   — and by **actually running the app**, because a static read will not find every path.
3. Where the UI would show the national figures or a city list, show nothing rather than a
   placeholder full of zeroes. **A missing figure must read as missing, not as 0** — that is the
   project's "null never means 0" rule, and it applies to the browser as much as to the data.

**Verify in a real browser.** The chrome-devtools MCP server is available in this environment.
Serve the site and confirm:

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m pipeline serve --port 8765 &
sleep 3
curl -s -o /dev/null -w "index.html http=%{http_code}\n" http://127.0.0.1:8765/
```

- the page loads and the map of India is visible,
- the browser console has **no errors**,
- clicking a land hex opens its district panel and does not throw,
- the top bar shows no national figures but no crash and no zeroes.

**Do not** stub `cities.json` or `nation.json` with fake data. Plan 2 builds them for real; a
stub would be a lie in the data directory.

- [ ] **Step 2: Commit**

```bash
git add web/js/main.js web/js/world.js
git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(web): boot the map before the city and national data land"
```

---

### Task 12: Point the check gate at India

**Files:**
- Modify: `indiaciv/pipeline/check.py`

**Interfaces:**
- Consumes: `web/data/*.json`.
- Produces: the same PASS/NOTE/WARN/FAIL report, exit 1 on FAIL, with India's vocabulary and India's required files.

- [ ] **Step 1: Replace the US constants**

In `indiaciv/pipeline/check.py`:

```python
# Density lens total vs the Census 2011 district total. Tight because lenses.py uses the
# same land-share formula, so this mainly catches dropped or double-counted people.
CONSERVATION_TOLERANCE = 0.005
LENS_NULL_WARN = 0.05  # share of Indian cells with a null lens value

REQUIRED = ["world.json", "cities.json", "states.json", "nation.json", "lenses.json", "sources.json"]
OPTIONAL = ["resources.json", "districts.json"]
```

and change `COUNTY_FORMATS` / `COUNTY_TEXT` to:

```python
DISTRICT_FORMATS = (LENS_FORMATS - {"category"}) | {"text", "km2"}  # categorical district columns are "text"
DISTRICT_TEXT = ["district_code", "name", "state", "mr"]

# India's district codes are FOUR digits (the Census of India 2011 district code, e.g. 0915
# for Bijnor), not the five-digit US FIPS shape. `pipeline/check.py` still hard-requires
# five digits — relax it to four in this task, and say so in the check's own text.

# The districts interim keys districts by the Census 2011 district code ("0915"), while the
# states interim keys states by shapeISO ("IN-UP") and abbr ("UP"). A hand-written crosswalk
# from the Census state code ("09") to the state's abbr is therefore required.
#
# WARNING, verified against the Census D-11 listing and the NSS 68th-round microdata: the
# Census district-code sequence is NOT the NSS microdata `District_Code` sequence. The two
# diverge for many districts — Pilibhit is 0920 in the Census listing and 0921 in NSS,
# Hardoi 0924 vs 0925, Unnao 0925 vs 0926, Lucknow 0926 vs 0927, Varanasi 0966 vs 0967.
# Any join to NSS or PLFS microdata must use an explicit crosswalk, never the raw code.
```

- [ ] **Step 2: Rename the county-specific checks**

Rename `check_counties` to `check_districts`, and inside it replace every "county" in the
message strings with "district". The file it reads is now `web/data/districts.json`.

- [ ] **Step 3: Update the state cross-check**

`check_states` compares each state against `world.json["states"]` by code. The key is now
`code`, not `fips`:

```python
        self.assertIn(s.get("code"), world_codes)
```

If the function reads `s["fips"]`, change it to `s["code"]`.

- [ ] **Step 4: Run the check**

Before running it, fix one stale read: `pipeline/check.py` reads `_world.county_samples`,
which Task 2 renamed to `_world.district_samples`. Left as it is, the district-coverage
line fails with "interim missing" on a perfectly good build.

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m pipeline check
```

Expected: `world.json` lines are PASS or NOTE. The lines for `cities.json`, `states.json`,
`nation.json`, `lenses.json` and `sources.json` are FAIL — those files are not built yet.
That is expected in Plan 1; they are Plan 2's work. Do not mark them PASS by removing them
from `REQUIRED` — instead leave them failing and note it here:

> **Plan 1 exit state.** `pipeline check` exits 1 because the data files that Plan 2 produces
> are missing. That is the expected state at the end of Plan 1. The Plan 1 gate is instead:
> `pipeline build world --deps` succeeds, `tests/test_india_world.py` passes, and the map
> renders in a browser.

- [ ] **Step 5: Commit**

```bash
git add pipeline/check.py tests/test_check.py tests/test_military.py tests/test_wonders.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(check): validate india data with district vocabulary"
```

---

### Task 13: Country copy in the browser

**Files:**
- Modify: `indiaciv/web/index.html`
- Modify: `indiaciv/web/js/ui/pedia.js`, `indiaciv/web/js/ui/topbar.js`, `indiaciv/web/js/app/help.js`
- Modify: `indiaciv/web/js/app/share.js` (`SITE_URL`)

**Interfaces:**
- Consumes: `web/data/world.json`.
- Produces: a browser app that opens on a map of India with no console errors and no US-specific copy.

- [ ] **Step 1: Find every US-specific string**

```bash
cd /Users/amitkairon/Downloads/indiaciv
grep -rn --include=*.js --include=*.html -iE "united states|u\.s\.|america|county|interstate|\$USD|usaciv|lower 48|america" web/ | grep -v "^web/dev/" | head -40
```

Every hit is either fixed in this task or belongs to a Plan 2/3 file that does not exist yet.

- [ ] **Step 2: Fix the page title and social card**

In `indiaciv/web/index.html`, change the `<title>`, the `og:title`, `og:description` and
`twitter:*` tags from the United States to India, and change the `SITE_URL` meta / canonical
URL to the `indiaciv` domain you intend to publish at. Leave the URLs pointing at
`karpathy.ai/usaciv` only if you have not chosen a domain — in that case set them to a
placeholder `https://example.invalid/indiaciv` and note it in the README, so the share images
do not point at the US site.

- [ ] **Step 3: Fix the in-app help text**

In `indiaciv/web/js/ui/pedia.js`, the opening paragraph reads "This is the real United States,
drawn like a strategy game." Change it to describe India, and change the surrounding copy from
"the nation" / "U.S. values" to "India" / "national values".

In `indiaciv/web/js/ui/topbar.js` and `indiaciv/web/js/app/help.js`, replace every "U.S.",
"United States" and "county" with "India" and "district".

- [ ] **Step 4: Fix the share image URL**

In `indiaciv/web/js/app/share.js`, change `SITE_URL` to the same value you used in Step 2.

- [ ] **Step 5: Serve and verify in a browser**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m pipeline serve --port 8765
```

First the data-level check, which is the one that gates this task:

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -c "
import json
w = json.load(open('web/data/world.json'))
owner = w['owner']
indian = [i for i, o in enumerate(owner) if o >= 0]
print('grid', w['grid'], '->', w['grid']['cols'] * w['grid']['rows'], 'cells')
print('indian land hexes:', len(indian))
print('water hexes:', sum(1 for o in owner if o == -1))
print('foreign hexes:', sum(1 for o in owner if o == -2))
print('states:', len(w['states']), 'districts:', len(w['districts']))
print('district cover:', sum(1 for d in w['district'] if d >= 0), 'cells have a district')
assert len(indian) > 1500, 'too few Indian land hexes'
assert len(w['states']) == 36, 'expected 36 states and union territories'
assert len(w['districts']) > 600, 'expected 640+ districts'
print('DATA CHECK OK')
"
```

Expected: roughly 2,050 Indian land hexes, 36 states, 640+ districts, and `DATA CHECK OK`.

Then the browser confirmation, which needs a browser tool — if none is available, say so in
your report rather than claiming you saw it. Serve the site and confirm:

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m pipeline serve --port 8765
```

- the map draws **India**, recognisably — the peninsula, the Himalaya in the north, the
  Western Ghats, the Thar in the west;
- the browser console has **no errors**;
- clicking a hex shows a panel that says "district", not "county";
- the top bar shows an empty or placeholder nation panel, without a crash.

**If the map is blank**, check in order: (1) `web/data/world.json` exists and has `owner` with
at least 1500 non-negative entries; (2) `web/js/main.js` reads `world.json` and not a missing
file; (3) the browser console error text.

- [ ] **Step 6: Commit**

```bash
git add web/ && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(web): india copy in the browser shell"
```

---

### Task 14: Plan 1 acceptance

**Files:**
- Modify: `indiaciv/README.md`

**Interfaces:**
- Consumes: everything above.
- Produces: a documented, working India map.

- [ ] **Step 1: Rewrite the README's opening and data-source table**

Replace the "United States as a strategy game" title and the 31-row source table with India's:
the 36 states/UTs from geoBoundaries, the Census 2011 districts, ETOPO1, Natural Earth and the
OSM extract, each with publisher and licence, plus a short "What is and is not real" section
saying that the demographic data arrives in Plan 2.

Also replace every remaining reference to the US project **anywhere in the README**, not just
in the opening: the live URL (`karpathy.ai/usaciv`), the `usaciv-source.zip` download link,
the packaging instructions that name `usaciv.zip`, and the deploy instructions that tell the
reader which address to change. The README must not tell anyone to publish this as the US
project. Check with:

```bash
cd /Users/amitkairon/Downloads/indiaciv
grep -n "usaciv\|United States\|karpathy" README.md
```

Expected: no hits.

- [ ] **Step 2: Run the full Plan 1 gate**

```bash
cd /Users/amitkairon/Downloads/indiaciv
uv run python -m unittest discover -s tests 2>&1 | tail -5
uv run python -m pipeline build world --deps
uv run python -c "
import json
w = json.load(open('web/data/world.json'))
owner = w['owner']
print('land hexes:', sum(1 for o in owner if o >= 0))
print('water hexes:', sum(1 for o in owner if o == -1))
print('foreign hexes:', sum(1 for o in owner if o == -2))
"
```

Expected: tests pass (the same set that passed at the end of Task 2), the build succeeds, and
the hex counts are roughly 2,000 Indian land, the rest sea and foreign land.

- [ ] **Step 3: Confirm `usaciv` is untouched**

**Do not run the pipeline inside `usaciv`.** `usaciv` has no `data/` cache, so
`pipeline build world --deps` would download the US sources into it and rewrite its
`web/data/world.json` — which the Global Constraint forbids. Prove the original is untouched
without writing anything:

```bash
cd /Users/amitkairon/Downloads/usaciv
find . -path ./.git -prune -o -path ./.idea -prune -o -type f -print | wc -l
find . -path ./.git -prune -o -path ./.idea -prune -o -type f -newermt "2026-11-26 12:16" -print
```

Expected: the file count is unchanged from the fork, and the second command prints **nothing** —
no file in `usaciv` has been modified since the fork. A non-empty listing means something wrote
there: stop and restore it.

- [ ] **Step 4: Commit**

```bash
cd /Users/amitkairon/Downloads/indiaciv
git add README.md web/data/sources.json && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "docs: describe the india build"
git log --oneline
```

Expected: thirteen commits — one per task, plus the extra "chore: untrack the IDE cache"
commit Task 2 makes.

---

### Task 16: Replace the US social card with an India one

**Files:**
- Modify: `indiaciv/web/og-image.png` (binary — regenerate)
- Modify: `indiaciv/web/index.html`

**Why this task exists.** `web/og-image.png` is still the **US** social card inherited from the
fork. It reads "UNITED STATES", "A strategy-map atlas of the real economy", "Data: Census ACS,
BEA, NOAA, USGS/MRLC, EIA, Natural Earth", a `civ-usa` footer, and city banners for Seattle,
Portland, San Francisco, Los Angeles, Denver, Houston, Minneapolis, St. Louis, Chicago, Atlanta,
Miami, Tampa, New York and Boston.

`web/index.html:18` and `:25` point `og:image` and `twitter:image` at it, and the alt text added in
Task 13 reads "Hex map of India, in the style of a strategy game". So publishing `web/` as it
stands ships a United States card for an India game, described by alt text that does not match the
image it names.

**What to do.**

1. **Produce the card from the app's own share composer.** `web/js/app/share.js` already renders an
   India card: `composeImage()` draws the title "INDIA" (`web/js/app/share.js:118`), the subtitle
   "The real country, drawn like a strategy game" (`:122`) and the credit line "Data: Census of
   India, geoBoundaries, ETOPO1, ESA WorldCover, Natural Earth" (`:28`). Do not hand-draw a card —
   use the app's, so the card cannot drift from the app.

   Drive it in a real browser (the chrome-devtools MCP server is available): serve the site with
   `uv run python -m pipeline serve --port 8765`, open it, click the share button and use
   "Download image" (a 1600×900 PNG). The browser writes the file to the download directory.

2. **Frame it on the whole of India**, the way the US card frames the whole of CONUS. Plan 1 has no
   cities, so the card carries no city banners — that is correct for this build, not a gap to fill.

3. **Size it.** The composer renders 1600×900 (16:9). The file it replaces is 1200×630 (1.905:1).
   Resize to **1200×675**, the same 16:9 aspect as the composer's output, so the scale is uniform
   and nothing is distorted. `sips` ships with macOS and is fine for this one-off asset
   (`sips -z 675 1200 in.png --out out.png`). Do **not** squash 1600×900 into 1200×630: that is a
   7% vertical squeeze of the map. `sips` produces a committed binary and nothing in the pipeline
   may call it — it must not become a dependency.

   Update the comment at `web/index.html:11`, which says "og-image.png is a 1200x630 render of the
   home view", to say 1200×675.

4. **Fix the search placeholder.** `web/index.html:36` says `placeholder="Search cities & states"`,
   but Plan 1 ships no `cities.json`, so the search covers states only. The placeholder must not
   promise a feature the build does not have — the same rule Task 13 applied to the meta
   description. Use `placeholder="Search states"`, and say in the report that Plan 2 must revisit
   the wording when `cities.json` lands.

**Verify.**

- Open the new `web/og-image.png` and confirm: no US text remains; it says INDIA; the credit line
  names the Indian sources; the map area shows India; the file is 1200×675.
- `web/index.html`'s og/twitter alt text describes the image that is actually there.
- The app still boots in a browser with no JavaScript errors.

- [ ] **Step 2: Commit**

```bash
git add web/og-image.png web/index.html && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "docs(web): replace the us social card with an india one"
```

---

### Task 17: The Almanac must list only the sources that built this map

**Files:**
- Modify: `indiaciv/pipeline/build/catalog.py`, `indiaciv/pipeline/sources/__init__.py` (or wherever
  the rule lives), `indiaciv/web/data/sources.json` (regenerated), `indiaciv/tests/…`

**Why this task exists.** `web/data/sources.json` is the Almanac's bibliography, and the Almanac's
Sources page renders it to the user (`web/js/ui/pedia.js:125`). The file currently holds **34**
entries: the six that actually built the India map, plus **27 inherited US sources** — ACS, BEA,
BLS QCEW, EIA, MSHA, USGS, DoD, FHWA, USACE, FAA, NPS, NSF, CDC PLACES, FEMA, MIRTA, IPEDS, the
US NLCD, the US Census gazetteer and more. Every one of the 27 has `"vintage": null` and
`"files": []`, because none was ever fetched in this repo. So the shipped India app tells the
user its map was built by the American Community Survey, the Bureau of Economic Analysis, the
Department of Defense and the National Park Service.

That breaks the spec's Stage 1 acceptance criterion 5 — "No US-specific string remains in the
user-visible copy of `web/`" — and the Global Constraint that the Almanac is generated from the
registered `SourceInfo`s, which is true of these entries but says nothing about whether they
built this map.

One entry is wrong in a second way: `natural_earth_roads` (Natural Earth 1:10m roads and rail)
has a vintage and a fetched file, but its `process()` filters `sov_a3 != "USA"`, so with the
India window it yields **0 road features** (only 678 rail features) and its vintage still names
the US 1:10m release. Plan 3 replaces the roads with the OSM extract; until then it must not be
presented as a source of the Indian map.

**What to do.**

1. **Make the catalog list only the sources behind the files this build actually ships.**
   - `pipeline/build/catalog.py` iterates `pipeline.sources.SOURCES`, and
     `pipeline/sources/__init__.py` auto-discovers every module in the package — so the 27 US
     source modules are registered, and each one is cited.
   - **The rule**: a source appears in `web/data/sources.json` if and only if it contributed to a
     file this build shipped. For Plan 1 the shipped files are `world.json` (and `sources.json`
     itself), and `pipeline/build/world.py`'s `REQUIRES` are `india_boundaries`,
     `india_districts`, `natural_earth`, `etopo`, `osm_vector_landuse`, `osm_vector_natural` and
     `worldcover` — six real sources: geoBoundaries ADM1, Census 2011 districts, Natural Earth
     1:50m, ETOPO1, the Geofabrik OSM extract and ESA WorldCover.
   - **Expected outcome**: `web/data/sources.json` names exactly the sources that built the map —
     no US agency, and no entry with a null vintage. Each entry must keep its `vintage` and its
     file provenance (`url`, `sha256`, `bytes`, `retrieved`) exactly as it is today, because that
     is where the user reads where the data came from.
   - **The mechanism is yours to choose, but it must be a rule, not a hard-coded list of ids.**
     Two shapes that work: (a) resolve the transitive `REQUIRES` closure of the builders whose
     `PRODUCES` files are present in `web/data/`, mapping interim names back to the source that
     wrote them (`osm_vector_landuse` and `osm_vector_natural` are per-layer interims of the one
     `osm_vector` source); or (b) retire the inherited US sources explicitly — a `RETIRED` set in
     `pipeline/sources/__init__.py` with a comment saying they are inherited from `usaciv`, feed
     nothing in this build, and are removed in Plan 2 — and have the catalog skip them.
   - Whichever you pick, `pipeline fetch` must not start downloading ACS and BEA (it iterates the
     same registry at `pipeline/__main__.py:155`), and `pipeline check` must stay green on its
     `sources.json` checks.

2. **Remove `natural_earth_roads` from the bibliography.** It produced zero road features for
   India and its vintage names the US 1:10m release. If the rule in step 1 drops it on its own
   (it is not in `world.py`'s `REQUIRES`), that is enough. Do **not** retarget the roads source
   here — Plan 3 owns that.

3. **Guard it with a test.** A test that fails if any entry in `web/data/sources.json` has a null
   or empty `vintage`, or an empty `files` list, or names a source this build does not use. The
   point is that the next source Plan 2 adds must arrive with its provenance, and that the US
   entries cannot come back.

**Verify.**

- `uv run python -m pipeline build catalog` (or whatever the builder is invoked as) regenerates
  `web/data/sources.json` with exactly the expected source ids, each with a real vintage and at
  least one file carrying a sha256.
- `uv run python -m pipeline check` — no new FAIL, and no new WARN about sources.
- `uv run python -m unittest discover -s tests` passes.
- Open the Almanac's Sources page in a browser and read it: every source it lists must be a source
  of the map of India.

- [ ] **Step 2: Commit**

```bash
git add pipeline/build/catalog.py pipeline/sources/__init__.py web/data/sources.json tests/ && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "fix(sources): cite only the sources that built the india map"
```

---

## What Plan 1 does not do

- **No economic data.** No yields, no cities, no top-bar figures, no lenses. That is Plan 2.
- **No map improvements.** Roads, rail, ports, airports and power plants are in the OSM interim
  but nothing draws them yet. That is Plan 3.
- **No City View, no advisors, no Almanac bibliography beyond the source registry.** Plan 2 and 3.
- **The Military advisor does not exist**, and will not be added: there is no public Indian
  equivalent of the US MIRTA installation file, and shipping a hollow layer would
  misrepresent the data. The Almanac says why.
