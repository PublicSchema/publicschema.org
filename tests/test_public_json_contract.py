"""Regression examples for the published JSON record and credential contracts."""

import json

import jsonschema
import pytest
import yaml
from pyshacl import validate
from rdflib import Graph

from build.build import build_vocabulary
from build.linkml_rdf_export import write_shacl

PS = "https://publicschema.org/"
PILOT = "https://pilot.example/terms/"


@pytest.mark.parametrize(
    ("instance", "conforms"),
    [
        ({"type": "Person", "nationality": "gb", "sex": "female"}, True),
        ({"@type": f"{PS}Person", "givenName": "Ada", "birthDate": "1980-07-07"}, True),
        ({"@type": "Person", "@id": "https://registre.example/élèves/1"}, True),
        ({"@type": "Person", "@id": "https://registry.example/คน/๑"}, True),
        ({"@type": "Person", "@id": "records/person-1"}, False),
        ({"nationality": "GB"}, False),
        ({"nationality": "zz"}, False),
        ({"type": "Person", "givn_name": "Ada"}, False),
        ({"@type": "Persno", "sex": "female"}, False),
        ({"birthDate": 14}, False),
        ({"given_name": "Ada", "givenName": "Other"}, False),
    ],
)
def test_person_schema_checks_published_fields_codes_and_types(
    built_vocabulary, instance, conforms
):
    schema = built_vocabulary["concept_schemas"]["Person"]
    validator = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
    assert validator.is_valid(instance) is conforms


@pytest.mark.parametrize(
    ("address", "conforms"),
    [
        ("https://pilot.example/address/42", True),
        ("https://registre.example/adresses/école", True),
        ({"@id": "https://pilot.example/address/42"}, True),
        ({"@type": "Address", "city": "Example"}, True),
        ({"@type": "Vehicle"}, False),
        ("address-42", False),
    ],
)
def test_household_address_accepts_typed_objects_and_portable_links(
    built_vocabulary, schema_registry, address, conforms
):
    schema = built_vocabulary["concept_schemas"]["Household"]
    validator = jsonschema.Draft202012Validator(
        schema, registry=schema_registry, format_checker=jsonschema.FormatChecker()
    )
    assert validator.is_valid({"address": address}) is conforms


def test_catalogue_context_retains_known_class_iri_without_an_alternate_name_alias(
    built_vocabulary,
):
    context = built_vocabulary["context"]["@context"]
    assert context["Person"] == f"{PS}Person"
    assert "alternateName" not in context


def test_imported_profile_preserves_iris_local_constraints_and_a_value_union(tmp_path):
    base = {
        "id": f"{PS}linkml/publicschema",
        "name": "publicschema",
        "default_prefix": "publicschema",
        "prefixes": {"publicschema": PS, "linkml": "https://w3id.org/linkml/"},
        "imports": ["linkml:types"],
        "classes": {"PublicService": {"slots": ["name"]}},
        "slots": {"name": {"range": "string"}},
    }
    profile = {
        "id": "https://pilot.example/profile",
        "name": "permit-catalogue",
        "default_prefix": "publicschema",
        "prefixes": {**base["prefixes"], "pilot": PILOT},
        "imports": ["base"],
        "classes": {
            "Any": {"class_uri": "linkml:Any"},
            "PermitCatalogueEntry": {
                "class_uri": "pilot:PermitCatalogueEntry",
                "is_a": "PublicService",
                "slots": ["intake_reference"],
                "slot_usage": {"name": {"required": True}},
            },
        },
        "slots": {
            "intake_reference": {
                "slot_uri": "pilot:intake_reference",
                "required": True,
                "range": "Any",
                "any_of": [{"range": "IntakeChannel"}, {"range": "integer"}],
            },
        },
        "enums": {"IntakeChannel": {"permissible_values": {"online": {}}}},
    }
    (tmp_path / "base.yaml").write_text(yaml.safe_dump(base))
    (tmp_path / "publicschema.yaml").write_text(yaml.safe_dump(profile))
    built = build_vocabulary(tmp_path)
    assert built["context"]["@context"]["PermitCatalogueEntry"] == f"{PILOT}PermitCatalogueEntry"
    assert built["context"]["@context"]["intake_reference"] == f"{PILOT}intake_reference"
    assert "Any" not in built["concept_schemas"]

    profile_schema = jsonschema.Draft202012Validator(
        built["concept_schemas"]["PermitCatalogueEntry"]
    )
    assert profile_schema.is_valid({"name": "Construction permit", "intake_reference": 7})
    assert profile_schema.is_valid({"name": "Construction permit", "intake_reference": "online"})
    assert not profile_schema.is_valid({"name": "Construction permit", "intake_reference": "typo"})
    assert not profile_schema.is_valid({"intake_reference": "online"})
    assert jsonschema.Draft202012Validator(built["concept_schemas"]["PublicService"]).is_valid({})


@pytest.mark.parametrize(
    "constraint", [{"equals_string": "Permit"}, {"equals_string_in": ["Permit"]}]
)
def test_class_specific_linkml_string_values_are_enforced_in_both_formats(tmp_path, constraint):
    from tests.conftest import jsonld_graph

    source = {
        "id": f"{PILOT}model",
        "name": "permit-catalogue",
        "default_prefix": "pilot",
        "prefixes": {"pilot": PILOT, "linkml": "https://w3id.org/linkml/"},
        "imports": ["linkml:types"],
        "classes": {
            "PublicService": {"slots": ["name"]},
            "PermitCatalogueEntry": {
                "is_a": "PublicService",
                "slot_usage": {"name": {"required": True, **constraint}},
            },
        },
        "slots": {"name": {"range": "string"}},
    }
    composite = tmp_path / "publicschema.yaml"
    composite.write_text(yaml.safe_dump(source))
    built = build_vocabulary(tmp_path)
    validator = jsonschema.Draft202012Validator(built["concept_schemas"]["PermitCatalogueEntry"])
    shapes = Graph().parse(write_shacl(tmp_path / "shapes.ttl", composite))
    for data, expected in (({"name": "Permit"}, True), ({"name": "Other"}, False), ({}, False)):
        record = {"@type": "PermitCatalogueEntry", **data}
        assert validator.is_valid(record) is expected
        conforms, _, report = validate(jsonld_graph(record, built["context"]), shacl_graph=shapes)
        assert conforms is expected, report
    assert jsonschema.Draft202012Validator(built["concept_schemas"]["PublicService"]).is_valid(
        {"name": "Other"}
    )


def test_publisher_reports_unprojected_slot_constraints(tmp_path):
    source = {
        "id": f"{PILOT}model",
        "name": "test-schema",
        "default_prefix": "pilot",
        "prefixes": {"pilot": PILOT, "linkml": "https://w3id.org/linkml/"},
        "imports": ["linkml:types"],
        "classes": {"Record": {"slots": ["count"]}},
        "slots": {"count": {"range": "integer", "equals_number": 0}},
    }
    (tmp_path / "publicschema.yaml").write_text(yaml.safe_dump(source))
    with pytest.raises(ValueError, match="count.*equals_number"):
        build_vocabulary(tmp_path)


@pytest.mark.parametrize(
    ("claims", "conforms"),
    [
        (
            {
                "iss": "did:web:issuer.example",
                "credentialSubject": {"type": "Person", "given_name": "Ada"},
            },
            True,
        ),
        ({"iss": ""}, False),
        ({"iss": "did:web:issuer.example"}, False),
        ({"iss": "did:web:issuer.example", "credentialSubject": {"type": "Person"}}, False),
        (
            {
                "iss": "did:web:issuer.example",
                "credentialSubject": {
                    "type": "Person",
                    "given_name": "Ada",
                    "pregnancy_status": "pregnant",
                },
            },
            False,
        ),
        (
            {
                "iss": "did:web:issuer.example",
                "credentialSubject": {
                    "type": "Person",
                    "given_name": "Ada",
                    "biometric_samples": ["https://pilot.example/sample"],
                },
            },
            False,
        ),
    ],
)
def test_identity_credential_cannot_accept_an_empty_envelope_or_an_entire_person_record(
    built_vocabulary, schema_registry, claims, conforms
):
    schema = built_vocabulary["credential_schemas"]["IdentityCredential"]
    validator = jsonschema.Draft202012Validator(schema, registry=schema_registry)
    payload = {"vct": schema["properties"]["vct"]["const"], "iat": 1700000000, **claims}
    assert validator.is_valid(payload) is conforms


def test_versioned_identity_claim_schema_can_validate_with_a_private_offline_registry(
    built_vocabulary,
):
    from referencing import Registry

    schema = built_vocabulary["credential_schemas"]["IdentityCredential"]
    vct = PS + "schemas/credentials/0.4.0/IdentityCredential"
    assert schema["$id"] == vct + ".schema.json"
    assert schema["properties"]["vct"]["const"] == vct

    validator = jsonschema.Draft202012Validator(
        schema, registry=Registry(), format_checker=jsonschema.FormatChecker()
    )
    payload = {
        "vct": vct,
        "iss": "did:web:issuer.example",
        "iat": 1700000000,
        "credentialSubject": {"identifiers": [{"identifier_value": "synthetic-id"}]},
    }
    validator.validate(payload)
    assert not validator.is_valid({**payload, "vct": PS + "schemas/credentials/IdentityCredential"})
    assert not validator.is_valid({**payload, "iss": "https://registre.example/émetteur"})


@pytest.mark.parametrize(
    "audience", ["registry.example", ["registry.example", "https://verifier.example/"]]
)
def test_versioned_claims_accept_standard_optional_envelope_metadata(
    built_vocabulary, schema_registry, audience
):
    from tests.conftest import EXAMPLES_DIR

    schema = built_vocabulary["credential_schemas"]["EnrollmentCredential"]
    validator = jsonschema.Draft202012Validator(
        schema, registry=schema_registry, format_checker=jsonschema.FormatChecker()
    )
    payload = json.loads((EXAMPLES_DIR / "enrollment-credential.json").read_text())
    payload.update(
        {
            "aud": audience,
            "jti": "synthetic-credential-1",
            "status": {"status_list": {"idx": 0, "uri": "https://issuer.example/status/1"}},
            "vct#integrity": "sha256-tQj2SF22hzb5+LGdjZHu4NRSwIslvDcoY6KHHOWnYlk=",
            "_sd": ["synthetic-digest"],
        }
    )
    validator.validate(payload)

    payload["_sd"] = []
    payload["credentialSubject"]["_sd"] = []
    validator.validate(payload)


@pytest.mark.parametrize(
    ("claims", "path", "keyword"),
    [
        ({"aud": [42]}, ["aud"], "oneOf"),
        ({"jti": 42}, ["jti"], "type"),
        ({"vct#integrity": ""}, ["vct#integrity"], "minLength"),
        ({"_sd": [""]}, ["_sd", 0], "minLength"),
        ({"status": {}}, ["status"], "required"),
        ({"status": {"status_list": {"idx": 0}}}, ["status", "status_list"], "required"),
        (
            {"status": {"status_list": {"idx": -1, "uri": "https://issuer.example/status/1"}}},
            ["status", "status_list", "idx"],
            "minimum",
        ),
        (
            {"status": {"status_list": {"idx": 0, "uri": "status/1"}}},
            ["status", "status_list", "uri"],
            "pattern",
        ),
        ({"pregnancy_status": "pregnant"}, [], "additionalProperties"),
        (
            {"credentialSubject": {"given_name": "Ada", "pregnancy_status": "pregnant"}},
            ["credentialSubject"],
            "additionalProperties",
        ),
    ],
)
def test_versioned_claims_validate_metadata_and_reject_fields_outside_the_allowlists(
    built_vocabulary, schema_registry, claims, path, keyword
):
    schema = built_vocabulary["credential_schemas"]["IdentityCredential"]
    validator = jsonschema.Draft202012Validator(
        schema, registry=schema_registry, format_checker=jsonschema.FormatChecker()
    )
    payload = {
        "vct": schema["properties"]["vct"]["const"],
        "iss": "did:web:issuer.example",
        "iat": 1700000000,
        "credentialSubject": {"given_name": "Ada"},
        **claims,
    }
    errors = list(validator.iter_errors(payload))
    assert any(list(error.path) == path and error.validator == keyword for error in errors)


@pytest.mark.parametrize(
    "filename",
    [
        "identity-credential",
        "enrollment-credential",
        "enrollment-credential-sd",
        "payment-credential",
    ],
)
def test_claim_schemas_accept_their_documented_synthetic_payloads(
    built_vocabulary, schema_registry, filename
):
    from tests.conftest import EXAMPLES_DIR

    data = json.loads((EXAMPLES_DIR / f"{filename}.json").read_text())
    kind = data["vct"].rsplit("/", 1)[-1]
    schema = built_vocabulary["credential_schemas"][kind]
    validator = jsonschema.Draft202012Validator(schema, registry=schema_registry)
    validator.validate(data)
