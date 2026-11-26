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
about but of the sources this map is made of: a source nobody reads cannot appear,
and a source a builder reads cannot be forgotten. Each entry cites the raw files
its latest process() used (the interim's "files"), or every manifest entry if it
did not say.
"""

from __future__ import annotations

from ..core.fetch import read_manifest
from ..core.paths import WEB_DATA
from ..core.store import load_interim_payload, write_web
from ..sources import SOURCES

REQUIRES: list[str] = []
PRODUCES = ["sources.json"]
RUN_LAST = True


def cited_source_ids() -> set[str]:
    """The ids of the sources behind the files this build ships.

    Walks the builders backwards from the files in web/data/: a builder that writes
    one of them contributes its requirements, a requirement that is another
    builder's output contributes that builder, and a requirement that names a
    source contributes that source.
    """
    from ..build import BUILDERS  # imported here: the build package imports this module

    ids = [s.id for s in SOURCES]
    producer = {out: name for name, mod in BUILDERS.items() for out in mod.PRODUCES}
    found: set[str] = set()
    walked: set[str] = set()

    def builder_sources(name: str) -> set[str]:
        if name in walked:
            return set()
        walked.add(name)
        out: set[str] = set()
        for req in getattr(BUILDERS[name], "REQUIRES", []):
            out |= resolve(req)
        return out

    def resolve(name: str) -> set[str]:
        if name in ids:
            return {name}
        if name in producer:
            return builder_sources(producer[name])
        # A source that writes one interim per layer names them after itself, so the
        # longest matching id wins: osm_vector_landuse is a layer of osm_vector.
        matches = [i for i in ids if name.startswith(f"{i}_")]
        return {max(matches, key=len)} if matches else set()

    for name, mod in BUILDERS.items():
        if any(p.endswith(".json") and (WEB_DATA / p).exists() for p in mod.PRODUCES):
            found |= builder_sources(name)
    return found


def build() -> None:
    cited = cited_source_ids()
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
