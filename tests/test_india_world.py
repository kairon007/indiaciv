"""The India world: grid, ownership and cross-references."""

import json
import unittest
from pathlib import Path

from pipeline.core.paths import WEB_DATA


class TestIndiaWorld(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = WEB_DATA / "world.json"
        if not path.exists():
            raise unittest.SkipTest("world.json not built yet")
        cls.world = json.loads(path.read_text())

    def test_grid_is_the_expected_size(self):
        grid = self.world["grid"]
        self.assertEqual(grid["radius"], 25)
        self.assertGreater(grid["cols"], 60)
        self.assertGreater(grid["rows"], 80)

    def test_every_cell_is_owned_by_something(self):
        n = self.world["grid"]["cols"] * self.world["grid"]["rows"]
        for key in ("owner", "district", "elev", "water", "relief", "cover"):
            self.assertEqual(len(self.world[key]), n, key)

    def test_indian_cells_belong_to_a_state_and_a_district(self):
        owner = self.world["owner"]
        district = self.world["district"]
        indian = [i for i, o in enumerate(owner) if o >= 0]
        self.assertGreater(len(indian), 1500)
        for i in indian:
            self.assertGreaterEqual(district[i], 0, f"cell {i} has no district")
            self.assertLess(owner[i], len(self.world["states"]), f"cell {i} has no state")

    def test_states_and_districts_are_listed(self):
        self.assertEqual(len(self.world["states"]), 36)
        self.assertGreater(len(self.world["districts"]), 600)

    def test_pct_keys_are_present(self):
        self.assertEqual(
            sorted(self.world["pct"].keys()),
            sorted(["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"]),
        )


if __name__ == "__main__":
    unittest.main()
