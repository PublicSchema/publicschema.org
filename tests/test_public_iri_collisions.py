"""Public class and slot declarations must keep distinct identities at each entry point."""

import pytest
import yaml

from build.build import build_vocabulary
from build.linkml_rdf_export import generate_owl_graph, write_shacl


def catalogue(composite, output):
    return build_vocabulary(composite.parent)


def ontology(composite, output):
    return generate_owl_graph(composite)


def shapes(composite, output):
    return write_shacl(output, composite)


@pytest.mark.parametrize("writer", [catalogue, ontology, shapes])
@pytest.mark.parametrize("declaration", ["class", "slot", "slot_usage"])
def test_profile_cannot_redeclare_existing_public_iri(tmp_path, writer, declaration):
    ps = "https://publicschema.org/"
    base = {
        "id": ps + "linkml/base",
        "name": "base",
        "default_prefix": "ps",
        "prefixes": {"ps": ps, "linkml": "https://w3id.org/linkml/"},
        "imports": ["linkml:types"],
        "classes": {"PublicService": {"slots": ["name"]}},
        "slots": {"name": {"range": "string"}},
    }
    (tmp_path / "base.yaml").write_text(yaml.safe_dump(base))
    profile = {
        "id": "https://pilot.example/profile",
        "name": "profile",
        "default_prefix": "pilot",
        "prefixes": {"pilot": "https://pilot.example/terms/", "ps": ps},
        "imports": ["base"],
        "classes": {
            "PermitCatalogueEntry": {"is_a": "PublicService", "slots": ["intake_reference"]}
        },
        "slots": {"intake_reference": {"range": "integer", "required": True}},
    }
    if declaration == "class":
        profile["classes"]["PermitCatalogueEntry"]["class_uri"] = "ps:PublicService"
        names, iri = ("PublicService", "PermitCatalogueEntry"), ps + "PublicService"
    else:
        if declaration == "slot_usage":
            profile["classes"]["PermitCatalogueEntry"]["slot_usage"] = {
                "intake_reference": {"slot_uri": "ps:name"}
            }
        else:
            profile["slots"]["intake_reference"]["slot_uri"] = ps + "name"
        names, iri = ("name", "intake_reference"), ps + "name"
    composite = tmp_path / "publicschema.yaml"
    composite.write_text(yaml.safe_dump(profile))
    with pytest.raises(ValueError) as error:
        writer(composite, tmp_path / "shapes.ttl")
    assert declaration.split("_")[0] in str(error.value)
    assert iri in str(error.value)
    assert all(name in str(error.value) for name in names)
    assert not (tmp_path / "shapes.ttl").exists()


def test_mirror_cannot_add_constraints_to_a_public_shape_reusing_upstream_iri(tmp_path):
    from rdflib import Graph, Namespace
    from rdflib.namespace import SH

    ns = Namespace("https://upstream.example/")
    shared = {
        "default_prefix": "up",
        "prefixes": {"up": str(ns), "linkml": "https://w3id.org/linkml/"},
        "imports": ["linkml:types"],
    }
    external = tmp_path / "external"
    external.mkdir()
    (external / "mirror.yaml").write_text(
        yaml.safe_dump(
            {
                **shared,
                "id": "https://publicschema.org/linkml/external/mirror",
                "name": "mirror",
                "classes": {"MirrorRecord": {"class_uri": "up:Record", "slots": ["mirror_field"]}},
                "slots": {"mirror_field": {"range": "integer", "required": True}},
            }
        )
    )
    composite = tmp_path / "publicschema.yaml"
    composite.write_text(
        yaml.safe_dump(
            {
                **shared,
                "id": "https://profile.example/schema",
                "name": "profile",
                "imports": ["linkml:types", "external/mirror"],
                "classes": {
                    "Record": {"class_uri": "up:Record", "slots": ["name"]},
                    "Entry": {"slots": ["linked_record"]},
                },
                "slots": {"name": {"range": "string"}, "linked_record": {"range": "MirrorRecord"}},
            }
        )
    )
    graph = Graph().parse(write_shacl(tmp_path / "shapes.ttl", composite))
    assert set(graph.objects(predicate=SH.targetClass)) == {ns.Record, ns.Entry}
    props = {graph.value(node, SH.path) for node in graph.objects(ns.Record, SH.property)}
    assert props == {ns.name}
    link = next(graph.subjects(SH.path, ns.linked_record))
    assert (link, SH["class"], ns.Record) in graph
