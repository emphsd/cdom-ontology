"""Build the documentation edition of cdom for Widoco: one Turtle file.

Widoco documents one ontology. cdom is split into modules (the core, captures, property kinds,
metadata, branches, studies, faults), each with its own owl:Ontology header. This script merges
the modules into docs/cdom-doc.ttl under the core's header:

- the modules' own headers are dropped (their terms stay, all in the cdom namespace);
- the published edition has its own release number (--version, default 0.1): the internal
  version numbers are left out, from the header (owl:versionInfo, owl:priorVersion) and from
  the texts ("Valid time (0.6.0): …" reads "Valid time: …"); notes that are only history
  ("0.9.0: new module…") are dropped; anything left is listed as a warning;
- shapes, checks, forms, examples and reference data (profiles, models, failure library,
  controlled values) are not part of it: they are published next to the ontology, not as terms.

The files of the twin are not changed: this writes docs/cdom-doc.ttl only.

    python -m pip install rdflib
    python build_doc.py                 # docs/cdom-doc.ttl
    python build_doc.py --no-imports    # without owl:imports (Widoco offline)
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

try:
    from rdflib import Graph, Literal, Namespace, URIRef
    from rdflib.namespace import DCTERMS, OWL, RDF, XSD
except ImportError:
    sys.exit("rdflib is needed: python -m pip install rdflib")

HERE = Path(__file__).resolve().parent
ONTOLOGY = HERE.parent

CORE = URIRef("https://digital_twin.org/campusDomain#")

#: the modules documented, in this order (files of the ontology folder)
MODULES = [
    "cdom.ttl",             # core: components, zones, elements, states, valid time
    "cdom-properties.ttl",  # property kinds
    "cdom-capture.ttl",     # 360° panoramas
    "cdom-meta.ttl",        # project and datasets
    "cdom-branch.ttl",      # branches (proposals)
    "cdom-study.ttl",       # studies and scenarios
    "cdom-fault.ttl",       # faults
    "cdom-fault-eval.ttl",  # evaluation of fault detection
]


RELEASE = "0.1"

_V = r"\d+\.\d+\.\d+"
#: a text that is only history: "0.9.0: new module…", "0.7.0 to 0.8.0: …"
HISTORY = re.compile(rf"^\s*{_V}(\s+to\s+{_V})?\s*:")
#: version mentions inside a text, and what they become
RULES = [
    (re.compile(rf"\s*\(\s*(?:cdom\s+)?{_V}\s*\)"), ""),                     # "(0.6.0)"
    (re.compile(rf"\(\s*(?:cdom\s+)?{_V}\s*,\s*"), "("),                     # "(0.5.0, module …)"
    (re.compile(rf",\s*{_V}\s*\)"), ")"),                                    # "(comfort profiles, 0.5.1)"
    (re.compile(rf"\(\s*(?:cdom\s+)?{_V}\s*:\s*"), "("),                     # "(cdom 0.6.0: …)"
    (re.compile(rf"(?m)^(\s*){_V}\s*:\s*(\w)"), lambda m: m.group(1) + m.group(2).upper()),  # "0.5.1: zones"
    (re.compile(rf"Deprecated in {_V}"), "Deprecated"),
    (re.compile(rf"\bSince {_V},?\s*(\w)"), lambda m: m.group(1).upper()),
    (re.compile(rf"\s+since {_V}"), ""),
    (re.compile(rf"\b(?:before|until) {_V}"), "in earlier versions"),
]
_LEFT = re.compile(rf"\b{_V}\b")


def unversioned(text: str) -> str:
    for rx, rep in RULES:
        text = rx.sub(rep, text)
    return text


def strip_versions(g: Graph) -> None:
    """The internal version numbers out of every text of the ontology."""
    dropped, left = 0, []
    for s, p, o in list(g):
        if not isinstance(o, Literal) or not isinstance(o.value, str) or not _LEFT.search(str(o)):
            continue
        g.remove((s, p, o))
        if HISTORY.match(str(o)):
            dropped += 1
            continue
        text = unversioned(str(o))
        g.add((s, p, Literal(text, lang=o.language, datatype=o.datatype)))
        if _LEFT.search(text):
            left.append(f"{s} {p}: …{text[max(0, _LEFT.search(text).start() - 40):][:90]}…")
    print(f"  version mentions removed ({dropped} history note(s) dropped)")
    for line in left:
        print(f"  warning: a version number is left in {line}")


def build(out: Path, version: str | None, imports: bool) -> Path:
    g = Graph()
    for name in MODULES:
        path = ONTOLOGY / name
        if not path.exists():
            sys.exit(f"missing module: {path}")
        g.parse(path, format="turtle")
        print(f"  read {name}")

    if (CORE, RDF.type, OWL.Ontology) not in g:
        sys.exit("the core header (owl:Ontology on the cdom namespace) was not found in cdom.ttl")

    # the modules' headers out: one ontology, the core's header
    for header in [s for s in g.subjects(RDF.type, OWL.Ontology) if s != CORE]:
        g.remove((header, None, None))
        g.remove((None, OWL.imports, header))

    release = version or RELEASE
    for p in (OWL.versionInfo, OWL.priorVersion, OWL.versionIRI):
        g.remove((CORE, p, None))
    g.add((CORE, OWL.versionInfo, Literal(release)))
    strip_versions(g)
    g.remove((CORE, DCTERMS.modified, None))
    g.add((CORE, DCTERMS.modified, Literal(dt.date.today().isoformat(), datatype=XSD.date)))
    if not imports:
        # Widoco loads the imported ontologies (BOT, SOSA, OPM, PROV, QUDT…) from the web;
        # offline, keep them as references instead
        for imported in list(g.objects(CORE, OWL.imports)):
            g.remove((CORE, OWL.imports, imported))
            g.add((CORE, DCTERMS.references, imported))

    g.bind("cdom", Namespace(str(CORE)))
    out.parent.mkdir(parents=True, exist_ok=True)
    g.serialize(out, format="turtle", encoding="utf-8")
    print(f"wrote {out} ({len(g)} triples, release {release})")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=HERE / "cdom-doc.ttl")
    ap.add_argument("--version", help=f"release number of the published edition (default {RELEASE})")
    ap.add_argument("--no-imports", action="store_true",
                    help="turn owl:imports into dcterms:references (Widoco without network)")
    args = ap.parse_args()
    build(args.out, args.version, imports=not args.no_imports)


if __name__ == "__main__":
    main()
