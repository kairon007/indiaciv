# indiaciv: India as a strategy game, built from real data

**Not published yet.** No domain has been chosen for this project, so every address in the app is the placeholder
`https://example.invalid/indiaciv`. Change both of them before you put the site on the internet — see
[Publishing](#publishing).

A visualizer (not a game) that draws the **real** India like a turn-based strategy map. Hex terrain comes from
elevation and land-cover data, the country is cut into its 36 states and union territories and its 640 Census-2011
districts, and the rivers and lakes sit where they actually run. The people, the money and the work come from the
Census of India, from MoSPI's state domestic product and from the Periodic Labour Force Survey.

It is a static site: plain ES modules and Canvas 2D, with no framework, no npm and no build step. The data is built
by a small Python pipeline that uses only the standard library plus one dependency (`rasterio`, for reading the ESA
WorldCover raster tiles), from public downloads that need no API keys.

## What is in the map today

This is **Plan 2 of three**. Plan 1 was the land — the terrain, the borders and the water. Plan 2 is the numbers:
the people, the money, the work and the lenses.

- **The grid.** 7,777 hexes of 25 km across, in a 77 × 101 grid, projected with an India Albers equal-area
  projection. 2,026 of them are Indian land, 2,902 are sea and 2,849 are the neighbours' land. A hex averages
  1,624 km².
- **Painted hex terrain.** Relief comes from ETOPO1 (flat, hills, mountains, peaks) and the land cover from ESA
  WorldCover 10 m for 2021. Over the land hexes: cropland 46%, forest 27%, grassland 12%, shrub 5%, built-up 2%,
  wetland 0.4%, pasture 0% — the Thar desert and the Ladakh glaciers (165 of the 2,026 land hexes are barren or
  ice). The shares are of the land-cover samples in each hex, so they do not add up to exactly 100%.
- **36 states and union territories**, coloured and named on the map. Every land hex belongs to one of them, except the
  three that are smaller than a 25 km hex — Chandigarh, Dadra and Nagar Haveli and Daman and Diu, and Lakshadweep —
  which own no hex at all and so are neither coloured nor named. Five more own only one to four hexes each.
- **640 Census-2011 districts**, with their codes and names; hover a hex to read them. Every land hex knows its
  district. 588 districts own at least one hex; the other 52 own none, for two reasons: 48 of them because a
  neighbouring district wins the sample points inside them (a hex takes the district that holds most of its seven
  sample points, so a small district loses every hex it touches to the neighbour around it), and 4 of them — South
  West, Baghpat, Gautam Buddha Nagar and Puducherry — because a *placement* took the last hex they had. The fourteen
  the grid cannot resolve at all — Delhi's four (North, North East, East and Central), Sheohar, Dadra & Nagar
  Haveli, Yanam, Mahe, Diu, Lakshadweep, Chennai, Karaikal, Nicobar and South Andaman — are **placed** on the hex at
  the centre of their own outline, and the placement is published with the data.
- **The people.** Every district carries the Census of India's own 2011 count, and the map's districts add up to
  **1,210,854,977 people** — the census's national total, exactly. The top bar shows the same figure, the workers
  (481,888,868 of them), the national output and the unemployment rate.
- **459 cities**, the Census's own Class-I urban entities that could be placed: 292 urban agglomerations and 167
  towns, holding 261,987,441 people. Together with the nine the OpenStreetMap extract has no place for
  (2,758,078 people), that is exactly the **264,745,519** people in the Census's 468 Class-I entities — 70 % of the
  377,106,125 people the census counted as urban. Click a city for its City View: its people, its workers, its
  yields and its place in the country.
- **The money.** MoSPI's state domestic product for the financial year 2022-23, in rupees crore, for the 34 states
  that publish one: **27,289,221** in all. Lakshadweep and Dadra & Nagar Haveli and Daman & Diu publish none, so
  they are left out of the total rather than counted as zero. Per-capita income comes from the same table. The
  country's total is that sum: MoSPI's table publishes no national row of its own, so there is no independent
  national figure to check it against.
- **The work.** The census's own worker categories — cultivators, agricultural labourers, household workers, other
  workers, each of them main or marginal — and the PLFS's share of India's work in each NIC-2008 division.
- **11 lenses** to read the map through: population, literacy, sex ratio, urbanisation, per-capita income,
  multidimensional poverty, faith, the largest tradition, health, electricity and land cover.
- **46 rivers**, from Natural Earth, drawn through the hexes they cross. There is **no lake** on the map: Natural
  Earth 1:50m holds no Indian lake at this scale — all 18 of the lakes in the map window are in Tibet and Ladakh —
  so the one hex classed as a lake is Nam Co, outside the border.
- **The neighbours** — Pakistan, China, Nepal, Bhutan, Bangladesh, Myanmar, Sri Lanka and the countries of the
  north-west — drawn as fogged foreign land, with the sea around the peninsula.
- **The app shell**: pan and zoom, a URL that remembers the view, share images, keyboard help, an art gallery at
  `/dev/art.html` and a trailer maker at `/dev/trailer.html`.

## What is not in it yet

Being plain about this matters more than a feature list, so:

- **Everything here is the 2011 census.** India has published one census and no newer one, so every population,
  worker and literacy figure on this map is the 2011 census's own count. There is no population **growth**
  anywhere: no publisher publishes a population series for a city, a district or a state, and the census's own
  2001–2011 decade has no published rate, so every growth figure is empty rather than zero.
- **No district GDP.** India publishes no district-level domestic product, so a district's gold is empty rather
  than an estimate, and no city's output is published either.
- **No Military advisor**, and there will not be one: there is no public Indian equivalent of the military
  installation file that advisor was built on, and shipping a hollow layer would misrepresent the data. The
  Almanac says so in as many words.
- **No metro layer.** The Census of India publishes no metropolitan-region table at all, so `metro` is false
  everywhere and a city's `mr` is null. A grouping invented to fill the slot would be worse than no grouping.
- **No sector mix for a state.** MoSPI publishes the state domestic product as one total, so the split by
  industry is not published and is left empty rather than estimated.
- **No improvements on the map.** The OpenStreetMap extract carries roads, railways, airports, ports and points of
  interest, but nothing draws them yet. **Plan 3** draws them.
- **No wonders, no resources, no trade routes, no disasters.** **Plan 3**.
- **Four lenses are not built** because no machine-readable file for them was found: the SDG score (NITI's index is
  published as page images with no text layer), unemployment (this build carries India's figure only, and a
  national figure is never spread over the map), disasters and broadband. **Four lenses were dropped** because
  India has no equivalent at the same granularity: degrees, veterans, amenities and income — the literacy, health,
  poverty and per-capita-income lenses replace them. The Almanac names each one and why.
- **The trailer maker is still the inherited US one.** `/dev/trailer.html` renders a storyboard written for the
  United States — New York, Seattle, San Jose, the US freight routes — and the files it reads (infrastructure.json,
  trade.json) arrive in **Plan 3**. Its title card says so rather than claiming to be an India trailer.
- **The inherited US source modules are still on disk.** The US federal ones are retired from the registry, so
  `pipeline fetch` does not download those tables, but the modules stay until **Plan 3** replaces the builders that
  read them and deletes them.
- **The Almanac's bibliography is computed, not listed.** `pipeline/build/catalog.py` walks the builders' `REQUIRES`
  graph back from the files in `web/data/` and cites a source only if it fed a file this build ships. So the Almanac
  lists exactly the 17 sources the map is built from, each with its vintage and the sha256 of every file it used.

## What is and is not real

- **The geography is real.** Every hex is a real place. Its relief is sampled from ETOPO1 at about 9 km, its land
  cover from ESA WorldCover 10 m for 2021, its state and district from published boundaries, its rivers and lakes
  from Natural Earth.
- **The demography is the census's own.** No figure on this map is an estimate of today. Where a publisher has not
  published something, the figure is null — never 0 — and the Almanac says which.
- **Boundaries are the ones published, in the vintage published.** The state layer is the generalised geoBoundaries
  ADM1 layer, whose publisher reports boundary year 2011 while carrying all 36 current units. The district layer is
  the 2011 census. Districts created since 2011 are reconciled by name against the Local Government Directory's
  current sub-districts, and the reconciliation is published: `districts.json` carries **today's 767 districts**,
  each with the 2011 population of the tehsils it now contains, and the crosswalk that maps every 2011 district to
  its successors.
- **Positions are schematic.** A hex is 25 km across and shows the place it covers, not a field of view: a district
  name on a hex means "this hex is mostly in that district".
- **Missing data stays missing.** It is null, never 0.

## Quick start

You need [uv](https://docs.astral.sh/uv/), which fetches a suitable Python for you (3.11+). Nothing else needs
installing.

```bash
uv run python -m pipeline serve        # http://127.0.0.1:8765
```

The built data (`web/data/`, about 2.7 MB) is included, so that is all it takes to run it. `web/` is a self-contained
static site that you can upload to any static host (Netlify, S3, GitHub Pages…).

To make a deploy package:

```bash
uv run python -m pipeline package      # → indiaciv.zip: one file to upload
```

`indiaciv.zip` unzips to an `indiaciv/` folder: `web/` without the dev pages, plus `indiaciv-source.zip`: this whole
project, minus downloads and caches, which the in-app help links to.

### Publishing

No domain has been chosen for this project yet, so every address in the app is the placeholder
`https://example.invalid/indiaciv`:

- the social-card and canonical URLs in `web/index.html` (`og:url`, `og:image`, `twitter:image`, `canonical`);
- `SITE_URL` in `web/js/app/share.js`, which is printed on the share images.

Change both to the real address before publishing, so that share cards and share images point at the India site
and nowhere else. The `indiaciv-source.zip` that the in-app help links to is written by the packaging command, so it
travels with the package. The trailer maker's end card is not on this list: that trailer is still the inherited US
one and carries the US map's own address.

To rebuild the data from the original publishers:

```bash
uv run python -m pipeline all          # download (cached) → process → build web/data/*.json → check
```

The first full run downloads about 9.4 GB into `data/raw/` (not included in the source zip) — 7.5 GB of it is the
ESA WorldCover tiles and 1.7 GB is the OpenStreetMap extract of India. Later runs reuse the cache.

> **The check gate is green.** `uv run python -m pipeline check` exits 0: every file this build ships is checked
> against `docs/DATA_CONTRACTS.md`, and the plan's cross-checks — the states' populations against 1.21 billion, the
> districts against the states, MoSPI's domestic product against the nation's figure (which is that same sum —
> MoSPI publishes no national total of its own), the cities against the Census's own urban table, the hex land
> against the district areas, the map's districts against today's, the lens values and the nulls that stand in for
> unknowns — run as lines of the report. On a fresh clone, which has no `data/interim/` cache, six of the eight run
> and the other two — the cities' urban total and the hex land area — report a note instead, because the interims
> they read are not there yet; the gate still exits 0.

## How it works

```
pipeline/
  core/       shared plumbing: cached downloads with a provenance manifest (fetch.py), the Source base class,
              projection (geo.py), hex grid (hexgrid.py), atomic JSON IO (store.py), a stdlib shapefile/DBF
              reader (shapefile.py)
  sources/    one module per data source: fetch() raw files, process() → data/interim/<id>.json
  build/      builders that put the sources onto the hex map → web/data/*.json
  check.py    validates web/data against docs/DATA_CONTRACTS.md and prints a data-quality report
tests/        unittest suite (standard library only)
web/
  js/         main.js (app shell), camera, hex grid (mirrors pipeline/core/hexgrid.py),
              render/ (map layers, banners, off-screen snapshots) and render/art/ (all the tile art),
              ui/ (panels, lenses, Almanac, minimap), app/ (app API, search, sharing, URL state),
              ext/ (extensions: City View, Advisors, map layers)
  data/       the generated JSON the browser loads
  dev/        the art gallery and the trailer maker
docs/         DATA_CONTRACTS.md: the shape of every web/data file, shared by pipeline and browser
```

The flow is always **source → interim → builder → web/data**:

- **Sources** know nothing about hexes or the UI. Each one turns a publisher's files into tidy JSON. Any `Source`
  subclass with a `SourceInfo` is discovered automatically.
- **Builders** put that data onto the shared 25 km hex grid (an Albers equal-area projection). They declare
  `REQUIRES` and `PRODUCES`, run in dependency order and are skipped when they are up to date. A builder may define
  `check(web_dir)` to add its own lines to the data-quality report; `pipeline/build/crosschecks.py` is the module
  that carries the plan's cross-checks, the ones that decide whether the numbers agree.
- **`catalog`** writes `sources.json` from the source registry and the download manifests (URL, sha256, size and
  date of every file), citing a source only if it fed a file this build ships. That is the Almanac's bibliography, so
  provenance stays accurate automatically.
- **`check`** is the gate: every line is PASS, NOTE, WARN or FAIL, and any FAIL exits 1.

The browser side has a small app API (`web/js/app/api.js`, documented in `docs/DATA_CONTRACTS.md`). The City View,
the Advisors and the map layers are all **extensions** built on it, and so can anything you add:
- `registerStaticLayer` draws into the cached map.
- `registerOverlay` draws per frame.
- `registerMode` and `ui.dock` give you a docked screen.
- `addMapToggle` adds a switch to the Map menu.
- `loadData` lazy-loads a data file.
- `setHighlight` links a view to the map.

### Commands

```bash
uv run python -m pipeline list                        # sources and builders (in build order)
uv run python -m pipeline fetch [source …]            # download raw files (cached; --force re-downloads)
uv run python -m pipeline process [source …]          # raw → data/interim/<source>.json
uv run python -m pipeline build [builder …]           # interim → web/data; up-to-date builders are skipped
uv run python -m pipeline build world --deps          # …also run the builders `world` depends on
uv run python -m pipeline build --force               # rebuild everything
uv run python -m pipeline check                       # validate web/data + data-quality report (exit 1 on FAIL)
uv run python -m pipeline all [--offline]             # fetch + process + build + check
uv run python -m pipeline serve [--port 8765]         # serve web/
uv run python -m pipeline package                     # indiaciv.zip: the site to upload, with the source inside
uv run python -m unittest discover -s tests           # tests
```

`--offline` never touches the network: it uses the newest complete cached release of each source.

### Adding a data source

1. Create `pipeline/sources/<name>.py` with a `Source` subclass. Give it a `SourceInfo` (title, publisher,
   license, description, what it's used for), a `fetch()` that calls `self.download(url, filename)`, and a
   `process()` that returns a dict.
2. Use it from a builder: extend an existing one or add a module to `pipeline/build/` with `REQUIRES`, `PRODUCES`
   and `build()`. A new lens is just another entry in `lenses.json`. Document any new file shape in
   `docs/DATA_CONTRACTS.md`.
3. Run `uv run python -m pipeline fetch <name> && uv run python -m pipeline process <name> && uv run python -m pipeline build --deps <builder> && uv run python -m pipeline check`.

## Data sources

All are public and none needs an API key. The Almanac (open it from the top bar) lists the exact files, URLs,
checksums, sizes and dates for every source the map is built from, and says what each one is used for.

These are the 17 the map itself is built from:

| Source | Publisher | Licence | Used for |
|---|---|---|---|
| India administrative boundaries, level 1 (36 states and union territories) | geoBoundaries (geoLab, William & Mary), from the DataMeet India community | CC BY 2.5 IN | State borders, hex ownership |
| District boundaries of India, 2011 census (640 districts) | Census of India, redistributed by the DataMeet India community (india-geodata) | Government work (Census of India), redistributed openly | District borders, district lookup |
| Local Government Directory 2024, sub-district boundaries | Ministry of Panchayati Raj, redistributed by the DataMeet India community | CC0 — a Government work | Today's districts, the crosswalk to 2011 |
| Primary Census Abstract, 2011 (640 districts) | Census of India | Government work | District population, workers, literacy, sex ratio |
| Primary Census Abstract, sub-district level, 2011 | Census of India | Government work | The tehsil populations the crosswalk reconstructs |
| Historical district tables through 2024 | DataMeet India community | CC BY 4.0 (DataMeet) | Which districts were created, split or renamed, and when |
| Urban agglomerations and Class-I towns, 2011 | Census of India | Government work | The cities on the map |
| Religious composition, table C-01, 2011 | Census of India | Government work | The faith lenses |
| State domestic product, 2022-23 | Ministry of Statistics and Programme Implementation (MoSPI) | Government work | State output, per-capita income, the gold yield |
| Periodic Labour Force Survey | Ministry of Statistics and Programme Implementation (MoSPI) | Government work | The unemployment rate, the NIC-2008 division shares |
| All India Survey on Higher Education | Ministry of Education / MHRD | Government work | The science yield (institutions) |
| National Multidimensional Poverty Index | NITI Aayog | Government work | The poverty lens (states only) |
| NFHS-5 | International Institute for Population Sciences (IIPS) | Government work | The health and electricity lenses |
| ETOPO1 global relief model | NOAA National Centers for Environmental Information (via ERDDAP) | Public domain (government work) | Relief: flat, hills, mountains, peaks; ocean depth |
| Natural Earth 1:50m (countries, lakes, rivers) | Natural Earth | Public domain | Neighbouring countries, lakes, rivers |
| OpenStreetMap vector extract of India (Geofabrik free shapefiles) | OpenStreetMap contributors, packaged by Geofabrik | ODbL 1.0 | Roads, rail, water, landuse, natural features, places, points of interest, transport features |
| ESA WorldCover 10 m global land cover (2021 v200) | European Space Agency and the WorldCover consortium | CC BY 4.0 | Land cover: forest, cropland, grassland, shrub, wetland, built-up |

Two notes on the OSM extract. It deliberately leaves out the minor street network (4.1 million residential, service
and path features) and the 10 million building footprints, because a country-scale map draws neither. And the land
cover on the map comes from ESA WorldCover, so the cropland you see is measured land cover, not what a crowd mapped
as farmland — the OSM landuse and natural polygons are only a fallback, for the cells WorldCover leaves unmapped.

### Reading the map honestly

The map is drawn to be fun, but what is on it is real, so it is worth knowing where the game metaphor stops:

- **The boundaries are the published ones.** A hex that shows a district name is mostly in that district. 588 of the
  640 districts own at least one hex; the other 52 own none — 48 because a neighbouring district wins the sample
  points inside them, and 4 (South West, Baghpat, Gautam Buddha Nagar and Puducherry) because a placement took the
  hex they had left — and the fourteen the grid cannot resolve at all are placed at the centre of their own outline.
- **The hex grid cannot measure a district.** The land the 7,777 hexes give the districts is compared with the
  Census's own 2011 areas **in total** — 3,143,440 km² against 3,187,430 km², −1.38 %, inside the plan's ±2 % — and
  that tolerance is on the national total, not on each district. Per district the median deviation is 6.0 %, and only
  113 of 626 districts agree within ±2 %: a 25 km hex is about 1,624 km² and the average Indian district is about
  4,990 km², so per-district resolution is geometrically impossible and no per-district area guarantee is implied.
- **The people are the census's own.** Every district's population is the Census of India's 2011 count, and the map's
  districts add up to the census's national total exactly. The map is cut on the 2011 boundaries, so **the map's 640
  districts** carry the same number in `population` and `population_2011` on purpose: no post-2011 census exists to
  differ from it. **Today's 767 districts** are a different thing: there `population` is the count reconstructed on
  today's boundaries and `population_2011` the census's published 2011 figure for the 2011 district the row came from,
  so the two differ for **277 of the 767 rows** — by design, and the crosswalk says which rule applies to each.
- **The terrain is sampled, not surveyed.** Each hex takes the mean and the spread of the ETOPO1 elevation samples
  inside it, so a hex is a summary of a real hillside, not a measurement of one point.
- **The land cover is a 2021 snapshot** of ESA WorldCover 10 m, downsampled to a 1 km class grid and sampled on a
  4 km lattice inside each hex. It says what was on the ground in 2021, not what is on it now.
- **Three states own no hex at all** — Chandigarh, Dadra and Nagar Haveli and Daman and Diu, and Lakshadweep are
  smaller than a 25 km hex. Delhi, Puducherry, Andaman & Nicobar, Goa and Sikkim own one to four. Zooming in is the
  only way to see those five.
- **Selections are rules, not opinions.** Every layer states the rule that produced it, inside the data file.
- **Every lens states its caveat.** The legend of each lens says what the measure does not cover.

### Credits and terms

The code is MIT-licensed (see [LICENSE](LICENSE)). That licence covers the code only, not the data:

- geoBoundaries ADM1 is CC BY 2.5 IN — credit geoBoundaries (geoLab, William & Mary);
- the district polygons are Census of India government work, redistributed openly by the DataMeet India community;
- the Local Government Directory is a Government work, redistributed by the same community under CC0;
- the OpenStreetMap extract is ODbL 1.0 — credit OpenStreetMap contributors;
- ESA WorldCover is CC BY 4.0 — credit ESA and the WorldCover consortium;
- Natural Earth and ETOPO1 are in the public domain;
- the census, MoSPI, the Ministry of Education, NITI Aayog and IIPS tables are Government works — credit the
  publisher of each.

Please keep the credits if you reuse the data.

The look is inspired by turn-based 4X strategy games, but every glyph, icon and texture here is original and drawn
in code. This project is not affiliated with or endorsed by any game publisher.

## Ideas

- Insets for the small states and the island territories, so the whole country is on the map at once.
- A district-level elections lens.
- Crop estimates from the agriculture ministry as agricultural resources.
- A district "Specialisation" lens from `city_sectors.json`.
- A time slider: yearly population and state domestic product history, once a publisher offers one.

Forks and experiments are welcome.
