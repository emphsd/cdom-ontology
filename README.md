# cdom — Campus Domain Ontology

**An open domain ontology for operational campus digital twins.**

cdom describes a campus as a digital twin uses it: sites, buildings, storeys, rooms and outdoor
zones; the elements, equipment, machines and sensors they contain; and every value that
changes over time, kept as a dated state with its provenance. It builds on the Linked
Building Data ontologies (BOT, BEO, OPM) and on the W3C PROV and SOSA ontologies rather than
replacing them.

📖 **Documentation:** https://&lt;account&gt;.github.io/cdom/ (English and French)
⬇️ **Ontology (merged, Turtle):** https://&lt;account&gt;.github.io/cdom/cdom.ttl

> Version 0.1 — draft. Terms may still change before a first stable release.

---

## Why cdom

A campus digital twin is not only a 3D model. It has to answer questions such as *what was
this room used for last year*, *who changed this value and why*, *which sensors monitor this
zone* or *what may a visitor see*. cdom gives those answers a shared model:

- **Two clocks.** *Valid time* says when a fact holds on the campus (`cdom:validFrom`,
  `cdom:validUntil`); *record time* says when the twin recorded or superseded it
  (`prov:generatedAtTime`, `prov:invalidatedAtTime`). Backdated entries, planned values and
  corrections are told apart; a mistake is retracted with a `cdom:Correction`, never by
  silently overwriting.
- **Every changing value is a state.** A component reaches a property (`opm:Property`, typed
  with a property kind such as `cdom:NetFloorArea`), whose states (`opm:PropertyState`)
  carry the values. The current one is marked `opm:CurrentPropertyState`.
- **Versioned location.** Containment in a zone, hosting by another element or being part
  of an assembly is a dated state (`cdom:HostingLocation`), so objects can move without
  losing their history. Zone topology stays in BOT.
- **Geometry by reference.** The graph says *what* a geometry is (role, kind, level of
  detail) and *where* it lives (`cdom:HasGeometrySource`): a spatial database, a model
  file, a 3D tileset. Coordinates are never stored as triples.
- **Access levels.** Each component and property kind has a level of information
  (`cdom:typeOfInformation`, `cdom:defaultAccessLevel`), so the same twin can serve
  visitors, members and administrators.
- **Sensors and operation.** Measurements, monitoring, operating ranges and operating
  profiles, with SOSA for sensors.

## Modules

| File | Content |
|---|---|
| `cdom.ttl` | Core: components, zones, elements, states, location, geometry, monitoring, valid time |
| `cdom-properties.ttl` | Property kinds (dimensions, safety, thermal, accessibility…), with units and IFC sources |
| `cdom-capture.ttl` | 360° panoramas and other captures of the campus |
| `cdom-meta.ttl` | Project and datasets: coverage, reference system, lineage, version in force |
| `cdom-branch.ttl` | Branches: proposed changes reviewed before they reach the twin |
| `cdom-study.ttl` | Studies and scenarios run on a branch |
| `cdom-fault.ttl`, `cdom-fault-eval.ttl` | Faults, detection runs and their evaluation |
| `cdom-shapes*.ttl`, `cdom-checks*.ttl` | SHACL shapes and checks for data quality |

The published documentation merges the modules into one file (`docs/build_doc.py`).

## Reused ontologies

| Prefix | Ontology | Used for |
|---|---|---|
| `bot:` | [Building Topology Ontology](https://w3id.org/bot) | sites, buildings, storeys, spaces |
| `beo:` | [Building Element Ontology](https://pi.pauwel.be/voc/buildingelement) | building element types |
| `opm:` | [Ontology for Property Management](https://w3id.org/opm) | properties and their states |
| `prov:` | [W3C PROV-O](https://www.w3.org/TR/prov-o/) | provenance, record time |
| `sosa:` | [W3C SOSA](https://www.w3.org/TR/vocab-ssn/) | sensors and observations |
| `qudt:` | [QUDT](https://qudt.org/) | units and quantity kinds |

## Example

A room whose usable area changed after a renovation in September 2025, entered in the twin
later (the valid time and the record time differ):

```turtle
@prefix cdom:   <https://digital_twin.org/campusDomain#> .
@prefix opm:    <https://w3id.org/opm#> .
@prefix prov:   <http://www.w3.org/ns/prov#> .
@prefix schema: <http://schema.org/> .
@prefix rdfs:   <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:    <http://www.w3.org/2001/XMLSchema#> .
@prefix ex:     <https://example.org/campus/> .

ex:room-B12 a cdom:Room ;
    rdfs:label "B12" ;
    cdom:HasDimensionProperty ex:room-B12-area .

ex:room-B12-area a cdom:NetFloorArea ;
    opm:hasPropertyState ex:area-1 , ex:area-2 .

# before the renovation
ex:area-1 a opm:PropertyState ;
    schema:value 42.0 ;
    cdom:validUntil "2025-09-01T00:00:00Z"^^xsd:dateTime ;
    prov:generatedAtTime "2024-03-10T09:00:00Z"^^xsd:dateTime .

# after the renovation, recorded in January 2026
ex:area-2 a opm:PropertyState , opm:CurrentPropertyState ;
    schema:value 48.5 ;
    cdom:validFrom "2025-09-01T00:00:00Z"^^xsd:dateTime ;
    prov:generatedAtTime "2026-01-15T14:20:00Z"^^xsd:dateTime .
```

*The area of B12 on 1 June 2025* is the state whose valid time holds then (42 m²);
*what the twin knew on 1 December 2025* is read with the record time (still 42 m²).

## Building the documentation

The documentation is generated with [Widoco](https://github.com/dgarijo/Widoco) and
published on GitHub Pages by `.github/workflows/docs.yml` on every push to `main`.

Locally (Windows):

```bat
python -m pip install rdflib
cd docs
make_docs.bat            :: needs Java and the Widoco jar in docs\
```

Then open `docs\site\index-en.html`.

## Context

cdom was developed for the digital twin of the campus of the École Hassania des Travaux
Publics (EHTP, Casablanca), as part of an end-of-studies project in the EHTP / Géodata Paris
double degree. The repository contains the ontology only: no campus data is published here.

## Licence

[Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).
You may reuse and adapt the ontology, including commercially, provided you credit it.

## Citation

> Lefriyekh, Y. (2027). *cdom — Campus Domain Ontology* (version 0.1).
> https://&lt;account&gt;.github.io/cdom/
