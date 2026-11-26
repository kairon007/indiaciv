"""The Almanac's bibliography: only the sources this map is made of, each with its provenance.

web/data/sources.json is what the Almanac's Sources page shows the reader. Two things
must hold for it: every entry names a source that fed a file this build ships, and
every entry carries the vintage and the raw files that source was read from. A source
with no vintage says nothing about where the data came from, and the US sources
inherited from usaciv (ACS, BEA, DoD, NPS …) built nothing here, so none of them may
come back. The next source Plan 2 adds has to arrive with its provenance, so an entry
without one fails the build rather than shipping.
"""

import json
import unittest
from unittest import mock

import pipeline.__main__ as cli
from pipeline.build.catalog import cited_source_ids
from pipeline.core.paths import WEB_DATA
from pipeline.sources import ALL_SOURCES, BY_ID, RETIRED, SOURCES

# The sources that built the map of India: the state outlines, the district outlines,
# the coastline and the neighbours, the relief, the OSM land cover and the land cover
# raster. Pinned so that a source leaving the build (or a US one entering it) is a
# deliberate change.
INDIA_SOURCES = {
    "etopo",
    "india_boundaries",
    "india_districts",
    "natural_earth",
    "osm_vector",
    "worldcover",
}


def bibliography() -> list:
    return json.loads((WEB_DATA / "sources.json").read_text())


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
        for s in bibliography():
            self.assertNotIn("U.S.", s["publisher"], f"{s['id']}: a US publisher is cited")

    def test_the_roads_source_of_the_us_release_is_not_cited(self):
        # Natural Earth 1:10m roads, filtered to sov_a3 == USA: no road features in the
        # India window, and nothing reads its interim. Plan 3 brings the roads from the
        # OSM extract instead.
        self.assertNotIn("natural_earth_roads", {s["id"] for s in bibliography()})

    def test_the_bibliography_is_the_sources_behind_the_shipped_files(self):
        self.assertEqual({s["id"] for s in bibliography()}, cited_source_ids())

    def test_the_cited_sources_are_the_ones_that_built_the_map(self):
        self.assertEqual(cited_source_ids(), INDIA_SOURCES)


class RegistryTest(unittest.TestCase):
    def test_the_registry_holds_the_sources_this_build_uses(self):
        self.assertEqual({s.id for s in SOURCES}, set(BY_ID))
        self.assertFalse(set(BY_ID) & RETIRED)

    def test_the_retired_sources_are_still_on_disk(self):
        # Plan 2 replaces the builders that read them and deletes the modules; until
        # then they are discovered, so the registry can show what was set aside.
        self.assertEqual({s.id for s in ALL_SOURCES}, {s.id for s in SOURCES} | RETIRED)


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
