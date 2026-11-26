# indiaciv: India as a strategy game, built from real data

**Not published yet.** No domain has been chosen for this project, so every address in the app is the placeholder
`https://example.invalid/indiaciv`. Change both of them before you put the site on the internet — see
[Publishing](#publishing).

A visualizer (not a game) that draws the **real** India like a turn-based strategy map. Hex terrain comes from
elevation and land-cover data, the country is cut into its 36 states and union territories and its 640 Census-2011
districts, and the rivers and lakes sit where they actually run.

It is a static site: plain ES modules and Canvas 2D, with no framework, no npm and no build step. The data is built
by a small Python pipeline that uses only the standard library plus one dependency (`rasterio`, for reading the ESA
WorldCover raster tiles), from public downloads that need no API keys.

## What is in the map today

This is **Plan 1 of three**. It is the land, the terrain, the borders and the water — nothing else yet.

- **The grid.** 7,777 hexes of 25 km across, in a 77 × 101 grid, projected with an India Albers equal-area
  projection. 2,026 of them are Indian land, 2,902 are sea and 2,849 are the neighbours' land.
- **Painted hex terrain.** Relief comes from ETOPO1 (flat, hills, mountains, peaks) and the land cover from ESA
  WorldCover 10 m for 2021. Over the land hexes: cropland 46%, forest 27%, grassland 12%, shrub 5%, built-up 2%,
  wetland 0.4%, barren 7% and ice 1% — the Thar desert and the Ladakh glaciers (165 of the 2,026 land hexes are
  barren or ice). The shares are of the land-cover samples in each hex, so they do not add up to exactly 100%.
- **36 states and union territories**, coloured and named on the map. Every land hex belongs to one of them, except the
  three that are smaller than a 25 km hex — Chandigarh, Dadra and Nagar Haveli and Daman and Diu, and Lakshadweep —
  which own no hex at all and so are neither coloured nor named. Five more own only one to four hexes each.
- **640 Census-2011 districts**, with their codes and names; hover a hex to read them. Every land hex knows its
  district. 578 districts own at least one hex; the other 62 own none, because a neighbouring district wins the
  sample points inside them: a hex takes the district that holds most of its seven sample points, so a small
  district loses every hex it touches to the neighbour around it. Fourteen are hit by no sample point at all:
  thirteen are assigned to their state by the centre of their outline, and one — Lakshadweep — sits out in the
  sea, and the map cannot place it at all.
- **46 rivers**, from Natural Earth, drawn through the hexes they cross. There is **no lake** on the map: Natural
  Earth 1:50m holds no Indian lake at this scale — all 18 of the lakes in the map window are in Tibet and Ladakh —
  so the one hex classed as a lake is Nam Co, outside the border.
- **The neighbours** — Pakistan, China, Nepal, Bhutan, Bangladesh, Myanmar, Sri Lanka and the countries of the
  north-west — drawn as fogged foreign land, with the sea around the peninsula.
- **The app shell**: pan and zoom, a URL that remembers the view, share images, keyboard help, an art gallery at
  `/dev/art.html` and a trailer maker at `/dev/trailer.html`.

## What is not in it yet

Being plain about this matters more than a feature list, so:

- **No economy, no people.** No cities, no yields, no top-bar figures, no lenses, no City View, no advisors. The
  demographic and economic data arrives in **Plan 2** — the Census of India, the NSS household surveys, state
  domestic product and the rest. Until then the national panel at the top is empty and the search box finds
  nothing, because there is nothing to show.
- **No improvements on the map.** The OpenStreetMap extract carries roads, railways, airports, ports and points of
  interest, but nothing draws them yet. **Plan 3** draws them.
- **No wonders.** **Plan 3**.
- **No Military advisor**, and there will not be one: there is no public Indian equivalent of the military
  installation file that advisor was built on, and shipping a hollow layer would misrepresent the data.
- **The trailer maker is still the inherited US one.** `/dev/trailer.html` renders a storyboard written for the
  United States — New York, Seattle, San Jose, the US freight routes — and the files it reads (cities.json,
  lenses.json, infrastructure.json, trade.json) arrive in **Plan 2** and **Plan 3**. Its title card says so
  rather than claiming to be an India trailer.
- **The inherited US source modules are still on disk.** The US federal ones are retired from the registry, so
  `pipeline fetch` does not download those tables, but the modules stay until **Plan 2** replaces the builders that
  read them and deletes them. The Natural Earth 1:10m roads and rail (`natural_earth_roads`) is the last one — two
  files of about 45 MB each, whose filter selects US features only, so it yields no road features in this window and
  is not in the Almanac.
- **The Almanac's bibliography is computed, not listed.** `pipeline/build/catalog.py` walks the builders' `REQUIRES`
  graph back from the files in `web/data/` and cites a source only if it fed a file this build ships. So the Almanac
  lists exactly the six sources the map is built from, each with its vintage and the sha256 of every file it used.

## What is and is not real

- **The geography is real.** Every hex is a real place. Its relief is sampled from ETOPO1 at about 9 km, its land
  cover from ESA WorldCover 10 m for 2021, its state and district from published boundaries, its rivers and lakes
  from Natural Earth.
- **The demography is not here yet.** This build has no people in it at all: no population, no jobs, no GDP, no
  incomes, no yields, no lenses. That is Plan 2, and until it lands nothing on the map is a statistic.
- **Boundaries are the ones published, in the vintage published.** The state layer is the generalised geoBoundaries
  ADM1 layer, whose publisher reports boundary year 2011 while carrying all 36 current units. The district layer is
  the 2011 census. Districts created since 2011 are reconciled geometrically, not redrawn: each hex takes the
  majority district of the sample points inside it, and a district hit by no sample point at all falls back to the
  state that holds the centre of its outline. The published crosswalk that will reconcile them by name is
  **Plan 2**'s work.
- **Positions are schematic.** A hex is 25 km across and shows the place it covers, not a field of view: a district
  name on a hex means "this hex is mostly in that district", and a hex averages 1,624 km².
- **Missing data stays missing.** It is null, never 0.

## Quick start

You need [uv](https://docs.astral.sh/uv/), which fetches a suitable Python for you (3.11+). Nothing else needs
installing.

```bash
uv run python -m pipeline serve        # http://127.0.0.1:8765
```

The built data (`web/data/`, about 420 KB) is included, so that is all it takes to run it. `web/` is a self-contained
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

> **The check gate fails on purpose today.** `uv run python -m pipeline check` exits 1 with exactly four FAILs:
> `cities.json`, `states.json`, `nation.json` and `lenses.json` are missing, because Plan 2 builds them. That is the
> gate working, not a broken build.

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
  `check(web_dir)` to add its own lines to the data-quality report.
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

These are the six the map itself is built from:

| Source | Publisher | Licence | Used for |
|---|---|---|---|
| India administrative boundaries, level 1 (36 states and union territories) | geoBoundaries (geoLab, William & Mary), from the DataMeet India community | CC BY 2.5 IN | State borders, hex ownership |
| District boundaries of India, 2011 census (640 districts) | Census of India, redistributed by the DataMeet India community (india-geodata) | Government work (Census of India), redistributed openly | District borders, district lookup |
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

- **The boundaries are the published ones.** A hex that shows a district name is mostly in that district. 578 of the
  640 districts own at least one hex; the other 62 own none, because a neighbouring district wins the sample points
  inside them — thirteen of them are hit by no sample point at all and are placed by the centre of their outline.
- **The terrain is sampled, not surveyed.** Each hex takes the mean and the spread of the ETOPO1 elevation samples
  inside it, so a hex is a summary of a real hillside, not a measurement of one point.
- **The land cover is a 2021 snapshot** of ESA WorldCover 10 m, downsampled to a 1 km class grid and sampled on a
  4 km lattice inside each hex. It says what was on the ground in 2021, not what is on it now.
- **Three states own no hex at all** — Chandigarh, Dadra and Nagar Haveli and Daman and Diu, and Lakshadweep are
  smaller than a 25 km hex. Delhi, Puducherry, Andaman & Nicobar, Goa and Sikkim own one to four. Zooming in is the
  only way to see those five.
- **Selections are rules, not opinions.** Every layer states the rule that produced it, inside the data file.
- **Every lens states its caveat.** The lenses arrive in Plan 2, and the rule applies to them.

### Credits and terms

The code is MIT-licensed (see [LICENSE](LICENSE)). That licence covers the code only, not the data:

- geoBoundaries ADM1 is CC BY 2.5 IN — credit geoBoundaries (geoLab, William & Mary);
- the district polygons are Census of India government work, redistributed openly by the DataMeet India community;
- the OpenStreetMap extract is ODbL 1.0 — credit OpenStreetMap contributors;
- ESA WorldCover is CC BY 4.0 — credit ESA and the WorldCover consortium;
- Natural Earth and ETOPO1 are in the public domain.

Please keep the credits if you reuse the data.

The look is inspired by turn-based 4X strategy games, but every glyph, icon and texture here is original and drawn
in code. This project is not affiliated with or endorsed by any game publisher.

## Ideas

- Insets for the small states and the island territories, so the whole country is on the map at once.
- A district-level elections lens.
- Crop estimates from the agriculture ministry as agricultural resources.
- A district "Specialisation" lens from `city_sectors.json`.
- A time slider: yearly population and state domestic product history, once Plan 2 has them.

Forks and experiments are welcome.
