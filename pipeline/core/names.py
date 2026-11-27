"""The name rules India's two publishers need to be compared with.

**Why this module exists.** The crosswalk builder and the Local Government
Directory source both need to answer the same two questions — *are these two
place names the same place?* and *do these two state names mean the same
state?* — and each used to carry its own copy of the answer. Two copies of a
rule drift apart, and the drift is invisible until a number is wrong. There is
one implementation of each rule here, and the callers import it.

**Place names.** The Census and the Local Government Directory write the same
tehsil in different ways: `Bharmour`/`Brahmaur`, `Khenawa`/`Khenewa`, a name
truncated at 40 characters, and the tags the Directory adds to a sub-district's
name (`Circle`, `ADC`, `HQ`, `(Pt)`). `normalise` drops the tags, so that a
name match is a match of the *place*, not of the way it is written;
`names_match` then allows one character of spelling drift, and `names_close`
is the stricter comparison that refuses a prefix (`Rajnagar` is not
`Rajnagar East`).

**State names.** The two publishers spell four states differently, and the
spellings are listed in `STATE_NAME_ALIASES` rather than guessed at: the
Directory writes `Jammu & Kashmir` where the DataMeet tables write
`Jammu and Kashmir`, and the Directory's one union territory of 2020 covers
the two states of 2011. `normalise_state` reduces a state name to its words,
and `same_state` compares two state names exactly — after the alias table has
been applied. A substring is never enough: `Daman and Diu` is not inside
`Dadra, Nagar Haveli, Daman & Diu` by accident, it is by name.
"""

from __future__ import annotations

import re

# The tags the Local Government Directory adds to a sub-district's name, and the
# words that carry no place. Dropping them makes a name match a match of the
# place, not of the way it is written.
NAME_NOISE = {
    "PT", "PART", "HQ", "CIRCLE", "ADC", "EAC", "SDO", "TEHSIL", "TAHSIL", "TALUK",
    "BLOCK", "MC", "M", "CORP", "CORPORATION", "WARD", "WARDS", "MUNICIPAL", "URBAN",
    "RURAL", "TOWN", "AREA", "NOT", "UNDER", "ANY", "SUB", "DISTRICT",
}


def normalise_words(text: str) -> str:
    """A name reduced to its words: upper case, punctuation to spaces."""
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", str(text).upper()).split())


def normalise(text: str) -> str:
    """A name reduced to the words that identify the place."""
    return " ".join(word for word in normalise_words(text).split() if word not in NAME_NOISE)


def names_match(left: str, right: str) -> bool:
    """True when two place names are the same name, allowing for spelling drift.

    One publisher writes `Bharmour` where the other writes `Brahmaur`, and the
    Census truncates long names at 40 characters. One character of difference is
    accepted; more is not.
    """
    if left == right:
        return True
    if not left or not right:
        return False
    if left.startswith(right) or right.startswith(left):
        return True
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) == len(right):
        return sum(1 for a, b in zip(left, right) if a != b) <= 1
    shorter, longer = (left, right) if len(left) < len(right) else (right, left)
    return any(longer[:i] + longer[i + 1:] == shorter for i in range(len(longer)))


def names_close(left: str, right: str) -> bool:
    """True when two place names differ by at most one character.

    Stricter than `names_match`: no prefix is accepted, so `Rajnagar` is not
    `Rajnagar East` and `Kalyanpur` is not `Kalyanpur Champara`.
    """
    if left == right:
        return True
    if not left or not right or abs(len(left) - len(right)) > 1:
        return False
    if len(left) == len(right):
        return sum(1 for a, b in zip(left, right) if a != b) <= 1
    shorter, longer = (left, right) if len(left) < len(right) else (right, left)
    return any(longer[:i] + longer[i + 1:] == shorter for i in range(len(longer)))


# The DataMeet tables' spelling of a state, and the Local Government
# Directory's spelling of the same state. Every difference between the two
# publishers is listed here; nothing is matched by substring.
STATE_NAME_ALIASES = {
    "JAMMU AND KASHMIR": "JAMMU KASHMIR",
    "ANDAMAN AND NICOBAR ISLANDS": "ANDAMAN NICOBAR",
    "DADRA AND NAGAR HAVELI": "DADRA NAGAR HAVELI DAMAN DIU",
    "DAMAN AND DIU": "DADRA NAGAR HAVELI DAMAN DIU",
}


def normalise_state(text: str) -> str:
    """A state name reduced to its words, with the publisher's spelling resolved."""
    words = normalise_words(text)
    return STATE_NAME_ALIASES.get(words, words)


def same_state(left: str, right: str) -> bool:
    """True when two state names mean the same state.

    The comparison is exact, after the alias table has resolved the two
    publishers' different spellings. A substring is never a match: two states
    can be spelled so that one is inside the other without being the same
    state.
    """
    return normalise_state(left) == normalise_state(right)
