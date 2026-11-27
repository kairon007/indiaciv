# Data contracts (v2)

The pipeline (Python) and the browser (web/js) agree on these files in `web/data/`. Change a contract here first, then on
both sides. All coordinates are **map km**: Albers equal-area, origin top-left, y **down** (see `pipeline/core/geo.py`).
Per-cell arrays have length `grid.cols * grid.rows`, with index `row * cols + col` (pointy-top, odd-r layout, see
`pipeline/core/hexgrid.py` ⇄ `web/js/hex.js`). `null` always means "no data". Never write `0` as a stand-in for "unknown":
every figure that counts people, money or land is either `null` or a positive number.

**What this build ships.** `web/data/` holds seven files: `world.json`, `districts.json`, `states.json`, `nation.json`,
`cities.json`, `lenses.json` and `sources.json`. Every section below describes one of them, in India's own shapes. The
sections at the end — the optional map-layer files — are the **inherited `usaciv` contracts**: files this build does
not ship, kept as the shape the Indian file has to take in Plan 3. They are not descriptions of what `web/data/` holds
today, and where they mention a US agency, a US code or a US unit, that is the shape to be replaced, not a fact about
India.

## Pipeline conventions

* **Sources** (`pipeline/sources/*.py`) are discovered automatically: any `Source` subclass with `info = SourceInfo(...)`.
  `process()` returns a dict. It may include `"vintage"` (str) and `"_files"` (list of raw-file paths relative to
  `data/raw/<id>/` that this processing actually used; the Almanac cites only those).
* **Builders** (`pipeline/build/*.py`) are discovered automatically: a module with `REQUIRES`, `PRODUCES` and `build()`.
  They run in dependency order. Interims made by builders start with `_`. Helpers without `build()` (e.g. `yields.py`,
  `india_yields.py`, `crosschecks.py`) are fine.
* The **`_world` interim** (made by `world`) holds, under `data`: `grid`, `projection` (`MapProjection` kwargs),
  `owner`, `district`, `district_samples` (**exactly 7 district indices per Indian cell**, `[]` for other cells; sample
  0 = centre), `states` (state code list, same order as world.json states), `districts` (Census 2011 district code list),
  `water`, `cover`, `pct` (same as world.json), `projection`, and **`placed_districts`** — the districts the 25 km grid
  cannot resolve, each `{code, name, cell, state, displaced, snapped, distance_km}`: the hex it was placed on, the
  district it would otherwise have been merged into, whether it was snapped to a neighbouring hex, and how far it sits
  from its true centre. The fourteen placed districts are Delhi's four — North, North East, East and Central —
  Sheohar, Dadra & Nagar Haveli, Yanam, Mahe, Diu, Lakshadweep, Chennai, Karaikal, Nicobar and South Andaman. Their
  people are counted whole on the hex they are placed on.
  Builders that need to know whether a cell is land must use `owner[cell] >= 0`.
* Python is **standard library only**, apart from `rasterio`, which reads the ESA WorldCover raster tiles. Two readers
  carry the plan's own weight and are stdlib: the OOXML/BIFF workbook reader in `pipeline/sources/_resource_util.py`
  (the MoSPI and AISHE workbooks) and the PDF text extractor in `pipeline/sources/_pdf_text.py` (the PLFS report, whose
  fonts are subsetted and defeat a naive reader).
* Under `--offline` (`core.fetch.OFFLINE`, `Source.offline`) sources skip discovery requests and use the newest complete
  cached data; a download of a file that is not cached raises `OfflineError`.
* **Builder checks.** Any module in `pipeline/build/` may define `check(web_dir: Path) -> list[(level, message)]`, level one
  of `PASS`, `NOTE`, `WARN`, `FAIL`. `pipeline check` discovers and runs them after its own checks (section "builder
  checks", each line prefixed with the module name), so a new builder never edits `pipeline/check.py`. Rules: read only
  `web_dir` (tests point it at a tiny synthetic dataset); report a **missing output as a NOTE** (never WARN/FAIL: the unit
  tests run every discovered check against a dataset without your files); a check that raises is reported as a FAIL.
  Validate your file's shape against this document (keys, types, null rules, cell ranges against world.json) and add a
  short data-quality summary (counts, coverage) as PASS/NOTE lines.
* **The plan's cross-checks** live in `pipeline/build/crosschecks.py`, a helper module that defines `check(web_dir)` and
  nothing else. It carries the eight cross-checks that decide whether "India in numbers" is done — the states'
  populations against 1.21 billion, the districts against the states, MoSPI's domestic product against the nation's,
  the cities against the Census's own urban table, the hex land against the district areas, the map's districts against
  today's, the lens values, and the rule that no unknown is written as `0`. They read `web/data/` and, where the browser
  never sees the data (the Census's urban table, the hex samples), the interims the builders wrote. **Two of the eight
  are not independent comparisons, and say so in their own text.** The domestic-product line compares `states.json`
  with the figure `nation.json` published at build time: MoSPI's workbook publishes a state-wise table and **no
  national row**, so this build's national figure *is* the sum of the states' figures and there is nothing independent
  to corroborate it against. The area line's ±2 % is on the **national total**, not on each district: the hexes give
  the districts 3,143,440 km² against the Census's 3,187,430 km² (−1.38 %), while the per-district median deviation is
  6.0 % and only 113 of 626 districts agree within ±2 %, because a 25 km hex (about 1,624 km²) cannot resolve a
  district smaller than itself (the average Indian district is about 4,990 km²). The module only runs against this
  build's data, and it decides that from the data's own **content markers** — the Census's national total and the map's
  640 districts — not from the grid's geometry, so a change of the hex grid does not switch the eight checks off; a
  build that keeps this build's grid but has lost its markers fails loudly instead of going quiet.
* **India's interims.** `census_pca` (the 2011 Primary Census Abstract, 640 districts: population, workers, literacy,
  sex ratio, area), `census_pca_sub` (the same tables at sub-district level), `lgd_subdistricts` (the Local Government
  Directory's current sub-district layer), `district_changes` (the DataMeet historical district tables), `census_ua` (the
  Class-I urban agglomerations and towns), `census_religion` (table C-01), `mospi_gsdp`, `plfs`, `aishe`, `niti_sdg`,
  `nfhs5`. Each is a Government work except the two redistributed by the DataMeet community.

## world.json

```jsonc
{
  "version": 2,
  "grid": {"radius": 25, "cols": 77, "rows": 101},
  "width": 3263.1, "height": 3732.0, "margin": 200,
  "owner":  [int],   // -1 water, -2 foreign land (Pakistan, Nepal, China, ...), >=0 index into states
  "district": [int],   // index into districts, -1 if none
  "elev":   [int],   // metres. Land: mean of land samples only. Water: mean of the hex's ETOPO samples below sea
                     // level (its depth, <= 0); lakes: min(mean, 0); -4000 where ETOPO has no samples
  "elev_max": [int], // optional: metres, the highest land sample in the hex (0 for water); the art uses it for snow
  "water":  [int],   // 0 land, 1 ocean, 2 coast (next to land or shallower than 200 m), 3 lake
  "relief": [int],   // 0 flat, 1 hills, 2 mountains, 3 peaks (alpine). 0 for water. A hex whose lower 60% of land
                     // samples is flat lowland (spread < 60 m, under 400 m) is eased one class (valley floors)
  "cover":  [int],   // land-cover id (see tables.cover). 0 = unknown/none (water, foreign land, or land with neither
                     // an ESA WorldCover class nor an OSM land-use polygon)
  "pct": {           // share of the cell's land-cover samples, 0..100 ints (Indian cells; 0 elsewhere)
    "forest": [int], "crop": [int], "pasture": [int], "grass": [int], "shrub": [int],
    "wetland": [int], "developed": [int]
  },
  "tables": {
    "water":  [{"id": 0, "name": "Land"}, {"id": 1, "name": "Ocean", "color": "#1b4266", "rule": "..."}, ...],
    "relief": [{"id": 0, "name": "Flat", "rule": "..."}, ...],
    "cover":  [{"id": 1, "key": "forest_deciduous", "name": "Deciduous forest", "color": "#4f7a35", "rule": "..."}, ...],
    "notes":  {"water": "...", "relief": "...", "cover": "..."}
  },
  "states":   [{"code": "IN-AN", "abbr": "AN", "name": "Andaman & Nicobar", "since": null}],
  "districts": [{"code": "0101", "district_code": "0101", "name": "Kupwara", "state_code": "01",
                 "since": null, "area_km2": 2008.9, "population": 870354, "population_2011": 870354}],
  "rivers":   [{"name": "Ganges", "rank": 1, "pts": [x0, y0, x1, y1, ...]}]   // clipped to the map; no lake centerlines
}
```

* **`states`**: `code` is the geoBoundaries shapeISO code (`IN-UP`), `abbr` the unit's **ISO 3166-2:IN subdivision
  code** (`UP`) — pinned for all 36 units against the ISO 3166 Maintenance Agency's list, last changed 23 November
  2023, and held in place by `tests/test_india_codes.py` — `since` the year the unit took its present form, where
  this build carries a sourced year for it (**Telangana 2014**; **Jammu & Kashmir and Ladakh 2019**; **Dadra and
  Nagar Haveli and Daman and Diu 2020**); `null` for the other 32 units, whose present form the publisher's layer
  does not date — the geoBoundaries ADM1 layer reports 2011 for the whole country — so no single year applies.
* **`districts`**: the **640 Census-2011 districts** the map is cut on. `district_code` is the four-digit census code
  (`0101`), `code` repeats it, `name` the census's own name, `state_code` the 2011 census state code (`01`; note that
  the 2011 tables number undivided Andhra Pradesh `28` and undivided Jammu & Kashmir `01`), `since` the year the
  district took its present form (`null` where the historical tables do not say), and `area_km2` the district's area
  as computed from its census polygon.
* **`population` and `population_2011` carry the same number on purpose** — in `world.json`. Both are the Census of
  India's own 2011 count for that district. The map is cut on the 2011 boundaries and no post-2011 census exists to
  differ from it, so the two keys are deliberately identical — this is not a bug, and a future census is what would
  make them differ. The map's 640 districts add up to 1,210,854,977 people, which is the census's own national total,
  exactly. **`districts.json` is a different thing**: it carries today's districts, where the two keys differ by design
  (see [districts.json](#districtsjson)).
* **`district`**: the majority district of the hex's 7 sample points, and it lies in the hex's own state where the
  samples allow it. The far-north Ladakh and Jammu & Kashmir area the 2011 census could not enumerate belongs to no
  district; those hexes stay Indian land and borrow the district of their nearest mapped neighbour in the same state.
  The **fourteen** districts the grid cannot resolve at all are placed on the hex at the centre of their own outline
  (see `_world.placed_districts`); 588 of the 640 districts own at least one hex, and the other 52 own none for two
  reasons: 48 because a neighbouring district wins the sample points inside them, and 4 — South West (`0708`),
  Baghpat (`0908`), Gautam Buddha Nagar (`0910`) and Puducherry (`3402`) — because a *placement* took the last hex
  they had (they are the `displaced` districts of `placed_districts`).

Cover ids (fixed): 0 none · 1 forest_deciduous · 2 forest_evergreen · 3 forest_mixed · 4 scrub (scrub & desert) ·
5 grassland · 6 pasture · 7 cropland · 8 wetland · 9 urban · 10 barren · 11 ice.
Dominant cover per cell = the largest group among its land-cover samples. A cell is **urban** if at least 30% of its
samples are urban — ESA WorldCover class 50 (Built-up), or the OSM developed classes (residential, industrial,
commercial, military, retail) where WorldCover has no class.

Cover comes from **ESA WorldCover 10 m for 2021**, a raster: the builder samples its 1 km class grid on a 4 km lattice
inside each hex. The **OpenStreetMap landuse and natural polygons are the fallback**, for the cells WorldCover leaves
unmapped. The shares are of the points that landed on a land cover, rounded to whole percent, so ice and barren land
count in the denominator but in no group. The `tables.cover` rows have no `nlcd` key (there is no NLCD here) and their
`rule` text names the WorldCover class and the OSM tags each id is built from. OSM landuse is crowd-sourced and
uneven: forest is mapped over large parts of the country, while farmland appears as small field boundaries, so a hex
can read as forest where it is really farmland; scrub, pasture and wetland are patchy. Foreign hexes (Pakistan, Nepal,
China, ...) carry no cover.

### Sources behind world.json

| Interims | Source id | Publisher | Licence |
|---|---|---|---|
| `india_boundaries` | `india_boundaries` | geoBoundaries (geoLab, William & Mary), for the DataMeet India community | Creative Commons Attribution 2.5 India (CC BY 2.5 IN) |
| `india_districts` | `india_districts` | Census of India, via the DataMeet India community | Government work (Census of India), redistributed openly by DataMeet |
| `natural_earth` | `natural_earth` | Natural Earth | Public domain |
| `etopo` | `etopo` | NOAA National Centers for Environmental Information (via ERDDAP) | Public domain (U.S. Government work) |
| `osm_vector_landuse`, `osm_vector_natural` | `osm_vector` | OpenStreetMap contributors, packaged by Geofabrik | Open Database License (ODbL) 1.0 |
| `worldcover` | `worldcover` | European Space Agency (ESA) and the WorldCover consortium | CC BY 4.0 (ESA WorldCover 10m v200, 2021) |
| `census_pca`, `census_pca_sub` | `census_pca`, `census_pca_sub` | Census of India | Government work |

The OSM extract is written one interim per layer (`osm_vector_<layer>`, each holding its `(properties, geometry)`
tuples under `features`), so a builder reads only the layers it needs.

## districts.json

One row per **current** Indian district — **767** of them — **column-oriented**. `world.json` remains on the 640
Census-2011 polygons, so its district codes resolve through this file's required top-level `crosswalk.reverse` mapping
rather than by row position.

```jsonc
{
  "vintage": "2011 census; current district geography through 2024",
  "fields": [{"key": "population", "label": "Population", "format": "int", "unit": "people", "higher_is": "neutral", "source": "census_pca_sub", "description": "..."}],
  "columns": ["district_code", "name", "state", "state_code", "area_km2", "land_km2", "population", "population_2011", "density", "since", "crosswalk", "mr"],
  "rows": [["0101", "Kupwara", "JK", "01", 2008.9, 2008.9, 870354, 870354, 433.25, null, null, null]],
  "crosswalk": {
    "rows": [{"current_code": "0101", "current_name": "Kupwara", "state_code": "01",
              "sources_2011": ["0101"], "tehsils": [["01", "001", "0001"]], "approximate_tehsils": [],
              "rule": null, "source": "Local Government Directory 2024 sub-districts (CC0); Census of India, basic population figures 2011"}],
    "reverse": {"0101": ["0101"]},
    "unplaced_tehsils": [], "merged_tehsils": [], "shared_tehsils": [], "rejected_tehsil_codes": []
  }
}
```

`rows[i][j]` is column `columns[j]`; `fields[j].key == columns[j]`.

**Codes.** `district_code` is four digits. A district that continues a 2011 district keeps that district's Census-2011 map
code, so the map's own codes keep resolving; a district created after 2011 takes the next free number in its state's
namespace. The four states reorganised after 2011 — 36 Telangana, 37 Andhra Pradesh, 38 Ladakh, 39 Dadra & Nagar Haveli and
Daman & Diu — number their districts from scratch in their own namespace, so no current code can ever be read as a
different district's 2011 code. `state_code` is the **post-reorganisation** Census state code (the Local Government
Directory's own); the 2011 tables number Andhra Pradesh 28 and undivided Jammu & Kashmir 01, and the joins are on the
national district and sub-district codes, which do not change.

**Population.** `population` is the **2011 census** population of the tehsils today's district contains: the sum of the
Census's own 2011 sub-district populations, taken from the Local Government Directory's current membership. `null` when it
cannot be assembled — never `0`. `population_2011` is the published 2011 population of the district's single 2011 source
district, and `null` when it has no single source (a district carved out of several, or a district created after 2011).
The two are therefore **not** the same number here, as they are in `world.json`: `population` is the count reconstructed on
today's boundaries, `population_2011` the Census's published figure for the 2011 district the row came from. They differ
for **277 of the 767 rows** — by design, and the `crosswalk` column says which rule applies to each.
`density = population / area_km2`, or null. `since` is the year the unit took its present form, from the DataMeet
historical tables, and `null` where they do not say so. `crosswalk` is the rule used to reconcile the district to the
2011 map — its vocabulary is below — and **`mr` is null everywhere**: this build has no metropolitan regions (see
[cities.json](#citiesjson)).

**The `crosswalk` rule.** `null` means the district is **unchanged**: it keeps its 2011 code and its 2011 name, and it
holds what it held in 2011. The other rules are:

| rule | what it means | rows |
|---|---|---|
| `null` | unchanged: the same code, the same name, the same people | 410 |
| `renamed from …` | the same district under the Census's other name | 99 |
| `created after 2011 from 2011 district …` | created after 2011 out of one or more 2011 districts | 125 |
| `created after 2011` | created after 2011 with no 2011 district behind it | 2 |
| `continues the 2011 district of the same code and name but holds only part of it; its population is reconstructed and differs from the Census's published 2011 figure` | the code and the name are the same, but part of the 2011 district has moved to a district created after 2011, or one of its tehsils is now shared, so the population is reconstructed | 93 |
| `continues the 2011 district of the same code and name and inherits part of …; its population is reconstructed` | the code and the name are the same, and the district also holds part of another 2011 district | 38 |

The last two are why `null` is the only "no rule": a reader must be able to tell an unchanged district from one whose
population was reconstructed and no longer matches the Census's published figure.

**Area.** `area_km2` is computed from the Census 2011 district boundary polygons with a spherical-area formula, **not**
taken from a District Census Handbook. Where a 2011 district was split, its polygon's area is apportioned between today's
districts in proportion to their mapped area, so the areas of today's districts still add up to the areas of the 640 map
polygons. `land_km2` deliberately repeats that same number for the inherited table gate; it is not a second area
measurement.

### The crosswalk

The crosswalk is **published twice**: as `data/interim/district_crosswalk.json` and as the `crosswalk` key of this file.
It is data, not code, and it is what reconciles the 2011 map to today's districts.

* **`rows`** — one row per current district (767): `current_code`, `current_name`, `state_code`, `sources_2011` (the
  2011 map codes it inherits), `tehsils` (the 2011 sub-districts it contains, as `[state, district, sub-district]` code
  triples), `approximate_tehsils` (the rows that hold only a *part* of an area-proportional tehsil), `rule` (how it was
  reconciled: `null` for an unchanged 2011 district, and the vocabulary above for every other case) and `source` (the
  publishers the row was built from). The `rule` here is the same string the table's `crosswalk` column carries.
* **`reverse`** — every 2011 map code (all 640) mapped to the current districts that hold it. 138 of the 640 were split
  and have more than one successor.
* **`unplaced_tehsils`** — a tehsil no current district names. It is **empty** in this build: every tehsil is placed.
* **`merged_tehsils`** — 8 tehsils that had to be merged into the district that kept its 2011 code.
* **`shared_tehsils`** — 30 tehsils today's districts share. Each entry carries the tehsil's code and name, its
  population, the districts that claim it, the **per-district shares** of its population, the number of claimants, the
  `rule` (`"split by mapped area"` when the split is proportional to the area each district covers, or an exact split),
  and whether it was approximate.
* **`rejected_tehsil_codes`** — the cross-state join refusals: a sub-district whose code says one state and whose
  geometry says another. They are published rather than dropped, so the join's refusals are visible.

The gate validates normal row shape, formats, numeric ranges and city ids as before. Its former US-only requirement that
rows equal `world.json` in the same order is replaced by the India rule: every 2011 district referenced by `world.json` has a
reverse-crosswalk target in `districts.json`, and every reverse source is a real 2011 map district. That rule is one of the
plan's cross-checks (`pipeline/build/crosschecks.py`), and it is exact.

## states.json

A list of **36 rows** — the 36 states and union territories, in the same order as `world.json` `states` — each with the
same economic fields as a city (`population`, `employed`, `yields`, `jobs`, medians, `unemployment`, `rent_burden`,
`gdp`, …) plus the fields India's publishers give:

```jsonc
{
  "code": "IN-AN", "abbr": "AN", "name": "Andaman & Nicobar",
  "population": 380581, "employed": 152535,
  "yields": {"food": 15677, "production": 108843, "gold": 11668.93, "science": null, "culture": null},
  "jobs": {"cultivators": 12997, "agricultural_labourers": 2680, "household_workers": 1390, "other_workers": 108843,
           "marginal_cultivators": 3570, "marginal_agricultural_labourers": 2101, "marginal_household_workers": 2337,
           "marginal_other_workers": 18617, "non_workers": 228046},
  "median_income": null, "median_rent": null, "home_value": null, "unemployment": null, "rent_burden": null,
  "gsdp": 11668.93, "gsdp_vintage": "MoSPI SDP 2025", "gsdp_financial_year": "2022-23",
  "gdp": 11668.93, "gdp_year": 2023,
  "per_capita": 306608,             // ₹ per person, the same year's output over the census's people
  "sector_mix": null,               // no publisher splits a state's output by industry
  "growth": null, "growth_years": null,   // no published population series → no rate, never 0
  "ranks": {"food": 33, "production": 34, "gold": 33, "science": null, "culture": null},
  "land": {"forest": 0.853, "crop": 0.02, "pasture": 0.0, "grass": 0.007, "shrub": 0.0, "wetland": 0.123, "developed": 0.0},
  "energy": null,                   // Plan 3: no resource layer is built in this plan
  "vintage": "2011 census; MoSPI SDP 2025",
  "note": "No growth rate: the window this build uses is the census's own 2001-2011 decade, and MoSPI's state-wise table publishes no population series for it."
}
```

* **`gsdp`**: MoSPI's gross state domestic product at current prices, in **rupees crore**, for the financial year
  2022-23. **34 of the 36** units publish one; Lakshadweep (`LD`) and Dadra & Nagar Haveli and Daman & Diu (`DH`)
  publish none, so their `gsdp` is **`null`** — never `0` — and the national total leaves them out and says so.
* **`gdp`** is the same figure as `gsdp` (a state's output is its state domestic product); the nation has no separate
  publisher's total — MoSPI's workbook publishes a state-wise table and no national row — so `nation.json`'s `gdp` is
  the sum of these, and there is no independent national figure to check that sum against.
* **`per_capita`**: the same year's output per person, in rupees — over the **2011 census**'s people, because India has
  published no census since.
* **`sector_mix` is `null` for every state.** No current official file carries the state-wise split of output by
  industry, so the split is left empty rather than estimated.
* **`growth` and `growth_years` are `null` for every state.** MoSPI publishes no population series, so the census's own
  2001→2011 window has no published rate. A rate is never invented and never `0`.
* **`land`**: land-cover shares as **0..1 fractions**: the mean of world.json `pct` over the state's cells
  (`owner == index`) that have land-cover samples (`cover > 0`). Keys are world.json `pct` keys. `null` for a state
  without such cells (Chandigarh, Lakshadweep and Dadra & Nagar Haveli and Daman & Diu own no hex).
* **`ranks`**: rank among the 36 states, 1 = largest, for each yield key; `null` where the value is `null`.
* **`energy`** is `null` in this build: no resource layer is built until Plan 3.

## nation.json

```jsonc
{
  "vintage": "2011 census · Census of India", "year": 2011,
  "gdp_vintage": "MoSPI SDP 2025",
  "nation": { /* the same economic shape as a city and a state */ },
  "yields": [{"key": "food", "icon": "y-food", "emoji": "🌾", "label": "Food", "color": "#7fbf3f",
              "unit": "workers|inr|institutions|people|usd", "description": "..."}],
  "industries": {"A": "Agriculture, forestry and fishing", "B": "Mining and quarrying", "C": "Manufacturing", "...": "..."}
}
```

* **`nation`**: `population` (1,210,854,977 — the census's own national total), `employed` (481,888,868), the five
  `yields`, `jobs`, `unemployment` (the PLFS rate for India), `per_capita`, `gdp`, `gdp_year`, `growth`/`growth_years`
  (null, as everywhere), the medians (null — India publishes no median household income, rent or house price in these
  sources), `jobs_unit` and `jobs_note`.
* **`vintage`** and **`year`**: the data's own vintage and the year it is of. India's
  census is a fixed year with nothing to advance to, so `year` is 2011 and it is
  never a turn — the top bar prints the vintage, not "Turn 2011".
* **`unit`**: the measure a yield counts in. `workers` is a count of people, `usd`
  dollars, `inr` rupees crore, `institutions` a count of universities, colleges and
  schools, `people` a count of adherents.
* **`industries`**: India's **NIC-2008 divisions** (`A`–`U`), the same job the US
  build's ACS industry list does. The keys are the division codes, the values their
  names.
* **`nation.jobs`**: the employment breakdown — the Census of India's own worker
  categories (counts) and, added to them, the PLFS NIC-2008 divisions, which the
  survey publishes as **percentage shares** of usually working persons. `jobs_unit`
  says which is which; a division with no sample is `null`, never `0`. Division `U`
  is null in this build: the PLFS publishes no worker count for an industry and no
  total anywhere in the report, so nothing was invented.
* **`nation.growth`** and **`nation.growth_years`**: the one window the states
  report, and the nation's rate over it. India has one census, so there is no
  population series to grow along; with no window there is no rate — `null`, never a
  zero.

## cities.json

**What this file holds.** The **468 Class-I urban entities the Census of India counted in 2011**: 298 urban
agglomerations and 170 towns of 100,000 people and above, holding **264,745,519 people** — 70 % of the 377,106,125
people the census counted as urban. They are the publisher's own list (the A-04 series, "Class I"), not every town in
India and not every urban agglomeration: the census counted 4,041 statutory towns and 3,894 census towns, and
everything below 100,000 people is not in this file. **459 of the 468 are drawn on the map** (292 urban agglomerations
and 167 towns, 261,987,441 people); the nine the OpenStreetMap extract has no place for are dropped with a note and are
listed by name in the build's report. The nine and the drawn 459 are exactly the Census's 468 — the plan's cross-checks
reconcile them.

**There is no metro layer.** The Census of India publishes no metropolitan-region table — its whole data catalogue
holds no such table, the urban agglomeration workbook carries no metropolitan column, the 29-MR report is unreachable, and
a rule-based grouping gives 46, not 29 — so `metro` is `false` everywhere and `mr` is `null`. A grouping invented to
fill a slot would be worse than no grouping. (The figure 393 cities, the plan's first draft, is not in this build.)

A list sorted by population, descending:

```jsonc
{
  "id": "27-501300000",         // the census state code with the city's own code (see below)
  "name": "Greater Mumbai", "full": "Greater Mumbai UA",
  "class": "UA",                // "UA" (an urban agglomeration) or "Town" (a town that is a city of its own right)
  "ua_code": "501300000", "town_code": null,   // the census's own codes; a town's UA code is the placeholder 900000000
  "states": ["MH"], "state": "MH",            // the map's abbreviations; a city whose districts straddle a state line has two
  "metro": false, "capital": false,           // capital: the national capital (the Delhi UA, whose seat is New Delhi)
  "mr": null,                                 // no metropolitan regions in this build
  "x": 651.2, "y": 2218.4,                    // the city's true position (map km)
  "cell": 4558,                              // land cell (owner >= 0), unique per city where possible; banners anchor here
  "population": 18394912, "employed": 7310492,
  "yields": {"food": 60356, "production": 6574958, "gold": null, "science": null, "culture": null},  // any may be null
  "jobs": {"cultivators": 24095, "...": null},
  "median_income": null, "median_rent": null, "home_value": null, "unemployment": null, "rent_burden": null,
  "gdp": null, "gdp_year": null,              // no publisher publishes a city-level GDP in this build
  "growth": null, "growth_years": null,       // no population series is published for a city
  "districts": ["2721"],                      // member districts, the map's own four-digit codes, sorted
  "components": [{"name": "Greater Mumbai (M Corp.)", "population": 12442373,
                  "district_code": "000", "town_code": "802794"}],   // the towns the city is made of
  "footprint": [4558, 4559, "..."],           // Indian land cells of the city, sorted (see below)
  "pop_series": null,                         // no city population series is published
  "vintage": "2011 census",
  "ranks": {"population": 1, "gdp": null, "gdp_per_capita": null, "growth": null,
            "food": 1, "production": 1, "gold": null, "science": null, "culture": null},  // 1 = top; null if value null
  "peers": ["07-500100000", "19-503400000", "..."]  // ids of the 5 cities closest in population
}
```

* **`id`**: the **census state code with the city's own code** — `27-501300000` for an urban agglomeration,
  `03-T800176` for a town. The UA code alone is not unique: only 61 distinct UA codes serve the 298 agglomerations
  (`500400000` is Srinagar, Batala and Kozhikode), because the code numbers the agglomerations of one state from one.
  The towns all carry the placeholder UA code `900000000` and are keyed by their town code instead. **No id is five
  digits**: that shape is the US CBSA's, and this build has no metropolitan regions to number.
* **`class`**: `UA` or `Town` — the census's own distinction between an urban agglomeration and a town that is a city
  of its own right. The two are different things and the map keeps them apart.
* **`states`**: the map's state abbreviations, from the districts the city lies in. A 2011 district that today straddles
  a state line (Khammam, between Andhra Pradesh and Telangana) gives its city both.
* **`footprint`**: the hexes that make up the city on the map (City view). An Indian land cell (`owner >= 0`) belongs to
  a city when at least 4 of its 7 district samples (`_world.district_samples`) fall in that city's districts; a cell two
  cities claim equally goes to the nearer one. The city's own `cell` is always included, even when it fails that test (a
  banner cell nudged off the water, or moved because a bigger city holds it), so `footprint` is never empty.
* **`districts`**: the districts the city lies in, as the map's own four-digit codes — the census's three-digit national
  district code, mapped through `india_districts`. The districts come from the city's constituent rows, because an
  agglomeration's own row carries `000` when it spans more than one district (12 do).
* **`components`**: the towns the city is made of, as the census published them (name, people, district, town code).
* **`pop_series`**: always `null`. India has one census (2011) and no population-estimates file, so no city has a
  yearly series.
* **`ranks`**: rank among all cities in cities.json, 1 = highest, for `population`, `gdp`, `gdp_per_capita`
  (`gdp / population`), `growth` (1 = fastest growing) and each yield key. `null` where the value is null; non-null
  ranks are a permutation of 1..N, ties broken by population.
* **`peers`**: the 5 other cities whose population is closest to this one's, by ratio (|log(p / q)|), nearest first.

**Positions.** A city is placed at the OpenStreetMap place that stands for it, matched by name against the `places`
interim. Where the two publishers spell the same city differently — `Greater Mumbai` and `Mumbai`, `Gurgaon` and
`Gurugram` — the **override table** in `pipeline/build/cities.py` (`POSITION_OVERRIDES`) says which OSM name to use; it
is published with the data in the `_cities` interim, and it is the reason 57 cities are placed rather than matched. A
city whose name matches nothing is placed at the centroid of its constituent towns, and a city with neither is dropped
with a note. **No city is ever drawn at (0, 0).** The `_cities` interim also records the dropped cities
(`dropped: [{id, name}]`), so the gate can tell a city that was dropped on purpose from one that was forgotten.

**Growth** (cities, states and `nation.nation`): `growth` and `growth_years` are **null** in this build. India has one
census, 2011; no publisher publishes a city-level or state-level population series here, and the census's 2001 figures
are not in this build, so there is no published rate to put in a window. A rate is never invented and never 0. The keys
stay in the shape so the browser's panels do not have to special-case them. The gate fails if rows disagree on
`growth_years`, if a window does not end at nation.json `year`, or if a state or the nation has a window but no rate.

## lenses.json

Produced by `pipeline/build/lenses.py`.

```jsonc
{
  "vintage": "2011 census; MoSPI SDP 2025; NITI National MPI 2023; NFHS-5 (2019-21)",
  "groups": [{"id": "people", "name": "People"}, {"id": "prosperity", "name": "Prosperity"},
             {"id": "knowledge", "name": "Knowledge"}, {"id": "life", "name": "Daily life"},
             {"id": "faith", "name": "Faith"}, {"id": "land", "name": "Land"}],
  "lenses": [{
    "id": "density", "group": "people", "name": "Population", "icon": "l-people", "emoji": "👥",
    "unit": "people / km²", "format": "int|usd|pct|float|minutes|years",   // pct values are 0..1 fractions
    "scale": "log|linear", "domain": [1.7, 1400],   // 2nd-98th percentile of the hex values, computed at build time
    "ramp": ["#..", "..."], "higher_is": "good|bad|neutral",
    "source": "census_pca", "description": "...",
    "values": [number|null],       // per cell; null on non-Indian cells and where the lens has nothing to say
    "note": "..."                  // required: the caveat the legend always shows
  }]
}
```

**Categorical lenses** (`"format": "category"`): each value is an integer index into `categories` (or null);
`"categories": [{"id": "...", "name": "...", "color": "#…", "description"?: "…"}]` (≥ 2), `ramp` = the
categories' colours in the same order, `"scale": "linear"`, `"domain": [0, n - 1]` (so the ramp stops land exactly on the
colours). The legend shows swatches (click one to show only it) and tooltips show the category name. `check` enforces all
of this.

**The 11 lenses this build ships:**

| id | group | format / unit | source | what it is |
|---|---|---|---|---|
| `density` | people | `int`, people / km² | `census_pca` | the census's own 2011 count, spread over the hexes that sample each district; the population is conserved |
| `literacy` | knowledge | `pct` (0..1) | `census_pca` | the census's literacy rate: the share of people aged 7 and over who can read and write a simple sentence |
| `sex_ratio` | people | `int`, females per 1,000 males | `census_pca` | the census's own sex ratio |
| `urbanisation` | people | `pct` (0..1) | `census_pca` | the share of the district's people living in urban areas |
| `per_capita` | prosperity | `int`, ₹ per person | `mospi_gsdp` | the state's per-capita income — **a state-level measure**: it colours the states, and a district reads null |
| `poverty` | prosperity | `pct` (0..1) | `niti_sdg` | NITI's multidimensional poverty index — **state-level**: a district reads null |
| `faith` | faith | `float`, residents in the largest religious community per 100 | `census_religion` | the largest community's share, from table C-01 — **state-level**: a district reads null |
| `faith_tradition` | faith | `category` | `census_religion` | the largest religious community — **state-level**: a district reads null |
| `health` | life | `float`, index (100 = the average district) | `nfhs5` | NFHS-5's own health index |
| `electricity` | life | `pct` (0..1) | `nfhs5` | the share of the population living in a household with electricity |
| `landcover` | land | `category` | `worldcover` | the land-cover class of the hex |

**State-level lenses.** `per_capita`, `poverty`, `faith` and `faith_tradition` are published for states and union
territories, not for districts: they colour the states, and a district reads `null` with the lens's caveat. A state's
figure is never spread over a district, and a state the publisher leaves out is never given a neighbour's figure. NITI's
SDG score would be the fifth such lens (see below).

**Four lenses are not built**, because no machine-readable file for them was found; the Almanac names each one and why:
`sdg_score` (NITI's SDG India Index 2023-24 is published as 356 page images with no text layer, and NITI publishes no
machine-readable score file), `unemployment` (the PLFS publishes the rate for India and for each state, but this build
carries India's figure only, and a national figure is never spread over the map), `disasters` (no reachable NDMA or SDMA
list of disaster declarations by district) and `broadband` (no reachable TRAI or BharatNet file of broadband subscriptions
by state).

**Four lenses were dropped** rather than relabelled, because India has no equivalent at the same granularity:
`degrees` (no count of degrees; the literacy lens covers the education the census counted), `veterans` (India keeps no
register of veterans), `amenities` (no CDC PLACES equivalent; the poverty and health lenses replace it) and `income`
(the ACS income lens is dropped; NITI's per-capita income replaces it as `per_capita`, with a different definition).

## sources.json

A list of `{id, title, publisher, homepage, license, description, used_for, vintage, files: [{file, url, retrieved, sha256, bytes}]}`.
`files` lists only files the latest `process()` used (`_files`), or every manifest entry if the source didn't say. A file
saved by `download_prefix()` has a `partial` note in the manifest, and its `sha256`/`bytes` describe the saved part.

**The rule: a source is cited if and only if it fed a file this build ships.** The shipped files are the ones in
`web/data/`; the sources behind them come out of the builders' own `REQUIRES` graph. A source nobody reads cannot appear,
and a requirement that resolves to nothing is reported rather than dropped. This build cites **17** sources:

| id | publisher | licence |
|---|---|---|
| `india_boundaries` | geoBoundaries (geoLab, William & Mary), for the DataMeet India community | CC BY 2.5 IN |
| `india_districts` | Census of India, via the DataMeet India community | Government work (Census of India), redistributed openly by DataMeet |
| `lgd_subdistricts` | Ministry of Panchayati Raj, Local Government Directory, redistributed by DataMeet | CC0 — a Government work |
| `census_pca` | Census of India | Government work |
| `census_pca_sub` | Census of India | Government work |
| `census_ua` | Census of India | Government work |
| `census_religion` | Census of India | Government work |
| `district_changes` | DataMeet India community | CC BY 4.0 (DataMeet) |
| `mospi_gsdp` | Ministry of Statistics and Programme Implementation (MoSPI) | Government work |
| `plfs` | Ministry of Statistics and Programme Implementation (MoSPI) | Government work |
| `aishe` | Ministry of Education / MHRD | Government work |
| `niti_sdg` | NITI Aayog | Government work |
| `nfhs5` | International Institute for Population Sciences (IIPS) | Government work |
| `etopo` | NOAA National Centers for Environmental Information (via ERDDAP) | Public domain |
| `natural_earth` | Natural Earth | Public domain |
| `osm_vector` | OpenStreetMap contributors, packaged by Geofabrik | ODbL 1.0 |
| `worldcover` | European Space Agency (ESA) and the WorldCover consortium | CC BY 4.0 |

**Credit IIPS, not the account that hosts the copy.** The NFHS-5 tables are published by the International Institute for
Population Sciences; where a copy is hosted elsewhere, the credit is still IIPS'.

## What this build does not have, and says so

Every gap below is stated in the Almanac, and where it affects a number, in that number's legend caveat.

1. **The census is 2011.** India has published one census and no newer one, so every demographic figure is the 2011
   count and is labelled `2011 census`. There is no population growth anywhere: `growth` and `growth_years` are null
   for every city, every state and the nation.
2. **No district GDP, and no city output.** India publishes no district-level domestic product, so a district's gold is
   null; no publisher publishes a city's output either, so a city's `gdp` is null. Nothing is estimated.
3. **No Military advisor, and there will not be one.** There is no public Indian equivalent of the US MIRTA
   installation file, and shipping a hollow layer would misrepresent the data. The advisor is absent and the Almanac
   says why.
4. **The cities are the Census's Class-I entities.** 468 urban agglomerations and towns holding 70 % of India's urban
   population; 459 of them are drawn, and the nine the OSM extract cannot place are dropped with a note. They are not
   "393 cities", and they are not every town in India.
5. **No metro layer.** The census publishes no metropolitan-region table, so `metro` is false and `mr` is null.
6. **`sector_mix` is null for every state.** No current official file carries the state-wise split of output by
   industry.
7. **Four lenses are absent and four were dropped** — see [lenses.json](#lensesjson).
8. **No roads, rail, ports, airports, power plants, wonders or trade routes are drawn.** They are in the OSM interim,
   but nothing draws them yet: that is Plan 3.

## Optional map-layer files

Every file below is **optional**: the app and `check` work without it, and each owning builder validates its own file with
a `check(web_dir)` (see Pipeline conventions). **None of them is built in this plan** — the sources they read are the
retired US ones — so what follows is the *inherited `usaciv` contract*, kept as the shape the Indian file has to take.
Where a field name, a unit or an agency is American, that is what Plan 3 replaces. Shared rules:

* Top level always has `"version": 1`, `"vintage"` (a human string, or `{part: string}`), and `"sources": [source ids]`
  (sources.json ids, so the Almanac can cite them).
* `cell` = a world.json cell index (pointy-top odd-r, `row * cols + col`); a site's `cell` is an Indian land cell
  (`owner >= 0`) unless stated. `x`, `y` = map km. `district` = the Census 2011 district code (four digits) from
  world.json `districts` (or null), `mr` = a cities.json `id` (or null), `state` = the unit's two-letter code (`abbr`).
* Money is **US dollars** in the inherited contracts (not thousands or millions) unless the key says otherwise
  (`_musd`); shares are 0..1 fractions; `null` = unknown, never `0`. A value that is a **lower bound** (suppressed parts
  left out) says so (`lower_bound: true` or a `suppressed` count).
* Rules that pick things (districts, wonders, routes) are published inside the file as text (`rule` / `rules`) so the UI
  and the Almanac can quote them.
* **Loading** (browser): `infrastructure`, `military`, `wonders`, `trade` load eagerly right after the first frame (keep
  each **under ~300 kB**); `citizens`, `districts`, `disasters` load on demand with `app.loadData(name)`.

### citizens.json (lazy)

Per city, the citizen mix for the City View's person icons, from a household-survey table. Figures are computed in the
pipeline with **largest-remainder rounding** (each row's figures sum exactly to its `figures` count), so the frontend
only draws icons. The US build reads the ACS 1-year (`acs_1yr`); India's would read the census's own worker categories
and the PLFS. The shape is unchanged: `{version, vintage, year, sources, figures: {row: count}, rows: {row: label},
groups: {row: [{key, label, icon, lines}]}, rule: {…}, national: {…}, cities: {id: {…}}}`.

### city_sectors.json (lazy)

Real industry specialisation as strategy-game districts. The US build reads BLS QCEW (`bls_qcew`) and IPEDS (`ipeds`);
India publishes no file of industry districts for its cities, so the City View draws no badge — the field stays in the
shape so the browser does not have to special-case it. The shape is unchanged: `{version, vintage, year, sources, rule,
catalog: [{id, name, icon, color, naics, own, sub, badge, description, caveat}], industries: {code: {title, us_emp}},
national: {emp, avg_pay}, cities: {id: {emp, avg_pay, districts, top, badge} | null}, districts: {id: {emp, districts}}}`.

### infrastructure.json (eager)

Roads, rail, ports, airports and restricted ground, drawn as map layers rather than statistics. The US build reads the
OSM extract, USACE, FAA and federal range files; India's would read the OSM extract alone. The shape is unchanged:
`{version, vintage, sources, roads: {links: [{a, b, class, name}], …}, rail: {links: …}, ports: [{name, x, y, cell,
enplanements, cargo_lbs}], airports: [{name, x, y, cell, hub, enplanements, cargo_lbs}], restricted: [{name, x, y, cell,
area_km2, kind}]}`.

**Road classes** (fixed ids, published here and priced by `trade.py`):

```jsonc
"road_classes": [{"id": "interstate", "name": "National highway"}, {"id": "major", "name": "Major highway"}]
```

The id is the machine key the data contract publishes and the step-cost table is keyed by, so the two are the same
string; the Indian framing ("National highway") is the class *name*, which is what the UI shows.

### trade.json (eager)

Freight "trade routes" between freight zones, domestic flows only, newest year. The US build reads FAF5 (`faf5`); India
publishes no comparable flow file, so this file stays unbuilt. The shape is unchanged: `{version, vintage, year,
sources, rule, path_note, units, modes, commodities, national_musd, zones: [{id, faf, name, short, kind, states, cities,
districts, anchor, partners, totals_musd}], routes: [{a, b, rank, value_musd, tons_k, tmiles_m, modes, top_mode,
top_commodity, dist_km, path}]}`.

### military.json (eager) — **not coming**

The US build reads the DoD MIRTA installation file (`mirta`), the DMDC personnel tables (`dmdc_personnel`), the OLDCC
spending tables (`oldcc_spending`) and the ACS. **India publishes no public file of military installations**, no register
of troops by state and no defence spending by state, and a layer scraped from OpenStreetMap's partial coverage would show
a map of the data rather than of the country. The Military advisor is therefore **absent from this build and will not be
added**, and the Almanac says so in as many words. The inherited shape — `{version, vintage, sources, rule, rules,
flagships, caveats, components, installations: [{id, name, component, joint, status, tier, area_km2, parts, cells, x, y,
cell, district, mr, state, state_filed}], ranges: [{id, name, component, area_km2, cells, state, hex_state, installation,
components}], states: {abbr: {personnel, spending}}, national: {…}, cities: {id: {tier, armed_forces, share, naval,
installations, installation_count}}}` — is kept here only as the record of what was left out.

### wonders.json (eager)

The US build reads the NPS (`nps_boundaries`, `nps_visits`), IPEDS (`ipeds`), NSF HERD (`herd`) and the National Register
(`nhl_landmarks`). India's wonders — UNESCO World Heritage, national parks, ASI monuments — are Plan 3. The shape is
unchanged: `{version, vintage, sources, rules: [{id, kind, kinds, year, text}], national: {…}, wonders: [{id, name,
short, kind, rule, rank, metrics: {…}, x, y, cell, cells, district, mr, state, curated, listed_as, state_note}]}`.

### disasters.json (lazy)

The US build reads OpenFEMA declarations (`fema_declarations`) and NOAA's billion-dollar disasters (`noaa_billions`).
No reachable Indian equivalent by district was found, so the disasters lens is not built. The shape is unchanged:
`{version, sources, vintage, fema: {window, as_of, rule, types, districts: {columns, rows}, states, recent_days, recent},
noaa: {years, final, unit, rule, types, states, national}}`.

## Browser module boundaries (web/js)

* `world.js`: `prepareWorld(world, cities, extras) → w` with `w.grid`, `w.raw`, `w.stateColor[]`, `w.cityByCell: Map<cell, city>`;
  `applyLens(w, lens, band = null)` sets `w.colors`/`w.rgb`; exports `WATER = -1`, `FOREIGN = -2`.
* `camera.js`: `Camera` with `fit()`, `toScreen()`, `toWorld()`, `zoomAt()`, `panBy()`, `centerOn()`, `flyTo(x, y, scale, ms)`,
  `step(dt) → bool stillMoving`, `view()`.
* `render/*`: map drawing and banners. `main.js` owns input, state and wiring. `ui/*` owns DOM panels.
* The `state` object (owned by `main.js`, read by `render/*`): `cities`, `lens` (a lenses.json lens or null = terrain),
  `band` (`[t0, t1]` in normalised lens units 0..1, or null: cells outside are dimmed, see `applyLens`), `hoverCell`,
  `selectedCity` (a city object or null), `selectedState` (a state index, abbr, code or `{index|abbr|code}`, or null;
  resolved with `world.js` `stateIndex(w, ref)`), `showResources`.
* `render/snapshot.js`: `renderToCanvas(target, cam, w, state, nation, opts) → {cam, hits}` draws a full frame off-screen
  (share images, OG cards) without touching the on-screen cache. `target` can be a canvas, OffscreenCanvas or 2D context;
  `opts`: `banners = true`, `overlay = true`, `dpr = 1`, `fit = "contain"|"cover"|"same"`, or an explicit `scale`, `x`, `y`.

## Browser extension API (window.__app; main.js "extension API", app/api.js)

Extensions live in `web/js/ext/<name>/index.js` and export `install(app)`; `ext/index.js` loads `cityView`, `advisors` and
`layers` (roads, rail, forts, ports, airports, wonders and trade routes). The API:

**Data.**
* `app.data.<name>`: the core files (`world`, `cities`, `states`, `nation`, `lenses`, `resources`, `sources`) are loaded
  before anything runs. Optional files: `undefined` until loaded, `null` when missing (404) or invalid.
* `app.loadData(name) → Promise<data | null>`: loads `data/<name>.json` once (cached promise; later calls return the same
  promise) and sets `app.data[name]`. Emits `"data"` `{name, data}` when it arrives. `infrastructure`, `military`,
  `wonders`, `trade` are requested automatically right after the first frame; `citizens`, `districts`, `disasters` (and
  `districts`) only when something calls `loadData`. `app.loadCounties()` = `app.loadData("districts")`.

**Static map layers** (art that belongs in the cached map, drawn once per cache render):

```js
const off = app.registerStaticLayer({
  id: "roads",                 // unique; registering the same id again replaces the layer
  z: 55,                       // where it draws among the built-in steps (app.layerZ / render/map.js Z)
  draw(ctx, vp, w, o) {},      // required. ctx starts in world km (saved/restored around the call)
  visible() { return on; },    // optional; false = not drawn, not hit-tested (part of the cache key)
  sig() { return "v1"; },      // optional; any string that changes when the art must re-render (cache key)
  minRpx: 6, maxRpx: Infinity, // optional zoom range in hex radius css px (drawn when minRpx <= Rpx < maxRpx)
  hit(xKm, yKm, Rpx) { return item | null; },   // optional hover / click test, pointer in world km
  tooltip(item) { return "<b>html</b>" | {text: "plain"} | null; },  // optional; a string is HTML: escape data yourself
  click(item, ev) { return true; },             // optional; true consumes the click (see below)
  warm(ctx, vp, w, o) {},      // optional; paint sprites for vp's zoom in idle time (stamps may land anywhere)
  snapshot: true,              // default true: drawn into share images too
});
off();   // or app.unregisterStaticLayer("roads" | layer)
```

* `o` = `{Rpx, s, dpr, lod, lens, selectedCity, showResources, snapshot, app, cells, range: {r0, r1, c0, c1},
  world(), screen(), toScreen(x, y) → [css px]}`. `cells` are the visible cell indices; `o.screen()` switches ctx to
  screen css px of the cache canvas (use `o.toScreen`), `o.world()` back. Use sprites (`render/art/sprites.js`
  getSprite/drawSprite) for anything richer than a few paths.
* Built-in z steps: `WATER 10`, `LAND 20` (land tiles), `GRID 30`, `GLYPHS 40` (terrain), `RIVERS_BORDERS 50`, `CITIES 60`
  (city tiles), `FOG 70` (edge mist), `RESOURCES 80` (screen-space icons), `LABELS 90` (state names). A layer with z
  between two steps draws after the lower one; equal to a step = right after it. Suggested slots: 45 terrain
  improvements, **55 roads and rail**, 58 restricted ground / protected land hatching, **65 sites** (ports, airports,
  forts, wonders, plaques), **85 trade routes** (above resources, under state names).
* The cache key includes every layer's id, `visible()` and `sig()`, so toggling or restyling re-renders the cache and
  nothing else does. Errors in `draw`/`hit`/`sig`/... are logged once per layer and the layer is skipped.
* **Performance**: nothing may animate continuously (an idle map draws no frames); keep each layer under ~3 ms per cache
  render at typical zooms (time it with `drawStatic(..., {layers: app.staticLayers(), timings: T})`: it reports
  `layer:<id>`); precompute geometry once (not per draw); cull to `vp`.
* `app.staticLayers()` lists the registered layers; `app.hitLayer(mx, my)` (screen css px) → `{layer: id, item} | null`.

**Hover and click.** The hover tooltip asks the layers (highest z first, only those drawn at the current zoom) after the
city banners: the first non-null `hit()` wins and its `tooltip(item)` is shown (the cell tooltip otherwise). The
`"hover"` event payload is `{cell, city, resource, x, y, layer, item}` (`layer` = id or null). A click builds
`ev = {cell, city, resource, state, x, y, pointerType, layer, item}`; outside a mode the layer's `click(item, ev)` goes
first (true consumes it), then the `"mapclick"` handlers, then the default (select city/state). While a mode is active
(City View, advisors) the `"mapclick"` handlers go first and the layer's `click` only after them.

**Map toggles.** `app.ui.addMapToggle({id, label, icon, get() → bool, set(on), title?, default?}) → remove()`: a switch
in the "Map" menu next to the Resources toggle in the lens dock (one button + a small menu, so it fits phones). `set` is
yours (flip the state your layer's `visible()` reads); main redraws. The hash key `layers` lists the switches that are on
(`#layers=roads,rail`, `layers=none`) and is written only while some switch differs from its default; switches
added after load are set from it, and ids whose extension has not loaded yet stay in the URL. `app.ui.mapToggles()` →
`[{id, label, on}]`. `app.ui.setMapToggle(id, on) → bool` switches one from code exactly as the menu would (redraw,
hash), e.g. an advisor's "show roads and rail" button; false if no toggle has that id (yet).

**URL.** Core keys: `lens`, `city` (a cities.json id), `state`, `at`, plus extension keys (`advisor`, `layers`, ...).
* `#state=` accepts the ISO 3166-2:IN subdivision code (`MZ`, `mz`), the publisher's own geoBoundaries code (`IN-MA`)
  or a unit's name (`Mizoram`); a link keeps the form it was opened with. India has no numeric state codes, so
  `#state=18` resolves to nothing.
* `at=x,y,z`: `x`, `y` = the map-km point at the centre of the screen (rounded), and `z` = **log2(camera scale ÷
  home-fit scale)**, the zoom relative to the "whole country fits" view: `0` = home framing, `1` = twice as close,
  negative = zoomed out past it. It is relative so a link frames the same area on any screen size; it is *not* the
  absolute scale (css px per km) that `app.flyTo(x, y, scale)` and `camera.scale` use. Convert with
  `scale = fitScale × 2^z`. `at` is written only once the user (or an extension) has moved the camera.
* When the hash is written: during a fly-to the link names the *destination* right away (within one 350 ms debounce
  of the flight starting); after a pan or wheel zoom it catches up 350 ms after the camera settles; `app.setMode`
  writes it on the next task. Lens, selection and mode changes push a history entry (Back undoes them); camera moves
  replace the current one. `app.hash.flush()` writes immediately (Share calls it before copying).

**Optional state and debug handles** (not data contracts; don't rely on them from other extensions without asking):
* `state.cityBadges`: an optional `Map<city id, {label, color: "#rrggbb"}>` that `render/banners.js` reads to draw a
  city-type tab on banners that show their yield row. Filled by `ext/cityView` from city_sectors.json; absent = no tabs.
* `app.cityView.model`: read-only getter on the City View's current model (debugging).
* `app.mapArt = {model, on, layers}`: added by `ext/layers` for debugging. `model` holds `installations`, `ports`,
  `airports`, `wonders`, each item `{data (the json row), cell, x, y}`. The layers' hit items have the shape
  `{kind: "fort"|"range"|"port"|"airport"|"wonder"|"route", data}` (route items: `data.route` with `a`/`b`); the
  advisors rely on that shape for map-to-dashboard links, so keep it.

**Who reads which fields.** The advisors read every districts.json column after `cell`, cities.json's `states`, `class`,
`components` and `districts`, and nation.json's `nation` and `industries`; the City View reads cities.json, nation.json
and lenses.json. Update `web/js/ext/advisors` and `web/js/ext/cityView` when renaming a field in those files.

**Lenses.** Legend ticks print numbers only (plus short units: %, ₹, min, /km²); a longer `unit` is printed once under
the ticks, so keep `unit` a plain phrase ("residents in the largest religious community, per 100"), not part of the
number. `lens.note` is shown in the legend; `format: "category"` lenses get a swatch legend (see lenses.json).
