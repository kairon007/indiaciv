"""The road-class contract: the ids infrastructure.py publishes and the step costs trade.py prices.

The two live in two files, and a lookup that falls back silently prices a national highway as a state
highway: the freight paths then follow the wrong roads and nobody can see it. These assertions pin the
two sides together, so renaming one of them without the other fails here instead of in the data.

The id is the machine key the data contract publishes and the price table is keyed by, so the two are
the same string; the Indian framing ("National highway") is the class *name*, which is what the UI shows.
"""

import json
import re
import unittest
from pathlib import Path

from pipeline.build import infrastructure, trade

DOC = Path(__file__).resolve().parents[1] / "docs" / "DATA_CONTRACTS.md"
NON_ROAD_STEPS = {"rail", "land", "water"}  # the step costs that are not road classes


class RoadClassContractTest(unittest.TestCase):
    def ids(self) -> list[str]:
        return [c["id"] for c in infrastructure.ROAD_CLASSES]

    def test_every_published_road_class_has_a_step_cost(self):
        for cid in self.ids():
            self.assertIn(cid, trade.STEP_COST, f"road class {cid!r} has no step cost")

    def test_the_step_cost_keys_are_exactly_the_published_ids(self):
        self.assertEqual(set(self.ids()), set(trade.STEP_COST) - NON_ROAD_STEPS)

    def test_each_class_prices_by_its_own_id(self):
        classes = self.ids()
        infra = {"road_classes": infrastructure.ROAD_CLASSES, "rail": [],
                 "roads": [[0, 1, 0, None], [2, 3, 1, None]]}
        cost = trade.road_graph(infra)
        self.assertEqual(cost[(0, 1)], trade.STEP_COST[classes[0]])
        self.assertEqual(cost[(2, 3)], trade.STEP_COST[classes[1]])
        self.assertNotEqual(cost[(0, 1)], cost[(2, 3)], "both classes priced alike: the lookup fell back")

    def test_an_unpublished_class_id_stops_the_build(self):
        infra = {"road_classes": [{"id": "national"}, {"id": "major"}], "rail": [], "roads": [[0, 1, 0, None]]}
        with self.assertRaises(KeyError):
            trade.road_graph(infra)

    def test_a_class_index_outside_the_published_list_stops_the_build(self):
        classes = self.ids()
        with self.assertRaises(ValueError):
            trade.road_cost(classes, len(classes))

    def test_the_contract_document_shows_the_published_road_classes(self):
        text = DOC.read_text()
        m = re.search(r'"road_classes":\s*(\[.*?\])', text)
        self.assertIsNotNone(m, "DATA_CONTRACTS.md no longer documents road_classes")
        self.assertEqual(json.loads(m.group(1)), infrastructure.ROAD_CLASSES)


if __name__ == "__main__":
    unittest.main()
