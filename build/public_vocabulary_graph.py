"""Publish the RDF vocabulary for records from the authored LinkML composite."""

from collections import defaultdict
from dataclasses import asdict
from urllib.parse import quote

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS, SKOS, XSD

from build.linkml_reader import _convert_enum_to_vocabulary, require_distinct_term_iris

LINKML = "https://w3id.org/linkml/"
SCHEMA = "https://publicschema.org/linkml/"
EXTERNAL_PARTIALS = SCHEMA + "external/"
CATALOGUE_METADATA = {
    SCHEMA + name for name in ("bibliography", "categories", "credentials", "extensions")
}
DECIMAL_DATATYPES = (XSD.decimal, XSD.integer, XSD.double)


def published(element):
    """Distinguish product schemas (including local profiles) from the known authoring modules."""
    owner = str(element.from_schema)
    return owner not in CATALOGUE_METADATA and not owner.startswith((EXTERNAL_PARTIALS, LINKML))


def public_classes(view):
    # linkml:Any is a range placeholder in local profiles, even when declared locally.
    classes = [
        cls
        for cls in view.all_classes().values()
        if published(cls) and view.get_uri(cls, expand=True) != LINKML + "Any"
    ]
    require_distinct_term_iris("class", ((cls.name, term_uri(view, cls)) for cls in classes))
    slots = [slot for slot in view.all_slots(attributes=False).values() if published(slot)]
    for cls in classes:
        slots.extend(view.class_induced_slots(cls.name))
    require_distinct_term_iris("slot", ((slot.name, term_uri(view, slot)) for slot in slots))
    return classes


def term_uri(view, element):
    return URIRef(view.get_uri(element, expand=True))


def is_json_slot(slot):
    annotation = slot.annotations["bespoke_type"] if "bespoke_type" in slot.annotations else None
    return annotation is not None and annotation.value == "geojson_geometry"


def enum_vocabulary(enum):
    """Restore public code spellings, including migrated permissible-value keys."""
    return _convert_enum_to_vocabulary(enum.name, asdict(enum))


def _partial_enum_uris(view):
    """IRIs minted by PublicSchema's external normalization modules are not upstream identifiers."""
    result = set()
    for enum in view.all_enums().values():
        if str(enum.from_schema).startswith(EXTERNAL_PARTIALS):
            result.add(term_uri(view, enum))
            result.update(
                URIRef(view.expand_curie(value.meaning))
                for value in enum.permissible_values.values()
                if value.meaning
            )
    return result


def _add_description(graph, view, subject, element, partial_uris):
    graph.add((subject, RDFS.label, Literal(element.title or element.name)))
    if element.description:
        graph.add((subject, RDFS.comment, Literal(element.description)))
    for attr in (
        "exact_mappings",
        "close_mappings",
        "broad_mappings",
        "narrow_mappings",
        "related_mappings",
    ):
        for curie in getattr(element, attr):
            target = URIRef(view.expand_curie(curie))
            if target not in partial_uris:
                graph.add((subject, RDFS.seeAlso, target))


def _slot_ranges(view, slot):
    """Return possible (OWL property kind, RDF range) pairs for this use of a slot."""
    if is_json_slot(slot):
        return {(OWL.DatatypeProperty, RDF.JSON)}
    names = [entry.range for entry in slot.any_of] or [
        slot.range or view.schema.default_range or "string"
    ]
    result = set()
    for name in names:
        if name == "uri":
            result.add((OWL.ObjectProperty, OWL.Thing))
        elif name == "decimal":
            result.update((OWL.DatatypeProperty, dt) for dt in DECIMAL_DATATYPES)
        elif name in view.all_enums():
            result.add((OWL.DatatypeProperty, XSD.string))
        elif name in view.all_types():
            datatype = view.induced_type(name)
            result.add((OWL.DatatypeProperty, URIRef(view.expand_curie(datatype.uri))))
        elif name in view.all_classes() and str(term_uri(view, name)) != LINKML + "Any":
            result.add((OWL.ObjectProperty, term_uri(view, name)))
        elif name == "string":
            result.add((OWL.DatatypeProperty, XSD.string))
        else:
            # An unconstrained alternative permits resources and literals.
            return {(RDF.Property, RDFS.Resource)}
    return result


def _owl_range(graph, ranges):
    """An OWL range union must contain only classes or only datatypes."""
    kinds = {kind for kind, _ in ranges}
    if len(kinds) != 1 or RDF.Property in kinds:
        return RDF.Property, None
    kind = kinds.pop()
    values = sorted(value for _, value in ranges)
    if len(values) == 1:
        return kind, values[0]
    union, members = BNode(), BNode()
    graph.add((union, RDF.type, RDFS.Datatype if kind == OWL.DatatypeProperty else OWL.Class))
    graph.add((union, OWL.unionOf, members))
    Collection(graph, members, values)
    return kind, union


def _add_terminology(graph, view, partial_uris):
    """Use the same scheme and concept identifiers as the catalogue's SKOS downloads."""
    base = view.expand_curie(f"{view.schema.default_prefix}:")
    schemes = {}
    for enum in view.all_enums().values():
        if not published(enum):
            continue
        key, vocabulary = enum_vocabulary(enum)
        scheme = URIRef(f"{base}vocab/{key}")
        schemes[enum.name] = scheme
        graph.add((scheme, RDF.type, SKOS.ConceptScheme))
        _add_description(graph, view, scheme, enum, partial_uris)
        by_standard_code = defaultdict(list)
        parent_links = []
        for value, authored in zip(
            vocabulary["values"], enum.permissible_values.values(), strict=True
        ):
            code = str(value["code"])
            uri = URIRef(f"{scheme}/{quote(code, safe='-._~+')}")
            if value.get("standard_code") is not None:
                by_standard_code[value["standard_code"]].append(uri)
            if value.get("parent_code") is not None:
                parent_links.append((uri, value["parent_code"]))
            graph.add((uri, RDF.type, SKOS.Concept))
            graph.add((uri, SKOS.inScheme, scheme))
            graph.add((uri, SKOS.notation, Literal(code)))
            for lang, label in value["label"].items():
                graph.add((uri, SKOS.prefLabel, Literal(label, lang=lang)))
            for lang, definition in value["definition"].items():
                graph.add((uri, SKOS.definition, Literal(definition, lang=lang)))
            if authored.meaning:
                meaning = view.expand_curie(authored.meaning)
                # The older PascalCase LinkML terms are authoring identifiers. An
                # explicitly external meaning in a custom profile remains a reference.
                if not meaning.startswith(base) and URIRef(meaning) not in partial_uris:
                    graph.add((uri, RDFS.seeAlso, URIRef(meaning)))
        # The source contract identifies a parent by its standard code. Only a
        # unique concept in this same scheme supports a broader relation.
        for child, parent_code in parent_links:
            parents = by_standard_code[parent_code]
            if len(parents) == 1:
                graph.add((child, SKOS.broader, parents[0]))
    return schemes


def vocabulary_graph(view):
    graph = Graph()
    for prefix, definition in view.schema.prefixes.items():
        graph.bind(prefix, str(definition.prefix_reference))
    ontology = URIRef(view.schema.id)
    graph.add((ontology, RDF.type, OWL.Ontology))
    if view.schema.version:
        graph.add((ontology, OWL.versionInfo, Literal(view.schema.version)))

    partial_uris = _partial_enum_uris(view)
    schemes = _add_terminology(graph, view, partial_uris)
    declarations = {}
    ranges_by_path = defaultdict(set)
    uses = []
    for slot in view.all_slots(attributes=False).values():
        if published(slot):
            path = term_uri(view, slot)
            declarations[path] = slot
            ranges_by_path[path].update(_slot_ranges(view, slot))
    for cls in public_classes(view):
        subject = term_uri(view, cls)
        graph.add((subject, RDF.type, OWL.Class))
        _add_description(graph, view, subject, cls, partial_uris)
        for parent in ([cls.is_a] if cls.is_a else []) + list(cls.mixins):
            graph.add((subject, RDFS.subClassOf, term_uri(view, parent)))
        for slot in view.class_induced_slots(cls.name):
            path = term_uri(view, slot)
            declarations.setdefault(path, slot)
            ranges = _slot_ranges(view, slot)
            ranges_by_path[path].update(ranges)
            uses.append((subject, path, ranges))

    kinds = {}
    for path, slot in declarations.items():
        kind, value_range = _owl_range(graph, ranges_by_path[path])
        kinds[path] = kind
        graph.add((path, RDF.type, kind))
        _add_description(graph, view, path, slot, partial_uris)
        for name in [option.range for option in slot.any_of] or [slot.range]:
            if name in schemes:
                graph.add((path, RDFS.seeAlso, schemes[name]))
        if value_range is not None:
            graph.add((path, RDFS.range, value_range))
    for subject, path, ranges in uses:
        if kinds[path] != RDF.Property:
            _, value_range = _owl_range(graph, ranges)
            restriction = BNode()
            graph.add((subject, RDFS.subClassOf, restriction))
            graph.add((restriction, RDF.type, OWL.Restriction))
            graph.add((restriction, OWL.onProperty, path))
            graph.add((restriction, OWL.allValuesFrom, value_range))
    return graph
