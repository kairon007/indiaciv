"""India's current districts, reconciled to the Census 2011 map.

**What this file publishes.** `world.json` stays cut on the Census 2011 district
polygons — 640 districts, the geometry the hex map is built from. The *game's*
districts are today's: 767 of them. This builder publishes today's districts in
`districts.json`, each with its 2011 population reconstructed from the tehsils
it contains, and it publishes the crosswalk that ties the two together in both
directions (`data/interim/district_crosswalk.json`, mirrored in the `crosswalk`
key of `districts.json`).

**The join is by code, never by name.** Three codes meet here:

| code | meaning |
|---|---|
| `censuscode` | the Census 2011 *national* district code (`001`–`640`), the key of the PCA tables |
| the map code | the four-digit code of the map's district polygon (`0101` = state `01`, first district) |
| the LGD code | the Local Government Directory's own district code: the 2011 national code for a district that continues a 2011 district, and a fresh `701`–`825`, `991` or `992` for one created after 2011 |

The Local Government Directory's 2024 sub-district layer (CC0, redistributed by
DataMeet — see `pipeline/sources/lgd_subdistricts.py`) says which tehsils
today's districts are made of, and carries the 2011 sub-district code
(`sdtcode11`) on each of them. The Census's own basic-population-figures
workbook (`census_pca_sub`) publishes the 2011 population of every one of those
5,988 tehsils. Joining the two on the sub-district code is what makes the
populations reconstructible.

**Two state-code numberings, and which one is used.** The LGD uses the Census's
*post-reorganisation* state codes: 36 Telangana, 37 Andhra Pradesh, 38 Ladakh,
39 Dadra & Nagar Haveli and Daman & Diu; 28 (Andhra Pradesh undivided) and the
old Jammu & Kashmir are gone as separate units. The 2011 tables use the old
numbering: 28 Andhra Pradesh undivided, 01 Jammu & Kashmir undivided, 25 and 26
the two former Dadra & Nagar Haveli and Daman & Diu. **This file publishes the
post-reorganisation numbering** — `state_code` is the LGD's own state code — and
joins on the *national* district and sub-district codes, which are the same in
both numberings. The map's own states are ISO 3166-2:IN codes (`IN-TS`, `IN-LA`),
not numbers, so nothing else in the project depends on the choice.

**How a current district's 2011 population is reconstructed.** A 2011 tehsil is
attributed to today's districts like this, in order:

1. **By code.** A current mandal that carries a 2011 sub-district code claims
   that tehsil — but only if the code belongs to the mandal's **own state**. A
   code that points at another state's tehsil is a publisher's slip, not a
   join: it is rejected, printed with both states, and the mandal is treated as
   carrying no code at all. Fourteen of the LGD's codes are demonstrably off by
   one (the sub-districts of Kamrup, plus `Rangia Pt` and `Nari ADC`); where
   the mandal's *name* identifies exactly one tehsil of the same district, the
   name wins and the correction is printed.
2. **By name.** A 2011 tehsil no current mandal claims is matched to a current
   mandal of the same name **in the same state**, allowing for the publishers'
   spelling drift (`Bharmour`/`Brahmaur`) and for the tags the LGD adds
   (`Circle`, `ADC`, `HQ`, `(Pt)`).
3. **By the district that kept the code.** A 2011 tehsil merged into a larger
   current mandal has no name left to match. It belongs to the current district
   that continues its 2011 district — the district that inherited the 2011
   district's published population says so in its crosswalk rule.
4. **Unplaced is reported, never guessed.** A tehsil that none of those rules
   can place is printed loudly with its people, and listed in the published
   crosswalk.

A 2011 tehsil that today's districts *share* (the Census published the `(Pt)`
parts of a shared tehsil as separate rows, one per 2011 district) is split
between the current districts holding it — by the Census's own parts where they
can be matched, otherwise in proportion to their mapped area. The split is
printed, and the **per-district shares** are published, so that a reader can
see how much of a district's population is the Census's own figure and how much
is an apportionment.

**The per-state check.** The national total is not the only total that has to
hold. The Census workbook publishes a 2011 total for each of its 35 states and
union territories, and today's districts of a state must add up to the 2011
total of the state they came from — undivided Andhra Pradesh for Telangana and
Andhra Pradesh together, undivided Jammu & Kashmir for Jammu & Kashmir and
Ladakh together, and the two states of Dadra & Nagar Haveli and Daman & Diu
for their union territory. The build checks this against the workbook's own
state rows and **fails** if a state does not add up, which is how a tehsil that
crossed a state boundary would be caught.

`null` never means `0`: a current district whose 2011 population cannot be
assembled is published as `null`. Every figure here is a **2011 census** figure
for today's geography; India has no census after 2011, so no district has a
population of its own beyond this reconstruction.

**Area** comes from the Census 2011 district boundary polygons (`india_districts`),
computed with a spherical polygon-area formula in the standard library — it is
not a District Census Handbook figure. Where a 2011 district was split, its
polygon's area is apportioned between today's districts in proportion to their
mapped area, so the areas of today's districts still add up to the areas of the
640 polygons the map is cut from. `land_km2` repeats `area_km2`; the inherited
table contract asks for the same number twice.
"""

from __future__ import annotations

from collections import defaultdict

from ..core.geo import spherical_area_km2
from ..core.names import names_close, names_match, normalise, normalise_words, same_state
from ..core.store import load_interim, save_interim, write_web
from ..sources.india_boundaries import ABBR

REQUIRES = ["india_districts", "census_pca", "census_pca_sub", "district_changes", "lgd_subdistricts"]
PRODUCES = ["_districts", "districts.json"]
VINTAGE = "2011 census; current district geography through 2024"
CROSSWALK_TOLERANCE = 0  # every source figure is an integer Census count, so no rounding is justified
NATIONAL_TOLERANCE = 0.001  # the plan's own national check: ±0.1%
NATIONAL_POPULATION = 1210854977  # the Census 2011 national total, from the workbook's own India row

# The states reorganised after 2011 number their districts from scratch, so that
# no current code can ever be read as a different district's 2011 map code.
REORGANISED_STATES = ("36", "37", "38", "39")

# The Local Government Directory numbers the states after the 2011
# reorganisation; the Census workbook numbers them before it. These four are the
# only ones that differ, and they say which 2011 states a state's districts may
# hold tehsils from — and, at the end of the build, which 2011 state totals
# today's districts of each state must add up to.
LGD_STATE_TO_2011 = {
    "36": ("28",),      # Telangana was part of undivided Andhra Pradesh
    "37": ("28",),      # Andhra Pradesh was part of undivided Andhra Pradesh
    "38": ("01",),      # Ladakh was part of undivided Jammu & Kashmir
    "39": ("25", "26"),  # Dadra & Nagar Haveli and Daman & Diu were two states
}

# The only state name the map's own table spells differently. (The alias table
# that reconciles the two *publishers* is in `pipeline/core/names.py`.)
STATE_ABBR_ALIASES = {"DADRA NAGAR HAVELI DAMAN DIU": "Dadra and Nagar Haveli and Daman and Diu"}


def _states_of(lgd_state: str) -> tuple[str, ...]:
    """The 2011 state codes today's districts of an LGD state may hold tehsils from."""
    return LGD_STATE_TO_2011.get(lgd_state, (lgd_state,))


def _field(key, label, fmt, unit, source, description):
    return {"key": key, "label": label, "format": fmt, "unit": unit, "higher_is": "neutral",
            "source": source, "description": description}


def fields() -> list[dict]:
    area_note = ("Computed from the Census 2011 district boundary polygons; not a District Census "
                 "Handbook figure. Where a 2011 district was split, its polygon's area is "
                 "apportioned between today's districts by their mapped area.")
    return [
        _field("district_code", "District code", "text", None, "lgd_subdistricts",
               "Four-digit code of the current district: its 2011 Census map code when it continues a "
               "2011 district, otherwise the next free number in its current state's namespace "
               "(36 Telangana, 37 Andhra Pradesh, 38 Ladakh, 39 Dadra & Nagar Haveli and Daman & Diu)."),
        _field("name", "District", "text", None, "lgd_subdistricts", "Today's district name."),
        _field("state", "State / UT", "text", None, "india_boundaries", "ISO 3166-2:IN subdivision abbreviation."),
        _field("state_code", "Census state code", "text", None, "lgd_subdistricts",
               "Two-digit Census state code in the post-reorganisation numbering (36 Telangana, "
               "37 Andhra Pradesh, 38 Ladakh, 39 Dadra & Nagar Haveli and Daman & Diu)."),
        _field("area_km2", "Area", "km2", "km²", "india_districts", area_note),
        _field("land_km2", "Land area", "km2", "km²", "india_districts",
               area_note + " Same value as area_km2 for the inherited table contract."),
        _field("population", "Population", "int", "people", "census_pca_sub",
               "2011 census population, reconstructed from the tehsils today's district contains; "
               "null when it cannot be assembled."),
        _field("population_2011", "2011 district population", "int", "people", "census_pca",
               "Published 2011 census population of the district's single 2011 source district; null "
               "when it has no single source."),
        _field("density", "Density", "float", "people / km²", "census_pca_sub",
               "Reconstructed 2011 census population divided by the district's area."),
        _field("since", "Present form since", "int", "year", "district_changes",
               "Year the district took its present form; null where the source does not state one."),
        _field("crosswalk", "Crosswalk rule", "text", None, "lgd_subdistricts",
               "Rule used to reconcile this current district to the 2011 map, read off the Local "
               "Government Directory's current membership against the Census's 2011 districts; null "
               "when the district is unchanged since 2011."),
        _field("mr", "Metropolitan region", "text", None, "census_ua",
               "Metropolitan region id, null until the metropolitan-region build; the ids are the "
               "metropolitan regions published in cities.json."),
    ]


def _group_current(features: list[dict]) -> dict[tuple[str, str], dict]:
    """Today's districts, keyed by (state code, district code), in the LGD's order."""
    current: dict[tuple[str, str], dict] = {}
    for feature in features:
        key = (feature["stcode11"], feature["dtcode11"])
        district = current.setdefault(key, {
            "state_code": feature["stcode11"],
            "state_name": feature["stname"],
            "lgd_code": feature["dtcode11"],
            "name": feature["dtname"],
            "mandals": [],
        })
        district["mandals"].append(feature)
    return current


def _build_tehsils(rows: list[dict]) -> dict:
    """The workbook's 5,988 tehsil rows grouped into the 5,952 published tehsils."""
    tehsils: dict = {}
    for row in rows:
        if row["subdistrict_code"] == "99999":
            key = ("residual", row["district_code"])
        else:
            key = ("tehsil", row["subdistrict_code"])
        tehsil = tehsils.setdefault(key, {"population": 0, "name": row["name"], "rows": [], "districts": set()})
        tehsil["population"] += row["population"]
        tehsil["rows"].append(row)
        tehsil["districts"].add(row["district_code"])
    return tehsils


def _resolve_mandal_codes(current, rows_by_code, rows_by_district) -> tuple[dict, list, list]:
    """The 2011 sub-district code of every current mandal that carries one.

    The LGD's codes are the Census's own sub-district codes, but fourteen of them
    are off by one (the sub-districts of Kamrup, plus `Rangia Pt` and `Nari ADC`).
    Where the mandal's *name* identifies exactly one tehsil of the same district
    and that tehsil is not the one the code points at, the name wins and the
    correction is recorded.

    A code that points at **another state's** tehsil is not an off-by-one: it is
    a publisher's slip, and joining on it would move one state's people into a
    neighbouring state. Such a code is rejected — the mandal keeps no code, and
    the rejection is recorded and printed with both states.
    """
    codes: dict[int, str | None] = {}
    corrections: list[tuple] = []
    rejected: list[dict] = []
    for district in current.values():
        allowed = set(_states_of(district["state_code"]))
        for mandal in district["mandals"]:
            raw = mandal["sdtcode11"]
            if len(raw) != 5 or raw == "00000":
                codes[id(mandal)] = None
                continue
            code = raw[-4:]
            rows = rows_by_code.get(code, [])
            if not rows:
                codes[id(mandal)] = None
                continue
            states = {row["state_code"] for row in rows}
            if not states <= allowed:
                codes[id(mandal)] = None
                rejected.append({
                    "district": district["name"],
                    "mandal": mandal["sdtname"],
                    "code": code,
                    "tehsil": rows[0]["name"],
                    "held_states": sorted(states),
                    "holder_state": district["state_code"],
                })
                continue
            name = normalise(mandal["sdtname"])
            if any(names_match(name, normalise(row["name"])) for row in rows):
                codes[id(mandal)] = code
                continue
            districts = {row["district_code"] for row in rows}
            if district["lgd_code"] in rows_by_district:
                districts.add(district["lgd_code"])
            candidates = [row for d in districts for row in rows_by_district.get(d, [])
                          if names_match(name, normalise(row["name"]))]
            if len(candidates) == 1:
                codes[id(mandal)] = candidates[0]["subdistrict_code"]
                corrections.append((district["name"], mandal["sdtname"], code,
                                     candidates[0]["subdistrict_code"], candidates[0]["name"]))
            else:
                codes[id(mandal)] = code
    return codes, corrections, rejected


def _mint_codes(current: dict, map_codes: dict[str, str]) -> dict:
    """The four-digit code of every current district.

    A district that continues a 2011 district keeps that district's map code, so
    the map's own codes keep resolving. A district created after 2011 takes the
    next free number in its current state's namespace, and the four states that
    were reorganised (Telangana, Andhra Pradesh, Ladakh, Dadra & Nagar Haveli and
    Daman & Diu) number their districts from scratch in their own namespace — so
    that no current code can ever be read as a different district's 2011 code.
    """
    taken = set(map_codes.values())
    codes: dict = {}
    by_state: dict[str, list] = defaultdict(list)
    for key, district in current.items():
        by_state[district["state_code"]].append(key)
    for state, keys in by_state.items():
        keys.sort(key=lambda key: current[key]["lgd_code"])
        reorganised = state in REORGANISED_STATES
        number = 0
        for key in keys:
            district = current[key]
            if not reorganised and district["lgd_code"] in map_codes:
                codes[key] = map_codes[district["lgd_code"]]
                continue
            number += 1
            candidate = f"{state}{number:02d}"
            while candidate in taken:
                number += 1
                candidate = f"{state}{number:02d}"
            taken.add(candidate)
            codes[key] = candidate
    return codes


def _state_abbreviation(state_name: str) -> str | None:
    """The map's ISO 3166-2:IN abbreviation for an LGD state name."""
    for name, abbreviation in ABBR.items():
        if normalise(name) == normalise(state_name):
            return abbreviation
    alias = STATE_ABBR_ALIASES.get(normalise(state_name))
    return ABBR.get(alias) if alias else None


def _since_years(changes, current, published) -> dict:
    """The year each current district took its present form, from the DataMeet tables.

    Only two events are published, and only when the DataMeet tables say so:
    a district created after 2011 takes the year it was created, and a district
    renamed since takes the year of the rename. Everything else stays null —
    the tables match on names, and a name is not proof of a district.

    The state is compared **exactly**, after the alias table has resolved the
    two publishers' different spellings: a substring is not a state.
    """
    def as_year(value):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return None

    created: dict[tuple[str, str], int] = {}
    for row in changes["tables"]["New_districts_created_1951_to_2024.csv"]:
        year = as_year(row.get("Year"))
        name = row.get("New District")
        if not name or year is None or year > 2024:
            continue
        created[(normalise_words(name), normalise_words(row.get("State/UT", "")))] = year
    renamed: dict[tuple[str, str], int] = {}
    for row in changes["tables"]["District_name_changes_1951_to_2021.csv"]:
        year = as_year(row.get("Year"))
        old = row.get("Old Name")
        new = row.get("New Name")
        if not old or not new or year is None:
            continue
        renamed[(normalise_words(old), normalise_words(new))] = year

    years: dict = {}
    for key, district in current.items():
        name = normalise_words(district["name"])
        state = district["state_name"]
        old = published.get(district["lgd_code"], {}).get("name")
        if old and normalise_words(old) != name:
            year = renamed.get((normalise_words(old), name))
            if year is not None:
                years[key] = year
                continue
        if district["lgd_code"] in published:
            continue  # a district of 2011 that has not changed form since
        matches = [year for (other, other_state), year in created.items()
                   if other == name and same_state(other_state, state)]
        if matches:
            years[key] = max(matches)
            continue
        close = [year for (other, other_state), year in created.items()
                 if names_close(name, other) and same_state(other_state, state)]
        if close:
            years[key] = max(close)
    return years


def _attribute(current, tehsils, claims, successors, mandals_by_name, inherited, mandals,
               keeping_codes, state_of):
    """Attribute every 2011 tehsil to today's districts.

    Returns the allocation, the tehsils that could not be placed at all, the
    tehsils that had to be merged into a district that kept the 2011 code, and
    the tehsils today's districts share.
    """
    allocation: dict = {}
    pending: list[tuple] = []
    unplaced: list[dict] = []
    merged: list[dict] = []
    shared: list[dict] = []

    for key, tehsil in tehsils.items():
        if key[0] == "residual":
            continue
        claimants, rule = _claimants_for(tehsil, key, claims, successors, mandals_by_name, current,
                                          inherited, keeping_codes, state_of)
        if not claimants:
            pending.append((key, tehsil))
            continue
        if len(claimants) == 1:
            allocation[key] = [(claimants[0][0], tehsil["population"])]
            continue
        exact = _split_by_rows(tehsil, claimants, inherited, keeping_codes)
        if exact is not None:
            allocation[key] = exact
            shared.append({"tehsil": key[1], "name": tehsil["name"], "population": tehsil["population"],
                           "holders": exact, "claimants": len(claimants),
                           "rule": "split by the Census's own parts", "approximate": False})
            continue
        parts = _split_by_area(tehsil, claimants)
        allocation[key] = parts
        shared.append({"tehsil": key[1], "name": tehsil["name"], "population": tehsil["population"],
                       "holders": parts, "claimants": len(claimants),
                       "rule": "split by mapped area", "approximate": True})

    # Second look: the two publishers spell some places differently, so a tehsil
    # no rule placed is compared with every mandal of its district, allowing for
    # one character of difference.
    still_pending = []
    for key, tehsil in pending:
        name = normalise(tehsil["name"])
        holders = set()
        for district in tehsil["districts"]:
            holders |= successors.get(district, set())
        state = next((state_of.get(district) for district in sorted(tehsil["districts"])
                      if state_of.get(district)), None)
        close = [pair for pair in mandals
                 if (state is None or current[pair[0]]["state_code"] == state)
                 and names_close(name, normalise(pair[1]["sdtname"]))]
        if len(close) == 1:
            allocation[key] = [(close[0][0], tehsil["population"])]
            merged.append({"tehsil": key[1], "name": tehsil["name"], "population": tehsil["population"],
                           "districts": sorted(tehsil["districts"]), "rule": "matched by name"})
            continue
        still_pending.append((key, tehsil))

    # Last resort: a tehsil nobody names today belongs to the current district
    # that kept its 2011 district's code — that district is the continuation of
    # the 2011 district. It is printed, because it is a rule, not a measurement.
    for key, tehsil in still_pending:
        keeping = []
        for holder, district in current.items():
            if district["lgd_code"] in tehsil["districts"]:
                keeping.append(holder)
        if len(keeping) == 1:
            allocation[key] = [(keeping[0], tehsil["population"])]
            merged.append({"tehsil": key[1], "name": tehsil["name"], "population": tehsil["population"],
                           "districts": sorted(tehsil["districts"]),
                           "rule": "merged into the district that kept the 2011 code"})
            continue
        unplaced.append({"tehsil": key[1], "name": tehsil["name"], "population": tehsil["population"],
                         "districts": sorted(tehsil["districts"]), "rule": "unplaced"})

    # The "Area not under any Sub-district" row of a 2011 district belongs to the
    # current district that kept that district's code.
    for key, tehsil in tehsils.items():
        if key[0] != "residual":
            continue
        district = key[1]
        holders = successors.get(district, set())
        keeping = [holder for holder in holders if current[holder]["lgd_code"] == district]
        if len(keeping) == 1:
            target = keeping[0]
        elif len(holders) == 1:
            target = next(iter(holders))
        else:
            unplaced.append({"tehsil": "99999", "name": tehsil["name"], "population": tehsil["population"],
                             "districts": [district], "rule": "no current district keeps this district's code"})
            continue
        allocation[key] = [(target, tehsil["population"])]
    return allocation, unplaced, merged, shared


def _claimants_for(tehsil, tehsil_key, claims, successors, mandals_by_name, current,
                   inherited, keeping_codes, state_of):
    """The current mandals that hold a 2011 tehsil, and the rule that placed them."""
    by_code = claims.get(tehsil_key[1], [])
    if by_code:
        return by_code, "code"
    holders: set = set()
    for district in tehsil["districts"]:
        holders |= successors.get(district, set())
    name = normalise(tehsil["name"])
    every = mandals_by_name.get(name, [])
    state = next((state_of.get(district) for district in sorted(tehsil["districts"])
                  if state_of.get(district)), None)
    # A name is only this tehsil's name in its own state. Two states can carry
    # the same name — `Piprasi` is a tehsil of Uttar Pradesh and of Bihar — and
    # matching across the border would move a state's people to a neighbour.
    named = [pair for pair in every if state is None or current[pair[0]]["state_code"] == state]
    if len(named) == 1:
        return named, "name"
    if len(named) > 1:
        bare = [pair for pair in named if not pair[1]["sdtcode11"]]
        if len(bare) == 1:
            return bare, "name"
        if _match_rows(tehsil, named, inherited, keeping_codes):
            return named, "name, matched to the Census's own parts"
        return [], "several districts claim this name"
    if len(holders) == 1:
        return [(next(iter(holders)), None)], "merged into the district that kept the 2011 code"
    absorbing = [holder for holder in holders
                 if any(not mandal["sdtcode11"] for mandal in current[holder]["mandals"])]
    if len(absorbing) == 1:
        return [(absorbing[0], None)], "merged into the mandal the district created"
    return [], "unplaced"


def _match_rows(tehsil, claimants, inherited, keeping_codes) -> bool:
    """True when the Census's own rows of a tehsil fit the districts that claim it.

    A tehsil the 2011 Census published in parts — one row per 2011 district —
    can be placed exactly when each current district keeps one of those parts.
    """
    used = set()
    for row in tehsil["rows"]:
        keeping = [holder for holder, _ in claimants
                   if holder not in used and holder in keeping_codes.get(row["district_code"], set())]
        if len(keeping) != 1:
            return False
        used.add(keeping[0])
    return len(used) == len(claimants)


def _split_by_rows(tehsil, claimants, inherited, keeping_codes):
    """Match the Census's `(Pt)` rows to the current districts that hold them.

    A tehsil the 2011 Census published in parts — one row per 2011 district —
    can be placed exactly when each current district inherits one of those parts.
    """
    pairs = []
    used = set()
    for row in tehsil["rows"]:
        candidates = [holder for holder, _ in claimants
                      if holder not in used and row["district_code"] in inherited.get(holder, set())]
        keeping = [holder for holder in candidates if holder in keeping_codes.get(row["district_code"], set())]
        if len(keeping) == 1:
            pairs.append((keeping[0], row["population"]))
            used.add(keeping[0])
            continue
        if len(candidates) == 1:
            pairs.append((candidates[0], row["population"]))
            used.add(candidates[0])
    if len(pairs) == len(tehsil["rows"]) and len(used) == len(claimants):
        return pairs
    return None


def _split_by_area(tehsil, claimants) -> list[tuple]:
    """Split a shared tehsil between today's districts in proportion to their area."""
    weights = [(holder, float(mandal["area_km2"] or 0.0)) if mandal else (holder, 0.0)
               for holder, mandal in claimants]
    total = sum(weight for _, weight in weights)
    if total <= 0:
        weights = [(holder, 1.0) for holder, _ in weights]
        total = float(len(weights))
    parts = []
    counted = 0
    for index, (holder, weight) in enumerate(weights):
        if index < len(weights) - 1:
            share = round(tehsil["population"] * weight / total)
            counted += share
        else:
            share = tehsil["population"] - counted
        parts.append((holder, share))
    return parts


def _areas_for(current, map_area, map_codes, mandal_codes, rows_by_code, sources) -> dict:
    """Today's districts' area, apportioned from the 2011 polygons they came from.

    A 2011 district's polygon area is split between the current mandals that
    carry its tehsil codes, in proportion to their mapped area, so that the areas
    of today's districts still add up to the areas of the 640 map polygons.
    """
    mandal_area: dict = defaultdict(float)
    for district in current.values():
        for mandal in district["mandals"]:
            mandal_area[id(mandal)] = float(mandal["area_km2"] or 0.0)

    share: dict[tuple[str, str], float] = defaultdict(float)
    for district_key, district in current.items():
        identity = district["lgd_code"]
        for mandal in district["mandals"]:
            code = mandal_codes[id(mandal)]
            if code:
                for row in (rows_by_code.get(code) or []):
                    share[(district_key, row["district_code"])] += mandal_area[id(mandal)]
            elif identity in map_codes:
                share[(district_key, identity)] += mandal_area[id(mandal)]
            else:
                for source in sorted(sources.get(district_key, set())):
                    share[(district_key, source)] += mandal_area[id(mandal)] / len(sources[district_key])
    totals: dict[str, float] = defaultdict(float)
    for (_, source), value in share.items():
        totals[source] += value

    areas: dict = defaultdict(float)
    for (district_key, source), value in share.items():
        polygon = map_area.get(map_codes.get(source, ""), 0.0)
        if not polygon or not totals.get(source):
            continue
        areas[district_key] += polygon * value / totals[source]
    return areas


def _loud_report(rows, unplaced, merged, shared, population, corrections, rejected) -> None:
    """Print every reconciliation problem. Nothing here is averaged away."""
    for item in rejected:
        print(f"    ! rejected a cross-state LGD code: {item['district']} {item['mandal']!r} carries "
              f"code {item['code']}, a 2011 tehsil of {item['held_states']} ({item['tehsil']!r}) and not "
              f"of its own state {item['holder_state']}; the mandal keeps no code")
    for correction in corrections:
        print(f"    ! corrected an off-by-one LGD code: {correction[0]} {correction[1]!r} "
              f"code {correction[2]} -> {correction[3]} ({correction[4]!r})")
    for item in unplaced:
        print(f"    ! UNPLACED 2011 tehsil {item['tehsil']} {item['name']!r}: {item['population']:,} people, "
              f"2011 district(s) {item['districts']} ({item['rule']})")
    for item in merged:
        print(f"    ~ merged 2011 tehsil {item['tehsil']} {item['name']!r}: {item['population']:,} people "
              f"of 2011 district(s) {item['districts']} ({item['rule']})")
    for item in shared:
        claimants = ", ".join(f"{code} ({item['shares'][code]:,})" for code in item["districts"])
        how = "approximate" if item["approximate"] else "exact"
        print(f"    ~ shared 2011 tehsil {item['tehsil']} {item['name']!r}: {item['population']:,} people "
              f"claimed by {item['claimants']} current mandals, split between {claimants} — "
              f"{item['rule']} ({how})")
    total = sum(population.values())
    difference = NATIONAL_POPULATION - total
    share = difference / NATIONAL_POPULATION
    if abs(share) > NATIONAL_TOLERANCE:
        raise RuntimeError(
            f"today's districts hold {total:,} people against the Census national total of "
            f"{NATIONAL_POPULATION:,} — a difference of {difference:,} ({share:+.3%}), over the "
            f"±{NATIONAL_TOLERANCE:.1%} the plan allows. The unplaced tehsils above are the cause; "
            f"nothing is averaged away."
        )
    print(f"    national check: {total:,} of {NATIONAL_POPULATION:,} people ({share:+.4%}, "
          f"tolerance ±{NATIONAL_TOLERANCE:.1%})")
    # The difference between what today's districts hold and what the Census published
    # for their 2011 source, district by district. It is never averaged away.
    differing = [row for row in rows
                 if row["population"] is not None and row["population_2011"] is not None
                 and abs(row["population"] - row["population_2011"]) > CROSSWALK_TOLERANCE]
    for row in differing:
        print(f"    ~ {row['district_code']} {row['name']}: {row['population']:,} people today against "
              f"{row['population_2011']:,} published for its 2011 source district "
              f"(difference {row['population'] - row['population_2011']:+,})")
    print(f"    {len(differing)} of {len(rows)} districts differ from their 2011 source district's published figure")


def _check_state_totals(current, population, states_2011) -> None:
    """Today's districts of a state must add up to the 2011 total of the state they came from.

    The Census workbook publishes a 2011 total for each of its 35 states and union
    territories. Today's districts are checked against those totals, not against
    each other: undivided Andhra Pradesh for Telangana and Andhra Pradesh
    together, undivided Jammu & Kashmir for Jammu & Kashmir and Ladakh together,
    and the two states of Dadra & Nagar Haveli and Daman & Diu for their union
    territory. A tehsil that crossed a state boundary shows up here as a state
    that does not add up, and the build fails rather than publishing it.
    """
    held: dict[str, int] = defaultdict(int)
    for key, people in population.items():
        held[current[key]["state_code"]] += people
    groups: dict[tuple[str, ...], set[str]] = {}
    for district in current.values():
        groups.setdefault(_states_of(district["state_code"]), set()).add(district["state_code"])
    for census_states, lgd_states in sorted(groups.items()):
        actual = sum(held.get(state, 0) for state in lgd_states)
        published = sum(states_2011.get(code, 0) for code in census_states)
        if actual != published:
            raise RuntimeError(
                f"today's districts of {', '.join(sorted(lgd_states))} hold {actual:,} people against the "
                f"Census 2011 total of {published:,} for {', '.join(census_states)} — a difference of "
                f"{actual - published:+,}. A tehsil has crossed a state boundary; nothing is averaged away."
            )
    print(f"    per-state check: {len(groups)} state groups add up to the Census's own 2011 state totals exactly")


def build() -> None:
    map_districts = load_interim("india_districts")["districts"]
    pca = load_interim("census_pca")["districts"]
    pca_sub = load_interim("census_pca_sub")
    subdistricts = pca_sub["subdistricts"]
    if not pca_sub.get("states"):
        raise RuntimeError("the census_pca_sub interim holds no state totals — re-run it: "
                           "uv run python -m pipeline process census_pca_sub")
    states_2011 = {row["state_code"]: row["population"] for row in pca_sub["states"]}
    features = load_interim("lgd_subdistricts")["subdistricts"]
    changes = load_interim("district_changes")

    published = {row["code"]: row for row in pca}
    map_codes = {row["censuscode"]: row["code"] for row in map_districts}
    map_area = {row["code"]: spherical_area_km2(row["rings"]) for row in map_districts}

    current = _group_current(features)
    rows_by_code: dict[str, list] = defaultdict(list)
    rows_by_district: dict[str, list] = defaultdict(list)
    for row in subdistricts:
        rows_by_code[row["subdistrict_code"]].append(row)
        rows_by_district[row["district_code"]].append(row)
    tehsils = _build_tehsils(subdistricts)

    mandal_codes, corrections, rejected = _resolve_mandal_codes(current, rows_by_code, rows_by_district)

    claims: dict[str, list] = defaultdict(list)
    for key, district in current.items():
        for mandal in district["mandals"]:
            code = mandal_codes[id(mandal)]
            if code and code in rows_by_code:
                claims[code].append((key, mandal))

    successors: dict[str, set] = defaultdict(set)
    inherited: dict[tuple[str, str], set] = defaultdict(set)
    for code, holders in claims.items():
        for holder, _ in holders:
            inherited[holder].update(row["district_code"] for row in rows_by_code[code])
    for key, district in current.items():
        if district["lgd_code"] in published:
            successors[district["lgd_code"]].add(key)
            inherited[key].add(district["lgd_code"])
    for code, holders in claims.items():
        for row in rows_by_code[code]:
            successors[row["district_code"]].update(holder for holder, _ in holders)

    mandals_by_name: dict[str, list] = defaultdict(list)
    mandals: list[tuple] = []
    for key, district in current.items():
        for mandal in district["mandals"]:
            mandals_by_name[normalise(mandal["sdtname"])].append((key, mandal))
            mandals.append((key, mandal))

    keeping_codes: dict[str, set] = defaultdict(set)
    state_of: dict[str, str] = {}
    for key, district in current.items():
        keeping_codes[district["lgd_code"]].add(key)
        state_of[district["lgd_code"]] = district["state_code"]

    allocation, unplaced, merged, shared = _attribute(current, tehsils, claims, successors,
                                                       mandals_by_name, inherited, mandals,
                                                       keeping_codes, state_of)

    population: dict = defaultdict(int)
    # A tehsil split between two mandals of the same district is one tehsil of
    # that district, not two: the list is a set, so it is published once.
    tehsils_of: dict = defaultdict(set)
    for key, parts in allocation.items():
        for holder, share in parts:
            population[holder] += share
            tehsils_of[holder].add(key)

    # The 2011 districts every current district inherits from.
    sources_of: dict[tuple[str, str], set] = defaultdict(set)
    for key, district in current.items():
        for tehsil in tehsils_of[key]:
            sources_of[key].update(row["district_code"] for row in tehsils[tehsil]["rows"])
        if district["lgd_code"] in published:
            sources_of[key].add(district["lgd_code"])

    codes_by_district = _mint_codes(current, map_codes)
    areas = _areas_for(current, map_area, map_codes, mandal_codes, rows_by_code, sources_of)
    since = _since_years(changes, current, published)

    # The shared tehsils, with the share each district holds — so that a reader
    # can see how much of a district's population is the Census's own figure and
    # how much is an apportionment of a tehsil the districts share.
    shared_published: list[dict] = []
    approximate_of: dict = defaultdict(set)
    holder_of_code = {code: holder for holder, code in codes_by_district.items()}
    for item in shared:
        shares: dict[str, int] = {}
        for holder, share in item["holders"]:
            code = codes_by_district[holder]
            shares[code] = shares.get(code, 0) + share
        # A district is marked when an area-proportional split gave it only
        # *part* of the tehsil: that part of its population is an apportionment.
        # A tehsil split between two mandals of the same district leaves that
        # district's population exact, so it is not marked.
        if item["approximate"]:
            for code, share in shares.items():
                if share < item["population"]:
                    approximate_of[holder_of_code[code]].add(item["tehsil"])
        shared_published.append({
            "tehsil": item["tehsil"],
            "name": item["name"],
            "population": item["population"],
            "districts": sorted(shares),
            "shares": dict(sorted(shares.items())),
            "claimants": item["claimants"],
            "rule": item["rule"],
            "approximate": item["approximate"],
        })

    rows = []
    crosswalk_rows = []
    reverse: dict[str, list[str]] = defaultdict(list)
    for key in sorted(current, key=lambda k: (current[k]["state_code"], current[k]["lgd_code"])):
        district = current[key]
        code = codes_by_district[key]
        name = district["name"]
        sources = sorted(sources_of[key])
        identity = district["lgd_code"] if district["lgd_code"] in published else None
        source_maps = [map_codes[source] for source in sources if source in map_codes]
        people = population.get(key)
        inherited = [map_codes[source] for source in sources if source != identity and source in map_codes]
        rule = _rule_for(published, identity, name, source_maps, people, inherited)
        area = areas.get(key)
        rows.append({
            "district_code": code,
            "name": name,
            "state": _state_abbreviation(district["state_name"]),
            "state_code": district["state_code"],
            "area_km2": round(area, 1) if area is not None else None,
            "land_km2": round(area, 1) if area is not None else None,
            "population": people if people else None,
            "population_2011": published[sources[0]]["population"] if len(sources) == 1 else None,
            "density": round(people / area, 2) if people and area else None,
            "since": since.get(key),
            "crosswalk": rule,
            "mr": None,
        })
        crosswalk_rows.append({
            "current_code": code,
            "current_name": name,
            "state_code": district["state_code"],
            "sources_2011": source_maps,
            "tehsils": sorted([[tehsils[t]["rows"][0][field]
                                for field in ("state_code", "district_code", "subdistrict_code")]
                               for t in tehsils_of[key]]),
            "approximate_tehsils": sorted(approximate_of.get(key, [])),
            "rule": rule,
            "source": "Local Government Directory 2024 sub-districts (CC0); Census of India, basic "
                      "population figures 2011",
        })
        for source in source_maps:
            reverse[source].append(code)

    _check_state_totals(current, population, states_2011)
    _loud_report(rows, unplaced, merged, shared_published, population, corrections, rejected)

    crosswalk = {"rows": crosswalk_rows, "reverse": {key: sorted(value) for key, value in reverse.items()},
                 "unplaced_tehsils": unplaced, "merged_tehsils": merged, "shared_tehsils": shared_published,
                 "rejected_tehsil_codes": rejected}
    save_interim("district_crosswalk", {"vintage": VINTAGE, **crosswalk}, vintage=VINTAGE)
    payload = {"vintage": VINTAGE, "districts": rows, "crosswalk": crosswalk}
    save_interim("_districts", payload, vintage=VINTAGE)
    fs = fields()
    columns = [field["key"] for field in fs]
    write_web("districts.json", {"vintage": VINTAGE, "fields": fs, "columns": columns,
                                  "rows": [[row[key] for key in columns] for row in rows],
                                  "crosswalk": crosswalk})
    missing = sum(1 for row in rows if row["population"] is None)
    print(f"    {len(rows)} current districts, {sum(row['population'] or 0 for row in rows):,} people "
          f"({missing} districts without a population)")


def _rule_for(published, identity, name, source_maps, people=None, inherited=None) -> str | None:
    """The rule that reconciles a current district to the 2011 map.

    `null` means the district is unchanged: it keeps its 2011 code and its 2011 name,
    and it holds what it held in 2011. A district can keep both and still not hold what
    it held — part of the 2011 district can have moved to a district created after 2011,
    or one of its tehsils can now be shared with another district — and then its
    reconstructed population differs from the Census's published figure. Those rows say
    so, so a reader can tell an unchanged district from a reconstructed one.
    """
    if identity:
        old_name = published[identity]["name"]
        if normalise(old_name) != normalise(name):
            return f"renamed from {old_name}"
        if inherited:
            return ("continues the 2011 district of the same code and name and inherits part of "
                    + ", ".join(inherited) + "; its population is reconstructed")
        if people is not None and published[identity]["population"] != people:
            return ("continues the 2011 district of the same code and name but holds only part of "
                    "it; its population is reconstructed and differs from the Census's published "
                    "2011 figure")
        return None
    if source_maps:
        return "created after 2011 from 2011 district " + ", ".join(source_maps)
    return "created after 2011"
