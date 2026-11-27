"""India's five yields, in one place.

The US build keeps its yield vocabulary in `pipeline/build/yields.py` — the same five
keys, the same icons, the same colours, so the browser's yield cards work unchanged. This
is India's counterpart: the same five keys with India's own definitions, India's own
sources and India's own caveats.

**The keys do not change, the meanings do.** A US yield counts workers in an industry
(ACS C24030) and the Gold yield is a state's GDP in dollars. India's are the Census of
India's own worker categories and MoSPI's state domestic product:

| yield | India |
|---|---|
| food | cultivators + agricultural labourers (the 2011 census's main workers) |
| production | the "other workers": industry, trade, transport and services outside the household |
| gold | gross state domestic product at current prices, ₹ crore |
| science | higher-education institutions (AISHE) — counts institutions, not research spending |
| culture | religious composition (Census 2011 C-01) — composition, not attendance |

**The unit of gold is `inr`.** The gate's `check_nation` accepts the US's units (`workers`
and `usd`) **and** India's own — `inr` (rupees crore), `institutions` (a count of
universities, colleges and schools) and `people` (a count of adherents) — so the nation
file's yields pass as they are (`pipeline/check.py`, `YIELD_UNITS`).

Tasks 5 to 9 read this file rather than spelling the yields out again, so the browser and
the Almanac always describe exactly what was computed.
"""

from __future__ import annotations

YIELDS = [
    {
        "key": "food",
        "icon": "y-food",
        "emoji": "🌾",
        "label": "Food",
        "color": "#7fbf3f",
        "unit": "workers",
        "industries": ["cultivators", "agricultural_labourers"],
        "description": "The state's cultivators and agricultural labourers — the main workers "
                       "the Census of India counted in 2011, from the Primary Census Abstract's "
                       "main-worker categories. Caveat: 2011.",
    },
    {
        "key": "production",
        "icon": "y-production",
        "emoji": "⚙️",
        "label": "Production",
        "color": "#d9823b",
        "unit": "workers",
        "industries": ["other_workers"],
        "description": "The state's 'other workers': industry, trade, transport and services "
                       "outside the household (Census of India 2011 main workers). Broader than "
                       "the US 'production'; the legend says so. Caveat: 2011.",
    },
    {
        "key": "gold",
        "icon": "y-gold",
        "emoji": "💰",
        "label": "Gold",
        "color": "#f2c94c",
        "unit": "inr",
        "industries": [],
        "description": "The state's gross state domestic product at current prices, in rupees "
                       "crore (MoSPI's state-wise SDP). The states' totals are for one financial "
                       "year, the latest for which MoSPI publishes a figure for every state; the "
                       "year travels with the figure.",
    },
    {
        "key": "science",
        "icon": "y-science",
        "emoji": "🔬",
        "label": "Science",
        "color": "#4fa3e0",
        "unit": "workers",
        "industries": [],
        "description": "The state's higher-education institutions (AISHE). It counts institutions, "
                       "not research spending — the label says 'Higher education'. The count arrives "
                       "with the nation build, so a state's value is null until then.",
    },
    {
        "key": "culture",
        "icon": "y-culture",
        "emoji": "🎭",
        "label": "Culture",
        "color": "#b07ce0",
        "unit": "workers",
        "industries": [],
        "description": "The state's religious composition (Census of India 2011, table C-01) and its "
                       "protected monuments. Composition, not attendance. The composition arrives "
                       "with the religion table, so a state's value is null until then.",
    },
]

YIELD_KEYS = [yield_["key"] for yield_ in YIELDS]
