"""sources.json – the Almanac's bibliography, generated from the registry + manifests.

**The rule: a source is cited if and only if it fed a file this build ships.**

The shipped files are the ones in web/data/, the directory the browser loads. The
sources behind them come out of the builders' own REQUIRES graph: a builder that
writes a shipped file pulls in what it requires, a requirement that names another
builder's output pulls in that builder, and a requirement that names a source cites
it. A source that writes one interim per layer is cited once, under its own id —
osm_vector_landuse and osm_vector_natural are two layers of osm_vector, so the
bibliography lists the extract once.

So the bibliography is not a list of the sources this repository happens to know
about but of the sources this map is made of: a source nobody reads cannot appear.
A requirement that resolves to nothing — a name that is neither a source of this
build nor a builder's output — is reported rather than dropped, naming the builder
that asked for it, so that a source which fed the map cannot go missing from the
bibliography unnoticed. Each entry cites the raw files its latest process() used
(the interim's "files"), or every manifest entry if it did not say.
"""

from __future__ import annotations

from ..core.fetch import read_manifest
from ..core.paths import WEB_DATA
from ..core.store import load_interim_payload, write_web
from ..sources import ALL_SOURCES, RETIRED, SOURCES

REQUIRES: list[str] = []
PRODUCES = ["sources.json"]
RUN_LAST = True

# Why a requirement could not be resolved to a source. Both are worth saying out
# loud: the first is a source this build set aside, the second a name this build
# has never heard of.
RETIRED_SOURCE = "a retired source (inherited from usaciv)"
NO_SUCH_SOURCE = "not a source of this build and not a builder's output"


def shipped_files(builders) -> set[str]:
    """The web files this build ships: the ones in web/data/ that a builder writes."""
    return {p for mod in builders.values() for p in mod.PRODUCES
            if p.endswith(".json") and (WEB_DATA / p).exists()}


def resolve_citations(builders, shipped) -> tuple[set[str], list[str]]:
    """The sources behind `shipped`, and the requirements that resolved to nothing.

    `builders` maps a builder name to its module; `shipped` is the set of web files
    the build ships. Walks the builders backwards from those files: a builder that
    writes one of them contributes its requirements, a requirement that is another
    builder's output contributes that builder, and a requirement that names a source
    contributes that source.

    A requirement that resolves to nothing is returned as a message, never dropped:
    a silent drop would leave a source that fed the map out of the bibliography.
    """
    ids = [s.id for s in SOURCES]
    registered = {s.id for s in ALL_SOURCES}  # live and retired
    producer = {out: name for name, mod in builders.items() for out in mod.PRODUCES}
    found: set[str] = set()
    walked: set[str] = set()
    unresolved: list[str] = []

    def builder_sources(name: str) -> set[str]:
        if name in walked:
            return set()
        walked.add(name)
        out: set[str] = set()
        for req in getattr(builders[name], "REQUIRES", []):
            out |= resolve(req, name)
        return out

    def resolve(name: str, builder: str) -> set[str]:
        if name in ids:
            return {name}
        if name in producer:
            return builder_sources(producer[name])
        # A source that writes one interim per layer names them after itself, so the
        # longest matching id wins: osm_vector_landuse is a layer of osm_vector.
        #
        # The prefix rule may only claim a name that is no source id at all. A name that
        # is registered — live or retired — is a source in its own right, and a retired
        # one must not be swallowed by the prefix it happens to share with a live
        # source: natural_earth_roads is the US 1:10m roads release, not a layer of
        # natural_earth, and reporting it as cited would leave a source that wrote the
        # roads out of the bibliography without a word.
        if name not in registered:
            matches = [i for i in ids if name.startswith(f"{i}_")]
            if matches:
                return {max(matches, key=len)}
        # Nothing to cite. Say so, rather than dropping the requirement quietly.
        reason = RETIRED_SOURCE if name in RETIRED else NO_SUCH_SOURCE
        unresolved.append(f"! {builder}: requires {name!r}, {reason} — it is not cited")
        return set()

    for name, mod in builders.items():
        if set(mod.PRODUCES) & shipped:
            found |= builder_sources(name)
    return found, unresolved


def cited_source_ids() -> set[str]:
    """The ids of the sources behind the files this build ships."""
    from ..build import BUILDERS  # imported here: the build package imports this module

    ids, _ = resolve_citations(BUILDERS, shipped_files(BUILDERS))
    return ids


def build() -> None:
    from ..build import BUILDERS  # imported here: the build package imports this module

    cited, unresolved = resolve_citations(BUILDERS, shipped_files(BUILDERS))
    for note in unresolved:
        print(f"    {note}")
    out = []
    for s in SOURCES:
        if s.id not in cited:
            continue
        try:
            payload = load_interim_payload(s.id)
        except FileNotFoundError:
            payload = {}
        manifest = read_manifest(s.id)
        used = payload.get("files")  # raw files the latest process() said it used, else cite them all
        names = sorted(manifest) if used is None else [f for f in sorted(used) if f in manifest]
        if used is not None and len(names) < len(used):
            print(f"    ! {s.id}: {len(used) - len(names)} used file(s) missing from manifest")
        files = [
            {"file": name, "url": m["url"], "retrieved": m["retrieved"], "sha256": m["sha256"], "bytes": m["bytes"]}
            for name in names
            for m in [manifest[name]]
        ]
        vintage = payload.get("vintage")
        if not vintage:
            print(f"    ! {s.id}: no vintage — it has not been processed yet")
        out.append({**s.info.to_dict(), "vintage": vintage, "files": files})
    write_web("sources.json", out)
    print(f"    {len(out)} sources cited: {', '.join(sorted(cited))}")
    if unresolved:
        print(f"    {len(unresolved)} requirement(s) could not be resolved and are not cited")
