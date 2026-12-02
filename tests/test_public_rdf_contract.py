"""Public vocabulary and records agree on RDF value kinds and publication ownership."""

import pytest
from pyshacl import validate
from rdflib import Literal, Namespace, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS, SH, SKOS, XSD

from tests.conftest import jsonld_graph

PS = Namespace("https://publicschema.org/")


def test_literal_code_ranges_and_meanings(built_vocabulary, owl_graph):
    for prop in built_vocabulary["properties"].values():
        if prop.get("vocabulary"):
            uri = URIRef(prop["uri"])
            assert (uri, RDF.type, OWL.DatatypeProperty) in owl_graph, uri
            assert set(owl_graph.objects(uri, RDFS.range)) == {XSD.string}, uri
            assert (uri, RDF.type, OWL.ObjectProperty) not in owl_graph
            for restriction in owl_graph.subjects(OWL.onProperty, uri):
                assert set(owl_graph.objects(restriction, OWL.allValuesFrom)) <= {XSD.string}
    scheme, meaning = PS["vocab/sex"], PS["vocab/sex/female"]
    assert (PS.sex, RDFS.seeAlso, scheme) in owl_graph
    assert (scheme, RDF.type, SKOS.ConceptScheme) in owl_graph
    assert (meaning, RDF.type, SKOS.Concept) in owl_graph
    assert (meaning, SKOS.inScheme, scheme) in owl_graph
    assert (meaning, SKOS.notation, Literal("female")) in owl_graph
    assert (PS.Sex, RDF.type, OWL.Class) not in owl_graph
    assert (PS["Sex/female"], RDF.type, OWL.Class) not in owl_graph


def test_catalogue_owns_ontology_classes_and_shape_targets(
    built_vocabulary, owl_graph, shacl_graph
):
    classes = {URIRef(term["uri"]) for term in built_vocabulary["concepts"].values()}
    assert {
        node for node in owl_graph.subjects(RDF.type, OWL.Class) if isinstance(node, URIRef)
    } == classes
    assert set(shacl_graph.objects(predicate=SH.targetClass)) == classes
    assert (None, PS.external_alignments_json, None) not in owl_graph
    for proxy in (
        URIRef("http://hl7.org/fhir/R4/FhirR4AdministrativeGender/male"),
        URIRef("http://data.europa.eu/m8g/SemicEUHumanSexNAL/male"),
    ):
        assert proxy not in owl_graph.all_nodes()


def test_geojson_rdf_datatype_and_instance(built_vocabulary, shacl_graph, owl_graph):
    location = {
        "@type": "Location",
        "@context": built_vocabulary["context"]["@context"],
        "geometry": {"type": "Point", "coordinates": [2, 48]},
    }
    data = jsonld_graph(location, built_vocabulary["context"])
    subject, value = next(data.subject_objects(PS.geometry))
    assert value.datatype == RDF.JSON
    assert set(owl_graph.objects(PS.geometry, RDFS.range)) == {RDF.JSON}
    for restriction in owl_graph.subjects(OWL.onProperty, PS.geometry):
        assert set(owl_graph.objects(restriction, OWL.allValuesFrom)) <= {RDF.JSON}
    conforms, _, report = validate(data, shacl_graph=shacl_graph)
    assert conforms, report
    data.set((subject, PS.geometry, Literal("not a JSON literal")))
    conforms, report, _ = validate(data, shacl_graph=shacl_graph)
    assert not conforms
    assert (None, SH.sourceConstraintComponent, SH.DatatypeConstraintComponent) in report


@pytest.mark.parametrize(
    ("term", "concept", "expected"),
    [
        ("geometry", "Location", RDF.JSON),
        ("sp/program_ref", "sp/Enrollment", PS["sp/Program"]),
    ],
)
def test_downloaded_rdf_term_ranges_match_the_aggregate(
    built_vocabulary, owl_graph, term, concept, expected
):
    uri = PS[term]
    range_includes = URIRef("https://schema.org/rangeIncludes")
    assert set(owl_graph.objects(uri, RDFS.range)) == {expected}
    for doc_key in (f"properties/{term}.jsonld", f"concepts/{concept}.jsonld"):
        graph = jsonld_graph(built_vocabulary["jsonld_docs"][doc_key], built_vocabulary["context"])
        assert set(graph.objects(uri, range_includes)) == {expected}, doc_key


def test_decimal_slot_downloads_describe_the_accepted_rdf_numeric_types(
    built_vocabulary, owl_graph, shacl_graph
):
    term = PS.payment_amount
    type_union = owl_graph.value(term, RDFS.range)
    assert type_union is not None
    members = owl_graph.value(type_union, OWL.unionOf)
    assert members is not None
    datatypes = {XSD.decimal, XSD.integer, XSD.double}
    assert set(Collection(owl_graph, members)) == datatypes
    range_includes = URIRef("https://schema.org/rangeIncludes")
    for doc_key in ("properties/payment_amount.jsonld", "concepts/PaymentEvent.jsonld"):
        graph = jsonld_graph(built_vocabulary["jsonld_docs"][doc_key], built_vocabulary["context"])
        assert set(graph.objects(term, range_includes)) == datatypes, doc_key

    payment = {"@type": "PaymentEvent", "payment_amount": 12.5}
    graph = jsonld_graph(payment, built_vocabulary["context"])
    (literal,) = graph.objects(predicate=term)
    assert literal.datatype == XSD.double
    conforms, _, report = validate(graph, shacl_graph=shacl_graph)
    assert conforms, report


def test_occupation_taxonomy_preserves_authored_parent_code(owl_graph):
    child = PS["vocab/occupation/health_professionals_22"]
    parent = PS["vocab/occupation/professionals_2"]
    assert (child, SKOS.broader, parent) in owl_graph
    assert (child, SKOS.notation, Literal("health_professionals_22")) in owl_graph


def test_string_constraints_accept_typed_and_plain_literals(tmp_path):
    from rdflib import Graph

    from build.linkml_rdf_export import write_shacl

    composite = tmp_path / "publicschema.yaml"
    composite.write_text("""\
id: https://example.test/enum/schema
name: sample
default_prefix: sample
prefixes:
  sample: https://example.test/enum/
  linkml: https://w3id.org/linkml/
imports: [linkml:types]
classes:
  Record:
    slots: [kind, channel]
slots:
  kind:
    range: string
    equals_string: permit
  channel:
    range: string
    equals_string_in: [online, desk]
""")
    ns = Namespace("https://example.test/enum/")
    shapes = Graph().parse(write_shacl(tmp_path / "shapes.ttl", composite))
    for datatype in (None, XSD.string):
        data = Graph()
        data.add((ns.record, RDF.type, ns.Record))
        data.add((ns.record, ns.kind, Literal("permit", datatype=datatype)))
        data.add((ns.record, ns.channel, Literal("desk", datatype=datatype)))
        conforms, _, report = validate(data, shacl_graph=shapes)
        assert conforms, report
        data.set((ns.record, ns.channel, Literal("unknown", datatype=datatype)))
        assert not validate(data, shacl_graph=shapes)[0]
