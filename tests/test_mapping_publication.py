"""Regression checks for the authored and published mapping contracts."""

from collections import defaultdict
from pathlib import Path

import pytest
import yaml

from build.linkml_reader import _convert_enum_to_vocabulary
from build.system_matchings import build_system_matchings
from build.validate_crosswalks import validate_all
from build.value_crosswalks import load_crosswalks

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schema"
CROSSWALKS = SCHEMA_DIR / "value_crosswalks"


def test_sex_and_administrative_gender_have_disjoint_exact_components():
    def expand(term, prefixes):
        prefix, separator, local = term.partition(":")
        return prefixes[prefix] + local if separator and prefix in prefixes else term

    edges = defaultdict(set)
    sex_terms = set()
    gender_terms = set()
    schema_paths = [*SCHEMA_DIR.glob("*.yaml"), *(SCHEMA_DIR / "external").glob("*.yaml")]
    vocabulary_values = {}
    for path in schema_paths:
        schema = yaml.safe_load(path.read_text())
        prefixes = schema.get("prefixes", {})

        for name, enum in schema.get("enums", {}).items():
            vocab_id, _ = _convert_enum_to_vocabulary(name, enum)
            for code, value in (enum.get("permissible_values") or {}).items():
                meaning = value.get("meaning")
                if not meaning:
                    continue
                meaning = expand(meaning, prefixes)
                vocabulary_values[vocab_id, code] = meaning
                if name == "Sex":
                    sex_terms.add(meaning)
                elif name == "GenderType":
                    gender_terms.add(meaning)
                for target in value.get("exact_mappings", []):
                    uri = expand(target, prefixes)
                    edges[meaning].add(uri)
                    edges[uri].add(meaning)

    # Authored crosswalks are a second source of exact semantic claims.
    for systems in load_crosswalks(CROSSWALKS).values():
        for doc in systems.values():
            source = doc["source_value_set"]
            if source["kind"] != "vocabulary":
                continue
            target_set = doc["target_value_set"]
            identifier = target_set.get("system_uri") or (target_set["source_id"], target_set["id"])
            target = (identifier, doc["standard"]["version"])
            for pair in doc["pairs"]:
                if pair["quality"] == "exact":
                    source_key = (source["id"], pair["source_value"])
                    native = vocabulary_values.get(source_key, source_key)
                    external = (*target, pair["target_value"])
                    edges[native].add(external)
                    edges[external].add(native)

    assert sex_terms and gender_terms
    component = set(sex_terms)
    pending = list(sex_terms)
    while pending:
        neighbors = edges[pending.pop()] - component
        pending.extend(neighbors)
        component.update(neighbors)
    assert component.isdisjoint(gender_terms)


def test_fhir_payment_evidence_reaches_the_public_projection(built_vocabulary):
    payment = built_vocabulary["vocabularies"]["payment-status"]["system_mappings"]["fhir_r4"]
    assert payment["standard"]["version"] == "4.0.1"
    assert len(payment["standard"]["source_sha256"]) == 64
    assert (
        payment["target_value_set"]["system_uri"]
        == "http://terminology.hl7.org/CodeSystem/paymentstatus"
    )
    by_code = {row["code"]: row for row in payment["values"]}
    assert by_code["paid"]["quality"] == "unmapped"
    assert by_code["paid"]["maps_to"] is None
    assert "receipt" in by_code["paid"]["unmapped_reason"]
    assert by_code["cleared"]["maps_to"] is None
    assert by_code["cleared"]["canonical_value"] == "paid"
    assert by_code["cleared"]["direction"] == "external_to_publicschema"
    assert by_code["cleared"]["quality"] == "close"
    assert "independent" in by_code["cleared"]["migration_note"]


def test_indicative_lsms_tenure_keeps_caveats_and_has_no_direct_lookup(built_vocabulary):
    tenure = built_vocabulary["vocabularies"]["agri/land-tenure"]["system_mappings"]["lsms_isa"]
    assert tenure["standard"]["artifact_kind"] == "none"
    assert tenure["standard"]["artifact_notes"]
    assert tenure["notes"]
    owned = [row for row in tenure["values"] if row["code"] == "1"]
    assert {row["canonical_value"] for row in owned} == {"owned_with_title", "owned_without_title"}
    assert all(
        row["maps_to"] is None and row["quality"] == "broad" and row["note"] for row in owned
    )
    assert all(row["direction"] == "publicschema_to_external" for row in owned)


def test_opencrvs_site_data_only_offers_v2_crosswalks(built_vocabulary):
    mappings = {
        key: vocab["system_mappings"]["opencrvs"]
        for key, vocab in built_vocabulary["vocabularies"].items()
        if "opencrvs" in (vocab["system_mappings"] or {})
    }
    assert set(mappings) == {"crvs/registration-status", "crvs/civil-status-record-type"}
    assert {mapping["standard"]["version"] for mapping in mappings.values()} == {"v2.0.0"}
    configured = mappings["crvs/civil-status-record-type"]
    assert configured["target_value_set"]["country_config"]["name"] == "Farajaland"
    assert {row["code"] for row in configured["values"]} == {"birth", "death"}
    assert "marriage" in configured["unmapped_canonical"]
    assert next(
        row for row in configured["unmapped_source_values"] if row["canonical_value"] == "marriage"
    )["unmapped_reason"]
    assert {row["code"] for row in mappings["crvs/registration-status"]["values"]} == {
        "CREATED",
        "NOTIFIED",
        "DECLARED",
        "REGISTERED",
        "ARCHIVED",
    }


def test_openspp_language_comparison_states_both_code_representations(built_vocabulary):
    metadata = build_system_matchings(ROOT / "external")
    comparison = metadata["openspp"]["standard_comparisons"]["language"]
    assert "Set 1" in comparison["external_representation"]
    assert "Set 3" in comparison["publicschema_representation"]
    assert "en in OpenSPP and eng in PublicSchema" in comparison["notes"]
    language = built_vocabulary["vocabularies"]["language"]
    assert "openspp" in language["same_standard_systems"]
    assert "fhir_r4" not in language["same_standard_systems"]
    assert any("BCP 47" in reference["notes"] for reference in language["references"])


@pytest.mark.parametrize(
    ("location", "invalid_value", "diagnostic"),
    [
        (("standard", "version"), "5.0.0", "target version must be '4.0.1'"),
        (("pairs", 0, "target_value"), "invented", "target code 'invented'"),
        (("pairs", 1, "quality"), "same_spelling", "pairs/1/quality"),
    ],
)
def test_validator_detects_wrong_target_version_code_and_quality_offline(
    tmp_path,
    location,
    invalid_value,
    diagnostic,
):
    doc = yaml.safe_load((CROSSWALKS / "payment-status--fhir_r4.yaml").read_text())
    target = doc
    for part in location[:-1]:
        target = target[part]
    target[location[-1]] = invalid_value
    (tmp_path / "payment-status--fhir_r4.yaml").write_text(yaml.safe_dump(doc))

    assert diagnostic in "\n".join(validate_all(tmp_path))
