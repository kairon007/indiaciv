"""The extensions speak about India.

`web/js/ext/` holds the City View and the advisors. Plan 1 left them carrying the United States' copy and its
data shape; Plan 2's data is Indian, so they must speak about India: no US token may survive, money is in
rupees, and the Military advisor is gone rather than relabelled.
"""

import re
import unittest

from pipeline.core.paths import WEB

EXT = WEB / "js" / "ext"

# The tokens that would betray a US build: the country, its statistical agencies and its geography.
FORBIDDEN = [
    r"U\.S\.",
    r"United States",
    r"\bBEA\b",
    r"\bACS\b",
    r"\bCBSA\b",
    r"Interstate",
    r"\bcount(?:y|ies)\b",
]


def sources():
    """Every JavaScript file of the extensions, with its path relative to the web root."""
    for path in sorted(EXT.rglob("*.js")):
        yield path, path.read_text(encoding="utf-8")


def hits(pattern, text, flags=0):
    """(line, matched text) for every match of pattern in text."""
    return [(text[: m.start()].count("\n") + 1, m.group(0)) for m in re.finditer(pattern, text, flags)]


class IndiaCopyTest(unittest.TestCase):
    def test_no_us_token_survives(self):
        found = []
        for path, text in sources():
            for pattern in FORBIDDEN:
                for line, matched in hits(pattern, text, re.IGNORECASE):
                    found.append(f"{path.relative_to(WEB)}:{line}: {matched!r}")
        self.assertEqual(found, [], "US tokens in the extensions:\n" + "\n".join(found))

    def test_no_dollar_sign_is_a_currency(self):
        # The shapes a money dollar takes in this code base: a lone "$" in a string, or a "$" in front of an
        # interpolation ("$${…}"). The $ a regular expression uses as its end-of-string anchor, and the $1 of a
        # replacement's backreference, are not money and are left alone.
        found = []
        for path, text in sources():
            for pattern in (r'"\$"', r"'\$'", r"\$\$\{"):
                for line, matched in hits(pattern, text):
                    found.append(f"{path.relative_to(WEB)}:{line}: {matched!r}")
        self.assertEqual(found, [], "a dollar sign in the extensions:\n" + "\n".join(found))

    def test_money_is_in_rupees(self):
        text = "\n".join(t for _, t in sources())
        self.assertIn("₹", text, "the extensions show no rupee")

    def test_the_census_is_named_as_2011(self):
        """Wherever the City View names the census, it says 2011."""
        screen = (EXT / "cityView" / "screen.js").read_text(encoding="utf-8")
        self.assertIn("Census of India 2011", screen)
        self.assertNotIn("Census population estimates", screen)


class MilitaryIsGoneTest(unittest.TestCase):
    def test_the_advisor_file_is_deleted(self):
        self.assertFalse((EXT / "advisors" / "views" / "military.js").exists())

    def test_no_advisor_and_no_layer_is_registered(self):
        text = "\n".join(t for _, t in sources())
        self.assertNotRegex(text, r'\{\s*id:\s*"military"')
        self.assertNotIn('id: "forts"', text)
        self.assertNotIn('id: "restricted"', text)
        self.assertNotIn("on.military", text)
        self.assertNotIn("military.json", text)


if __name__ == "__main__":
    unittest.main()
