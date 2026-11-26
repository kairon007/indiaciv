# Verification — will Plans 2 and 3 give `indiaciv` the cards `usaciv` has?

**Date:** 2026-11-27 · **Scope:** verification only. No implementation. Nothing in Plan 2 or 3 was
started; this document audits them.

**The request being verified:** the live US build at `karpathy.ai/usaciv/` shows data cards; the
India build shows none. Will Plans 2 and 3 deliver the same surfaces?

**Method:** the US build was measured in a real browser (chrome-devtools MCP) — its top-bar buttons
and their tooltips, its controls, its Almanac pages and the JSON files it actually requests. The
India build was measured the same way, and its code was read. Plans 2 and 3 were then checked
surface by surface against the measurement.

---

## 1. The target, measured from the live US build

**Data files the US build loads (11):** `world.json`, `cities.json`, `nation.json`, `sources.json`,
`lenses.json`, `states.json`, `resources.json`, `infrastructure.json`, `military.json`,
`wonders.json`, `trade.json`.

**Top-bar stat cards (7)** — each one names its source table in its tooltip:

| # | Card | US measure and source |
|---|---|---|
| 1 | `342M` | Population — residents (ACS B01003) |
| 2 | `1.7M` | Food — workers in agriculture, forestry, fishing & hunting, where they live (ACS C24030) |
| 3 | `27.9M` | Production — workers in manufacturing, construction and mining (ACS C24030) |
| 4 | `$29.3T` | Gold (GDP) — gross domestic product per year, current dollars (BEA CAGDP2) |
| 5 | `17.3M` | Science — workers in professional, scientific & technical services and information (ACS C24030) |
| 6 | `3.8M` | Culture — workers in arts, entertainment & recreation (ACS C24030) |
| 7 | `4.9%` | Unemployment rate — unemployed ÷ civilian labour force (ACS B23025) |

**Controls:** `Advisors` · `Share` · `Help` · `Almanac` · a `Resources` toggle (key `R`) · a
`Map` button whose badge counts the default-on layers · a lens quick row · `Lenses▾` · minimap.

**Map layers (6 rows, 5 on by default):** Roads · Railroads · Ports & airports · Military ·
Wonders · Trade routes. The badge is the count of **enabled** layers, not the number of rows.

**Almanac pages (7):** About this map · Yields · States · Terrain · Lenses · Resources · Sources.

**The lens quick row is not a fixed list.** `web/js/ui/lenses.js:1` says it is "Terrain + the 3 most
recent lenses", remembered in `localStorage` under `RECENT_KEY`. The four buttons on the live US
site (Terrain / Population / Income / Degrees) are the author's own recent lenses, not a hard-coded
set. A fresh browser shows only Terrain.

## 2. What the India build shows today

Measured in the same browser against `indiaciv`'s dev server:

| | US build | India build today |
|---|---|---|
| Data files loaded | 11 | **2** (`world.json`, `sources.json`) |
| Top-bar stat cards | 7 | **0** |
| `Advisors` button | present | **absent** (`ext/advisors/index.js`'s `install()` returns `false` without `nation.json`) |
| `Resources` toggle | present, works | present, **shows nothing** (`resources.json` is absent) |
| Map layers | 6 rows, 5 on | 6 rows, **6 on** — but every one draws nothing |
| Lens quick row | Terrain + recents | Terrain only |
| Almanac pages | 7 | 7 — but Yields, States, Lenses and Resources are "not yet" notes |
| Console | clean | 10 × HTTP 404 for the Plan-2/3 files (network noise, no JS errors) |

This is Plan 1 behaving exactly as designed: **the map and nothing else.** The 66 commits built
India's geometry, land cover and districts; every data card is Plan 2 or Plan 3.

## 3. Surface by surface: will it be delivered?

| Surface | Delivered by | Verdict |
|---|---|---|
| 7 top-bar cards | Plan 2 Task 6 (`nation.json`: population + 5 yields + unemployment) | ✅ **Yes, all 7, in the same order.** `web/js/ui/yieldReport.js`'s `statDefs(nation)` returns population + one card per declared yield + unemployment, so the count follows the file. The spec's five yields — Food, Production, Gold, Science, Culture — give exactly the US seven. |
| Card tooltips naming the source | Plan 2 Task 6 (each yield carries a description and a vintage) | ✅ Yes — but see gap **D** below. |
| `Advisors` button | Plan 2 Task 8 (the extension installs once `nation.json` exists) | ✅ Yes. |
| Economy / People / Knowledge advisors | Plan 2 Task 8 | ✅ Yes. |
| Energy / Commerce / Culture / Land advisors | Plan 3 Task 6 | ✅ Yes. |
| City screen, City View, 393 cities, 29 metros | Plan 2 Task 3 | ⚠️ **Conditional on the data being fetchable** — see gap **E**. |
| Lens picker and legend card | Plan 2 Task 7 (`lenses.json`) | ✅ Yes — 14 lenses against the US's 4. |
| `Population` lens | Plan 2 Task 7 | ✅ Yes (`density`). |
| `Income` lens | — | ❌ **No.** See gap **A**. |
| `Degrees` lens | — | ❌ Deliberately dropped (the spec: "no Indian equivalent at the same granularity; `literacy` covers it"). Documented, not a defect. |
| `Resources` toggle and the Almanac's Resources page | — | ❌ **No.** See gap **B**. |
| Map layers (roads, rail, ports, airports, power, mines) | Plan 3 Tasks 1 and 5 (`infrastructure.json` + the art) | ⚠️ Partly — see gap **C**. |
| `Military` layer | — | ❌ Deliberately dropped (no MIRTA equivalent) — but the row is still in the UI. See gap **C**. |
| `Trade routes` layer | — | ❌ Deliberately dropped (no public freight OD matrix; the spec says trade routes are port cargo flows, not city-to-city arcs). The row is still in the UI. See gap **C**. |
| `Wonders` layer | Plan 3 Task 4 + Task 5 | ⚠️ Yes, but the row's description still describes the US set. See gap **C**. |
| Almanac: About / Yields / States / Terrain / Lenses / Resources / Sources | Plan 2 Task 9, Plan 3 Task 7 | ✅ Yes for the pages; the Resources page depends on gap **B**. |
| `Sources` page | Plan 1's computed bibliography | ✅ Already working — 6 sources today, more as Plan 2/3 land. |
| `Turn 2025 · ACS 2025 1-year` line | — | ⚠️ See gap **D**. |
| `Share` / `Copy link` / `Download image` | Plan 1 | ✅ Already working. |
| Help modal, minimap | Plan 1 | ✅ Already working. |

**Summary: of the 7 card/data surfaces the US build has, Plans 2 and 3 deliver 5 in full, 2
conditionally, and miss 2 outright (the Income lens and the Resources layer) — plus they leave a
third surface (the map-layers menu) still carrying US claims.**

---

## 4. The gaps

### A. There is no Income lens

The US build's lens row includes **Income**. The spec's §9 table drops `income` — but the same
sentence says *"income (ACS income; NITI per-capita income replaces it at state/district level with
a different definition)"*. A replacement was named and then never appears in the lens table, and
Plan 2 Task 7 copies that table verbatim.

**Consequence:** the India build's lens picker would have no per-capita income lens, and the NITI
district per-capita income — the one source that makes India's money comparable at district level —
would have no home. Plan 2 Task 7 already fetches `niti_sdg`, so the data would be in hand.

**Fix:** add a `per_capita` lens (₹ per person, state and district, NITI SDG India Index) to the
spec's §9 table and to Plan 2 Task 7, with the caveat that it is a different measure from the US
income lens.

### B. Nothing builds `resources.json`

The US build's `Resources` toggle draws resource medallions on the tiles. That layer reads
`resources.json`, whose contract `pipeline/check.py:574` requires: a `types` array and an `items`
array where each item carries `type, name, x, y, cell, value, detail, state, mr`. `main.js:64` also
derives `showResources` from it, and the Almanac's Resources page reads it.

Plan 3 Task 1 puts power sites, quarries, mines, airports and ports into **`infrastructure.json`**,
and Plan 3 Task 5 draws them as *tile improvements*. Neither task builds `resources.json`.

**Consequence:** the `Resources` button would stay in the UI and do nothing, and the Almanac's
Resources page would read "This data build has no resources layer" forever — a page the US build
has and fills.

**Fix:** either give Plan 3 a task that builds `resources.json` for India (power plants, mines,
ports and airports as resource items, with `value` and a `detail` string), or fold the resource
medallions into `infrastructure.json` and point the toggle and the Almanac page at it. The first
keeps the US contract intact; the second is less work but changes an engine file.

### C. `web/js/ext/layers/index.js` is unassigned, and it is still US copy

No task owns this file. Its six rows today read:

```
Roads          National highways and major roads (Natural Earth, as map art)
Railroads      Main and secondary rail lines (Natural Earth, as map art)
Ports & airports  Principal ports by tonnage, primary and cargo airports
Military       Military installations as forts, the largest ranges as restricted ground
Wonders        Most-visited parks, top research universities and curated landmarks
Trade routes   The 40 largest freight flows between states (freight estimates)
```

Four problems:

- **Roads and Railroads name Natural Earth.** `natural_earth_roads` filters `sov_a3 != "USA"` and
  yields **zero** features for India — Plan 1 retired it. Plan 3 replaces the roads with OSM, so the
  label will name a source the layer no longer uses.
- **Military** claims US installations as forts. There is no Indian equivalent (the spec drops the
  Military advisor for exactly this reason), and the row is **on by default**. Plan 2 Task 8 removes
  the Military *advisor*; nobody removes the Military *layer row*.
- **Trade routes** describes FAF5 freight flows between US states. The spec says there is no public
  Indian freight OD matrix.
- **Wonders** describes NPS parks and research universities. India's set is UNESCO properties,
  national parks and ASI monuments.

**Consequence:** the India build's map-layers menu would show a Military layer and a Trade-routes
layer that cannot exist, and a Wonders layer described in US terms. This is user-visible US copy in
the shipped app — the same class of defect the Plan 1 copy wave closed elsewhere.

**Fix:** assign `web/js/ext/layers/**` to a task, and make that task rewrite the rows to India's
set — Roads (OSM national highways and expressways) · Railroads (OSM main-line rail, metre gauge
distinct) · Ports & airports · Power · Wonders — with the Military and Trade-routes rows **removed**
rather than relabelled, and the count badge recomputed. Plan 3 Task 5 currently says "draw India's
roads, rail, ports, airports and power" without saying the menu that offers them must change.

### D. The "Turn" line has no year

`web/js/ui/topbar.js:26` renders `Turn <b>{nation.year}</b> · {nation.vintage}`. The US build shows
"Turn 2025 · ACS 2025 1-year". Plan 2 Task 6's `nation.json` fields are population, GSDP,
unemployment, yields and industries — **`year` is not among them**, so the line would render
"Turn · 2011 census" with an empty year.

**Consequence:** a small visible glitch in the one place the app states its vintage.

**Fix:** decide what the line should say for a build whose data is a fixed 2011 census. "Turn" is a
game-year mechanic; India has no year to turn to. Either drop the word and show the vintage alone
("2011 census · Census of India"), or set `year` explicitly and say so. This is a one-line decision
that belongs to the human, not to the implementer.

### E. The cities — RESOLVED, the source is reachable after all

The earlier probe was misleading: `www.censusindia.gov.in` does not answer from this machine
(connect timeout after 75 s), but **`censusindia.gov.in` without the `www.` does**, and it serves the
NADA catalogue downloads directly. Confirmed by downloading and hashing:

| File | URL | Result |
|---|---|---|
| District PCA (state+district) | `https://censusindia.gov.in/nada/index.php/catalog/6191/download/9268/DDW_PCA0000_2011_Indiastatedist.xlsx` | **200**, 1,376,414 B, sha256 `7a8f70d4…` — **byte-identical** to the two GitHub mirrors |
| Urban Agglomeration PCA | `https://censusindia.gov.in/nada/index.php/catalog/45261/download/48987/PCA11-UA-0000.xlsx` | **200**, 2,031,740 B |
| C-01 religious community | catalogue `11361`, file `DDW00C-01 MDDS.XLS` | catalogue located, download not yet checked |

The district workbook parses with the project's own stdlib XLSX reader: 2,029 rows (India + 35
states + 640 districts, each with Total/Rural/Urban) and 94 fields — `No_HH, TOT_P, TOT_M, TOT_F,
P_06, M_06, F_06, P_SC, M_SC, F_SC, P_ST, M_ST, F_ST, P_LIT, M_LIT, F_LIT, P_ILL, …,
TOT_WORK_P, MAINWORK_P, MAIN_CL_P, MAIN_AL_P, MAIN_HH_P, MAIN_OT_P, MARGWORK_P, MARG_CL_P, …,
NON_WORK_P` — which is exactly the published basis for the Food and Production yields, and it
carries literacy, sex ratio and area for the lenses.

The UA workbook's `Data` sheet has **3,320 rows** and the columns
`ST Code, DT Code, SubDT Code, Town Code, UA Code, UA Name, Level, Ward From, Ward To, No_HH,
TOT_P, TOT_M, …`. `Level` 0 is the urban agglomeration itself, 1 its constituent town, 2 the ward.
Each row carries the **UA code, the UA name, and the state / district / sub-district codes** — so
the 393 cities, their populations, their member towns and their member districts all come out of
this one official government-work file.

**Consequence: Plan 2 Task 3 is unblocked as to *reachability*, and the cities can come from the
publisher's own file rather than a mirror — but a deeper audit of the file's contents corrected the
plan's assumption about how many cities it holds. See §5b.** The provenance story gets *better*, not worse: `SourceInfo` names the
Census of India and the manifest records the official NADA URL; the GitHub mirrors are byte-identical
and can serve as fallbacks, which is now a verified statement rather than a hope.

**Two tables are still to locate**, both reachable-looking but not yet found:
- the **sub-district (tehsil) PCA**, which the district crosswalk needs for its tehsil sums;
- the **Metropolitan Region** table (29 MRs) and the UA→MR assignment.
The DataMeet release's `PC11_TV_DIR.csv.7z` (verified readable, 657,010 rows) supplies the
town → sub-district → district hierarchy in the meantime, and SHRUG's sub-district attributes supply
tehsil-level Census-2011 population — but SHRUG is **CC-BY-NC-SA 4.0**, non-commercial and
share-alike, so it is not a substitute for a government work and is a last resort, not a plan.

---

## 5. Source availability

**The rule this table exists to enforce:** a source that cannot be fetched means the corresponding
card can never appear.

**A host that answers without `www.`** — this was the single most consequential finding of the
audit. `www.censusindia.gov.in` and `nada.nic.in` time out from this machine, but
**`censusindia.gov.in` (no `www.`) serves the NADA catalogue downloads directly**, and
`mospi.gov.in` answers too. Every earlier "unreachable" verdict for the Census was an artefact of
the prefix.

| Source | Reachable? | URL that works | Contains | Feeds | Licence |
|---|---|---|---|---|---|
| Census PCA, district | ✅ | `censusindia.gov.in/nada/index.php/catalog/6191/download/9268/DDW_PCA0000_2011_Indiastatedist.xlsx` | 2,029 rows × 94 fields; 640 districts × Total/Rural/Urban; workers, main-worker categories, literacy, sex ratio, area | Population card, Food, Production, the demographic lenses, the crosswalk's inputs | Government work |
| Census PCA, urban agglomeration | ✅ | `censusindia.gov.in/nada/index.php/catalog/45261/download/48987/PCA11-UA-0000.xlsx` | 3,320 rows; `ST Code, DT Code, SubDT Code, Town Code, UA Code, UA Name, Level, No_HH, TOT_P, …`; Level 0 = the UA | The 393 cities, their populations, their member towns and districts, the City View | Government work |
| Census C-01, religious community | ✅ catalogue | catalogue `11361`, `DDW00C-01 MDDS.XLS` | the district religion tables | the faith lenses, the Culture card | Government work |
| Census PCA, sub-district | ❓ | not yet located | the tehsil populations | the district crosswalk's tehsil sums | Government work |
| Metropolitan Region table (29 MRs) | ❓ | not yet located | the UA→MR assignment | the metro layer, the City View's metro grouping | Government work |
| MoSPI state SDP | ✅ | `mospi.gov.in/sites/default/files/press_releases_statements/Statewise_SDP.xls` | 210,432 B, BIFF | the Gold (GDP) card, states.json, the Economy advisor | Government work |
| MoSPI PLFS | ❓ | not yet located | employment by NIC-2008 division; unemployment rate | the unemployment card, the industries map | Government work |
| NITI SDG India Index | ❓ | not yet located | district SDG scores, district per-capita income | the sdg_score and poverty lenses, **the missing Income lens** | Government work |
| NFHS-5 district indicators | ❓ | not yet located | district health indicators | the health lens | Government work |
| AISHE | ✅ site | `aishe.gov.in` | the higher-education tables (file URL still to pin) | the Science card, the Knowledge advisor | Government work |
| DataMeet Census release | ✅ | `github.com/yashveeeeeeer/india-geodata/releases/download/census/2011/PC11_TV_DIR.csv.7z` | 657,010 rows of the town/village hierarchy; `.7z` readable with `bsdtar` | the crosswalk's tehsil→district membership, city positions | Government work (Census of India) |
| SHRUG sub-district attributes | ✅ | `.../shrug-subdistrict-pc11.geojsonl.7z` | tehsil-level Census 2011 attributes | a **fallback** for the crosswalk's tehsil sums | **CC-BY-NC-SA 4.0** — non-commercial, share-alike |
| UNESCO World Heritage | ⚠️ 403 | `whc.unesco.org/en/list/xml/` returns 403 to plain requests | the World Heritage list | the wonders layer | CC BY-SA 3.0 IGO |
| CEA installed capacity | ⚠️ | `cea.nic.in` answers; the Excel endpoint needs the report's UUID | capacity by state and fuel | the Energy advisor | Government work |
| GEM plant trackers | ⚠️ | the site answers; the 2024-11 data path is 410 Gone | per-plant coal/solar/wind MW | the energy map glyphs | CC BY 4.0 |
| AAI airport traffic | ❓ | not yet located | passengers and cargo by airport | the runway glyph, the Commerce advisor | Government work |
| Major ports | ❓ | `mport.gov.in` unreachable from here | cargo tonnage by port | the harbour glyph, the Commerce advisor | Government work |
| MoEFCC parks | ❓ | `www.moef.gov.in` unreachable from here | park and sanctuary boundaries | the wonders layer | Government work |
| ASI monuments | ✅ | `asi.nic.in` | the monument list | the ASI monument clusters | Government work |
| OSM extract | ✅ **already on disk** | Plan 1's per-layer interims | roads, rail, water, landuse, natural, places, POIs, airports, buildings | every map layer | ODbL-1.0 |

**What this changes:** the cards the user is asking about — population, food, production, GDP,
science, culture, unemployment, the cities, the lenses, the map layers — rest on sources that are
**confirmed reachable**, five of them from the publisher's own domain and one already on disk.
The remaining ❓ rows are one lens each (poverty, SDG, health, broadband), one card
(unemployment, pending PLFS) and one metro layer; none of them blocks the seven top-bar cards or
the cities.

**What still needs a decision:** the sub-district PCA and the MR table. If the MR table cannot be
found, the 29 metros drop out and the City View shows cities without their metro grouping — a
smaller loss than losing the cities, but a real one, and it is Plan 2's Task 3 that would decide.

---

## 5b. The source audit's corrections — including two that correct this document

A separate audit downloaded and **inspected** every Plan 2 and Plan 3 source rather than trusting
its filename or its catalogue entry. It confirmed the Census routes above and corrected several
things this document and the plans got wrong:

| # | What the audit found | Consequence for the plans |
|---|---|---|
| 1 | **`censusindia.gov.in` and `moef.gov.in` both answer without `www.`** — only their `www.` hosts time out. `nada.nic.in` is still dead. | Every "unreachable" verdict was retried on the apex host. Both plans' source tables now carry the working URLs. |
| 2 | **The UA workbook holds 298 UA-level rows, not 393** — 220,162,820 persons against a Census urban total of 377,106,125 (58 %), and nine states have no UA row. | Plan 2's acceptance check "exactly 393 cities" **cannot pass**. The plan now ships the UAs the Census publishes and says so, and tries the A-04 series first. |
| 3 | **The UA code is not unique** — 61 distinct codes for 298 rows. | A city's key must be `(state, ua_code)`. |
| 4 | **There is no UA→MR table anywhere.** The NADA catalogue enumerates **all 779** Census 2011 tables and not one is a Metropolitan Region table. | The 29 metros must be **hand-built** from the Census's own MR definition and published like the district crosswalk, or dropped. The plan's "5-digit MR id" had nothing to point at and is gone. |
| 5 | **NITI's SDG Index and MPI are state-level**; district scores exist only for the eight North-Eastern states, and **no district per-capita-income file exists at all**. | `sdg_score`, `poverty` and the new `per_capita` lens are **state-level**. The plan says so and forbids mapping a state figure onto a district. |
| 6 | **India's UNESCO list is 45 properties, not 42 or 43** (37 cultural + 7 natural + 1 mixed — the plan's own arithmetic already said 45). UNESCO's site is 403 on every path; the **PIB annexure works**. | Plan 3 now says 45 and prints the number the PIB list carries. The PIB route is a Government work — a licence improvement. |
| 7 | **MoEFCC publishes no protected-area list.** The apex host answers but has no list file; Protected Planet needs a token and the WDPA is not CC-licensed. | The parks half of the wonders layer **does not ship**, and the Almanac says why. |
| 8 | **GEM's unit-level plant data is form-gated** — a POST to a Supabase RPC and then a presigned S3 URL; the data-explorer page 403s. Only country-level summary CSVs are fetchable. | Per-plant MW is **not available**. A plant shows its type and `null` capacity, never 0 MW. |
| 9 | **The ports route is `shipmin.gov.in`**, not `mport.gov.in` (dead) — and its `.xls` is BIFF8. | Plan 3 Task 3 now uses the working host. The BIFF reader (already committed to by Plan 2 Task 5) now has **three** consumers: the MoSPI SDP, the C-01 religion file and the ports file. |
| 10 | **CEA's Excel UUID rotates monthly.** The dashboard page must be scraped on every run. | Plan 3 Task 2 says so; a hardcoded UUID would rot within a month. |
| 11 | **AAI's airport-wise traffic is PDF-only**, Hindi-first, dense tables. | Plan 3 Task 3 flags that it needs a careful parser, not a text scrape. |
| 12 | **PLFS is PDF-only** (572 pp) and **its font layer is subsetted — naive extraction finds zero occurrences of "NIC"**. | Plan 2 Task 6 says a real text extractor is needed. |
| 13 | **C-01 religion is BIFF8 `.xls`**, not OOXML. | The BIFF reader now has a second Census consumer. |
| 14 | **The sub-district PCA is confirmed complete**: 5,988 tehsils with names and Total/Rural/Urban populations, and the full `TOT_WORK` / `MAIN_CL` / `MAIN_AL` / `MAIN_HH` / `MAIN_OT` worker-category columns. India's row is 1,210,854,977 total / 377,106,125 urban. | The crosswalk's tehsil sums and the Food and Production yields both come from this one official Government work. **SHRUG is not needed at all**, so its non-commercial licence never applies. |
| 15 | **NFHS-5's publisher is dead** — IIPS's server 404s; only two third-party GitHub CSVs carry the data. | The Almanac must credit IIPS, not the account. |

**What this changes about the user's request.** The seven top-bar cards and the city screen are
**deliverable** — every source they rest on is reachable and government-published. Two things are
smaller than the US build: **the city set is the ~298 UAs the Census publishes (58 % of urban
India), not 393**, and **there are no metros** unless the 29 are hand-built from the Census's own
definition. Both are now stated in the plans rather than promised.

---

## 6. Deliberate differences that are **not** gaps

These are choices the spec makes and states in the Almanac. They will make the India build look
different from the US one, and that is intended:

1. **No `Degrees` lens** — literacy covers it.
2. **No Military advisor or layer** — no public Indian equivalent of the MIRTA installation file;
   shipping a hollow layer would misrepresent the data.
3. **No freight OD matrix** — trade routes are port cargo flows, not city-to-city arcs.
4. **The middle three cards measure different things.** The US *Science* card counts workers in
   professional and scientific services; India's *Science* is higher-education institutions and
   enrolment (AISHE), labelled "Higher education" in the UI. The US *Production* counts
   manufacturing, construction and mining workers; India's is "other workers" — industry, trade,
   transport and services outside the household. The US *Food* counts agriculture, forestry, fishing
   and hunting workers; India's is cultivators plus agricultural labourers. The spec says the legend
   must say so, and Plan 2 Task 6 carries each yield's definition into the tooltip. **The card
   positions and the click-through reports will match; the numbers will not be comparable.**
5. **The census is 2011** — every demographic card says so, and no card will show a "current"
   figure that does not exist.
6. **India's quick lens row starts as Terrain only**, exactly as the US build does for a first-time
   visitor.

## 7. What has to change in the plans before they are run

| # | Change | Where |
|---|---|---|
| 1 | Add a `per_capita` lens (NITI district per-capita income, ₹/person) to the lens table and to Plan 2 Task 7 | spec §9; Plan 2 Task 7 |
| 2 | Add a task (or extend Plan 3 Task 1) to build `resources.json` for India, so the `Resources` toggle and the Almanac's Resources page work | Plan 3 |
| 3 | Assign `web/js/ext/layers/**` to a task and rewrite the rows to India's set — remove Military and Trade routes, fix the Roads/Railroads source and the Wonders description | Plan 3 Task 5 |
| 4 | Decide what the top bar's "Turn … · …" line says for a fixed 2011 census, and put `year` (or its removal) into `nation.json` | Plan 2 Task 6 |
| 5a | The audit's corrections: the city count becomes "the UAs the Census publishes"; the metros become a hand-built, published crosswalk; `sdg_score`/`poverty`/`per_capita` become state-level; the UNESCO count becomes 45; the parks layer and per-plant MW become absent | Plan 2 Tasks 3, 6, 7; Plan 3 Tasks 2, 3, 4 — **applied, commit `50f6513`** |
| 5 | ~~Resolve the UA workbook~~ — **done.** The official source works without `www.`; the district, urban-agglomeration **and basic-population-figures** workbooks are downloaded, hashed and parsed, so the cities *and* the crosswalk's tehsil sums both come from the Census's own files. **Still to do:** locate the Metropolitan Region table, or accept that the cities ship without their metro grouping | Plan 2 Task 3 |

Gaps 1–4 are small and mechanical. Gap 5 was the only one that could stop a card from ever
appearing, and it is now closed: the district, urban-aglomeration and basic-population-figures
workbooks are all reachable from the Census's own domain and all parse with the project's stdlib
reader. Only the Metropolitan Region table remains unlocated, and its absence costs the metro
grouping, not the cities.

**Status: all five amendments were applied on 2026-11-27** (commit `0411557`) — the `per_capita`
lens in spec §9 and Plan 2 Task 7, `resources.json` in Plan 3 Task 1, the layers menu in Plan 3
Task 5, and the top bar's vintage line in Plan 2 Task 6. Plan 1's own final-review findings are
being fixed in a separate wave.
