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
        # rho0 is strictly monotonic in lat0 for fixed parallels, so it pins the latitude
        # of origin: 23.5N gives 14471.055, while the old US 37.5N would give 12897.587.
        self.assertAlmostEqual(a.rho0, 14471.054988499, places=6)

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

    def test_india_extents_in_map_km(self):
        a = Albers()
        west = a(68.1, 23.0)[0]
        east = a(97.4, 23.0)[0]
        south = a(82.0, 8.1)[1]
        north = a(82.0, 37.1)[1]
        self.assertGreater(east - west, 2600)
        self.assertGreater(north - south, 2800)


if __name__ == "__main__":
    unittest.main()
