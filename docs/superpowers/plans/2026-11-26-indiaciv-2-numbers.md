# indiaciv Plan 2 — India in numbers

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fill the map with the real India — the people, the money, the work and the cities — so the
map stops being a coastline with a legend and becomes a country you can read.

**Architecture:** Plan 1 built the geometry: 7,777 hexes over India's true extent, 36 states and
union territories, 640 Census-2011 districts, ESA WorldCover land cover, ETOPO relief, Natural Earth
rivers and a Geofabrik OSM extract. This plan adds the *numbers* on top of that geometry, using
India's own statistical instruments: the Census of India's Primary Census Abstract for people,
MoSPI's State Domestic Product for money, PLFS for work, AISHE for knowledge, and the NITI SDG
Index for the composite scores. It writes `cities.json`, `states.json`, `nation.json` and
`lenses.json`, publishes the district crosswalk, and turns the four remaining `FAIL`s of the
`check` gate into `PASS`es.

**Tech Stack:** Python 3.11+ (standard library only), ES modules + Canvas 2D in the browser (no
framework, no npm, no build step), `uv` for the Python runtime, `unittest` for tests.

**Spec:** `docs/superpowers/specs/2026-11-26-indiaciv-design.md` (see §6.2–6.5, §7.2, §8, §9,
§12, §14, §15, §16, §18)

---

## Global Constraints

- **The census is 2011.** Every demographic figure is labelled `2011 census`. District population
  *growth* is `null` — not 0 — because the PCA has no later year; state growth is carried from
  MoSPI's own series and the Almanac states the gap to today.
- **`null` never means `0`.** Missing data stays missing, everywhere, in every file, including the
  browser. A district whose population cannot be assembled is `null`.
- **No official district GDP exists.** District Gold is `null` unless NITI's district per-capita
  income can be turned into an estimate, in which case it is flagged `gdp_estimated` and marked ≈
  in the UI. Never present an estimate as a measurement.
- **Every figure carries a vintage string** naming the publisher and year it came from
  (`"2011 census"`, `"MoSPI SDP 2025"`, `"PLFS 2024-25"`, …).
- **Every source registers a `SourceInfo`** with `id`, `title`, `publisher`, `homepage`, `license`,
  `description` and `used_for`. The Almanac is generated from these; a source without one is
  invisible to the user.
- **Downloads go through `Source.download()`** so the provenance manifest (URL, sha256, size, date)
  is recorded. Never use `urllib` directly in a source. **A source with several candidate URLs
  keeps the list**, tries each with `download_checked(..., skip_errors=True)` from
  `pipeline/sources/_resource_util.py`, and records in `_files` which one it actually used.
- **Interim files are written with `save_interim()`** and read with `load_interim()`; web files
  with `write_web()`.
- **A builder declares `REQUIRES` and `PRODUCES`** and may define `check(web_dir) -> list[(level,
  message)]` with level in `PASS`/`NOTE`/`WARN`/`FAIL`. It never edits `pipeline/check.py`.
- **One Python dependency: `rasterio`.** Everything else is standard-library-only. **One system
  tool: `bsdtar`** (libarchive), used only to read the `.7z` archives the DataMeet Census release
  ships, and only when the official Census route is unreachable. `bsdtar` is present on macOS as
  `/usr/bin/bsdtar` and on Linux via `libarchive-tools`; if it is missing the source that needs it
  **fails loudly** and names the tool. It is not a Python dependency and nothing in the build may
  assume it silently.
- **Stage only the files you changed — never `git add -A`.** Other workers' in-flight work shares
  this working tree, and a blanket add sweeps it into your commit. Name the paths explicitly.
- **Commit after every task**, using a conventional-commit message: `feat(scope): …`, `fix(scope): …`,
  `chore(scope): …`, `refactor(scope): …`, `docs(scope): …` or `test(scope): …`. The scope in
  parentheses is optional, but the type prefix is not.
- **`usaciv` at `/Users/amitkairon/Downloads/usaciv` is never modified.**

---

## What was verified about the sources on 2026-11-27

Every source below was probed from the development machine on 2026-11-27. **Record these results in
each task's report, and re-probe at implementation time** — reachability changes.

| Source | Route | Result on 2026-11-27 |
|---|---|---|
| **The `www.` prefix matters.** `www.censusindia.gov.in` and `nada.nic.in` time out from this machine (connect timeout after 75 s), but **`censusindia.gov.in` without `www.` serves the NADA catalogue downloads directly**, and `mospi.gov.in` answers too. Every earlier "unreachable" verdict for the Census was an artefact of the prefix. |
| Census PCA, district level | `https://censusindia.gov.in/nada/index.php/catalog/6191/download/9268/DDW_PCA0000_2011_Indiastatedist.xlsx` | **reachable** — 1,376,414 B, sha256 `7a8f70d4…`; **byte-identical** to the two GitHub mirrors, so the mirror is a *verified* fallback, not a hope. Parses with the project's stdlib reader: 2,029 rows (India + 35 states + 640 districts, each Total/Rural/Urban) × 94 fields — `No_HH, TOT_P, TOT_M, TOT_F, P_06 …, P_LIT, P_ILL, TOT_WORK_P, MAINWORK_P, MAIN_CL_P, MAIN_AL_P, MAIN_HH_P, MAIN_OT_P, MARGWORK_P, MARG_CL_P, …, NON_WORK_P` |
| Census PCA, urban agglomeration | `https://censusindia.gov.in/nada/index.php/catalog/45261/download/48987/PCA11-UA-0000.xlsx` | **reachable** — 2,031,740 B, sha256 `c38d96e0…`; `Data` sheet, 3,319 rows; columns `ST Code, DT Code, SubDT Code, Town Code, UA Code, UA Name, Level, Ward From/To, No_HH, TOT_P, …` — `Level` 0 is the UA, 1 its constituent group, 2 a town/ward, 3 or blank a single-town UA. **It carries 298 UA-level rows, not 393** — 220,162,820 persons against a Census urban total of 377,106,125, i.e. **58 % of urban India** — and nine states have no UA row at all (Sikkim, Arunachal Pradesh, Nagaland, Mizoram, Tripura, D&NH, Lakshadweep, A&N). The UA code is also **not unique** (61 distinct codes for 298 rows), so a city's key must be **`(state, ua_code)`**, never the code alone. |
| Census basic population figures (tehsil level) | `https://censusindia.gov.in/nada/index.php/catalog/42559/download/46185/2011-IndiaStateDistSbDistTwn-0000.xlsx` | **reachable** — 16,044,425 B; 28,390 rows: 1 India + 35 states + 640 districts + **5,988 sub-districts**, each with `No_HH, TOT_P, TOT_M, TOT_F, …`. **This is the tehsil population the district crosswalk needs — no SHRUG required.** |
| Census 2011 town/village directory | `https://github.com/yashveeeeeeer/india-geodata/releases/download/census/2011/PC11_TV_DIR.csv.7z` (3.09 MB) | **reachable**; `bsdtar` extracts it; 657,010 rows; columns `State Code, District Code, Sub District Code, Town-Village Code, Town-Village Name` |
| Census C-01, religious community | catalogue `11361`, file `DDW00C-01 MDDS.XLS` | catalogue located; the download was not checked |
| District crosswalk tables | `https://raw.githubusercontent.com/yashveeeeeeer/india-geodata/main/data/census/historical/{New_districts_created_1951_to_2024,District_splits_and_carveouts_1951_to_2024,District_name_changes_1951_to_2021}.csv` | **reachable**, plain CSV, ~930–1000 rows each |
| SHRUG sub-district attributes | `.../releases/download/census/2011/shrug-subdistrict-pc11.geojsonl.7z` (29.3 MB) | reachable, but licence **CC-BY-NC-SA 4.0** (non-commercial, share-alike) — **not needed**: the official basic-population-figures workbook above carries the tehsil populations |
| MoSPI State Domestic Product | `https://mospi.gov.in/sites/default/files/press_releases_statements/Statewise_SDP.xls` | **reachable** — 210,432 bytes, `application/vnd.ms-excel` (BIFF) |
| AISHE | `https://aishe.gov.in/` | reachable; the report file URL must be found and verified in Task 6 |
| `www.iso.org` | the ISO OBP browser | 403 to plain requests — **not** a usable source |
| PLFS | ✅ PDF only | `https://www.mospi.gov.in/sites/default/files/publication_reports/AnnualReport_PLFS2023-24L2.pdf` — 26.9 MB, 572 pp. Statement 7 = workers by broad NIC-2008 division; Appendix A Table 26 = 4-digit NIC-2008 all-India, Table 27 = NIC-2008 sections per State/UT. **The PDF's font layer is subsetted, so naive text extraction finds zero occurrences of "NIC" — a real text extractor is needed, and no machine-readable XLSX was found.** |
| NITI SDG India Index | ✅ state-level only | `https://www.niti.gov.in/sites/default/files/2024-07/SDG_India_Index_2023-24.pdf` (356 pp, 36 states, 16 goals, 113 indicators) and `…/2024-07/SDA_INDIA.pdf`. **District scores exist only for the eight North-Eastern states** (`…/2025-07/SDG-NER-Report.pdf`). MPI: `…/2023-08/India-National-Multidimentional-Poverty-Index-2023.pdf` — **state-level only**. |
| NFHS-5 district indicators | ⚠️ mirrors only | IIPS's own server no longer serves the factsheets (`rchiips.org` → 404 / connect fail). Reachable: `https://raw.githubusercontent.com/SaiSiddhardhaKalla/NFHS/main/India.csv` (73,631 rows, carries the 2011 census district codes) and `https://raw.githubusercontent.com/pratapvardhan/NFHS-5/master/NFHS-5-Districts.csv` (35,464 rows), plus the government-side catalogue at `data.gov.in/catalog/national-family-health-survey-5-nfhs-5-india-districts-factsheet-data-provisional`. **Third-party redistributions — the Almanac credits IIPS, not the account.** |
| Census C-01, religion | ✅ but BIFF | `https://censusindia.gov.in/nada/index.php/catalog/11361/download/14474/DDW00C-01` — 52,736 B, **BIFF8 `.xls` (OLE2), not OOXML**. The project's reader is OOXML-only, so a BIFF reader is required (see Task 5). |
| **Census UA→MR (the 29 metros)** | ❌ **does not exist in any reachable place** | The NADA master catalogue enumerates **all 779 Census 2011 tables and not one is a Metropolitan Region table**; the UA workbook has no MR column; the DataMeet release has no MR asset. The 29 MRs must be **hand-built** from the Census's own MR definition and published like the district crosswalk, or dropped. |

**The rule this table exists to enforce:** every source has more than one candidate URL, the
official one is always first and always the one named in the `SourceInfo`, and the manifest records
the URL that was actually used. A third-party mirror is a fallback, never the primary — and when one
is used, the Almanac says which mirror it was.

---

## Roadmap — the three plans of Stage 1

| Plan | Subject | Ends with |
|---|---|---|
| **1** | The map of India | ✅ A served hex map of India with terrain, states, districts, rivers, lakes, land cover |
| **2 (this one)** | India in numbers | Census PCA, GSDP, PLFS, AISHE, NITI → districts, cities, yields, lenses, top bar, City View, and a green `check` gate |
| **3** | India in detail | OSM tiles, CEA/GEM/AAI/ports, UNESCO/parks/ASI → roads, rail, ports, airports, power, wonders, advisors, Almanac |

---

### Task 1: Census 2011 — the district's people

**Files:**
- Create: `indiaciv/pipeline/sources/census_pca.py`
- Test: `indiaciv/tests/test_census_pca.py`

**Interfaces:**
- Consumes: nothing (a source). Produces: the `_census_pca` interim and the `census_pca` source id.

**Why this task exists.** Plan 1's districts have geometry and codes but no people. This is the
source of every demographic figure in the game.

**What to do.**

1. **The source.** `pipeline/sources/census_pca.py`, modelled on `pipeline/sources/india_districts.py`
   (which already reads a Census file and registers a `SourceInfo`). Candidate URLs, in order:
   - `https://censusindia.gov.in/nada/index.php/catalog/6191/download/9268/DDW_PCA0000_2011_Indiastatedist.xlsx` — **the official Census of India catalogue. The host has no `www.` prefix: `www.censusindia.gov.in` times out from the build machine while this one answers.**
   - `https://raw.githubusercontent.com/aumirza/census-dash/main/DDW_PCA0000_2011_Indiastatedist.xlsx` — a fallback mirror, **verified byte-identical** to the official file (sha256 `7a8f70d4…`)
   Use `download_checked(..., skip_errors=True)` from `pipeline/sources/_resource_util.py` so one
   dead candidate does not fail the fetch, and record which URL was used in the interim's `_files`.
   **The Almanac must name the Census of India as the publisher**, never the mirror, and say which
   URL was actually used.

2. **The reader.** The workbook is OOXML `.xlsx`. `pipeline/sources/_resource_util.py` already has a
   **stdlib OOXML reader** — use it rather than writing a new one. Read the district-level sheet
   and the state-level sheet.

3. **The interim.** One row per district, keyed by the **Census district code** (the 4-digit code
   `001`–`640`), carrying:
   - `name`, `state_code` (the 2-digit Census state code, `01`–`35`)
   - `population` (total persons)
   - `population_workers` (total workers) and the main-worker categories: cultivators, agricultural
     labourers, other workers, and (separately) the marginal workers and non-workers, so the Food
     and Production yields have a published basis
   - `households`, `literacy_rate`, `sex_ratio` (females per 1,000 males), `area_km2`
   - `vintage`: `"2011 census"`

4. **The code set.** Census district codes are 4 digits and run 001–640; the codes are **not** the
   same as the 2-digit state codes. Plan 1's `pipeline/sources/india_districts.py` already keyed the
   district polygons by `censuscode`, and the ledger records that **the codes diverge from NSS** for
   253 of 584 checked districts across 16 states — key on the Census code and say so in the docstring.

5. **The loud failures.** If the workbook yields fewer than 640 districts, or a district code that
   is not in `001`–`640`, **fail loudly** — do not write a partial interim. If the sum of the
   district populations does not match the workbook's own national total, print the difference.

**Verify.**

- `uv run python -m pipeline fetch census_pca` succeeds and records the URL it used.
- The interim has exactly 640 rows, and the population sum matches the workbook's national row.
- A district's figures match the workbook cell-for-cell for at least three districts, including one
  in each of three different states.

- [ ] **Step 2: Commit**

```bash
git add pipeline/sources/census_pca.py tests/test_census_pca.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(sources): census 2011 primary census abstract for india"
```

---

### Task 2: The district crosswalk — reconciling 2011 with today

**Files:**
- Create: `indiaciv/pipeline/sources/district_changes.py`, `indiaciv/pipeline/build/districts.py`
  (rewrite — it is currently the inherited US builder)
- Create: `indiaciv/data/interim/district_crosswalk.json` (published table — see below)
- Test: `indiaciv/tests/test_district_crosswalk.py`

**Interfaces:**
- Consumes: the `_census_pca` interim (Task 1), the `PC11_TV_DIR.csv` directory, the DataMeet
  historical CSVs. Produces: the `_districts` interim and `districts.json`.

**Why this task exists.** India's administrative geography changed after 2011: Telangana (2014),
Ladakh and the reorganization of Jammu & Kashmir (2019), the merger of Dadra & Nagar Haveli with
Daman & Diu (2020), and the 2022–24 creations in Andhra Pradesh, Arunachal Pradesh, Assam, Madhya
Pradesh and Rajasthan. The map's districts are the **2011** boundaries. The game's districts must be
**today's**, with their 2011 population reconstructed.

**What to do.**

1. **The three published tables.** Fetch them from DataMeet (plain CSV, verified reachable):
   - `data/census/historical/New_districts_created_1951_to_2024.csv` — old → new districts
   - `data/census/historical/District_splits_and_carveouts_1951_to_2024.csv` — splits and carve-outs
   - `data/census/historical/District_name_changes_1951_to_2021.csv` — renames
   These are the raw material; the crosswalk is **hand-built from them**, not read from them.

2. **The hierarchy.** `PC11_TV_DIR.csv` (from the DataMeet release `census/2011`, 3.09 MB, `.7z`)
   gives every town and village with its `State Code`, `District Code`, `Sub District Code` and
   `Town-Village Code` — 657,010 rows. Read it with `bsdtar -xOf` (or extract it once into
   `data/raw/`), and use it to answer **which tehsils (sub-districts) are in which district**,
   which is what makes the sums reconstructible. If `bsdtar` is missing, fail loudly and name it.

3. **The crosswalk table** — `data/interim/district_crosswalk.json`, hand-built and **published**:
   every row records the new district, its 2011 source district(s), the tehsil list, the rule used,
   and the source. The rules, verbatim from the spec:
   - a district created after 2011 takes its 2011 population from the **sum of the sub-district
     (tehsil) populations** it contains;
   - a 2011 district that was dissolved is dropped;
   - a 2011 district that was renamed is aliased, keeping its code.
   A district whose 2011 population cannot be assembled from tehsils is `null` — **not 0**.

4. **The tehsil populations.** From the Census's own **basic population figures** workbook,
   `https://censusindia.gov.in/nada/index.php/catalog/42559/download/46185/2011-IndiaStateDistSbDistTwn-0000.xlsx`
   (16.0 MB, verified reachable): 28,390 rows — 1 India + 35 states + 640 districts + **5,988
   sub-districts**, each with `No_HH, TOT_P, TOT_M, TOT_F, …`. It is a **Government work**, so there
   is no licence restriction and no non-commercial term to publish. Do **not** use SHRUG for this: it
   is CC-BY-NC-SA 4.0 (non-commercial, share-alike), and the official file removes the reason to.

5. **`districts.json`.** One row per district, in the same order as `world.json`'s `districts`:
   `code` (Census code), `name` (today's name), `state_code`, `area_km2`, `population`,
   `population_2011`, `since` (the year the unit took its present form), and `crosswalk` (the rule
   used to reconcile it, or `null` for an unchanged 2011 district).

6. **The loud failures.** If a crosswalk row names a tehsil that no district claims, or two
   districts claim the same tehsil, fail loudly and print both. If a district's reconstructed
   population does not match the 2011 population of its source districts to within a tolerance you
   state and justify, print the difference per district rather than averaging it away.

**Verify.**

- Every district in `districts.json` has a `population` that is either a number or an explicit
  `null` — never 0 for unknown.
- The reconstructed population of each post-2011 district equals the sum of its tehsils to the
  penny.
- The sum of all district populations equals the Census national total to ±0.1%.
- Telangana's ten districts reconstruct to the Census 2011 population of the undivided Andhra
  Pradesh, district by district.

- [ ] **Step 2: Commit**

```bash
git add pipeline/sources/district_changes.py pipeline/build/districts.py data/interim/district_crosswalk.json tests/test_district_crosswalk.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(build): the district crosswalk and india's districts"
```

---

### Task 3: Cities — the urban agglomerations the Census publishes, and the metros

**Files:**
- Create: `indiaciv/pipeline/sources/census_ua.py`, `indiaciv/pipeline/build/cities.py`
  (rewrite — inherited US builder)
- Test: `indiaciv/tests/test_cities.py`

**Interfaces:**
- Consumes: the PCA Urban Agglomeration table, `PC11_TV_DIR.csv`, the OSM `places` interim.
  Produces: the `_cities` interim and `cities.json`.

**What to do.**

1. **The source.** The Census PCA urban-agglomeration table,
   `https://censusindia.gov.in/nada/index.php/catalog/45261/download/48987/PCA11-UA-0000.xlsx`
   (2.0 MB, verified reachable): the `Data` sheet has 3,320 rows with
   `ST Code, DT Code, SubDT Code, Town Code, UA Code, UA Name, Level, Ward From, Ward To, No_HH,
   TOT_P, …`. `Level` 0 is the urban agglomeration, 1 its constituent group, 2 a town or ward, and
   3 or blank a single-town UA. Same candidate-and-skip discipline as Task 1, and the catalogue id
   is recorded in `_files`.
   **What the file actually holds, and what it does not:** it carries **298 UA-level rows, not 393**
   — 220,162,820 persons against a Census urban total of 377,106,125, i.e. **58 % of urban India**
   — and **nine states have no UA row at all** (Sikkim, Arunachal Pradesh, Nagaland, Mizoram,
   Tripura, D&NH, Lakshadweep, A&N). State coverage is uneven (Maharashtra 15 UAs, Tamil Nadu 25,
   Karnataka 11). The plan's earlier "exactly 393 cities" was a **planning assumption, not the
   published data**, and it cannot pass as an acceptance check.
   **The UA code is not unique** — 61 distinct codes serve 298 rows (e.g. `500400000` is Srinagar
   *and* Batala *and* Kozhikode) — so a city's key must be **`(state, ua_code)`**, never the code
   alone.
   **Before building, try the A-04 series** (`PC11_A04-I…VI`, e.g.
   `https://censusindia.gov.in/nada/index.php/catalog/42876/download/46544/CLASS_I.xlsx`), which
   lists towns and UAs by population-size class with 1901 and 2011 variation — it may carry the UAs
   the PCA-UA file omits. If it does, use it and say so. If it does not, **the city set is the
   ~298 the Census publishes**, the Almanac must say "the N urban agglomerations the Census 2011
   publishes, covering 58 % of urban India", and Task 10's acceptance check must change with it.
   **Never pad the city list from a third-party dataset to reach a number.**
   **The Metropolitan Region table is a separate Census file and is not yet located.** The 29 MRs
   and the UA→MR assignment must come from it; the UA workbook carries no MR column. If it cannot
   be found, **the cities still ship and the metro grouping does not** — say so in the Almanac
   rather than deriving metros from a guess. The MR id is **not** five digits: that was the US CBSA
   id shape, and `pipeline/check.py:328` and `docs/DATA_CONTRACTS.md:115` must move together with
   whatever the Census publishes.
2. **One city per UA the Census publishes** (298 as published, unless the A-04 series carries
   more). Each carries `name`, `ua_code`, the `state` it belongs to, `population`,
   `states` (the abbrs it touches), `components` (its constituent towns) and `mr` (the
   Metropolitan Region code or `null`).
3. **The metros — hand-built, because no publisher's table exists.** There is **no reachable
   UA→MR table**: the NADA catalogue enumerates all 779 Census 2011 tables and not one is a
   Metropolitan Region table, the UA workbook has no MR column, and the DataMeet release has no MR
   asset. So build the 29 MRs **by hand from the Census's own published MR definition** — a UA of
   1 million or more plus the contiguous UAs sharing its core district — and ship it as a
   **published crosswalk**, exactly like the district crosswalk in Task 2: every row records the MR,
   its member UAs, the rule used, and the source of the rule. Each MR carries its member UAs and,
   through them, its member districts — the district list is what GDP aggregation and the
   `footprint` cell list need.
   **If the crosswalk cannot be built honestly, drop the metro layer** and say so in the Almanac.
   A metro grouping invented to fill a slot is worse than no metro layer.
   **The MR id is not five digits** — that was the US CBSA id shape and there is no id to point at.
   Give each MR a code of this build's own (a two-digit ordinal is enough), and move
   `pipeline/check.py:328` and `docs/DATA_CONTRACTS.md:115` **together** with it.
4. **Positions.** Match UA names against the OSM `places` interim, with a **curated override table**
   for the top ~120 agglomerations where the two naming schemes disagree ("Greater Mumbai" /
   "Mumbai", "Bengaluru Urban" / "Bengaluru"). The override table is published in the Almanac.
5. **A UA with no matched position** is placed at the centroid of its constituent towns, or
   **dropped with a NOTE** — **never drawn at (0, 0)**.
**Verify.**

- `cities.json` holds one city per UA the Census publishes (298 unless the A-04 series turns out
  to carry more), plus 29 metros if the MR crosswalk was built honestly — and the counts match
  what the Almanac says.
- Every city has a position inside India's bounding box, and none is at (0, 0).
- The sum of the city populations equals the Census urban total to ±0.1%.

- [ ] **Step 2: Commit**

```bash
git add pipeline/sources/census_ua.py pipeline/build/cities.py tests/test_cities.py pipeline/check.py docs/DATA_CONTRACTS.md && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(build): india's urban agglomerations and metropolitan regions"
```

---

### Task 4: District population on the map — the conservation check's gate

**Files:**
- Modify: `indiaciv/pipeline/build/world.py`
- Test: `indiaciv/tests/test_india_world.py`

**Interfaces:**
- Consumes: the `_districts` interim (Task 2). Produces: `world.json` with a populated
  `districts[].population`.

**Why this task exists.** `pipeline/check.py`'s whole **conservation branch** is gated on
`world.json["districts"][i]["population"]`, which the builder currently hard-codes to `null`. Until
this task lands, that branch is inert and the check reports a NOTE forever. This is the single
highest-value line in Plan 2: it is what lets the game say "this hex holds 4.2 million people".

**What to do.**

1. In `pipeline/build/world.py`, populate `districts[].population` from the `_districts` interim,
   and `districts[].population_2011` alongside it. A district whose population could not be
   assembled stays `null`.
2. Keep the world build **deterministic**: the same inputs must give a byte-identical `world.json`.
   Re-run the build and compare the sha256 — the Plan 1 baseline is
   `8fef0ed3a506585acb69db2f9b1f6180df7e4617f8e724fa62a73d8de65165a6` for the **map-only** build;
   after this task the file legitimately changes, so record the new hash in the report.
3. Extend the builder's own `check(web_dir)` with the district-population line, so the
   conservation check reports a real number rather than a NOTE.

**Verify.**

- `uv run python -m pipeline check` — the district conservation line moves from NOTE to PASS.
- No hex shows a zero where a district's population is unknown.

- [ ] **Step 2: Commit**

```bash
git add pipeline/build/world.py tests/test_india_world.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(build): district populations on the map"
```

---

### Task 5: States — GSDP, per-capita income, growth and the sector mix

**Files:**
- Create: `indiaciv/pipeline/sources/mospi_gsdp.py`, `indiaciv/pipeline/build/states.py`
  (rewrite — inherited US builder)
- Test: `indiaciv/tests/test_states.py`

**What to do.**

1. **The source.** MoSPI's state-wise SDP. The BIFF `.xls` at
   `https://mospi.gov.in/sites/default/files/press_releases_statements/Statewise_SDP.xls` is
   **verified reachable** (210,432 bytes, `application/vnd.ms-excel`). Prefer the eSankhyiki
   catalogue's OOXML (`State_wise_SDP-17032025_GSDP_Current.xlsx`) when it is reachable, and fall
   back to the BIFF file. **If the BIFF fallback is used**, add a minimal BIFF reader beside the
   existing OOXML reader in `pipeline/sources/_resource_util.py` — extend it, do not replace it.
   **That reader now has three consumers**, not one: the MoSPI SDP `.xls`, the Census C-01
   religion `.xls` (BIFF8/OLE2 — `pipeline/sources/census_religion.py` in Task 7) and the
   Ministry of Ports cargo `.xls` (Plan 3). Build it once and reuse it.
2. **What to build.** `states.json`, one row per state and union territory, in the same order as
   `world.json`'s `states`: `gsdp` (₹ crore, current prices), `gsdp_vintage`, `population` (from
   the Census), `per_capita` (₹), `growth` (the state's own series — `null` where absent),
   `sector_mix` (the shares agriculture/industry/services), and `vintage`.
3. **The scope of the numbers.** 33 states and union territories publish an SDP; the UT
   administrations for Lakshadweep, A&N, Dadra & Nagar Haveli and Daman & Diu and Puducherry do not
   publish one in this table. Their `gsdp` is `null` — **not 0** — and the Almanac says why.
4. **The district↔state join.** Map MoSPI's state names onto the map's 36 units. The names differ
   ("Uttaranchal" vs "Uttarakhand", "Odisha" vs "Orissa", "Telangana" absent from older tables) —
   build the mapping explicitly and fail loudly on an unmatched name rather than dropping it.

**Verify.**

- `states.json` has 36 rows in `world.json`'s order.
- The GSDP values match the workbook, and the vintage says which release they came from.
- Every state with no published SDP has `null`, never 0.

- [ ] **Step 2: Commit**

```bash
git add pipeline/sources/mospi_gsdp.py pipeline/build/states.py pipeline/sources/_resource_util.py tests/test_states.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(build): state domestic product for india"
```

---

### Task 6: Nation — population, GDP, and the NIC-2008 industries

**Files:**
- Create: `indiaciv/pipeline/sources/plfs.py`, `indiaciv/pipeline/build/nation.py`
- Test: `indiaciv/tests/test_nation.py`

**What to do.**

1. **PLFS.** MoSPI's Periodic Labour Force Survey annual report, for employment by **NIC-2008
   division** and the unemployment rate. It is reachable as a **PDF only**
   (`https://www.mospi.gov.in/sites/default/files/publication_reports/AnnualReport_PLFS2023-24L2.pdf`,
   572 pp) — every state-wise XLSX path 404s — and **its font layer is subsetted, so naive text
   extraction returns zero occurrences of "NIC"**. A real text extractor is needed, and the tables
   are dense: Statement 7 (broad divisions, rural/urban × sex, 2021-22 → 2023-24), Appendix A
   Table 26 (4-digit NIC-2008, all-India) and Table 27 (NIC-2008 sections per State/UT). If the
   report cannot be parsed, the source degrades: the lens reports a `NOTE` and the nation file omits
   the industry breakdown — **it does not write zeros**.
   Indian yields, per the spec's §8 table), and `industries` — **India's NIC-2008 divisions at the
   same level of detail as the US ACS list**, so the Employment panel keeps its depth.
   **The five yields give exactly the seven top-bar cards the US build shows**, in the same order:
   `statDefs(nation)` in `web/js/ui/yieldReport.js` returns population + one card per declared
   yield + unemployment. Do not add or drop a yield without reading that function.
3. **The five yields**, verbatim from the spec:
   - **Food** — cultivators + agricultural labourers (workers), district and state, from the PCA
     main-worker categories. Caveat: 2011.
   - **Production** — "other workers": industry, trade, transport and services outside the
     household. Broader than the US "production"; **the legend says so**.
   - **Gold** — GSDP at current prices, ₹ crore, state and nation. **No official district GDP**:
     district Gold is `null` unless NITI's district per-capita income supports an estimate, which
     is flagged `gdp_estimated` and marked ≈.
   - **Science** — higher-education institutions and enrolment, from AISHE. Counts institutions,
     not research spending; the label says "Higher education".
   - **Culture** — religious composition (Census 2011 C-01) and protected monuments. Composition,
     not attendance.
4. **AISHE.** `https://aishe.gov.in/` is reachable; find the current report's data file, record its
   URL, and verify the institution count for a state you can cross-check.

5. **The top bar's vintage line.** `web/js/ui/topbar.js:26` renders
   `Turn <b>{nation.year}</b> · {nation.vintage}`. "Turn" is a game-year mechanic — the US build
   advances its ACS year — and **India's census is a fixed year with nothing to advance to**, so the
   word is wrong here. Put the honest wording in `nation.json` and in the one line of `topbar.js`
   that prints it: the line must read like **"2011 census · Census of India"** — the data's vintage,
   no turn. If `nation.year` is set at all, it is `2011` and it is the census year, never a turn.
   Check the rendered line in a browser; an empty `<b></b>` between "Turn" and the vintage is the
   failure this replaces.

**Verify.**

- `nation.json` parses, and every figure carries its vintage.
- The five yields are present, each with its definition string and its caveat.
- The industries map is non-empty and every entry names a NIC-2008 division.

- [ ] **Step 2: Commit**

```bash
git add pipeline/sources/plfs.py pipeline/build/nation.py tests/test_nation.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(build): the nation file and india's nic-2008 industries"
```

---

### Task 7: Lenses

**Files:**
- Create: `indiaciv/pipeline/sources/niti_sdg.py`, `indiaciv/pipeline/sources/census_religion.py`,
  `indiaciv/pipeline/build/lenses.py` (rewrite — inherited US builder)
- Test: `indiaciv/tests/test_lenses.py`

**What to do.**

1. **The lens set**, per the spec's §9 table. Each lens keeps the `usaciv` contract: a caveat
   string, a computed 2nd–98th percentile domain, and a `higher_is` direction.
   `density` (people/km²) · **`per_capita` (₹ per person — NITI's per-capita income, the lens
   that replaces the US `income` lens, which the spec drops)** · `literacy` (%) ·
   `sex_ratio` (females per 1,000 males) ·
   `urbanisation` (%) · `poverty` (NITI MPI, %) — **state level only** · `sdg_score` (NITI) — **state level only** · `health` (NFHS-5) ·
   `electricity` (%) · `unemployment` (PLFS, %) · `faith` (C-01, adherents per 100) ·
   `faith_tradition` (largest religious group) · `landcover` (WorldCover, not OSM) ·
   `disasters` (NDMA/SDMA declarations) · `broadband` (TRAI/BharatNet — **state level only**).
0. **Three lenses are state-level only, and the Almanac must say so.** NITI's SDG India Index
   publishes composite scores for the 36 states and union territories; **district scores exist only
   for the eight North-Eastern states**. Its MPI is state-level too, and **no district
   per-capita-income file was found at all**. So `sdg_score`, `poverty` and `per_capita` are
   **state-level lenses**: they colour the states, and a district reads `null` with the lens's
   caveat. **Never map a state figure onto a district.** If a district estimate is ever derived,
   it is flagged `estimated` and marked ≈, exactly like district Gold.
1. **The dropped lenses, with the reason stated in the Almanac:** `degrees` (no Indian equivalent
   at the same granularity; `literacy` covers it), `veterants` (no Indian register), `amenities`
   (no CDC PLACES equivalent; `poverty` and `health` replace it), `income` (ACS income — the lens
   itself is dropped; NITI's district per-capita income replaces it as **`per_capita`**, with a
   different definition, so the US lens's name and meaning are not carried over).
   **The US build's lens row shows Population / Income / Degrees.** India's shows Terrain plus its
   own lenses, and the quick row is "Terrain + the three most recent lenses"
   (`web/js/ui/lenses.js`), so a first-time visitor sees Terrain only — the same as the US build.
   `DEFAULT_RECENT` in that file must name lens ids that exist in this build.
3. **Degradation is a NOTE, never a zero.** If NITI's district workbook is unreachable, the `sdg`
   and `poverty` lenses report a `NOTE` and carry no values — **the rest of the map is unaffected**.
   If the C-01 religion table is unreachable, the `faith` lenses are absent, not zero. `null` is
   `null` in every case.
4. **The `landcover` lens now reads ESA WorldCover**, not OSM landuse — Plan 1 changed the source.
   The lens's category names come from the WorldCover class table.
5. **Every lens value is `null` or a finite number** — the check enforces it exactly.

**Verify.**

- `lenses.json` parses; every lens has a caveat, a domain and a `higher_is`.
- `pipeline check` reports no lens value that is neither `null` nor finite.
- Every lens that has no source says so in the Almanac.

- [ ] **Step 2: Commit**

```bash
git add pipeline/sources/niti_sdg.py pipeline/sources/census_religion.py pipeline/build/lenses.py tests/test_lenses.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(build): india's lenses"
```

---

### Task 8: The City View and the advisors — India's data, not the United States'

**Files:**
- Modify: `indiaciv/web/js/ext/cityView/**` (31 files), `indiaciv/web/js/ext/advisors/**` (15 files)

**Why this task exists.** `web/js/ext/` still carries the US copy and, more importantly, the US
*data shape*: "the U.S. share", "Share of U.S. GDP", "BEA GDP by district", "Census population
estimates", US industry codes, the Military advisor. Plan 1 left it deliberately, because
relabelling US data as Indian would assert something false. Now the data is Indian, so the
extensions must speak about India.

**What to do.**

1. **The City View** shows a city's population, workers, output and its share of the state and the
   nation, in **rupees** and with India's units. Replace "Share of U.S. GDP" with the Indian
   equivalent ("Share of state GDP" / "Share of national GDP"), and "Census population estimates"
   with "Census 2011".
2. **The advisors** per the spec's §12: **Economy** (GSDP, per-capita, growth, sector mix),
   **People** (population, literacy, workers, sex ratio), **Energy** (capacity by fuel, plants,
   per-state — partly Plan 3), **Knowledge** (higher education, AISHE), **Commerce** (ports,
   airports, trade — Plan 3), **Culture** (religion, monuments, wonders — partly Plan 3), **Land**
   (cover mix, rivers, protected land).
3. **The Military advisor stays absent.** There is no public Indian equivalent of the US MIRTA
   installation file; shipping an empty or OSM-derived defence layer would misrepresent the data.
   The Almanac says why. `web/js/ext/advisors/views/military.js` and the `military` layer are
   **removed**, not relabelled.
4. **Every string.** No "U.S.", "United States", "BEA", "ACS", "CBSA", "Interstate", "county" or
   "$" survives in `web/js/ext/`. The country's names are Pakistan, China, Nepal, Bhutan,
   Bangladesh, Myanmar and Sri Lanka.
5. **The currency.** Rupees, formatted Indian style (lakh and crore) where the UI shows large
   amounts, with the unit named.

**Verify.**

- Grep `web/js/ext/` for every US token above: zero hits.
- Open the City View for three cities in a browser and read every panel.
- The Almanac's advisor page explains the absent Military advisor.

- [ ] **Step 2: Commit**

```bash
git add web/js/ext/ && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(web): the city view and advisors for india"
```

---

### Task 9: The top bar, the yield reports and the Almanac's data pages

**Files:**
- Modify: `indiaciv/web/js/ui/topbar.js`, `indiaciv/web/js/ui/yieldReport.js`,
  `indiaciv/web/js/ui/infoPanel.js`, `indiaciv/web/js/ui/pedia.js`, `indiaciv/web/js/main.js`

**What to do.**

1. **The top bar** shows India's national figures: population (Census 2011), GDP (GSDP),
   unemployment (PLFS) — each with its vintage, and each **absent rather than zero** when its
   file is missing.
2. **The yield reports** replace the US vocabulary. `web/js/ui/yieldReport.js` still carries US
   concepts — median gross rent, median household income, "Amenities & housing" — which have no
   Indian equivalent in this build. Replace them with India's: GSDP, workers by main-worker
   category, literacy, the sector mix. The **median rent and house-price lenses are removed** from
   the Indian lens set, so nothing may still compute them.
3. **The `/^acs/i.test(lens.source)` check at `web/js/ui/yieldReport.js:159`** must go: no Indian
   lens source id will ever match it, so it silently suppresses the vintage of every lens. Replace
   it with a check that matches an actual Indian source id.
4. **The Almanac's data pages** now have something to describe. Update the "Yields", "States" and
   "Lenses" pages to explain India's measures, and remove the "this data build has no …" notes
   that are no longer true. **Keep** the notes that are still true: there is still no district GDP,
   still no Military advisor, and the census is still 2011.
5. **The census vintage.** Wherever a demographic number appears, the UI says **2011**. A reader
   must never mistake a 2011 population for a current one.

**Verify.**

- Grep `web/js/` for `acs`, `BEA`, `rent`, `house price`, `United States`, `U.S.` — zero hits
  outside the two files Plan 2 deliberately leaves for Plan 3 (the `ext/` advisors' energy,
  commerce and culture views).
- The top bar shows the national figures with their vintages, and clicking one opens a report
  whose definitions are India's.

- [ ] **Step 2: Commit**

```bash
git add web/js/ui/ web/js/main.js && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(web): the top bar and yield reports for india"
```

---

### Task 10: Plan 2 acceptance — the gate turns green

**Files:**
- Modify: `indiaciv/README.md`, `indiaciv/docs/DATA_CONTRACTS.md`

**What to do.**

1. **The gate.** `uv run python -m pipeline check` must report **0 FAILs** — the four Plan-1 FAILs
   (`cities.json`, `states.json`, `nation.json`, `lenses.json`) are gone, and nothing new fails.
   **The gate must not be softened to get there**: `pipeline/check.py` is not to be edited to make
   a failure pass.
2. **The four headline cross-checks** from the spec's §15.2, each of which must be a real line in
   the gate:
   - state populations sum to 1.21 billion, ±0.1%
   - district populations sum to the state total, exact
   - MoSPI GSDP sums to the national GDP, ±0.5%
   - UA populations sum to the Census urban total, ±0.1%
   - hex land area per district vs the Census 2011 district area, ±2%
   - every district referenced by `world.district` exists in `districts.json`, exact
   - every lens value is `null` or a finite number, exact
   - no `0` written as a stand-in for unknown, exact
3. **The README** says what the build now contains, and what it still does not. Every number in it
   is re-derived from `web/data/`, not remembered.
4. **The data contracts** are rewritten for India: every file's keys, units, null rules and
   caveats, per the spec's §14.
5. **The Almanac's bibliography** lists the new sources with their vintages and their sha256s —
   Plan 1's rule (a source is cited iff it fed a file this build ships) takes care of itself.
6. **`usaciv` is untouched.** Prove it without writing to it: the file count is unchanged and no
   file in `usaciv` has been modified since the fork. **Do not run the pipeline inside `usaciv`** —
   it has no `data/` cache, so it would download the US sources into it and rewrite its
   `web/data/world.json`.

**Verify.**

- `uv run python -m unittest discover -s tests` — all green.
- `uv run python -m pipeline check` — **0 FAILs**, exit 0.
- `uv run python -m pipeline build world --deps` — byte-identical on a second run.
- The app boots in a browser with no JavaScript errors, a hex shows its district's population, and
  a city opens its City View with Indian numbers.

- [ ] **Step 2: Commit**

```bash
git add README.md docs/DATA_CONTRACTS.md && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "docs: india in numbers"
```

---

## What Plan 2 does not do

- **No map improvements.** Roads, rail, ports, airports and power plants are in the OSM interim but
  nothing draws them yet. That is Plan 3.
- **No wonders.** UNESCO World Heritage, national parks and ASI monuments are Plan 3.
- **The Military advisor does not exist**, and will not be added: there is no public Indian
  equivalent of the US MIRTA installation file, and shipping a hollow layer would misrepresent the
  data. The Almanac says why.
- **No district GDP.** It is not published. District Gold is `null` or an explicitly flagged
  estimate.
- **No post-2011 census.** The census is 2011 and everything demographic says so. District
  population *growth* is `null`, not 0.
- **No new dependencies.** `rasterio` and `bsdtar` are all this plan adds, and `bsdtar` only for
  the `.7z` archives the Census release ships.
