"""Offline LinkML source package and archived context contracts."""

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import jsonschema
import pytest
from linkml.generators.jsonschemagen import JsonSchemaGenerator
from linkml_runtime.utils.schemaview import SchemaView
from pyld import jsonld

ROOT = Path(__file__).resolve().parents[1]


def test_bundled_schema_loads_locally_and_keeps_source_identity(tmp_path, monkeypatch):
    from build.linkml_package import write_linkml_source_bundle

    # Loading a missing upstream module over HTTP would hide an incomplete bundle.
    def refuse_network(*args, **kwargs):
        pytest.fail("The unpacked source attempted network access")

    monkeypatch.setattr("socket.socket.connect", refuse_network)
    first = write_linkml_source_bundle(ROOT / "schema", tmp_path / "first.zip")
    second = write_linkml_source_bundle(ROOT / "schema", tmp_path / "second.zip")
    assert first.read_bytes() == second.read_bytes()
    target = tmp_path / "unpacked"
    with ZipFile(first) as archive:
        assert archive.namelist() == sorted(archive.namelist())
        assert all(path.endswith(".yaml") for path in archive.namelist())
        assert "external/fhir_r4.yaml" in archive.namelist()
        assert "publicschema-extensions.yaml" in archive.namelist()
        assert not any(path.startswith("value_crosswalks/") for path in archive.namelist())
        for path in archive.namelist():
            assert archive.read(path) == (ROOT / "schema" / path).read_bytes()
        archive.extractall(target)
    unpacked = SchemaView(str(target / "publicschema.yaml"))
    source = SchemaView(str(ROOT / "schema" / "publicschema.yaml"))
    assert unpacked.schema.id == source.schema.id
    assert unpacked.schema.version == source.schema.version
    assert {schema.id for schema in unpacked.all_schema()} == {
        schema.id for schema in source.all_schema()
    }
    assert unpacked.get_uri("Person", expand=True) == "https://publicschema.org/Person"
    assert unpacked.get_enum("FhirR4AdministrativeGender") is not None


def test_documented_profile_import_keeps_authoring_partials_out_of_public_projection(tmp_path):
    from build.linkml_package import write_linkml_source_bundle
    from build.linkml_reader import load_raw_from_linkml

    profile_dir = tmp_path / "profile"
    package_dir = profile_dir / "publicschema"
    package_dir.mkdir(parents=True)
    bundle = write_linkml_source_bundle(ROOT / "schema", tmp_path / "linkml-source.zip")
    with ZipFile(bundle) as archive:
        archive.extractall(package_dir)

    profile = profile_dir / "publicschema.yaml"
    profile.write_text(
        """\
id: https://services.example/profile/permit-catalogue
name: permit-catalogue
prefixes:
  local: https://services.example/terms/
default_prefix: local
imports:
  - publicschema/publicschema
classes:
  PermitCatalogueEntry:
    class_uri: local:PermitCatalogueEntry
    is_a: PublicService
    slots: [intake_route]
    slot_usage:
      name:
        required: true
slots:
  intake_route:
    slot_uri: local:intake_route
    range: string
    required: true
"""
    )

    view = SchemaView(str(profile))
    assert view.get_uri("PermitCatalogueEntry", expand=True) == (
        "https://services.example/terms/PermitCatalogueEntry"
    )
    assert view.induced_slot("name", "PermitCatalogueEntry").required is True

    generated = json.loads(JsonSchemaGenerator(str(profile)).serialize())
    profile_schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$ref": "#/$defs/PermitCatalogueEntry",
        "$defs": generated["$defs"],
    }
    validator = jsonschema.Draft202012Validator(profile_schema)
    validator.validate({"name": "Construction permit", "intake_route": "online"})
    assert not validator.is_valid({"intake_route": "online"})
    assert not validator.is_valid({"name": "Construction permit"})

    projected = load_raw_from_linkml(profile_dir)
    source = load_raw_from_linkml(ROOT / "schema")
    assert "PermitCatalogueEntry" in projected["concepts"]
    assert set(projected["vocabularies"]) == set(source["vocabularies"])
    assert "fhir-r4-administrative-gender" not in projected["vocabularies"]
    assert "dci-sex-category-enum" not in projected["vocabularies"]


@pytest.mark.parametrize("dependency", ["https://example.test/a", "../outside", "missing"])
def test_unpackable_source_leaves_existing_bundle_intact(tmp_path, dependency):
    from build.linkml_package import write_linkml_source_bundle

    schema = tmp_path / "schema"
    schema.mkdir()
    (schema / "publicschema.yaml").write_text(f"imports: ['{dependency}']\n")
    (tmp_path / "outside.yaml").write_text("name: outside\n")
    output = tmp_path / "source.zip"
    output.write_bytes(b"previous")
    with pytest.raises((ValueError, FileNotFoundError), match="import|missing"):
        write_linkml_source_bundle(schema, output)
    assert output.read_bytes() == b"previous"


def test_archived_context_matches_published_bytes_and_historical_alias():
    archive = ROOT / "site/src/data/contexts/0.3.0.jsonld"
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == (
        "231382b4daee6fbb1b48f7a3789a03eba2a213240e31429044db5e8a512b96ac"
    )
    (expanded,) = jsonld.expand(
        {
            "@context": json.loads(archive.read_text())["@context"],
            "alternateName": "Mina",
        }
    )
    assert expanded["https://publicschema.org/preferred_name"] == [{"@value": "Mina"}]
