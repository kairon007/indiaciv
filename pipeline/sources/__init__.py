"""Registry of data sources, discovered automatically.

To add a source, drop a module in this package containing a Source subclass
with an `info = SourceInfo(...)` class attribute. Nothing else to register.

**Retired sources.** The sources inherited from usaciv that feed nothing in the
India build are retired. Their modules stay on disk — the still-US builders
(cities.py, lenses.py, yields.py, infrastructure.py) read their interims until
Plan 2 replaces those builders with Indian ones — but the registry does not carry
them, so `pipeline fetch` does not download the American tables and the Almanac
does not cite them. Plan 2 deletes the modules and the ids below. The Natural
Earth 1:10m roads source is among them: Plan 3 takes the roads and the rail from
the OSM extract, and the US release of them yields nothing in this window.
"""

from __future__ import annotations

import importlib
import pkgutil

from ..core.source import Source

# The inherited usaciv sources, retired in this build: US federal tables (and the
# US releases of them) that no Indian builder reads. Retiring them is what keeps
# `pipeline fetch` from pulling gigabytes of American data into this repo.
RETIRED = frozenset({
    # Census Bureau
    "acs_1yr", "acs_5yr", "census_gazetteer", "cbsa_delineation", "pep_population",
    # Bureau of Economic Analysis, Bureau of Labor Statistics, Education Department
    "bea_gdp", "bls_qcew", "ipeds",
    # Energy Information Administration, Labor Department (MSHA)
    "eia_860m", "eia_coal", "eia_shale_plays", "msha_mines",
    # Defense Department, Homeland Security (FEMA), Health (CDC)
    "dmdc_personnel", "mirta", "oldcc_spending", "fema_declarations", "cdc_places",
    # Interior (National Park Service), Geological Survey (NLCD), NSF
    "nps_boundaries", "nps_visits", "nhl_landmarks", "nlcd", "herd",
    # Transportation (FHWA, FAA), Army Corps of Engineers, NOAA, American Religious
    # Conversation Survey
    "faf5", "faa_airports", "usace_ports", "noaa_billions", "usrc_2020",
    # Natural Earth 1:10m roads and rail: the US release of it, whose filter selects
    # sov_a3 == USA, so it yields no road features in the India window and nothing
    # reads its interim. Plan 3 brings the roads and the rail from the OSM extract
    # instead, so this source has no role left in this build.
    "natural_earth_roads",
})


def _discover() -> list[Source]:
    found: dict[str, Source] = {}
    for m in pkgutil.iter_modules(__path__):
        mod = importlib.import_module(f"{__name__}.{m.name}")
        for obj in vars(mod).values():
            if (
                isinstance(obj, type)
                and issubclass(obj, Source)
                and obj.__module__ == mod.__name__
                and getattr(obj, "info", None) is not None
            ):
                inst = obj()
                if inst.id in found:
                    raise RuntimeError(f"duplicate source id {inst.id!r}")
                found[inst.id] = inst
    unknown = RETIRED - set(found)
    if unknown:
        # A retired id that no module registers is a typo here or a module that has
        # been deleted without this set being updated (Plan 2 does both).
        raise RuntimeError(f"retired source ids that no module registers: {sorted(unknown)}")
    return sorted(found.values(), key=lambda s: s.id)


ALL_SOURCES = _discover()
#: The registry of the sources this build uses: every discovered source that is not retired.
SOURCES = [s for s in ALL_SOURCES if s.id not in RETIRED]
BY_ID = {s.id: s for s in SOURCES}
#: The retired sources, still on disk and still discovered, but not part of this build.
RETIRED_SOURCES = [s for s in ALL_SOURCES if s.id in RETIRED]
RETIRED_BY_ID = {s.id: s for s in RETIRED_SOURCES}
