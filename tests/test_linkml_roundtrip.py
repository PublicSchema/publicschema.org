"""Cross-check authored LinkML identities through both published RDF entry points."""

from linkml_runtime.utils.schemaview import SchemaView
from rdflib import Graph, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS

from build.rdf_export_legacy import build_turtle
from tests.conftest import SCHEMA_DIR


def test_catalogue_term_documents_and_vocabulary_share_class_iris_and_hierarchy(
    built_vocabulary, owl_graph
):
    catalogue = Graph().parse(data=build_turtle(built_vocabulary), format="turtle")
    concepts = built_vocabulary["concepts"]
    class_iris = {URIRef(concept["uri"]) for concept in concepts.values()}
    assert set(catalogue.subjects(RDF.type, RDFS.Class)) == class_iris
    assert {
        node for node in owl_graph.subjects(RDF.type, OWL.Class) if isinstance(node, URIRef)
    } == class_iris

    for graph in (catalogue, owl_graph):
        actual = {
            (subject, parent)
            for subject, parent in graph.subject_objects(RDFS.subClassOf)
            if subject in class_iris and isinstance(parent, URIRef)
        }
        expected = {
            (URIRef(concept["uri"]), URIRef(concepts[parent]["uri"]))
            for concept in concepts.values()
            for parent in concept.get("supertypes", [])
        }
        assert actual == expected


def test_authored_mapping_reaches_public_rdf_as_a_reference(built_vocabulary, owl_graph):
    view = SchemaView(str(SCHEMA_DIR / "publicschema.yaml"))
    subject = URIRef(view.get_uri("Person", expand=True))
    target = URIRef("http://www.w3.org/ns/person#Person")
    assert str(target) in {
        view.expand_curie(uri) for uri in view.get_class("Person").exact_mappings
    }
    doc = built_vocabulary["jsonld_docs"]["concepts/Person.jsonld"]
    catalogue = Graph().parse(
        data=build_turtle({**built_vocabulary, "jsonld_docs": {"concepts/Person.jsonld": doc}}),
        format="turtle",
    )
    for graph in (catalogue, owl_graph):
        assert (subject, RDFS.seeAlso, target) in graph
        assert (subject, SKOS.exactMatch, target) not in graph
        assert (subject, OWL.equivalentClass, target) not in graph
