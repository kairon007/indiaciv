# indiaciv Plan 3 — India in detail

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fill the map with the country's detail — the roads and railways that connect it, the ports
and airports that reach it, the power plants that run it, and the places worth going to — so the
map stops being a map of a country and becomes a map of a civilisation.

**Architecture:** Plan 1 built the geometry and the land cover; Plan 2 added the people and the
money. This plan draws the layers on top of the existing hexes and completes the product's
advisors and Almanac. Its data comes from the OSM extract Plan 1 already downloaded (roads, rail,
water, landuse, natural, places, POIs, airports and building footprints, in the per-layer interims),
from India's own energy and transport statistics (CEA, AAI, the port authorities), and from the
heritage registers (UNESCO, MoEFCC, the Archaeological Survey of India).

**Tech Stack:** Python 3.11+ (standard library only), ES modules + Canvas 2D in the browser (no
framework, no npm, no build step), `uv` for the Python runtime, `unittest` for tests.

**Spec:** `docs/superpowers/specs/2026-11-26-indiaciv-design.md` (see §7.3, §10, §11, §12, §16)

---

## Global Constraints

All of Plan 2's global constraints carry over unchanged — the census vintage rule, `null` never
means `0`, every figure carries a vintage, `Source.download()` for every fetch with candidate URLs
and `download_checked(..., skip_errors=True)`, `save_interim()`/`load_interim()`/`write_web()`,
builders declare `REQUIRES`/`PRODUCES`, one Python dependency (`rasterio`) plus one system tool
(`bsdtar`), stage only your own files, conventional-commit messages, and `usaciv` is never
modified. Two rules are specific to this plan:

- **A layer that cannot be sourced is absent, not blank.** If a source cannot be fetched, the layer
  is not drawn and the Almanac says why. A missing power layer must never render as "no power
  plants in India".
- **Heritage is a published list, not an opinion.** Every wonder, park and monument comes from a
  named register with a stated rule for which are shown. The rule is printed in the Almanac.

## What was verified about the sources on 2026-11-27

Probed from the development machine on 2026-11-27. **Re-probe at implementation time** — these
services move their files around, and each task must record the URL it actually used.

| Source | Route | Result on 2026-11-27 |
|---|---|---|
| UNESCO World Heritage List | `https://whc.unesco.org/…` | **403 on every path**, any User-Agent, http and https — hard-blocked. **The PIB annexure works**: `https://static.pib.gov.in/WriteReadData/specificdocs/documents/2024/aug/doc202488369601.pdf` (Sl.No. / Site / State / Year) and the current release `https://pib.gov.in/PressReleasePage.aspx?PRID=2303427&reg=48&lang=1` — **45 properties** (37 cultural, 7 natural, 1 mixed), after Sarnath's inscription in July 2026. **No coordinates in any PIB document** — take them from OSM named features. |
| UNESCO, human-facing | `https://whc.unesco.org/en/list/` | 403 as well |
| Global Energy Monitor trackers | `https://globalenergymonitor.org/projects/global-coal-plant-tracker/` | **reachable** (200). Country-level summary tables are fetchable as CSV (Google Sheets export, July 2026 release). **The unit-level tracker — the thing that gives per-plant MW — is not URL-addressable**: it sits behind an interactive form that POSTs to a Supabase RPC and then a presigned S3 URL, and `…/coal-data-explorer` 403s. A plain `Source.download()` cannot get it. |
| Archaeological Survey of India | `https://asi.nic.in/` | **reachable** (200) |
| CEA installed capacity | `https://cea.nic.in/reports/dashboardView?headingId=107&subHeadingId=1003&subSubHeadingId=10014&lang=en` → `https://cea.nic.in/api/dashboardReports/download-excel/en/<uuid>` | **reachable** — the dashboard page carries the UUID. **The UUID rotates monthly**, so the source must scrape the dashboard page on every run rather than hardcode one. State × fuel (Coal/Lignite/Gas/Diesel/Thermal/Nuclear/Hydro/RES/Total), latest 31.10.2026 |
| AAI airports | `https://www.aai.aero/en/business-opportunities/aai-traffic-news` → `https://www.aai.aero/sites/default/files/traffic-news/<Mon>2k26Annex<N>.pdf` | **reachable** — PDFs for Jan–Oct 2026. Annexure-III is **airport-wise passengers**, Annexure-IV freight, Annexure-V region-wise, Annexure-VI State/UT traffic |
| Ministry of Ports | `https://shipmin.gov.in/` (**not** `mport.gov.in`, which is dead) | **reachable** — `…/Cargo%20Traffic%20at%20Major%20Ports_0.xls` (25,600 B, BIFF) with port-wise cargo FY 2001-02 → 2025-26(P) for 13 port entities, `…/BPS%202024-25_compressed.pdf` (Basic Port Statistics) and monthly per-port PDFs through Oct 2026 |
| MoEFCC | `https://moef.gov.in/` (**not** `www.moef.gov.in`) | the apex host is **reachable** (the `www.` host times out), and `/wildlife`, `/wildlife-wl` and `/wildlife-notification` answer — but **no protected-area list file is published there**. The parks half of the wonders layer therefore has no sourced path. |
| OSM extract (Plan 1) | `data/interim/osm_vector_*.json` | **already on disk** — Plan 3 reads the existing per-layer interims and downloads nothing |

**The rule this table exists to enforce:** the OSM extract is the one source Plan 3 does not have
to fetch. Everything else has more than one candidate route, and a service that is unreachable from
the build machine is a source that must degrade to an absent layer, never a zero-filled one.

---

### Task 1: The map layers — roads, rail, water and landuse from the OSM extract

**Files:**
- Create: `indiaciv/pipeline/build/infrastructure.py` (rewrite — inherited US builder)
- Test: `indiaciv/tests/test_infrastructure.py`

**Interfaces:**
- Consumes: the per-layer OSM interims (`osm_vector_roads`, `osm_vector_railways`,
  `osm_vector_water_a`, `osm_vector_waterways`, `osm_vector_landuse_a`, `osm_vector_landuse_2`,
  `osm_vector_natural`, `osm_vector_places`, `osm_vector_pois`, `osm_vector_airports`).
  Produces: the `_infrastructure` interim, `infrastructure.json` **and `resources.json`** (see
  step 7).

**Why this task exists.** Plan 1 fetched the OSM extract and classified it, but **nothing draws
it**. The roads, rail, water and landuse features are sitting in the interims waiting for a
builder to turn them into hex-attached features.

**What to do.**

1. **The hex assignment.** Every OSM feature is attached to the hex it falls in, using the same
   projection and grid as the rest of the pipeline (`pipeline/core/geo.py`'s `Albers`, the
   `HexGrid` in `pipeline/core/hexgrid.py`). A feature on a hex boundary goes to the hex whose
   centre it is nearest — the same rule Plan 1 uses for districts.
2. **The features.** `infrastructure.json` carries, per hex: the national highways and expressways
   (with their road numbers), the state highways (thinner), the main-line rail (with metre gauge
   marked distinctly), the major water bodies, the power sites, the quarries and mines, the
   airports and the ports. Each feature keeps its OSM identity so the Almanac can cite it.
3. **`sources` and `vintage`.** The output names the source it came from — `osm_vector` — and
   carries the OSM vintage (January 2021). The OSM coverage caveat is stated in the Almanac:
   national highways, rail and major cities are well covered; power plants and quarries are patchy
   in some states.
4. **The retired `natural_earth_roads`.** `pipeline/build/infrastructure.py` still lists
   `natural_earth_roads` in its `REQUIRES`, but that source is **retired** — Plan 1's catalog rule
   now reports it loudly and does not cite it. Remove it from `REQUIRES` and take the roads from
   OSM, which is what Plan 3 was always going to do. The warning
   `! infrastructure: requires 'natural_earth_roads', a retired source …` must stop firing.
5. **`census_boundaries` must go too.** Six builders still read an interim that no source produces
   (`pipeline/build/states.py:162`, `infrastructure.py:236`, `military.py:169`,
   `resources.py:466`, `trade.py:226`, `wonders.py:22`) — those builders will raise
   `FileNotFoundError` when they run. The Census 2011 district polygons come from
   `india_districts`, not from `census_boundaries`; fix the reference.
6. **The silent-drop rule applies here too.** A layer that reads an interim that does not exist
   must **fail loudly or say so**, never quietly produce an empty layer.

7. **`resources.json` — the Resources layer.** The US build has a `Resources` toggle (key `R`) that
   draws resource medallions on the tiles, and an Almanac page for them. That layer reads
   `resources.json`, whose contract `pipeline/check.py:574` requires: a `types` array and an `items`
   array where each item carries `type, name, x, y, cell, value, detail, state, mr`. `main.js:64`
   derives `showResources` from it and the Almanac's Resources page reads it, so **without this file
   the toggle is dead and the page says so forever.**
   Build it here, from the same OSM features: the power sites, the mines and quarries, the ports
   and the airports become resource items — each with a `type`, a `name`, the hex it sits on
   (`cell`, and `x`/`y` for the map position), a `value` where a published figure exists (a plant's
   MW from GEM or the port's tonnage) and **`null` where none does** — never 0, which would read as
   "a zero-megawatt plant" — plus a `detail` string, the `state` it belongs to and its `mr` where
   it has one. `types` describes each type for the legend.

**Verify.**

- `infrastructure.json` parses; the road and rail features are on plausible hexes (roads on land,
  not in the sea).
- A road density map over India looks like India: dense in the Ganga–Yamuna plain and the
  Konkan, sparse in Ladakh and the Thar.
- `pipeline check` reports the retired-source warning no longer firing.

- [ ] **Step 2: Commit**

```bash
git add pipeline/build/infrastructure.py tests/test_infrastructure.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(build): osm map layers for india"
```

---

### Task 2: Power — installed capacity by state and fuel, and the plants

**Files:**
- Create: `indiaciv/pipeline/sources/cea_capacity.py`, `indiaciv/pipeline/sources/gem_plants.py`
- Test: `indiaciv/tests/test_power.py`

**Interfaces:**
- Consumes: the OSM power-site features (Task 1), the CEA workbook, the GEM tracker CSVs.
  Produces: the `_power` interim.

**What to do.**

1. **CEA.** Installed capacity by state and fuel. Find the current report's Excel URL from the CEA
   dashboard (the `download-excel` endpoint needs the report's **UUID**, which the dashboard page
   carries) and record it. If the workbook is unreachable, the **Energy advisor** degrades to a
   NOTE and the per-state capacity figures are absent — **not zero**.
2. **GEM — country-level only.** The Global Coal / Solar / Wind Plant Tracker's **summary tables**
   are fetchable as CSV (Google Sheets export, July 2026 release) and are **CC BY 4.0**, so
   attribute GEM in the Almanac. **The unit-level tracker — the thing that gives per-plant MW — is
   not URL-addressable**: it sits behind an interactive form that POSTs to a Supabase RPC and then a
   presigned S3 URL, and the data-explorer page 403s. A plain `Source.download()` cannot reach it,
   and POSTing a person's email to a third party on every build is not acceptable.
   **So per-plant MW is not available.** A plant's capacity is `null` unless a published source
   gives it; it is never 0 MW, which would read as "a zero-megawatt plant".
3. **The honest caveat.** GEM tracks coal, solar and wind but **not all gas or hydro**, and the
   Almanac must say so — even the country totals are partial.
4. **The power sites.** The OSM `power=plant` features give the location and the type; CEA gives
   the state total. A plant with no published capacity shows its type and **no capacity**.

**Verify.**

- Each state's capacity sum from the plants is **less than** the state's CEA total, because the
  plants are not exhaustive and most have no capacity at all — a negative gap is expected, and the
  report must state the ratio rather than treat it as an error.
- Every power plant carries a vintage and, where it has one, a capacity with its source.

- [ ] **Step 2: Commit**

```bash
git add pipeline/sources/cea_capacity.py pipeline/sources/gem_plants.py tests/test_power.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(sources): india's power capacity and plants"
```

---

### Task 3: Airports and ports — the country's gateways

**Files:**
- Create: `indiaciv/pipeline/sources/aai_airports.py`, `indiaciv/pipeline/sources/major_ports.py`
- Test: `indiaciv/tests/test_gateways.py`

**What to do.**

1. **Airports.** AAI's monthly traffic news: passenger counts and cargo **by airport**, from
   `https://www.aai.aero/en/business-opportunities/aai-traffic-news` → the monthly Annexure PDFs
   (Annexure-III passengers, Annexure-IV freight). **PDFs only**, and they are Hindi-first documents
   with a dense tabular layout — the English/ASCII columns are extractable, but this needs a careful
   parser, not a text scrape. Rank the airports by the cumulative Apr–Oct figure.
2. **Ports.** The major-port cargo tables from the Ministry of Ports, Shipping and Waterways —
   **`shipmin.gov.in`**, not `mport.gov.in`, which is dead.
   `…/Cargo%20Traffic%20at%20Major%20Ports_0.xls` (BIFF) gives port-wise cargo FY 2001-02 →
   2025-26(P) for 13 port entities; the Basic Port Statistics PDF adds the per-port, per-commodity
   breakdown, and monthly per-port PDFs run to Oct 2026. **The `.xls` is BIFF8**, so it uses the BIFF
   reader Plan 2 Task 5 adds. A port with no published tonnage still appears on the map with its
   name and **no tonnage**.
   cargo tonnage — the same art Plan 3's map layers use for the tiles.

**Verify.**

- Every airport and port in the file has a name, a location on a land hex, and a vintage.
- A port or airport with no published traffic figure has `null`, not `0`.

- [ ] **Step 2: Commit**

```bash
git add pipeline/sources/aai_airports.py pipeline/sources/major_ports.py tests/test_gateways.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(sources): india's airports and ports"
```

---

### Task 4: Wonders — UNESCO and the monuments (no published park list, so no park layer)

**Files:**
- Create: `indiaciv/pipeline/sources/unesco_wh.py`, `indiaciv/pipeline/sources/asi_monuments.py`
  (**not** `national_parks.py` — no published park list exists, so the parks layer does not ship)
- Modify: `indiaciv/pipeline/build/wonders.py` (rewrite — inherited US builder)
- Test: `indiaciv/tests/test_wonders.py`

**What to do.**

1. **UNESCO World Heritage.** `whc.unesco.org` is **403 on every path** — hard-blocked — so the
   source uses the **PIB annexure** instead: the GoI's own list of every property with its state and
   inscription year. The current release (August 2026) has **45 properties — 37 cultural, 7 natural,
   1 mixed** — after Sarnath's inscription in July 2026; Maratha Military Landscapes took it to 44 in
   March 2025. **The plan's earlier "43 properties (37 cultural, 7 natural, 1 mixed)" was wrong
   twice: the count was stale, and its own arithmetic (37+7+1) already said 45.** The Almanac must
   print the number the PIB list actually carries, with its date.
   **No PIB document carries coordinates**, so they come from OSM named features. The PIB list is a
   **Government work** — a licence improvement over the plan's own fallback, not a compromise.
2. **National parks and sanctuaries — no published list, so the layer is absent.** The MoEFCC apex
   host (`moef.gov.in` — the `www.` host times out) answers, and `/wildlife`,
   `/wildlife-notification` and `/wildlife-wl` all load, but **no protected-area list file is
   published there**: the only PDFs those pages link are unrelated. Protected Planet's API needs a
   registered token (401) and the WDPA is not CC-licensed. So **the parks half of the wonders layer
   does not ship**, and the Almanac says why — Plan 3's rule is that a layer which cannot be
   sourced is absent, never blank. (Hand-building from OSM `leisure=park` / `boundary=protected_area`
   is a legitimate alternative, but then the rule must be published like the district crosswalk.)
3. **ASI protected monuments** — the most numerous group — ranked by monument count per district.
   `asi.nic.in` is reachable.
4. **The published selection rule**, verbatim: *every UNESCO World Heritage property, every national
   park with a published boundary, and the ASI monument clusters with the most monuments.* The rule
   is printed in the Almanac, and the app shows it, exactly as the US version did.
5. **Positions.** From the register's own coordinates where it publishes them, otherwise from OSM
   named features. A wonder with no position is **not drawn at (0, 0)**.

**Verify.**

- Every wonder names its register and carries that register's vintage.
- The count of UNESCO properties matches what the Almanac says, to the number.
- The selection rule appears verbatim in the Almanac.

- [ ] **Step 2: Commit**

```bash
git add pipeline/sources/unesco_wh.py pipeline/sources/asi_monuments.py pipeline/build/wonders.py tests/test_wonders.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(sources): india's world heritage sites and monuments"
```

---

### Task 5: Drawing the layers

**Files:**
- Modify: `indiaciv/web/js/render/art/improvements.js`, `indiaciv/web/js/render/art/terrain.js`
- Modify: `indiaciv/web/js/ext/layers/index.js`, `indiaciv/web/js/ext/layers/layers.js`,
  `indiaciv/web/js/ext/layers/model.js`

**What to do.**

1. **The tile improvements** per the spec's §10 table: national highways and expressways drawn as
   major roads and state highways thinner; main-line rail between hex centres with metre gauge in a
   distinct glyph; a harbour glyph sized by cargo tonnage; a runway glyph sized by passengers; an
   energy glyph by fuel type; a mineral glyph for mines and quarries.
2. **Reuse the machinery that is already there.** `web/js/render/art/improvements.js` is the
   inherited US road-and-rail painter, and Plan 1 already retitled its vocabulary to "national
   highway" and "major highway". The route widths and the hex-to-hex line drawing carry over; what
   changes is the **data source** (OSM's Indian roads instead of Natural Earth's US ones) and the
   new glyphs.
3. **The layers menu itself — `web/js/ext/layers/**` — is this task's.** It is the menu that
   offers the map layers, and it is the one place in the browser that still describes the United
   States:
   - **Roads** and **Railroads** name *Natural Earth*, which Plan 1 retired and which yields no
     features for India. The label must name OSM, which is where the roads come from.
   - **Military** ("Military installations as forts, the largest ranges as restricted ground") has
     no Indian equivalent — the spec drops the Military advisor for exactly this reason — and the
     row is currently **on by default**. **Remove the row**, do not relabel it.
   - **Trade routes** ("The 40 largest freight flows between states") is the US FAF5 count. There
     is no public Indian freight OD matrix. **Remove the row.**
   - **Wonders** ("Most-visited parks, top research universities and curated landmarks") describes
     the US set. India's is UNESCO properties, national parks and ASI monuments.
   The surviving rows are **Roads** (OSM national highways and expressways) · **Railroads** (OSM
   main-line rail, metre gauge in a distinct glyph) · **Ports & airports** · **Power** ·
   **Wonders**. The button's badge counts the **enabled** layers, so it must be recomputed from the
   surviving list.
   The extension must also stop advertising layers that have no data: mirror what
   `web/js/ext/advisors/index.js` already does — return `false` from `install()` when the data
   files are absent, with a readable reason — so a toggle never appears for a layer that cannot
   draw. It must be able to show the Indian layers once their data lands, not just hide itself.
4. **A layer that is absent draws nothing**, and the Almanac says the layer is absent — never an
   empty legend that reads as "no roads in India".
5. **The tile furniture.** The relief art Plan 1 fixed for Ladakh must not regress: the Changthang
   keeps its mesas (11) and basin flats (7).

**Verify.**

- In a browser: zoom into the Ganga plain and the roads follow the cities; the Konkan coast has a
  rail line; Delhi, Mumbai, Chennai and Kolkata have runways; the Gujarat coast has ports.
- The Ladakh mesa and basin counts are unchanged from Plan 1 (11 and 7).

- [ ] **Step 2: Commit**

```bash
git add web/js/render/art/ web/js/ext/layers/ && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(web): draw india's roads, rail, ports, airports and power"
```

---

### Task 6: The advisors — energy, commerce, culture and land

**Files:**
- Modify: `indiaciv/web/js/ext/advisors/**`

**Interfaces:**
- Consumes: the `_power`, `_gateways` and `_wonders` interims, through the same
  `resources.json` / `infrastructure.json` / `wonders.json` contract Plan 1 defined.

**What to do.**

1. **Energy** — installed capacity by fuel and by state, the largest plants, per-plant MW where
   GEM has it. **Commerce** — ports, airports and the trade they carry. **Culture** — religious
   composition, the monuments, the wonders. **Land** — the cover mix (now ESA WorldCover, not OSM
   landuse), the rivers, and the protected land.
2. **No US agencies.** The advisor index still lists "Census ACS…, BEA GDP, BLS QCEW, EIA and MSHA…,
   USACE and FAA traffic, NPS…, the U.S. Religion Census, CDC PLACES, FEMA and NOAA". Replace the
   list with India's sources and their vintages. Grep `web/js/ext/` for every US token — zero hits.
3. **The Military advisor stays absent.** It was removed in Plan 2 and is not coming back: there is
   no public Indian equivalent of the US MIRTA installation file, and shipping an OSM-derived
   defence layer would misrepresent the data. The Almanac says why.
4. **Every figure carries its vintage**, and a figure the sources did not publish is absent.

**Verify.**

- Grep `web/js/ext/` for `ACS|BEA|EIA|MSHA|FHWA|USACE|FAA|NPS|NSF|CDC|FEMA|MIRTA|United States|U\.S\.`:
  zero hits.
- Each advisor opens in a browser with real numbers and no zeroes standing in for unknowns.

- [ ] **Step 2: Commit**

```bash
git add web/js/ext/advisors/ && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "feat(web): the energy, commerce, culture and land advisors"
```

---

### Task 7: The Almanac — the whole bibliography and every gap explained

**Files:**
- Modify: `indiaciv/web/js/ui/pedia.js`, `indiaciv/docs/DATA_CONTRACTS.md`, `indiaciv/README.md`

**What to do.**

1. **Every gap the spec lists, stated in the product** (§16):
   - no public military installations data — the advisor is absent and the Almanac explains why;
   - no public freight OD matrix — trade routes are port cargo flows, not city-to-city arcs;
   - the census is 2011 — every demographic figure says so;
   - no official district GDP — district Gold is null or an explicitly flagged estimate;
   - CEA publishes state capacity, not per-plant MW, and GEM misses gas and hydro;
   - OSM coverage is uneven — the Almanac says which layers are OSM-derived and when;
   - India's administrative geography changed after 2011 — the crosswalk table makes the
     reconciliation explicit, and the table is printed.
2. **The sources page** lists every source with its publisher, licence, vintage, URL and sha256.
   Plan 1's rule takes care of the mechanics: a source is cited iff it fed a file this build ships.
3. **The data contracts** are rewritten for India — every file's keys, units, null rules and
   caveats, per the spec's §14.
4. **The README** says what the build now contains and what it still does not. Every number in it
   is re-derived from `web/data/`, not remembered.

**Verify.**

- The Almanac has a page for every gap in the spec's §16 list, and each one explains rather than
  hides.
- The sources page lists only sources that fed this build, each with a vintage and a sha256.

- [ ] **Step 2: Commit**

```bash
git add web/js/ui/pedia.js docs/DATA_CONTRACTS.md README.md && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "docs: the almanac for the whole india build"
```

---

### Task 8: Plan 3 acceptance

**Files:**
- Modify: `indiaciv/pipeline/check.py` (only to add the new check lines)

**What to do.**

1. **The gate.** `uv run python -m pipeline check` — 0 FAILs, and the new layers' checks are real
   lines, not NOTEs.
2. **New checks**, each of which must be able to fail:
   - every hex feature in `infrastructure.json` sits on a land hex;
   - every power plant's state agrees with the hex it sits on;
   - every wonder's position is inside India's bounding box and none is at (0, 0);
   - every airport and port has a vintage;
   - no `0` written as a stand-in for unknown.
3. **The whole build** is deterministic: `uv run python -m pipeline build world --deps` twice gives
   a byte-identical `web/data/world.json`.
4. **The app** boots in a browser with no JavaScript errors; the map draws the layers; the Almanac
   is complete; every advisor opens.
5. **`usaciv` is untouched** — proved without writing to it (file count unchanged, nothing modified
   since the fork). **Do not run the pipeline inside `usaciv`.**
6. **The packaging** (`pipeline/package.py`) still produces `indiaciv.zip` and
   `indiaciv-source.zip`, and `web/dev/` is still excluded from the shipped site.

**Verify.**

- `uv run python -m unittest discover -s tests` — all green.
- `uv run python -m pipeline check` — **0 FAILs**, exit 0.
- A browser run: the map, the layers, the Almanac, the advisors.

- [ ] **Step 2: Commit**

```bash
git add pipeline/check.py && git -c user.name="mavis" -c user.email="mavis@localhost" commit -q -m "test: check india's layers, power and wonders"
```

---

## What Plan 3 does not do

- **No economic data beyond Plan 2's.** The census is 2011 and says so; district GDP is not
  published and is never invented.
- **No Military advisor.** There is no public Indian equivalent of the US MIRTA installation file,
  and shipping a hollow layer would misrepresent the data. The Almanac says why.
- **No live data.** OSM is a January 2021 snapshot; the Almanac dates every layer.
- **No new dependencies.** `rasterio` and `bsdtar` are all this plan adds.
