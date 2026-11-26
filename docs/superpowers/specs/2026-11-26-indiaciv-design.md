# indiaciv — design spec

**Date:** 2026-11-26
**Status:** approved for implementation planning
**Origin:** `usaciv` (Karpathy) — "the United States as a strategy game, built from real data"
**Decisions taken with the user:** Approach A (faithful sibling port, stdlib-only) · new sibling project `../indiaciv` · mainland + North-East extent · Census 2011 Urban Agglomerations as cities, 29 Metropolitan Regions as metros · staged delivery (core map first).

---

## 1. Purpose

Build `indiaciv`: the real India drawn as a turn-based strategy map, on the same engine and with the same
honesty rules as `usaciv` — every number traces to a public publisher, every selection follows a published
rule, missing data stays missing, and the in-app Almanac carries the full bibliography with URLs and
checksums.

The intent is *truth first*: where India publishes no equivalent of a US dataset, the game says so rather
than substituting a weaker proxy silently.

## 2. Non-goals

- Not a game. No mechanics are added; this is a visualizer, as `usaciv` is.
- Not a fork that breaks upstream. `usaciv` stays untouched and independently runnable.
- Not a data warehouse. Only what the map renders is collected.
- No paid, login-walled, or API-key data sources. Every source in §7 is open.
- One dependency, `rasterio`, for the ESA WorldCover land cover (§7.1). Everything else is
  standard-library-only (see §15.4).

## 3. Deliverable shape

Three stages. Only Stage 1 is in the initial implementation plan; Stages 2 and 3 are written down so the
Stage 1 design does not paint itself into a corner.

### Stage 1 — "India as a map"

A complete, true, playable India map: painted hex terrain, states and districts, 393 cities, the yield
banners, the top bar, the core lens set, the map layers (roads, rail, ports, airports, power plants),
wonders, City View, the Almanac, and the `pipeline check` gate green.

### Stage 2 — "India in depth"

ESA WorldCover 10 m land cover (adds `rasterio` — the one dependency this project would ever take),
Global Energy Monitor per-plant MW, the full advisor set, NFHS-5 health lens, NDMA disaster lens,
port-cargo trade arcs.

### Stage 3 — "one engine, two country packs" (optional, future)

Extract the country-agnostic engine into a core with `countries/us` and `countries/india` packs. Not
planned now; Stage 1 deliberately keeps the two projects separate so the extraction has a working
example of what is truly common.

## 4. Repository layout

```
/Users/amitkairon/Downloads/indiaciv/     # new sibling project
├── pipeline/
│   ├── core/          # hexgrid, geo, store, fetch, paths, source  (UNCHANGED except geo.py constants)
│   ├── sources/       # India sources only
│   ├── build/         # world, states, districts, cities, yields, ...
│   └── check.py
├── web/               # engine + art UNCHANGED; country copy and data keys REWRITTEN
├── tests/             # ported + new India tests
└── docs/
    ├── DATA_CONTRACTS.md
    └── superpowers/specs/   # this file, copied over
```

**Kept byte-identical** (so upstream `usaciv` changes stay diffable):

- `pipeline/core/hexgrid.py`, `store.py`, `fetch.py`, `paths.py`, `source.py`
- `pipeline/sources/_resource_util.py` (stdlib XLSX reader + `download_checked` multi-URL fallback)
- `web/js/hex.js`, `web/js/camera.js`, `web/js/color.js`, `web/js/terrain.js`
- `web/js/render/**` (all art), `web/js/ui/icon.js`, `web/js/app/share.js` (except `SITE_URL`)
- `web/dev/**` (art gallery, trailer maker)

**Changed**: `pipeline/core/geo.py` (constants only), all of `pipeline/sources/`, most of
`pipeline/build/`, the country-flavoured parts of `web/js/`, `docs/DATA_CONTRACTS.md`, `README.md`.

## 5. Geometry

### 5.1 Projection

`pipeline/core/geo.py`'s `Albers` class takes four constants; they become:

| Parameter | `usaciv` | `indiaciv` |
|---|---|---|
| `lat1` (standard parallel) | 29.5 | **12.47** |
| `lat2` (standard parallel) | 45.5 | **35.16** |
| `lat0` (latitude of origin) | 37.5 | **23.5** |
| `lon0` (central meridian) | −96.0 | **80.0** |

`AlbersEllipsoid` (used only to look up rasters) is not used in Stage 1 — OSM land cover arrives as
polygons, not rasters — so its EPSG:5070 defaults stay untouched and unused.

The projection is *derived* from the admin boundaries in `pipeline/build/world.py`, so the map rectangle,
the hex grid, `minimap` and the share-image canvas all re-fit without further change.

### 5.2 Extent

Mainland + North-East. Excluded from the map: **Lakshadweep**, and the
outermost island territories of Dadra and Nagar Haveli and Daman and Diu.

**Andaman & Nicobar is on the map**, in three hexes at 92.75–93.05°E / 12.39–13.38°N — the real islands — owned by
the state and by the district **North & Middle Andaman** (3502). It was left out of this section by mistake and the
shipped data has it.

- Bounding box used for data windows: **lon 67.9 … 97.5, lat 7.9 … 37.3** (with the 200 km map margin
  falling outside it).
- Neighbouring countries — Pakistan, China, Nepal, Bhutan, Bangladesh, Myanmar, Sri Lanka, the Maldives
  and the Arabian Sea — are drawn as **foreign land**, fogged, exactly as Canada and Mexico are in
  `usaciv`. Their outlines come from Natural Earth 1:50m.

### 5.3 Grid

- `HEX_RADIUS_KM = 25.0` — unchanged, so the terrain art and city banner art keep their tuning.
- `MARGIN_KM = 200.0` — unchanged.
- Expected result: ≈ **3,336 km × 3,653 km** rectangle, ≈ 79 × 99 ≈ 7,821 cells, of which ≈ **2,050 are
  Indian land** and the rest are sea or foreign land.
- Consequence to state in the Almanac: an average Indian district (≈ 4,900 km²) covers ≈ **3 hexes**,
  against ≈ 1.6 for an average US county. India therefore reads slightly coarser at district level. This
  is a geometric fact, not a data gap, and is stated rather than hidden.
- `HEX_RADIUS_KM` is exposed as a single constant so a finer grid can be dialled in later; 20 km would
  give ≈ 3,200 land hexes and ≈ 5 hexes per district.

## 6. Administrative hierarchy

Three layers, three different vintages, each carrying its own date in the UI.

### 6.1 States and Union Territories — 36, current

- Source: geoBoundaries `gbOpen/IND/ADM1` (ODbL-1.0, attribution required). Verified: 36 features with
  current names, including Telangana, Ladakh and "Dadra and Nagar Haveli and Daman and Diu".
- Each state carries a `since` year where this build has a sourced one: **Telangana 2014**; **Jammu & Kashmir and
  Ladakh 2019** (J&K's Ladakh district became a UT); **Dadra and Nagar Haveli and Daman and Diu 2020**
  (merged). The other 32 units are `null`: the geoBoundaries ADM1 layer reports 2011 for the whole country and does
  not date when each unit took its present form, so no single year applies (see `docs/DATA_CONTRACTS.md`).
- Census 2011 codes (01–35) are mapped onto the current 36 by name. Telangana takes code 36, Ladakh 37.
- `fips` → `code`; `abbr` stays (IN-AR style ISO codes from geoBoundaries, or a curated 2-letter
  abbreviation where ISO is unhelpful).

### 6.2 Districts — 640 Census 2011 districts plus a published crosswalk

- Base geometry: Census 2011 district polygons (640 districts, WGS84), sourced from DataMeet via
  `india-geodata`.
- Base data: Census 2011 Primary Census Abstract, district level — population, households, workers and
  main-worker categories, literacy, housing tenure.
- **Post-2011 changes** are handled by `data/interim/district_crosswalk.json`, a hand-built and
  **published** table. This is the same pattern `usaciv` already uses for Connecticut's 2022 planning
  regions, where sources on the eight legacy counties need an overlap crosswalk.
- Rules:
  - A district created after 2011 (Telangana's 10, Ladakh's 7, the 2022–24 creations in Andhra Pradesh,
    Arunachal Pradesh, Assam, Madhya Pradesh and Rajasthan) takes its 2011 population from the **sum of
    the Census 2011 sub-district (tehsil) populations** it contains.
  - A 2011 district that was dissolved is dropped.
  - A 2011 district that was renamed is aliased, keeping its code.
- Every crosswalk row records: the new district, its 2011 source district(s), the tehsil list, the rule
  used, and the source. The Almanac prints the table.
- The `usaciv` rule "missing data stays missing, never 0" carries over: a district whose 2011
  population cannot be assembled from tehsils is `null`, not 0.

### 6.3 Cities — 393 Urban Agglomerations

- Census 2011 UA population from the PCA Urban Agglomeration table.
- Positions: OSM `place` nodes matched to UA names, with a curated override table for the top ~120
  agglomerations where the two naming schemes disagree ("Greater Mumbai" / "Mumbai", "Bengaluru Urban" /
  "Bengaluru"). Overrides are published in the Almanac.
- A UA with no matched position is placed at the centroid of its constituent towns, or dropped with a
  `NOTE` in the data-quality report — never drawn at (0, 0).

### 6.4 Metros — 29 Metropolitan Regions

- Census 2011 Metropolitan Regions: the official Indian near-equivalent of a US CBSA.
- Membership: the Census UA → MR assignment. Each MR lists its member UAs and, through them, its member
  districts (used for GDP aggregation and the `footprint` cell list).

### 6.5 The metro question, answered explicitly

India has no single official "metropolitan area" concept after the 2011 Census. The game uses **UAs as
cities** and **MRs as the metro layer**, and the Almanac states this mapping plainly, including the
caveat that Census 2011 defined 29 MRs on a national basis and that the Planning Commission's
metropolitan regions are a different, overlapping list.

## 7. Data sources

Every source: publisher, licence, format, what it feeds, and its caveats. All are open; none needs an
API key; all are fetched through `Source.download()` so the Almanac gets URL, sha256, size and date.

### 7.1 Geometry and terrain

| id | Source | Publisher | Licence | Format | Feeds | Caveats |
|---|---|---|---|---|---|---|
| `india_boundaries` | geoBoundaries `gbOpen/IND/ADM1` | geoLab / geoBoundaries, sourced from the DataMeet India community | **CC BY 2.5 IN** (as stated by the publisher for this layer) | GeoJSON | States/UTs, foreign-land outlines | Attribution required in the Almanac. The publisher reports `boundaryYear: 2011` for this layer even though it carries all 36 current units, so the 2011 framing is stated in the Almanac rather than implied |
| `india_districts` | Census 2011 district polygons | Census of India via DataMeet | Government work / open redistribution | Shapefile + DBF | District outlines, hex ownership | 2011 boundaries; the crosswalk in §6.2 covers later splits |
| `natural_earth` | Natural Earth 1:50m countries/lakes/rivers | Natural Earth | Public domain | GeoJSON | Foreign land, lakes, rivers | Unchanged source, new bbox |
| `etopo` | ETOPO1 global relief via NOAA ERDDAP | NOAA NCEI | Public domain | CSV | Elevation, relief, ocean depth, hill-shading | Unchanged source, new bbox: lat 8–37, lon 66–98 |
| `osm_vector` | OSM free shapefiles via Geofabrik | OpenStreetMap contributors / Geofabrik | **ODbL-1.0** | Shapefile + DBF | Roads, rail, water, landuse, places, airports, POIs, building footprint | Jan 2021 vintage; OSM coverage varies by state |

**The OSM shapefile reader is new code.** `pipeline/core/geo.py` already contains a hand-written KML
reader for Census cartographic boundaries; the shapefile + DBF reader follows the same pattern
(binary `.shp` records, `.dbf` fields, `.prj` projection note). It reads the `.shp`/`.dbf` pairs inside
`india-latest-free.shp.zip` (1.87 GB, resolves to the `india-210101` snapshot) and produces the same
kind of tidy JSON every other source emits.

Layers consumed: `gis_osm_roads_free_1`, `gis_osm_railways_free_1`, `gis_osm_water_a_free_1`,
`gis_osm_waterways_free_1`, `gis_osm_landuse_a_free_1` + `_2`, `gis_osm_natural_free_1`,
`gis_osm_places_free_1`, `gis_osm_pois_free_1`, `gis_osm_airports_free_1`, `gis_osm_building_a_free_1`.

### 7.2 People and economy

| id | Source | Publisher | Licence | Format | Feeds |
|---|---|---|---|---|---|
| `census_pca` | Primary Census Abstract, India/States/UTs District level | Census of India | Government work | XLSX | District population, households, workers, literacy, housing |
| `census_pca_sub` | PCA at sub-district (tehsil) level | Census of India | Government work | XLSX | Tehsil sums for the district crosswalk |
| `census_pca_ua` | PCA Urban Agglomeration | Census of India | Government work | XLSX | City populations, UA → MR mapping |
| `census_religion` | C-01 Population by Religious Community (district level) | Census of India | Government work | XLSX | Faith lens, Culture yield |
| `mospi_gsdp` | State-wise SDP, current + constant prices | MoSPI | Government work | XLS | Gold yield (state), growth, per-capita |
| `plfs` | Periodic Labour Force Survey annual report tables | MoSPI | Government work | XLS | Employment by NIC-2008 division, unemployment rate |
| `aishe` | All India Survey on Higher Education | MoE / MHRD | Government work | XLS | Science yield, knowledge lens |
| `niti_sdg` | SDG India Index (district scores) | NITI Aayog | Government work | XLSX | District SDG composite, per-capita income, multidimensional poverty |
| `nfhs5` | National Family Health Survey, district indicators | IIPS / MoHFW | Government work | XLS | Health lens |

### 7.3 Energy, minerals, transport, culture

| id | Source | Publisher | Licence | Format | Feeds |
|---|---|---|---|---|---|
| `cea_capacity` | Installed capacity by state and fuel | Central Electricity Authority | Government work | XLS | Energy advisor, per-state capacity |
| `gem_plants` | Global Coal / Solar / Wind Plant Tracker CSVs | Global Energy Monitor | CC BY 4.0 | CSV | Per-plant MW for coal, solar, wind |
| `aai_airports` | Traffic news / monthly statistics | Airports Authority of India | Government work | XLS | Airport ranking by passengers |
| `major_ports` | Major port traffic | Ministry of Ports / port authorities | Government work | XLS | Port ranking, harbour tiles |
| `unesco_wh` | World Heritage List, India | UNESCO WHC | CC BY-SA 3.0 IGO | XML / CSV | Wonders |
| `national_parks` | National park and sanctuary boundaries | MoEFCC | Government work | CSV / KML | Wonders, protected land |
| `asi_monuments` | Protected monuments | Archaeological Survey of India | Government work | CSV | Wonders, Culture yield |

### 7.4 Fetch risks found during design (and their mitigations)

These were tested live on 2026-11-26; each has a mitigation already supported by the existing code.

| Finding | Mitigation |
|---|---|
| `censusindia.gov.in/pca/DDW_PCA0000_2011_Indiastatedist.xlsx` over **https** returns **404**; the canonical URL is `http://` | Source lists **candidate URLs** and uses `download_checked(..., skip_errors=True)` from `_resource_util.py` — the NADA mirror (`/nada/index.php/catalog/<id>/download/<fileid>/<file>.xlsx`) serves the same workbook and responded instantly during design |
| `censusindia.gov.in` served the district workbook slowly enough to time out from the dev machine | Downloads run under `pipeline fetch`, which is resumable and cached; the NADA mirror is the primary candidate, the `http://` origin the fallback |
| `whc.unesco.org/en/list/xml/` returns **403** (Cloudflare) to plain curl *and* to a browser user-agent | Primary candidate is UNESCO's official list; fallbacks are the MoEFCC/PIB annexure PDF (verified: the 42-property list with state and inscription year) and coordinates resolved from OSM named features. Whichever is used is cited in the Almanac |
| `niti.gov.in/node/1350` exposes only a PDF link, not the district workbook | The source enumerates candidate NITI endpoints and the SDG India Index report PDF; a missing district file downgrades that lens to a `NOTE`, never to zeros |
| Geofabrik's `india-latest-free.shp.zip` is a **307 redirect** to `india-210101-free.shp.zip` | The redirect is followed by the existing downloader; the resolved filename is recorded in the provenance manifest so the Almanac cites the real vintage (January 2021) |
| Some sources publish only `.xls` (BIFF), not `.xlsx` | The MoSPI state SDP is preferred from the eSankhyiki catalogue (`State_wise_SDP-17032025_GSDP_Current.xlsx`, OOXML) and falls back to `mospi.gov.in/.../Statewise_SDP.xls` (BIFF, verified 200). If the fallback is used, a minimal BIFF reader is added next to the existing OOXML reader in `_resource_util.py`; the OOXML reader is extended, not replaced |
| Census NADA mirror holds the same workbook under a different catalogue id | The source keeps a **list** of candidate catalogue ids and file ids for the district, sub-district and UA workbooks, and records which one it actually used in `_files` so the Almanac cites the real file |

## 8. Yields

`usaciv` yields are job counts by industry plus GDP. The Indian equivalents keep the same semantics
(workers where they live, GDP where it is produced) but use India's own statistical instruments.

| Yield | India definition | Level | Source | Caveat |
|---|---|---|---|---|
| **Food** | cultivators + agricultural labourers (workers) | district, state | Census 2011 PCA main-worker categories | 2011 |
| **Production** | "other workers" — industry, trade, transport, services outside the household | district, state | Census 2011 PCA | Broader than US "production"; the legend says so |
| **Gold** | GSDP at current prices, ₹ crore | state, nation | MoSPI SDP | **No official district GDP.** District Gold is `null` unless NITI's district per-capita income can be turned into an estimate, in which case it is flagged as estimated (`gdp_estimated`) and marked ≈ in the UI |
| **Science** | higher-education institutions and enrolment | district, state | AISHE | Counts institutions, not research spending — the label says "Higher education" |
| **Culture** | religious composition and protected monuments | district, state | Census 2011 C-01, ASI | Composition, not attendance |

State and national employment breakdowns additionally use **PLFS** NIC-2008 divisions, giving the
Employment panel the same depth the US version gets from ACS industry codes.

`nation.json`'s `industries` map is replaced with India's NIC-2008 divisions at the same level of
detail as the US ACS list.

## 9. Lenses

The US lens set is ported where an Indian equivalent exists, dropped where none does, and extended where
India publishes something the US does not.

| Lens id | Name | Source | Unit |
|---|---|---|---|
| `density` | Population | Census 2011 | people / km² |
| `per_capita` | Per capita income | NITI SDG India Index | ₹ per person |
| `literacy` | Literacy | Census 2011 | % |
| `sex_ratio` | Sex ratio | Census 2011 | females per 1,000 males |
| `urbanisation` | Urban population | Census 2011 | % |
| `poverty` | Multidimensional poverty | NITI national MPI | % |
| `sdg_score` | SDG score | NITI SDG India Index | index |
| `health` | Health | NFHS-5 district indicators | index |
| `electricity` | Electricity access | CEA / NITI | % households |
| `unemployment` | Unemployment | PLFS | % |
| `faith` | Religious composition | Census 2011 C-01 | adherents per 100 residents |
| `faith_tradition` | Largest religious group | Census 2011 C-01 | category |
| `landcover` | Land cover | OSM landuse | category |
| `disasters` | Disaster declarations | NDMA / SDMA | declarations |
| `broadband` | Broadband | TRAI / BharatNet | **state level only** |

**Dropped, with the reason stated in the Almanac:** `degrees` (no Indian equivalent at the same
granularity; `literacy` covers it), `veterans` (no Indian register), `amenities` (no CDC PLACES
equivalent; `poverty` and `health` replace it), `income` (ACS income — the lens itself is dropped;
NITI's district per-capita income replaces it at state and district level as the **`per_capita`**
lens above, with a different definition, so the US lens's name and meaning are not carried over).

Every lens keeps the `usaciv` contract: `null` never `0`, a caveat string, a computed 2nd–98th percentile
domain, and a `higher_is` direction.

## 10. Map layers (tile improvements)

| Layer | Source | Rule |
|---|---|---|
| Roads | OSM `highway` | National highways and expressways drawn as major roads; state highways drawn thinner |
| Rail | OSM `railway=rail` | Main lines between hex centres; metre gauge shown with a distinct glyph |
| Ports | OSM `industrial=port` + major port traffic | Harbour glyph, sized by annual cargo tonnage |
| Airports | OSM `aeroway=aerodrome` + AAI traffic | Runway glyph, sized by annual passengers |
| Power | OSM `power=plant` + GEM + CEA | Energy glyph by fuel type; per-plant MW where GEM has it, state capacity otherwise |
| Mines | OSM `man_made=mines` / `landuse=quarry` + IBM | Mineral glyph |

## 11. Wonders

`usaciv` picks wonders by a published rule and shows the rule in the app. India's set is stronger than
the US one:

- **43 UNESCO World Heritage sites** (37 cultural, 7 natural, 1 mixed) — all of them, ranked by
  inscription year.
- **National parks and sanctuaries** from MoEFCC — ranked by protected area where published.
- **ASI protected monuments** — the most numerous group, ranked by monument count per district.

The selection rule is published: *every UNESCO World Heritage property, every national park with a
published boundary, and the ASI monument clusters with the most monuments.*

## 12. Advisors

Stage 1 ships: **Economy** (GSDP, per-capita, growth, sector mix), **People** (population, literacy,
workers, sex ratio), **Energy** (capacity by fuel, plants, per-state), **Knowledge** (higher education,
AISHE), **Commerce** (ports, airports, trade), **Culture** (religion, monuments, wonders), **Land** (cover
mix, rivers, protected land).

**Dropped in Stage 1:** the **Military** advisor. There is no public Indian equivalent of the US MIRTA
installation file; shipping an empty or OSM-derived defence layer would misrepresent the data. The
Almanac says why the advisor is absent. If OSM `military=*` areas prove dense enough to be meaningful,
they return in Stage 2 with an explicit coverage caveat.

**Trade routes** are replaced by **port cargo flows** (which port handles what), not by the US
inter-metre freight OD arcs, because India publishes no public OD matrix.

## 13. Frontend changes

### 13.1 Data key renames

Mechanical, and guarded by the ported test suite:

| `usaciv` | `indiaciv` |
|---|---|
| `counties.json` | `districts.json` |
| `world.county` / `world.county_samples` | `world.district` / `world.district_samples` |
| `cities[].counties` (member list) | `cities[].districts` |
| `cities[].id` (5-digit CBSA) | `cities[].id` (MR code, e.g. `"MR01"`) |
| `cities[].metro` | `cities[].mr` |
| `resources[].cbsa` | `resources[].mr` |
| `states[].fips` | `states[].code` |
| `districts[].geoid` | `districts[].district_code` |
| `nation.industries` (ACS) | `nation.industries` (NIC-2008) |
| lens `amenities` | lens `poverty` |
| `districts.json` | `districts.json` (city-occupation districts → renamed `city_districts.json`) |

The last row resolves a collision: `usaciv` uses "districts" for two different things — counties on the
map and industry districts inside a city. In `indiaciv` the map-level unit is **district** and the
City-View unit becomes **sector district**, in file `city_districts.json`.

### 13.2 Copy

Every user-visible string moves from US to Indian framing: "county" → "district", "U.S." → "India",
"$" → "₹ crore", "GDP" → "GSDP" at state level, "CBSA" → "Metropolitan Region", "interstate" → "national
highway", "R1 university" → "university with AISHE R&D" (or the actual Indian rule used), "power plant"
thresholds rescaled to Indian fleet sizes, and the Religious Census caveat replaced with the Census 2011
faith caveat (counts adherents by religious community, 2011, not attendance).

### 13.3 Branding

Title, social-card tags, `SITE_URL` in `web/js/app/share.js`, and the trailer storyboard all change from
`usaciv` to `indiaciv`. The art, terrain painting, banners, icons and city rendering are **not**
re-skinned — they are country-neutral by design.

## 14. Data contracts

`docs/DATA_CONTRACTS.md` is rewritten for India: every file's keys, units, null rules and caveats. The
`check` gate keeps its PASS/NOTE/WARN/FAIL discipline, and builders keep declaring `REQUIRES`/`PRODUCES`
and may define `check(web_dir)`.

New contract items specific to India:

- `world.json` gains `district` (index into `districts`) and `district_samples` (7 samples per cell),
  replacing `county`/`county_samples`.
- `districts.json` rows carry `code`, `name`, `state_code`, `area_km2` (Census 2011), `population`,
  `population_2011`, `since`, and `crosswalk` (the rule used to reconcile post-2011 changes).
- `cities.json` rows carry `mr` (Metropolitan Region code or null), `mr_name`, `ua_code`, and
  `components` (constituent towns).
- Every figure carries its vintage string: `"2011 census"`, `"MoSPI SDP 2025"`, `"PLFS 2024-25"`, etc.

## 15. Validation

### 15.1 The gate

`uv run python -m pipeline check` — every line PASS, NOTE, WARN or FAIL; any FAIL exits 1. The same
command runs after every build.

### 15.2 Concrete cross-checks (new `check` lines)

| Check | Tolerance |
|---|---|
| State populations sum to 1.21 billion | ± 0.1% |
| District populations sum to the state total | exact |
| MoSPI GSDP sums to national GDP | ± 0.5% |
| UA populations sum to the Census urban total | ± 0.1% |
| Hex land area per district vs Census 2011 district area | ± 2% |
| Every district referenced by `world.district` exists in `districts.json` | exact |
| Every lens value is `null` or a finite number | exact |
| No `0` written as a stand-in for unknown | exact |

### 15.3 Tests

Ported from `usaciv`, plus new tests for: the Albers inverse round-trip for India; the district crosswalk
(tehsil sums reconstruct the published populations); the shapefile reader; the OSM→tile classification;
and the district area check.

### 15.4 Dependency policy

The pipeline is standard-library-only apart from `rasterio`, which the ESA WorldCover land
cover needs. That is achievable because:

- `pipeline/sources/_resource_util.py` already contains a **stdlib OOXML (XLSX) reader**, which reads
  Census, MoSPI, CEA, AISHE and NITI workbooks with no dependency.
- `pipeline/core/geo.py` already contains a **stdlib KML reader**; the new **stdlib shapefile/DBF reader**
  follows the same pattern.
- ETOPO arrives as CSV from ERDDAP; OSM arrives as shapefiles; geoBoundaries arrives as GeoJSON.

`rasterio` is used in exactly one source module — the WorldCover reader — and nowhere else.

## 16. Known gaps — how each is presented in the product

Every gap below is stated in the Almanac and, where it affects a number, in that number's legend caveat.

1. **No public military installations data.** The Military advisor and fort layer are absent in Stage 1.
   The Almanac explains the absence rather than leaving a hole.
2. **No public freight OD matrix.** Trade routes are port cargo flows, not city-to-city arcs.
3. **The census is 2011.** Every demographic figure is labelled 2011. District population growth is
   `null`; state growth is carried forward from the Census's own 2001→2011 series and MoSPI, and the
   Almanac notes the gap to 2024.
4. **No official district GDP.** District Gold is `null` or an explicitly flagged estimate.
5. **CEA publishes state capacity, not per-plant MW.** Per-plant figures come from GEM, which tracks coal,
   solar and wind but not all gas or hydro.
6. **OSM coverage is uneven.** National highways, rail and major cities are well covered; power plants and
   quarries are patchy in some states. The Almanac says which layers are OSM-derived and when.
7. **India's administrative geography changed after 2011** in Telangana, Ladakh and five other states.
   The crosswalk table makes the reconciliation explicit.

## 17. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Census/MoSPI servers slow or flaky during `fetch` | High | Low | Multi-URL candidates via `download_checked`; cached downloads; `--offline` mode |
| OSM shapefile schema differs from expectation | Medium | Medium | Read the `.dbf` header dynamically; skip unknown columns; the reader is small and testable |
| District crosswalk tehsil sums don't reconcile | Medium | High | Per-district check line; unmatched districts stay `null` and are listed in the report |
| NITI district workbook unreachable | Medium | Low | Lens degrades to `NOTE`; the rest of the map is unaffected |
| Post-2011 district set drifts again (2025–26 creations) | Medium | Low | The crosswalk is data, not code — new rows are added without touching the pipeline |
| The `county` → `district` rename breaks something | Medium | Medium | Ported test suite runs on every change; renames are scripted and reviewed as a single diff |

## 18. Stage 1 acceptance criteria

Stage 1 is done when all of the following hold:

1. `uv run python -m pipeline all` completes and `uv run python -m pipeline check` exits 0.
2. The map renders India with painted terrain, 36 states/UTs, ≈ 640+ districts, 393 cities and 29 metros.
3. Every yield, lens and advisor figure traces to a source listed in the Almanac with URL, sha256, size
   and date.
4. The four headline cross-checks in §15.2 pass.
5. No US-specific string remains in the user-visible copy of `web/` — checked by grepping `web/js` and
   `web/index.html` for "county", "U.S.", "United States", "CBSA", "Interstate", "$" and inspecting every
   hit (template literals make a blind grep noisy, so hits are reviewed, not just counted).
6. `usaciv` still builds and checks green, untouched.
7. The `tests/` suite passes.
