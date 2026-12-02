"""SyntheticSocialProtectionExchangeV1 is a bounded local exchange, not universal policy."""

import copy
import json
from pathlib import Path

import jsonschema
import pytest
from pyshacl import validate
from rdflib import Literal, Namespace, URIRef
from rdflib.namespace import RDF

from tests.conftest import jsonld_graph, load_example

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://example.org/social-protection/"
RECORDS = json.loads((ROOT / "examples/social-protection-exchange/records.json").read_text())


def profile():
    return load_example("social-protection-exchange/profile.py")


def record(records, name):
    return next(item for item in records if item["@id"] == BASE + name)


def test_exchange_validates_through_native_exports_and_named_profile(
    built_vocabulary, schema_registry, shacl_graph, subclass_hierarchy
):
    for item in RECORDS:
        kind = item["@type"]
        key = kind if kind in built_vocabulary["concept_schemas"] else "sp/" + kind
        jsonschema.Draft202012Validator(
            built_vocabulary["concept_schemas"][key],
            registry=schema_registry,
            format_checker=jsonschema.FormatChecker(),
        ).validate(item)
    conforms, _, report = validate(
        jsonld_graph(RECORDS, built_vocabulary["context"]),
        shacl_graph=shacl_graph,
        ont_graph=subclass_hierarchy,
    )
    assert conforms, report
    before = copy.deepcopy(RECORDS)
    profile().validate_exchange(
        RECORDS, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z"
    )
    assert RECORDS == before


@pytest.mark.parametrize(
    "as_of,known_at,expected",
    [
        ("2026-01-01", "2026-06-01", None),
        ("2026-01-20", "2026-06-01", "active"),
        ("2026-02-05", "2026-02-05", "suspended"),
        ("2026-02-05", "2026-02-11", "active"),
        ("2026-03-02", "2026-06-01", "active"),
        ("2026-03-20", "2026-06-01", "suspended"),
        ("2026-04-02", "2026-06-01", "active"),
        ("2026-05-02", "2026-06-01", "closed"),
    ],
)
def test_status_has_effective_and_recording_time_views(as_of, known_at, expected):
    actual = profile().status_at(
        RECORDS, BASE + "enrollment", as_of=as_of + "T12:00:00Z", known_at=known_at + "T12:00:00Z"
    )
    assert actual == expected


def test_exit_and_re_enrollment_keep_distinct_participation_identities():
    p = profile()
    assert (
        p.status_at(
            RECORDS,
            BASE + "enrollment",
            as_of="2026-06-02T00:00:00Z",
            known_at="2026-06-02T00:00:00Z",
        )
        == "closed"
    )
    assert (
        p.status_at(
            RECORDS,
            BASE + "re-enrollment",
            as_of="2026-06-02T00:00:00Z",
            known_at="2026-06-02T00:00:00Z",
        )
        == "active"
    )


@pytest.mark.parametrize(
    "name,field,value,message",
    [
        ("enrollment", "enrollment_status", "active", "summary disagrees"),
        ("re-enrollment", "is_enrolled", False, "indicator disagrees"),
        ("active", "enrollment_ref", BASE + "re-enrollment", "different enrollment"),
        ("active", "authority", BASE + "person", "wrong referenced type"),
        ("decision", "applicant", BASE + "authority", "wrong referenced type"),
        ("observation", "respondent", None, "respondent: required"),
        ("observation", "respondent_relationship", None, "respondent_relationship: required"),
        ("observation", "observation_date", None, "observation_date: required"),
        ("person", "pregnancy_status", "pregnant", "outside the minimum identity profile"),
        ("person", "date_of_birth", "1980-09-20", "both exact and known precision"),
        ("person", "date_of_birth_known", "1980-02-31", "calendar date"),
        ("assignment", "identifier_issuer", None, "identifier_issuer: required"),
        ("assignment", "start_date", "2026-01-01", "reversed assignment period"),
    ],
)
def test_profile_rules_fail_with_addressed_messages(name, field, value, message):
    changed = copy.deepcopy(RECORDS)
    target = record(changed, name)
    if value is None:
        del target[field]
    else:
        target[field] = value
    p = profile()
    with pytest.raises(p.ProfileError, match=message):
        p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


def test_person_and_household_decisions_use_the_same_handoff_without_substituting_a_proxy():
    changed = copy.deepcopy(RECORDS)
    record(changed, "decision")["applicant"] = BASE + "person"
    for name in ("enrollment", "re-enrollment"):
        record(changed, name)["beneficiary"] = BASE + "person"
    profile().validate_exchange(
        changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z"
    )
    record(changed, "decision")["applicant"] = BASE + "proxy"
    p = profile()
    with pytest.raises(p.ProfileError, match="decision subject disagrees"):
        p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


def test_qualified_identifier_expiry_and_reissue_preserve_both_assignments():
    p = profile()
    assert p.identifiers_at(RECORDS, BASE + "person", "2025-12-31") == [
        (BASE + "person-scheme", "P-001")
    ]
    assert p.identifiers_at(RECORDS, BASE + "person", "2026-01-01") == [
        (BASE + "person-scheme", "P-002")
    ]
    assert len([r for r in RECORDS if r["@type"] == "IdentifierAssignment"]) == 2


def test_equal_effective_and_recording_times_are_ambiguous_not_order_dependent():
    changed = copy.deepcopy(RECORDS)
    duplicate = copy.deepcopy(record(changed, "active"))
    duplicate["@id"] = BASE + "ambiguous"
    changed.append(duplicate)
    record(changed, "enrollment")["enrollment_status_history"].append(duplicate["@id"])
    p = profile()
    with pytest.raises(p.ProfileError, match="ambiguous status precedence"):
        p.status_at(
            changed,
            BASE + "enrollment",
            as_of="2026-01-03T00:00:00Z",
            known_at="2026-01-03T00:00:00Z",
        )


def test_embedded_evidence_must_name_its_parent_and_trusted_local_authority():
    changed = copy.deepcopy(RECORDS)
    record(changed, "active")["evidence_assertions"] = [
        {
            "assertion_uri": BASE + "suspended",
            "assertion_authority": BASE + "authority",
            "evidence_source": BASE + "source/v1",
            "evidence_role": "supports",
            "recorded_at": "2026-01-02T10:00:00Z",
        }
    ]
    p = profile()
    with pytest.raises(p.ProfileError, match="evidence is about a different assertion"):
        p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")
    record(changed, "active")["evidence_assertions"][0]["assertion_uri"] = BASE + "active"
    p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


def test_an_empty_graph_is_not_a_complete_exchange():
    p = profile()
    with pytest.raises(p.ProfileError, match="at least one enrollment"):
        p.validate_exchange([], as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


@pytest.mark.parametrize("mode", ["proxy", "assisted"])
def test_collection_conditions_are_named_profile_rules(mode):
    changed = copy.deepcopy(RECORDS)
    observation = record(changed, "observation")
    observation["administration_mode"] = mode
    p = profile()
    p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")
    del observation["respondent"]
    with pytest.raises(p.ProfileError, match="respondent: required"):
        p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")
    observation["administration_mode"] = "self"
    del observation["respondent_relationship"]
    p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


def test_inline_respondent_passes_base_shapes_but_cannot_bypass_minimization(
    built_vocabulary, schema_registry, shacl_graph, subclass_hierarchy
):
    changed = copy.deepcopy(RECORDS)
    record(changed, "observation")["respondent"] = {
        "@id": BASE + "proxy",
        "@type": "Person",
        "pregnancy_status": "pregnant",
    }
    schema = built_vocabulary["concept_schemas"]["FunctioningProfile"]
    jsonschema.Draft202012Validator(schema, registry=schema_registry).validate(
        record(changed, "observation")
    )
    graph = jsonld_graph(changed, built_vocabulary["context"])
    conforms, _, report = validate(graph, shacl_graph=shacl_graph, ont_graph=subclass_hierarchy)
    assert conforms, report
    ps = Namespace("https://publicschema.org/")
    assert (URIRef(BASE + "proxy"), ps.pregnancy_status, Literal("pregnant")) in graph
    p = profile()
    with pytest.raises(p.ProfileError, match=r"observation.respondent: identity-only reference"):
        p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


def test_fixed_context_type_alias_cannot_admit_person_identifiers(
    built_vocabulary, shacl_graph, subclass_hierarchy
):
    changed = copy.deepcopy(RECORDS)
    identifier_uri = BASE + "synthetic-identifier-001"
    authority = record(changed, "authority")
    authority.update(type="Person", identifiers=[identifier_uri])
    changed.append({"@id": identifier_uri, "@type": "EvidenceAssertion", "type": "Identifier"})
    graph = jsonld_graph(changed, built_vocabulary["context"])
    conforms, _, report = validate(graph, shacl_graph=shacl_graph, ont_graph=subclass_hierarchy)
    assert conforms, report
    ps = Namespace("https://publicschema.org/")
    assert (URIRef(authority["@id"]), RDF.type, ps.Person) in graph
    assert (URIRef(authority["@id"]), ps.identifiers, URIRef(identifier_uri)) in graph

    p = profile()
    with pytest.raises(p.ProfileError, match=r"authority.type:.*declare types with @type"):
        p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


def test_compact_and_absolute_record_ids_cannot_describe_the_same_rdf_subject(
    built_vocabulary, schema_registry, shacl_graph, subclass_hierarchy
):
    expanded = "https://schema.org/sample-instrument"
    records = [
        {"@id": key, "@type": "Instrument", "name": "Example instrument"}
        for key in ("schema:sample-instrument", expanded)
    ]
    validator = jsonschema.Draft202012Validator(
        built_vocabulary["concept_schemas"]["Instrument"],
        registry=schema_registry,
        format_checker=jsonschema.FormatChecker(),
    )
    for item in records:
        validator.validate(item)
    changed = [*RECORDS, *records]
    graph = jsonld_graph(changed, built_vocabulary["context"])
    conforms, _, report = validate(graph, shacl_graph=shacl_graph, ont_graph=subclass_hierarchy)
    assert conforms, report
    ps = Namespace("https://publicschema.org/")
    assert (URIRef(expanded), RDF.type, ps.Instrument) in graph
    assert (URIRef("schema:sample-instrument"), RDF.type, ps.Instrument) not in graph

    p = profile()
    with pytest.raises(p.ProfileError, match=r"record @id must be an absolute HTTP\(S\) IRI"):
        p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")
    p.validate_exchange(
        [*RECORDS, records[1]], as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z"
    )
    with pytest.raises(p.ProfileError, match="duplicate record identity"):
        p.validate_exchange(
            [*RECORDS, records[1], records[1]],
            as_of="2026-06-01T12:00:00Z",
            known_at="2026-06-01T12:00:00Z",
        )


@pytest.mark.parametrize("field", ["rdf:type", str(RDF.type)])
def test_qualified_predicates_are_outside_the_compact_record_boundary(field):
    changed = copy.deepcopy(RECORDS)
    record(changed, "authority")[field] = "https://publicschema.org/Person"
    p = profile()
    with pytest.raises(p.ProfileError, match=r"compact native fields"):
        p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


@pytest.mark.parametrize("field", ["respondent", "subject", "performed_by"])
@pytest.mark.parametrize("mode", ["proxy", "self"])
def test_reference_boundary_includes_optional_person_links(field, mode):
    changed = copy.deepcopy(RECORDS)
    observation = record(changed, "observation")
    observation["administration_mode"] = mode
    observation[field] = {"@id": BASE + "proxy", "@type": "Person", "pregnancy_status": "pregnant"}
    p = profile()
    with pytest.raises(p.ProfileError, match=rf"observation.{field}: identity-only reference"):
        p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


def test_anonymous_membership_cannot_hide_an_inline_person():
    changed = copy.deepcopy(RECORDS)
    record(changed, "household")["memberships"] = [
        {
            "@type": "GroupMembership",
            "person": {
                "@id": BASE + "proxy",
                "@type": "Person",
                "pregnancy_status": "pregnant",
            },
        }
    ]
    p = profile()
    with pytest.raises(
        p.ProfileError, match=r"household.memberships\[0\]: identity-only reference"
    ):
        p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


def test_context_override_cannot_reinterpret_an_allowed_person_field(
    built_vocabulary, schema_registry, shacl_graph, subclass_hierarchy
):
    changed = copy.deepcopy(RECORDS)
    person = record(changed, "person")
    person["@context"] = {"given_name": "https://publicschema.org/pregnancy_status"}
    person["given_name"] = "pregnant"
    jsonschema.Draft202012Validator(
        built_vocabulary["concept_schemas"]["Person"], registry=schema_registry
    ).validate(person)
    graph = jsonld_graph(changed, built_vocabulary["context"])
    conforms, _, report = validate(graph, shacl_graph=shacl_graph, ont_graph=subclass_hierarchy)
    assert conforms, report
    ps = Namespace("https://publicschema.org/")
    assert (URIRef(BASE + "person"), ps.pregnancy_status, Literal("pregnant")) in graph
    p = profile()
    with pytest.raises(p.ProfileError, match="fixed native context"):
        p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


def test_additional_full_iri_person_cannot_skip_the_compact_record_checks():
    changed = copy.deepcopy(RECORDS)
    changed.append(
        {
            "@id": BASE + "additional",
            "@type": "https://publicschema.org/Person",
            "pregnancy_status": "pregnant",
        }
    )
    p = profile()
    with pytest.raises(p.ProfileError, match="supported compact record type"):
        p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


def test_inline_identifier_cannot_attach_values_to_an_existing_person_identity():
    changed = copy.deepcopy(RECORDS)
    record(changed, "assignment")["assigned_identifier"]["@id"] = BASE + "proxy"
    p = profile()
    with pytest.raises(p.ProfileError, match="identity-only reference"):
        p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


@pytest.mark.parametrize("form", ["uri", "id", "typed"])
def test_identity_only_respondent_forms_remain_valid(
    built_vocabulary, schema_registry, shacl_graph, subclass_hierarchy, form
):
    changed = copy.deepcopy(RECORDS)
    value = BASE + "proxy"
    if form != "uri":
        value = {"@id": value}
        if form == "typed":
            value["@type"] = "Person"
    observation = record(changed, "observation")
    observation["respondent"] = value
    jsonschema.Draft202012Validator(
        built_vocabulary["concept_schemas"]["FunctioningProfile"], registry=schema_registry
    ).validate(observation)
    conforms, _, report = validate(
        jsonld_graph(changed, built_vocabulary["context"]),
        shacl_graph=shacl_graph,
        ont_graph=subclass_hierarchy,
    )
    assert conforms, report
    profile().validate_exchange(
        changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z"
    )


@pytest.mark.parametrize("form", ["inline", "uri", "id", "typed"])
def test_explicit_inline_values_and_evidence_are_preserved(form):
    changed = copy.deepcopy(RECORDS)
    evidence = {
        "@type": "EvidenceAssertion",
        "assertion_uri": BASE + "active",
        "assertion_authority": {"@id": BASE + "authority", "@type": "Organization"},
        "evidence_source": BASE + "source/v1",
        "evidence_role": "supports",
        "recorded_at": "2026-01-02T10:00:00Z",
    }
    if form == "inline":
        value = evidence
    else:
        evidence["@id"] = BASE + "active-evidence"
        changed.append(evidence)
        value = evidence["@id"] if form == "uri" else {"@id": evidence["@id"]}
        if form == "typed":
            value["@type"] = "EvidenceAssertion"
    record(changed, "active")["evidence_assertions"] = [value]
    before = copy.deepcopy(changed)
    profile().validate_exchange(
        changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z"
    )
    assert changed == before


def test_allowed_inline_evidence_does_not_exempt_its_nested_entity_references():
    changed = copy.deepcopy(RECORDS)
    record(changed, "active")["evidence_assertions"] = [
        {
            "@type": "EvidenceAssertion",
            "assertion_uri": BASE + "active",
            "assertion_authority": {
                "@id": BASE + "authority",
                "@type": "Organization",
                "name": "inline name",
            },
            "evidence_source": BASE + "source/v1",
            "evidence_role": "supports",
            "recorded_at": "2026-01-02T10:00:00Z",
        }
    ]
    p = profile()
    with pytest.raises(p.ProfileError, match="assertion_authority: identity-only reference"):
        p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


def test_fixed_native_context_is_optional_but_explicit_url_remains_supported():
    changed = copy.deepcopy(RECORDS)
    p = profile()
    for item in changed:
        item["@context"] = p.CONTEXT_URL
    p.validate_exchange(changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z")


def test_membership_description_can_be_separate_without_inlining_person_data():
    changed = copy.deepcopy(RECORDS)
    changed.append(
        {
            "@id": BASE + "membership",
            "@type": "GroupMembership",
            "person": {"@id": BASE + "proxy", "@type": "Person"},
            "group": {"@id": BASE + "household", "@type": "Household"},
        }
    )
    record(changed, "household")["memberships"] = [{"@id": BASE + "membership"}]
    profile().validate_exchange(
        changed, as_of="2026-06-01T12:00:00Z", known_at="2026-06-01T12:00:00Z"
    )
