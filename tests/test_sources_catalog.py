"""The Almanac's bibliography: only the sources this map is made of, each with its provenance.

web/data/sources.json is what the Almanac's Sources page shows the reader. Two things
must hold for it: every entry names a source that fed a file this build ships, and
every entry carries the vintage and the raw files that source was read from. A source
with no vintage says nothing about where the data came from, and the US sources
inherited from usaciv (ACS, BEA, DoD, NPS …) built nothing here, so none of them may
come back. The next source Plan 2 adds has to arrive with its provenance, so an entry
without one fails the build rather than shipping.

The rule itself is pinned on synthetic builders, so it does not depend on what happens
to be in web/data/; the pins on the shipped file are relaxed to supersets, so Plan 2
shipping cities.json (and an Indian census in the bibliography) does not break them.
"""

import contextlib
import importlib
import io
import json
import pkgutil
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pipeline.__main__ as cli
import pipeline.sources as sources
from pipeline.build import BUILDERS, catalog
from pipeline.build.catalog import cited_source_ids, resolve_citations
from pipeline.core.paths import WEB_DATA
from pipeline.core.source import Source
from pipeline.sources import ALL_SOURCES, BY_ID, RETIRED, SOURCES

# The sources that built the map of India: the state outlines, the district outlines,
# the coastline and the neighbours, the relief, the OSM land cover and the land cover
# raster. Pinned so that a source leaving the build is a deliberate change.
INDIA_SOURCES = {
    "aishe",
    "census_pca",
    "census_pca_sub",
    "census_religion",
    "census_ua",
    "district_changes",
    "etopo",
    "india_boundaries",
    "india_districts",
    "lgd_subdistricts",
    "mospi_gsdp",
    "natural_earth",
    "nfhs5",
    "niti_sdg",
    "osm_vector",
    "plfs",
    "worldcover",
}

# The publisher of each of them. NOAA NCEI is here because ETOPO1 is the global
# relief model, not a dataset of the United States.
INDIA_PUBLISHERS = {
    "aishe": "Ministry of Education, Government of India",
    "census_pca": "Census of India, Office of the Registrar General & Census Commissioner",
    "census_pca_sub": "Census of India, Office of the Registrar General & Census Commissioner",
    "census_religion": "Census of India, Office of the Registrar General & Census Commissioner",
    "census_ua": "Census of India, Office of the Registrar General & Census Commissioner",
    "district_changes": "DataMeet India community",
    "etopo": "NOAA National Centers for Environmental Information (via ERDDAP)",
    "india_boundaries": "geoBoundaries (geoLab, William & Mary), sourced from the DataMeet India community",
    "india_districts": "Census of India, via the DataMeet India community (india-geodata)",
    "lgd_subdistricts": "Ministry of Panchayati Raj, Local Government Directory, via the DataMeet India community",
    "mospi_gsdp": "Ministry of Statistics and Programme Implementation (MoSPI), National Accounts Division",
    "natural_earth": "Natural Earth",
    "nfhs5": "International Institute for Population Sciences (IIPS), Mumbai, for the Ministry of Health and Family Welfare",
    "niti_sdg": "NITI Aayog (National Institution for Transforming India), Government of India",
    "osm_vector": "OpenStreetMap contributors, packaged by Geofabrik",
    "plfs": "Ministry of Statistics & Programme Implementation (MoSPI), Government of India",
    "worldcover": "European Space Agency (ESA) and the WorldCover consortium",
}


def bibliography() -> list:
    return json.loads((WEB_DATA / "sources.json").read_text())


def fake_builder(requires, produces) -> SimpleNamespace:
    """A builder module: all the rule reads is its REQUIRES and its PRODUCES."""
    return SimpleNamespace(REQUIRES=list(requires), PRODUCES=list(produces))


def module_file(source_id: str) -> Path | None:
    """The file of the module in pipeline/sources/ that registers `source_id`."""
    for m in pkgutil.iter_modules(sources.__path__):
        mod = importlib.import_module(f"pipeline.sources.{m.name}")
        for obj in vars(mod).values():
            if (
                isinstance(obj, type)
                and issubclass(obj, Source)
                and obj.__module__ == mod.__name__
                and getattr(obj, "info", None) is not None
                and obj.info.id == source_id
            ):
                return Path(mod.__file__)
    return None


class RuleTest(unittest.TestCase):
    """The rule on synthetic builders: what it resolves, and what it reports."""

    def test_a_requirement_naming_a_source_cites_it(self):
        builders = {"world": fake_builder(["india_boundaries", "worldcover"], ["world.json"])}
        ids, unresolved = resolve_citations(builders, {"world.json"})
        self.assertEqual(ids, {"india_boundaries", "worldcover"})
        self.assertEqual(unresolved, [])

    def test_a_per_layer_interim_cites_the_source_it_is_named_after(self):
        # osm_vector_landuse and osm_vector_natural are two layers of one source, so
        # the extract is cited once.
        builders = {"world": fake_builder(["osm_vector_landuse", "osm_vector_natural"], ["world.json"])}
        ids, unresolved = resolve_citations(builders, {"world.json"})
        self.assertEqual(ids, {"osm_vector"})
        self.assertEqual(unresolved, [])

    def test_a_requirement_naming_a_builder_output_pulls_in_that_builder(self):
        builders = {
            "world": fake_builder(["india_boundaries"], ["_world", "world.json"]),
            "states": fake_builder(["_world"], ["states.json"]),
        }
        ids, unresolved = resolve_citations(builders, {"states.json"})
        self.assertEqual(ids, {"india_boundaries"})
        self.assertEqual(unresolved, [])

    def test_a_requirement_that_resolves_to_nothing_is_reported_not_dropped(self):
        # A source whose interim is neither its id nor id_layer: the rule cannot map
        # it, so it has to say so rather than leave the source out of the bibliography
        # without a word.
        builders = {"world": fake_builder(["india_boundaries", "gdp_table"], ["world.json"])}
        ids, unresolved = resolve_citations(builders, {"world.json"})
        self.assertEqual(ids, {"india_boundaries"})
        self.assertEqual(len(unresolved), 1)
        self.assertIn("gdp_table", unresolved[0])
        self.assertIn("world", unresolved[0])

    def test_a_retired_requirement_is_reported_as_retired(self):
        builders = {"cities": fake_builder(["acs_1yr"], ["cities.json"])}
        ids, unresolved = resolve_citations(builders, {"cities.json"})
        self.assertEqual(ids, set())
        self.assertEqual(len(unresolved), 1)
        self.assertIn("acs_1yr", unresolved[0])
        self.assertIn("retired", unresolved[0])

    def test_a_retired_source_is_not_absorbed_by_a_live_id_it_shares_a_prefix_with(self):
        # natural_earth_roads is a source of its own — the US 1:10m roads release —
        # not a layer of natural_earth. The prefix rule must not swallow it, or the
        # source that wrote the roads would be missing from the bibliography without
        # a word.
        builders = {"infrastructure": fake_builder(["natural_earth_roads", "natural_earth"], ["infrastructure.json"])}
        ids, unresolved = resolve_citations(builders, {"infrastructure.json"})
        self.assertEqual(ids, {"natural_earth"}, "the live source is cited on its own merits")
        self.assertEqual(len(unresolved), 1)
        self.assertIn("'natural_earth_roads'", unresolved[0])
        self.assertIn("retired", unresolved[0])

    def test_no_registered_source_id_is_absorbed_by_a_prefix_match(self):
        # Every registered id — live or retired — is a source in its own right, so no
        # retired one may ever be resolved as a layer of a live source that happens to
        # share its prefix.
        live = {s.id for s in SOURCES}
        for sid in sorted({s.id for s in ALL_SOURCES} - live):
            builders = {"x": fake_builder([sid], ["x.json"])}
            ids, unresolved = resolve_citations(builders, {"x.json"})
            self.assertEqual(ids, set(), f"{sid} is retired but was cited")
            self.assertEqual(len(unresolved), 1, f"{sid} is retired but was not reported")
            self.assertIn("retired", unresolved[0])

    def test_the_cited_sources_do_not_change_when_the_us_era_files_are_present(self):
        # Every legacy US-era output in web/data/ pulls in the still-US builders, whose
        # requirements are retired or missing. None of that may change what is cited.
        legacy = {"cities.json", "states.json", "nation.json", "lenses.json", "citizens.json",
                  "resources.json", "districts.json", "disasters.json", "military.json",
                  "trade.json", "wonders.json", "infrastructure.json", "city_sectors.json"}
        ids, _ = resolve_citations(BUILDERS, legacy)
        self.assertEqual(ids, INDIA_SOURCES)

    def test_a_builder_that_ships_nothing_is_not_walked(self):
        # The rule is about the files this build ships, so a builder that ships none
        # is not part of it — and its requirements are not reported as missing.
        builders = {"cities": fake_builder(["gdp_table"], ["cities.json"])}
        ids, unresolved = resolve_citations(builders, set())
        self.assertEqual(ids, set())
        self.assertEqual(unresolved, [])

    def test_the_build_prints_the_requirement_it_could_not_resolve(self):
        builders = {"world": fake_builder(["india_boundaries", "gdp_table"], ["world.json"])}
        buf = io.StringIO()
        with mock.patch.dict("pipeline.build.BUILDERS", builders, clear=True), \
                mock.patch.object(catalog, "shipped_files", return_value={"world.json"}), \
                mock.patch.object(catalog, "write_web"), \
                contextlib.redirect_stdout(buf):
            catalog.build()
        out = buf.getvalue()
        self.assertIn("gdp_table", out)
        self.assertIn("world", out)
        self.assertIn("not cited", out)


class BibliographyTest(unittest.TestCase):
    def test_every_entry_has_a_vintage(self):
        for s in bibliography():
            self.assertIsInstance(s.get("vintage"), str, s.get("id"))
            self.assertTrue(s["vintage"].strip(), f"{s.get('id')}: empty vintage")

    def test_every_entry_cites_its_files(self):
        for s in bibliography():
            self.assertTrue(s.get("files"), f"{s.get('id')}: no files cited")
            for f in s["files"]:
                for key in ("file", "url", "retrieved", "sha256", "bytes"):
                    self.assertIn(key, f, f"{s.get('id')}: a file entry lacks {key}")
                self.assertTrue(f["sha256"], f"{s.get('id')}: a file entry has no sha256")

    def test_no_us_source_is_cited(self):
        cited = {s["id"] for s in bibliography()}
        self.assertFalse(cited & RETIRED, f"US sources cited: {sorted(cited & RETIRED)}")

    def test_the_roads_source_of_the_us_release_is_not_cited(self):
        # Natural Earth 1:10m roads, filtered to sov_a3 == USA: no road features in the
        # India window, and nothing reads its interim. Plan 3 brings the roads from the
        # OSM extract instead, so the source is retired with the other US ones.
        self.assertNotIn("natural_earth_roads", {s["id"] for s in bibliography()})

    def test_the_bibliography_is_the_sources_behind_the_shipped_files(self):
        self.assertEqual({s["id"] for s in bibliography()}, cited_source_ids())

    def test_the_sources_that_built_the_map_are_cited(self):
        # A superset, not an equality: Plan 2 ships cities.json and adds India's
        # census to the bibliography, and this test must not break when it does.
        missing = INDIA_SOURCES - cited_source_ids()
        self.assertFalse(missing, f"not cited: {sorted(missing)}")

    def test_the_publishers_of_the_map_data_are_the_publishers_cited(self):
        cited = {s["id"]: s["publisher"] for s in bibliography()}
        for sid, publisher in INDIA_PUBLISHERS.items():
            self.assertEqual(cited.get(sid), publisher, f"{sid}: publisher")


class RegistryTest(unittest.TestCase):
    def test_the_registry_holds_the_sources_this_build_uses(self):
        self.assertEqual({s.id for s in SOURCES}, set(BY_ID))
        self.assertFalse(set(BY_ID) & RETIRED)

    def test_every_retired_source_has_a_module_on_disk(self):
        # Plan 2 replaces the builders that read them and deletes the modules; until
        # then the module is still there, so the source can be looked at and reused.
        for sid in sorted(RETIRED):
            path = module_file(sid)
            self.assertIsNotNone(path, f"{sid}: no module under pipeline/sources/ registers it")
            self.assertTrue(path.exists(), f"{sid}: {path} is gone")
            self.assertEqual(path.parent, Path(sources.__path__[0]), sid)


class FetchScopeTest(unittest.TestCase):
    def test_fetch_does_not_touch_the_us_sources(self):
        """`pipeline fetch` iterates the registry, so the registry is the proof."""
        called = []
        patches = []
        for sid, src in BY_ID.items():
            p = mock.patch.object(src, "fetch", side_effect=lambda force=False, sid=sid: called.append(sid))
            p.start()
            patches.append(p)
        self.addCleanup(lambda: [p.stop() for p in patches])
        with mock.patch("builtins.print"), mock.patch.object(cli.fetch, "OFFLINE", False):
            cli.cmd_fetch([])
        self.assertEqual(sorted(called), sorted(BY_ID))
        self.assertFalse(set(called) & RETIRED)

    def test_a_retired_source_cannot_be_fetched_by_name(self):
        with mock.patch("builtins.print"), self.assertRaises(SystemExit) as cm:
            cli.cmd_fetch(["acs_1yr"])
        self.assertIn("retired", str(cm.exception.code))


if __name__ == "__main__":
    unittest.main()
