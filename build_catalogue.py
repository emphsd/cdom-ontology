"""cdom property catalogue → ontology files, shapes and converter mapping.

    python build_catalogue.py property_catalogue.yaml out/ [cdom.ttl]

Writes into out/:
    cdom-properties.ttl       property kinds, category link predicates, annotations
    cdom-vocab.ttl            controlled values (SKOS), raw IFC spellings as hidden labels
    cdom-shapes.ttl           SHACL enforced by GraphDB: link, one current state, datatype
    cdom-shapes-review.ttl    SHACL review checks (sh:Warning): allowed values, ranges, units,
                              formats, retired links; run as a report, never loaded as shapes
    cdom-mapping.json         converter mapping: kinds, by_pset_property, by_element
    cdom.ttl                  (with the third argument) that file with the generated block
                              between its markers replaced, or appended when it has none

The catalogue is checked first; nothing is written when it is wrong (unknown link or
scheme, a synonym shared by two terms, a range on a non-numeric kind…).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

CDOM = "https://digital_twin.org/campusDomain#"
VALUE_KINDS = {"boolean", "quantity", "count", "enumeration", "identifier", "code", "text"}
DATATYPES = {"boolean": "xsd:boolean", "quantity": "xsd:decimal", "count": "xsd:integer",
             "enumeration": "xsd:string", "identifier": "xsd:string", "code": "xsd:string", "text": "xsd:string"}
ACCESS = {"Public", "Restricted for users", "Only for admins"}
#: links removed from cdom: a review check warns about data still using them
RETIRED_LINKS = {"HasManufacturerProperty": ("0.4.0", "HasTechnicalProperty")}
NAME = re.compile(r"^[A-Z][A-Za-z0-9]*$")
UNIT = re.compile(r"^[A-Za-z0-9_-]+$")
SOURCE = re.compile(r"^[A-Za-z0-9_]+\|[A-Za-z0-9_]+$")
BEGIN = "# >>> generated: property catalogue (build_catalogue.py) — do not edit inside"
END = "# <<< generated: property catalogue"
LINE = "#" * 65


class CatalogueError(Exception):
    pass


# --------------------------------------------------------------------------- turtle helpers

def lit(text: str, lang: str | None = None) -> str:
    s = str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{s}"' + (f"@{lang}" if lang else "")


def number(x) -> str:
    return str(int(x)) if float(x) == int(float(x)) else str(x)


def block(subject: str, lines: list[str]) -> str:
    """A subject and its predicate lines: ' ;' between them, ' .' after the last."""
    return subject + "\n" + " ;\n".join("    " + line for line in lines) + " .\n"


def labels(d: dict | None) -> list[tuple[str, str]]:
    """{en: [...], fr: [...]} → [(text, lang)], English first."""
    d = d or {}
    out = []
    for lang in ("en", "fr"):
        out += [(t, lang) for t in d.get(lang) or []]
    for lang, ts in d.items():
        if lang not in ("en", "fr"):
            out += [(t, lang) for t in ts or []]
    return out


def joined(items: list[str]) -> str:
    return " , ".join(items)


# --------------------------------------------------------------------------- reading and checking

def load(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as f:
        cat = yaml.safe_load(f)
    check(cat)
    return cat


def kind_unit(p: dict) -> str | None:
    return p.get("unit") if p.get("value_kind") == "quantity" else None


def datatype(p: dict) -> str:
    return p.get("datatype") or DATATYPES[p["value_kind"]]


def check(cat: dict) -> None:
    problems: list[str] = []
    meta = cat.get("meta") or {}
    for key in ("ontology_iri", "imports", "version", "mapping_id"):
        if not meta.get(key):
            problems.append(f"meta.{key} is missing")
    categories = cat.get("categories") or {}
    schemes = cat.get("schemes") or {}
    kinds: dict[str, dict] = {}
    for c, d in categories.items():
        d = d or {}
        if not NAME.match(c):
            problems.append(f"category {c}: not a PascalCase name")
        if not d.get("existing") and not (d.get("label") or {}).get("en"):
            problems.append(f"category {c}: a new category needs label.en")
    for n, p in enumerate(cat.get("properties") or [], start=1):
        k = p.get("kind")
        where = f"property {k or '#' + str(n)}"
        if not k or not NAME.match(k):
            problems.append(f"{where}: kind must be a PascalCase name")
            continue
        if k in kinds:
            problems.append(f"{where}: declared twice")
        kinds[k] = p
        if p.get("link") not in categories:
            problems.append(f"{where}: link {p.get('link')!r} is not in categories")
        if p.get("value_kind") not in VALUE_KINDS:
            problems.append(f"{where}: value_kind must be one of {', '.join(sorted(VALUE_KINDS))}")
            continue
        if not p.get("existing"):
            if not (p.get("label") or {}).get("en") or not (p.get("label") or {}).get("fr"):
                problems.append(f"{where}: a new kind needs label.en and label.fr")
            if not p.get("comment"):
                problems.append(f"{where}: a new kind needs a comment")
        vk = p["value_kind"]
        if vk == "enumeration" and p.get("scheme") not in schemes:
            problems.append(f"{where}: an enumeration needs a scheme from schemes")
        if p.get("scheme") and vk != "enumeration":
            problems.append(f"{where}: only an enumeration has a scheme")
        if vk == "quantity" and not p.get("unit"):
            problems.append(f"{where}: a quantity needs a unit")
        if p.get("unit") and vk != "quantity":
            problems.append(f"{where}: only a quantity has a unit")
        if p.get("unit") and not UNIT.match(str(p["unit"])):
            problems.append(f"{where}: unit {p['unit']!r} is not a QUDT unit name (M2, KiloW, W-PER-M2-K…)")
        if p.get("quantity_kind") and not UNIT.match(str(p["quantity_kind"])):
            problems.append(f"{where}: quantity_kind {p['quantity_kind']!r} is not a QUDT quantity kind name")
        if "range" in p:
            r = p["range"]
            if vk not in ("quantity", "count"):
                problems.append(f"{where}: only a quantity or a count has a range")
            elif not (isinstance(r, list) and len(r) == 2 and all(isinstance(x, (int, float)) for x in r) and r[0] <= r[1]):
                problems.append(f"{where}: range must be [min, max] with min <= max")
        if p.get("pattern"):
            try:
                re.compile(p["pattern"])
            except re.error as e:
                problems.append(f"{where}: pattern does not compile ({e})")
        if p.get("access", "Public") not in ACCESS:
            problems.append(f"{where}: access must be one of {', '.join(sorted(ACCESS))}")
        for s in p.get("sources") or []:
            if not SOURCE.match(str(s)):
                problems.append(f"{where}: source {s!r} is not \"Pset_Name|Property\"")
        for key in ("applies_to", "applies_to_class"):
            v = p.get(key)
            if v is not None and not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
                problems.append(f"{where}: {key} is a list of class names")
    for k, p in kinds.items():
        d = p.get("derived_from")
        if d and d not in kinds:
            problems.append(f"property {k}: derived_from {d!r} is not a kind of the catalogue")
    used = {}
    for k, p in kinds.items():
        if p.get("scheme"):
            if p["scheme"] in used:
                problems.append(f"scheme {p['scheme']}: used by {used[p['scheme']]} and {k}")
            used[p["scheme"]] = k
    for s, d in schemes.items():
        if s not in used:
            problems.append(f"scheme {s}: no enumeration kind uses it")
        concepts = d.get("concepts") or {}
        values = {}
        for c, v in concepts.items():
            if not v.get("value"):
                problems.append(f"scheme {s}, concept {c}: value is missing")
            elif v["value"] in values:
                problems.append(f"scheme {s}: value {v['value']!r} is used by {values[v['value']]} and {c}")
            values[v.get("value")] = c
            if v.get("broader") and v["broader"] not in concepts:
                problems.append(f"scheme {s}, concept {c}: broader {v['broader']!r} is not a concept of the scheme")
        for coll, cd in (d.get("collections") or {}).items():
            for m in cd.get("members") or []:
                if m not in concepts:
                    problems.append(f"scheme {s}, collection {coll}: {m!r} is not a concept of the scheme")
    for e in cat.get("element_classes") or []:
        if e.get("kind_from_name") not in kinds or not kinds[e["kind_from_name"]].get("scheme"):
            problems.append(f"element_classes {e.get('class')}: kind_from_name must be an enumeration kind")
    if not problems:
        problems += synonym_clashes(cat)
    if problems:
        raise CatalogueError("\n".join(problems))


def synonym_clashes(cat: dict) -> list[str]:
    """A word people say must point to one term: kinds' labels and synonyms, concepts' labels
    and synonyms (hidden labels are raw spellings, not words people say)."""
    seen: dict[str, set[str]] = {}

    def say(text: str, term: str) -> None:
        seen.setdefault(text.strip().lower(), set()).add(term)

    for p in cat.get("properties") or []:
        term = "kind " + p["kind"]
        for t, _ in labels(p.get("label") and {l: [v] for l, v in p["label"].items()}):
            say(t, term)
        for t, _ in labels(p.get("altLabels")) + labels(p.get("extra_altLabels")):
            say(t, term)
    for s, d in (cat.get("schemes") or {}).items():
        for c, v in (d.get("concepts") or {}).items():
            term = f"value {s}.{c}"
            for t in [v.get("value"), v.get("fr")] + list(v.get("alt") or []):
                if t:
                    say(t, term)
    return [f"synonym {t!r} points to several terms: {', '.join(sorted(terms))}"
            for t, terms in sorted(seen.items()) if len(terms) > 1]


# --------------------------------------------------------------------------- cdom-properties.ttl

ANNOTATIONS = '''{line}
#  Annotations used by the KGQA resolver
{line}

cdom:defaultUnit
    a owl:AnnotationProperty ;
    rdfs:label "default unit"@en ;
    rdfs:comment "QUDT unit of the normalised values of a property kind."@en .

cdom:quantityKind
    a owl:AnnotationProperty ;
    rdfs:label "quantity kind"@en ;
    rdfs:comment "QUDT quantity kind of a property kind."@en .

cdom:valueScheme
    a owl:AnnotationProperty ;
    rdfs:label "value scheme"@en ;
    rdfs:comment "SKOS concept scheme listing the allowed values of a property kind."@en .

cdom:appliesToIfcClass
    a owl:AnnotationProperty ;
    rdfs:label "applies to IFC class"@en ;
    rdfs:comment "IFC class of the components that carry this property kind."@en .

cdom:appliesToCampusClass
    a owl:AnnotationProperty ;
    rdfs:label "applies to campus class"@en ;
    rdfs:comment "cdom class of the components that carry this property kind, for components that do not come from IFC (GIS imports, editor additions). Not cdom:appliesToClass, which says which machines an operating profile is for."@en .

cdom:sourceIfcProperty
    a owl:AnnotationProperty ;
    rdfs:label "source IFC property"@en ;
    rdfs:comment "\\"PropertySet|Property\\" of the IFC properties mapped to this kind."@en .

cdom:derivableFrom
    a owl:AnnotationProperty ;
    rdfs:label "derivable from"@en ;
    rdfs:comment "How the same fact can be obtained from the graph; the KGQA layer should prefer it."@en .

cdom:derivedFromKind
    a owl:AnnotationProperty ;
    rdfs:label "derived from kind"@en ;
    rdfs:comment "Property kind this kind is computed from by the normaliser."@en .

'''.format(line=LINE)


def properties_body(cat: dict) -> str:
    """Everything after the ontology header: annotations, new categories, kinds."""
    parts = [ANNOTATIONS, f"{LINE}\n#  Category link predicates\n{LINE}\n\n"]
    for c, d in (cat.get("categories") or {}).items():
        d = d or {}
        if d.get("existing"):
            continue
        lab = d["label"]
        lines = ["a owl:ObjectProperty", "rdfs:subPropertyOf cdom:HasRelativeDataProperty",
                 "rdfs:label " + joined([lit(t, l) for t, l in labels({k: [v] for k, v in lab.items()})])]
        if d.get("comment"):
            lines.append("rdfs:comment " + lit(d["comment"], "en"))
        lines += ["rdfs:range opm:Property", "cdom:statePattern cdom:TwoHop"]
        parts.append(block("cdom:" + c, lines) + "\n")
    parts.append(f"{LINE}\n#  Property kinds\n{LINE}\n\n")
    for p in cat.get("properties") or []:
        parts.append(kind_block(p))
    return "".join(parts)


def kind_block(p: dict) -> str:
    k = p["kind"]
    alts = labels(p.get("altLabels")) + labels(p.get("extra_altLabels"))
    tail = []
    if alts:
        tail.append("skos:altLabel " + joined([lit(t, l) for t, l in alts]))
    if p.get("sources"):
        tail.append("cdom:sourceIfcProperty " + joined([lit(s) for s in p["sources"]]))
    if p.get("scheme"):
        tail.append("cdom:valueScheme cdom:" + p["scheme"])
    if p.get("applies_to_class"):
        tail.append("cdom:appliesToCampusClass " + joined(["cdom:" + c for c in p["applies_to_class"]]))
    if p.get("existing"):
        if not tail:
            return ""
        return f"# cdom:{k} is defined in cdom.ttl; additions only.\n" + block("cdom:" + k, tail) + "\n"
    lab = p["label"]
    lines = ["a owl:Class", "rdfs:subClassOf opm:Property",
             "rdfs:label " + joined([lit(t, l) for t, l in labels({x: [v] for x, v in lab.items()})]),
             "rdfs:comment " + lit(p["comment"], "en"),
             "cdom:categoryLink cdom:" + p["link"],
             "cdom:valueDatatype " + datatype(p),
             "cdom:defaultAccessLevel " + lit(p.get("access", "Public"))]
    if kind_unit(p):
        lines.append("cdom:defaultUnit unit:" + p["unit"])
    if p.get("quantity_kind"):
        lines.append("cdom:quantityKind quantitykind:" + p["quantity_kind"])
    if p.get("applies_to"):
        lines.append("cdom:appliesToIfcClass " + joined([lit(c) for c in p["applies_to"]]))
    if p.get("derivable"):
        lines.append("cdom:derivableFrom " + lit(p["derivable"], "en"))
    if p.get("derived_from"):
        lines.append("cdom:derivedFromKind cdom:" + p["derived_from"])
    return block("cdom:" + k, lines + tail) + "\n"


def properties_ttl(cat: dict) -> str:
    m = cat["meta"]
    head = """@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix opm: <https://w3id.org/opm#> .
@prefix qudt: <http://qudt.org/schema/qudt/> .
@prefix unit: <http://qudt.org/vocab/unit/> .
@prefix quantitykind: <http://qudt.org/vocab/quantitykind/> .
@prefix cdom: <https://digital_twin.org/campusDomain#> .

"""
    onto = block(f"<{m['ontology_iri']}>", [
        "a owl:Ontology",
        'dct:title "cdom property kinds (campus EHTP)"@en',
        "owl:versionInfo " + lit(m["version"]),
        f"owl:imports <{m['imports']}>",
        'dct:description "Property kinds and category link predicates generated from property_catalogue.yaml. Do not edit by hand."@en',
    ])
    return head + onto + "\n" + properties_body(cat)


def merge_into(cdom_ttl: str, cat: dict) -> str:
    body = BEGIN + "\n\n" + properties_body(cat) + END
    if BEGIN in cdom_ttl and END in cdom_ttl:
        s, e = cdom_ttl.index(BEGIN), cdom_ttl.index(END) + len(END)
        return cdom_ttl[:s] + body + cdom_ttl[e:]
    return cdom_ttl.rstrip("\n") + "\n\n" + body + "\n"


# --------------------------------------------------------------------------- cdom-vocab.ttl

def scheme_kinds(cat: dict) -> dict[str, str]:
    return {p["scheme"]: p["kind"] for p in cat.get("properties") or [] if p.get("scheme")}


def vocab_ttl(cat: dict) -> str:
    m = cat["meta"]
    out = ["""@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix cdom: <https://digital_twin.org/campusDomain#> .

"""]
    vocab_iri = m["ontology_iri"].rsplit("/", 1)[0] + "/vocab"
    out.append(block(f"<{vocab_iri}>", [
        "a owl:Ontology",
        'dct:title "cdom controlled values"@en',
        "owl:versionInfo " + lit(m["version"]),
        'dct:description "Allowed values of the cdom property kinds that point here with cdom:valueScheme. '
        'skos:notation is the value written in schema:value; prefLabel and altLabel are what people say; '
        'hiddenLabel are other raw spellings found in IFC files. Generated from property_catalogue.yaml."@en',
    ]) + "\n")
    owners = scheme_kinds(cat)
    for s, d in (cat.get("schemes") or {}).items():
        kind = owners[s]
        concepts = d.get("concepts") or {}
        iri = {c: f"cdom:{kind}_{c}" for c in concepts}
        tops = [c for c, v in concepts.items() if not v.get("broader")]
        out.append(block("cdom:" + s, [
            "a skos:ConceptScheme",
            "skos:prefLabel " + joined([lit(t, l) for t, l in labels({x: [v] for x, v in d["label"].items()})]),
            "dct:subject cdom:" + kind,
            "skos:hasTopConcept " + joined([iri[c] for c in tops]),
        ]) + "\n")
        ifc_of: dict[str, list[str]] = {c: [] for c in concepts}
        for coll, cd in (d.get("collections") or {}).items():
            lines = ["a skos:Collection",
                     "skos:prefLabel " + joined([lit(t, l) for t, l in labels({x: [v] for x, v in cd["label"].items()})])]
            if cd.get("applies_to"):
                lines.append("cdom:appliesToIfcClass " + lit(cd["applies_to"]))
                for mem in cd.get("members") or []:
                    if cd["applies_to"] not in ifc_of[mem]:
                        ifc_of[mem].append(cd["applies_to"])
            lines.append("skos:member " + joined([iri[mem] for mem in cd.get("members") or []]))
            out.append(block(f"cdom:{s}_{coll}", lines) + "\n")
        if d.get("applies_to"):
            for c in concepts:
                ifc_of[c] = [d["applies_to"]] if isinstance(d["applies_to"], str) else list(d["applies_to"])
        narrower = {c: [x for x, v in concepts.items() if v.get("broader") == c] for c in concepts}
        for c, v in concepts.items():
            lines = ["a skos:Concept", "skos:inScheme cdom:" + s]
            lines.append(f"skos:broader {iri[v['broader']]}" if v.get("broader") else "skos:topConceptOf cdom:" + s)
            if narrower[c]:
                lines.append("skos:narrower " + joined([iri[x] for x in narrower[c]]))
            lines.append("skos:notation " + lit(v["value"]))
            pref = [(v["value"], "en")] + ([(v["fr"], "fr")] if v.get("fr") else [])
            lines.append("skos:prefLabel " + joined([lit(t, l) for t, l in pref]))
            if v.get("alt"):
                lines.append("skos:altLabel " + joined([lit(t, "en") for t in v["alt"]]))
            hidden = [r for r in v.get("raw") or [] if r not in (v["value"], v.get("fr"))]
            if hidden:
                lines.append("skos:hiddenLabel " + joined([lit(h) for h in hidden]))
            if ifc_of[c]:
                lines.append("cdom:appliesToIfcClass " + joined([lit(x) for x in ifc_of[c]]))
            if d.get("applies_to_class"):
                lines.append("cdom:appliesToCampusClass " + joined(["cdom:" + x for x in d["applies_to_class"]]))
            out.append(block(iri[c], lines) + "\n")
    return "".join(out)


# --------------------------------------------------------------------------- shapes

SHAPES_HEAD = """@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix schema: <http://schema.org/> .
@prefix opm: <https://w3id.org/opm#> .
@prefix qudt: <http://qudt.org/schema/qudt/> .
@prefix unit: <http://qudt.org/vocab/unit/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix cdom: <https://digital_twin.org/campusDomain#> .

# Generated from property_catalogue.yaml by build_catalogue.py — do not edit.
"""


def prop(lines: list[str]) -> str:
    return "sh:property [\n" + " ;\n".join("        " + x for x in lines) + "\n    ]"


def shape(subject: str, head: list[str], props: list[str]) -> str:
    return subject + "\n" + " ;\n".join("    " + x for x in head + props) + " .\n\n"


def state_shape(dt: str) -> str:
    """The shape a state of a kind with datatype `dt` must match: its schema:value has that
    datatype. Kinds point to it with sh:node from opm:hasPropertyState, instead of
    sh:datatype on the sequence path (opm:hasPropertyState schema:value): GraphDB 11.5
    (rdf4j's ShaclSail) fails on the latter with a NullPointerException in DatatypeFilter."""
    return "cdom:State" + dt.split(":")[1][0].upper() + dt.split(":")[1][1:] + "Shape"


def shapes_ttl(cat: dict) -> str:
    out = [SHAPES_HEAD, "# Enforced by GraphDB: load in the repository's SHACL shapes graph.\n\n"]
    used = sorted({datatype(p) for p in cat.get("properties") or []})
    for dt in used:
        out.append(shape(state_shape(dt), ["a sh:NodeShape"], [
            prop(["sh:path schema:value", f"sh:datatype {dt}",
                  f'sh:message "This state\'s value is an {dt}."@en'])]))
    for p in cat.get("properties") or []:
        k, link, dt = p["kind"], p["link"], datatype(p)
        out.append(shape(f"cdom:{k}Shape", ["a sh:NodeShape", f"sh:targetClass cdom:{k}"], [
            prop([f"sh:path [ sh:inversePath cdom:{link} ]", "sh:minCount 1",
                  f'sh:message "A cdom:{k} is attached to its component with cdom:{link}."@en']),
            prop(["sh:path opm:hasPropertyState", "sh:qualifiedValueShape [ sh:class opm:CurrentPropertyState ]",
                  "sh:qualifiedMaxCount 1", f'sh:message "A cdom:{k} has at most one current state."@en']),
            prop(["sh:path opm:hasPropertyState", f"sh:node {state_shape(dt)}",
                  f'sh:message "The value of a cdom:{k} is an {dt}."@en']),
        ]))
    return "".join(out)


def review_ttl(cat: dict) -> str:
    out = [SHAPES_HEAD, "# Review checks (sh:Warning): run as a report, do NOT load in the SHACL shapes graph.\n\n"]
    for old, (version, new) in RETIRED_LINKS.items():
        out.append(shape(f"cdom:Retired{old}Shape",
                         ["a sh:NodeShape", f"sh:targetSubjectsOf cdom:{old}", "sh:severity sh:Warning"],
                         [prop([f"sh:path cdom:{old}", "sh:maxCount 0",
                                f'sh:message "cdom:{old} was removed in {version}: use cdom:{new}."@en'])]))
    schemes = cat.get("schemes") or {}
    value = "sh:path ( opm:hasPropertyState schema:value )"
    for p in cat.get("properties") or []:
        k, vk, props = p["kind"], p["value_kind"], []
        if p.get("scheme"):
            values = " ".join(lit(c["value"]) for c in (schemes[p["scheme"]].get("concepts") or {}).values())
            props.append(prop([value, f"sh:in ( {values} )",
                               f'sh:message "The value of a cdom:{k} is not in cdom:{p["scheme"]} '
                               f'(add it to the vocabulary or fix the source)."@en', "sh:severity sh:Warning"]))
        if p.get("pattern"):
            example = f" (e.g. {p['pattern_example']})" if p.get("pattern_example") else ""
            props.append(prop([value, "sh:pattern " + lit(p["pattern"]),
                               f'sh:message "The value of a cdom:{k} does not have the expected format{example}."@en',
                               "sh:severity sh:Warning"]))
        if vk in ("quantity", "count"):
            lo, hi = (p.get("range") or [0, None])
            lines = [value, f"sh:minInclusive {number(lo)}"]
            if hi is not None:
                lines.append(f"sh:maxInclusive {number(hi)}")
                says = f"is between {number(lo)} and {number(hi)}"
            else:
                says = f"is at least {number(lo)}"
            props.append(prop(lines + [f'sh:message "The value of a cdom:{k} {says}."@en', "sh:severity sh:Warning"]))
        if kind_unit(p):
            u = "unit:" + p["unit"]
            props.append(prop(["sh:path ( opm:hasPropertyState qudt:unit )", f"sh:in ( {u} )",
                               f'sh:message "A cdom:{k} is expressed in {u}; the source unit could not be converted."@en',
                               "sh:severity sh:Warning"]))
        if props:
            out.append(shape(f"cdom:{k}ReviewShape", ["a sh:NodeShape", f"sh:targetClass cdom:{k}"], props))
    return "".join(out)


# --------------------------------------------------------------------------- cdom-mapping.json

def mapping(cat: dict) -> dict:
    m = cat["meta"]
    schemes = cat.get("schemes") or {}
    props = cat.get("properties") or []
    derived = {}
    for p in props:
        if p.get("derived_from"):
            d = {"kind": p["kind"], "take": "trailing_integer", "datatype": datatype(p).split(":")[1]}
            if kind_unit(p):
                d["unit"] = "unit:" + p["unit"]
            derived.setdefault(p["derived_from"], []).append(d)

    def spellings(scheme: str, names: bool = False) -> dict[str, str]:
        out = {}
        for c in (schemes[scheme].get("concepts") or {}).values():
            for t in [c["value"], c.get("fr")] + list(c.get("ifc_names" if names else "raw") or []):
                if t:
                    out.setdefault(t, c["value"])
        return dict(sorted(out.items()))

    by_pset = {}
    for p in props:
        for s in p.get("sources") or []:
            e = {"kind": p["kind"]}
            if p.get("access", "Public") != "Public":
                e["access"] = p["access"]
            e["datatype"] = datatype(p).split(":")[1]
            if kind_unit(p):
                e["unit"] = "unit:" + p["unit"]
            if p.get("scheme"):
                e["values"] = spellings(p["scheme"])
            if p["kind"] in derived:
                e["derive"] = derived[p["kind"]]
            by_pset[s] = e
    kinds_by_name = {p["kind"]: p for p in props}
    by_element = {}
    for ec in cat.get("element_classes") or []:
        kp = kinds_by_name[ec["kind_from_name"]]
        concepts = (schemes[kp["scheme"]].get("concepts") or {}).values()
        predefined = {}
        for c in concepts:
            for t in c.get("ifc_predefined") or []:
                predefined.setdefault(t, c["value"])
        for ifc in ec["ifc"]:
            by_element[ifc.upper()] = {"class": ec["class"], "kind": ec["kind_from_name"],
                                       "names": spellings(kp["scheme"], names=True),
                                       "predefined": dict(sorted(predefined.items()))}
    return {"mapping_id": m["mapping_id"], "mapping_version": m["version"], "extends": m.get("mapping_extends"),
            "kinds": dict(sorted((p["kind"], p["link"]) for p in props)),
            "by_pset_property": dict(sorted(by_pset.items())),
            "by_element": dict(sorted(by_element.items()))}


# --------------------------------------------------------------------------- main

def build(cat: dict) -> dict[str, str]:
    return {
        "cdom-properties.ttl": properties_ttl(cat),
        "cdom-vocab.ttl": vocab_ttl(cat),
        "cdom-shapes.ttl": shapes_ttl(cat),
        "cdom-shapes-review.ttl": review_ttl(cat),
        "cdom-mapping.json": json.dumps(mapping(cat), indent=2, ensure_ascii=False) + "\n",
    }


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 3):
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    try:
        cat = load(argv[0])
    except CatalogueError as e:
        print("not built, the catalogue has problems:\n" + str(e), file=sys.stderr)
        return 1
    out = Path(argv[1])
    out.mkdir(parents=True, exist_ok=True)
    files = build(cat)
    endings = {name: "\n" for name in files}
    if len(argv) == 3:
        raw = Path(argv[2]).read_bytes()
        files["cdom.ttl"] = merge_into(raw.decode("utf-8-sig").replace("\r\n", "\n"), cat)
        endings["cdom.ttl"] = "\r\n" if b"\r\n" in raw else "\n"  # keep the file's line endings
    for name, text in files.items():
        (out / name).write_text(text, encoding="utf-8", newline=endings[name])
    kinds = cat.get("properties") or []
    print(f"catalogue {cat['meta']['version']}: {len(kinds)} kinds "
          f"({sum(1 for p in kinds if not p.get('existing'))} defined here), "
          f"{len(cat.get('schemes') or {})} schemes → {out}/: {', '.join(files)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
