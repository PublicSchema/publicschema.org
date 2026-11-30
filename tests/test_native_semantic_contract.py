"""Native identity, participation and typed-reference semantics in published exports."""

import jsonschema
import pytest
from pyshacl import validate
from rdflib import Namespace, URIRef
from rdflib.namespace import RDFS, SKOS

from tests.conftest import jsonld_graph

PS = Namespace("https://publicschema.org/")


def test_alternate_name_is_not_a_preferred_name_alias(built_vocabulary, owl_graph):
    context = built_vocabulary["context"]["@context"]
    assert "alternateName" not in context
    assert (
        PS.preferred_name,
        SKOS.exactMatch,
        URIRef("http://schema.org/alternateName"),
    ) not in owl_graph
    assert "schema-org" in built_vocabulary["properties"]["preferred_name"]["external_equivalents"]


@pytest.mark.parametrize("fact", ["birth", "death"])
@pytest.mark.parametrize("value", ["1980", "1980-09", "1980-09-20"])
def test_person_preserves_known_date_precision(
    built_vocabulary, schema_registry, shacl_graph, subclass_hierarchy, fact, value
):
    slot = f"date_of_{fact}_known"
    data = {"@id": "https://example.org/person", "@type": "Person", slot: value}
    validator = jsonschema.Draft202012Validator(
        built_vocabulary["concept_schemas"]["Person"], registry=schema_registry
    )
    assert slot in validator.schema["properties"]
    validator.validate(data)
    graph = jsonld_graph(data, built_vocabulary["context"])
    conforms, _, report = validate(graph, shacl_graph=shacl_graph, ont_graph=subclass_hierarchy)
    assert conforms, report
    assert str(graph.value(URIRef(data["@id"]), PS[slot])) == value


@pytest.mark.parametrize("fact", ["birth", "death"])
def test_exact_day_predicates_and_legacy_input_remain_date_typed(
    built_vocabulary, schema_registry, fact
):
    slot = f"date_of_{fact}"
    schema = built_vocabulary["concept_schemas"]["Person"]
    validator = jsonschema.Draft202012Validator(
        schema, registry=schema_registry, format_checker=jsonschema.FormatChecker()
    )
    validator.validate({slot: "1980-09-20"})
    with pytest.raises(jsonschema.ValidationError):
        validator.validate({slot: "1980"})
    assert built_vocabulary["properties"][slot]["type"] == "date"
    cp = built_vocabulary["properties"][slot]["external_equivalents"]["semic"]
    assert cp["match"] == "close" and "precision" in cp["note"]


@pytest.mark.parametrize(
    "value",
    ["1980-13", "1980-00", "80", "1980-09-00", "1980-09-32", " 1980", "1980-09-20T00:00:00Z"],
)
def test_reduced_precision_date_rejects_malformed_values(built_vocabulary, schema_registry, value):
    validator = jsonschema.Draft202012Validator(
        built_vocabulary["concept_schemas"]["Person"], registry=schema_registry
    )
    with pytest.raises(jsonschema.ValidationError):
        validator.validate({"date_of_birth_known": value})


@pytest.mark.parametrize(
    "kind,allowed",
    [
        ("Person", True),
        ("Household", True),
        ("Organization", True),
        ("SoftwareAgent", False),
        ("Program", False),
    ],
)
def test_eligibility_applicant_is_the_assessed_party_in_resolved_graph(
    built_vocabulary, shacl_graph, subclass_hierarchy, kind, allowed
):
    data = [
        {
            "@id": "https://example.org/decision",
            "@type": "EligibilityDecision",
            "applicant": "https://example.org/subject",
        },
        {"@id": "https://example.org/subject", "@type": kind},
    ]
    graph = jsonld_graph(data, built_vocabulary["context"])
    conforms, _, _ = validate(graph, shacl_graph=shacl_graph, ont_graph=subclass_hierarchy)
    assert conforms is allowed
    assert built_vocabulary["properties"]["applicant"]["type"] == "concept:Party"


def test_enrollment_is_standing_participation_with_qualified_status_history(
    built_vocabulary, owl_graph
):
    enrollment = built_vocabulary["concepts"]["sp/Enrollment"]
    assert not enrollment["supertypes"]
    assert (PS["sp/Enrollment"], RDFS.subClassOf, PS.Event) not in owl_graph
    schema = built_vocabulary["concept_schemas"]["sp/Enrollment"]
    assert {
        "identifiers",
        "enrollment_status_history",
        "enrollment_status",
        "is_enrolled",
    } <= schema["properties"].keys()
    assertion = built_vocabulary["concept_schemas"]["sp/EnrollmentStatusAssertion"]
    assert {
        "enrollment_ref",
        "enrollment_status",
        "effective_at",
        "recorded_at",
        "authority",
    } <= assertion["properties"].keys()


def test_identifier_is_unqualified_and_has_no_exact_adms_claim(built_vocabulary, owl_graph):
    assert (
        PS.Identifier,
        SKOS.exactMatch,
        URIRef("http://www.w3.org/ns/adms#Identifier"),
    ) not in owl_graph
    assert (
        PS.Identifier,
        RDFS.seeAlso,
        URIRef("http://www.w3.org/ns/adms#Identifier"),
    ) in owl_graph
    assert (
        built_vocabulary["concepts"]["Identifier"]["external_equivalents"]["semic"]["match"]
        == "close"
    )
    for lang in ("en", "fr", "es"):
        assert (
            "IdentifierAssignment" in built_vocabulary["concepts"]["Identifier"]["definition"][lang]
        )
        assert (
            "IdentifierAssignment"
            in built_vocabulary["properties"]["identifiers"]["definition"][lang]
        )


def test_actor_receiver_and_relationship_definitions_match_their_ranges(built_vocabulary):
    for language in ("en", "fr", "es"):
        agent = built_vocabulary["concepts"]["Agent"]["definition"][language]
        assert "Person" in agent and "Organization" in agent
        relationship = built_vocabulary["concepts"]["Relationship"]["definition"][language]
        assert "GroupMembership" in relationship
    assert built_vocabulary["properties"]["object_person"]["type"] == "concept:Person"


@pytest.mark.parametrize(
    "kind,allowed",
    [
        ("Person", True),
        ("Household", True),
        ("Organization", True),
        ("SoftwareAgent", False),
        ("Program", False),
    ],
)
def test_typed_applicant_json_references_preserve_the_party_boundary(
    built_vocabulary, schema_registry, kind, allowed
):
    schema = built_vocabulary["concept_schemas"]["sp/EligibilityDecision"]
    validator = jsonschema.Draft202012Validator(schema, registry=schema_registry)
    data = {"applicant": {"@id": "https://example.org/subject", "@type": kind}}
    assert (not list(validator.iter_errors(data))) is allowed


def test_legacy_enrollment_fields_remain_structurally_valid(
    built_vocabulary, schema_registry, shacl_graph, subclass_hierarchy
):
    enrollment = {
        "@id": "https://example.org/enrollment",
        "@type": "Enrollment",
        "beneficiary": {"@id": "https://example.org/person", "@type": "Person"},
        "program_ref": "https://example.org/program",
        "identifiers": [{"@type": "Identifier", "identifier_value": "E-001"}],
        "enrollment_status": "active",
        "enrollment_date": "2026-01-02",
        "is_enrolled": True,
    }
    schema = built_vocabulary["concept_schemas"]["sp/Enrollment"]
    jsonschema.Draft202012Validator(
        schema, registry=schema_registry, format_checker=jsonschema.FormatChecker()
    ).validate(enrollment)
    graph = jsonld_graph(
        [enrollment, {"@id": "https://example.org/program", "@type": "Program"}],
        built_vocabulary["context"],
    )
    conforms, _, report = validate(graph, shacl_graph=shacl_graph, ont_graph=subclass_hierarchy)
    assert conforms, report
    # The complete-history rule belongs to the named exchange, not every description.
    assert "enrollment_status_history" not in schema.get("required", [])
