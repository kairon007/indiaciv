"""The state codes: the map's abbr is the ISO 3166-2:IN code, the publisher's shapeISO is not.

The panel and the URL both use the abbr and label it ISO 3166-2:IN, so that claim is worth
backing. The ABBR table must hold the current ISO subdivision codes for all 36 units; when ISO
changes one, this test fails and the table is updated on purpose.
"""

import json
import unittest

from pipeline.core.paths import WEB_DATA
from pipeline.sources.india_boundaries import ABBR

# The current ISO 3166-2:IN subdivision codes (the Indian list as last changed on 23 November
# 2023, when IN-UT became IN-UK; IN-DN and IN-DD were replaced by IN-DH on 11 November 2020).
ISO_3166_2_IN = {
    "Andaman & Nicobar": "AN",
    "Andhra Pradesh": "AP",
    "Arunachal Pradesh": "AR",
    "Assam": "AS",
    "Bihar": "BR",
    "Chandigarh": "CH",
    "Chhattisgarh": "CG",
    "Dadra and Nagar Haveli and Daman and Diu": "DH",
    "Delhi": "DL",
    "Goa": "GA",
    "Gujarat": "GJ",
    "Haryana": "HR",
    "Himachal Pradesh": "HP",
    "Jammu & Kashmir": "JK",
    "Jharkhand": "JH",
    "Karnataka": "KA",
    "Kerala": "KL",
    "Ladakh": "LA",
    "Lakshadweep": "LD",
    "Madhya Pradesh": "MP",
    "Maharashtra": "MH",
    "Manipur": "MN",
    "Meghalaya": "ML",
    "Mizoram": "MZ",
    "Nagaland": "NL",
    "Odisha": "OD",
    "Puducherry": "PY",
    "Punjab": "PB",
    "Rajasthan": "RJ",
    "Sikkim": "SK",
    "Tamil Nadu": "TN",
    "Telangana": "TS",
    "Tripura": "TR",
    "Uttar Pradesh": "UP",
    "Uttarakhand": "UK",
    "West Bengal": "WB",
}

# The publisher's own shapeISO, which is a different scheme from ISO 3166-2:IN. These are the
# units where the two differ; if the publisher renames one, update this and the source docstring
# together. The panel never shows this code under an ISO label.
PUBLISHER_CODES = {
    "Mizoram": "IN-MA",
    "Telangana": "IN-TG",
    "Dadra and Nagar Haveli and Daman and Diu": "IN-DD",
}


def _built_states():
    path = WEB_DATA / "world.json"
    if not path.exists():
        raise unittest.SkipTest("world.json not built yet")
    world = json.loads(path.read_text())
    return {s["name"]: s for s in world["states"]}


class TestIndiaStateCodes(unittest.TestCase):
    def test_abbr_table_covers_all_36_units(self):
        self.assertEqual(len(ABBR), 36)
        self.assertEqual(len(set(ABBR.values())), 36, "a code is used twice")
        for name, code in ABBR.items():
            self.assertRegex(code, r"^[A-Z]{2}$", name)

    def test_abbr_values_are_the_iso_3166_2_in_codes(self):
        self.assertEqual(ABBR, ISO_3166_2_IN)

    def test_world_states_carry_the_iso_abbr(self):
        states = _built_states()
        self.assertEqual(len(states), 36)
        for name, code in ABBR.items():
            self.assertIn(name, states)
            self.assertEqual(states[name]["abbr"], code, name)

    def test_the_publisher_code_is_a_different_scheme(self):
        states = _built_states()
        for name, publisher_code in PUBLISHER_CODES.items():
            self.assertEqual(states[name]["code"], publisher_code, name)
            # The two schemes must not be interchangeable: the panel labels the abbr as the ISO code.
            self.assertNotEqual(states[name]["code"], "IN-" + ABBR[name], name)
