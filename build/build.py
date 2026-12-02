"""Builds PublicSchema outputs from YAML source files.

Reads all YAML files from schema/ and generates:
1. vocabulary.json: full vocabulary as structured JSON
2. context.jsonld: JSON-LD context mapping IDs to URIs
3. schemas/*.schema.json: one JSON Schema per concept (for VC validation)
4. jsonld/*.jsonld: per-concept, per-property, per-vocabulary JSON-LD documents
"""

import json
import re
import shutil
import sys
from pathlib import Path

from build.loader import load_yaml

# Type mappings from YAML types to JSON Schema
TYPE_MAP = {
    "string": {"type": "string"},
    "date": {"type": "string", "format": "date"},
    "datetime": {"type": "string", "format": "date-time"},
    "integer": {"type": "integer"},
    "number": {"type": "number"},
    "float": {"type": "number"},
    "decimal": {"type": "number"},
    "boolean": {"type": "boolean"},
    "uri": {"type": "string", "format": "uri"},
    "geojson_geometry": {"$ref": "https://geojson.org/schema/Geometry.json"},
}

IRI_REFERENCE = {
    "type": "string",
    "format": "iri",
    "pattern": r"^[A-Za-z][A-Za-z0-9+.-]*:[^\s]+$",
    "description": "Absolute IRI. Resolving and checking the target is a graph-level operation.",
}

# The historical bespoke renderer left large code sets open in JSON and SHACL.
BESPOKE_VOCAB_SIZE_THRESHOLD = 50

# Bare class names already published in the JSON-LD context, with the URI each
# expands to. A JSON-LD document may use any of them, so the build fails if one
# would disappear or expand to a different class. Retiring an alias is a
# deliberate edit of this file, recorded in the release notes.
PUBLISHED_CLASS_ALIASES = "published_class_aliases.json"

# Type mappings from YAML types to JSON-LD @type coercion values.
# Only non-string types need coercion; plain strings are left as bare URIs.
JSONLD_TYPE_COERCION = {
    "date": "xsd:date",
    "datetime": "xsd:dateTime",
    "integer": "xsd:integer",
    # The LinkML reader represents its float range as the legacy number type.
    "number": "xsd:float",
    "float": "xsd:float",
    # No decimal coercion: JSON-LD writes a fractional JSON number as a double
    # lexical form (2.5E0), which is not a valid xsd:decimal. Uncoerced numbers
    # become xsd:integer or xsd:double, which the SHACL shapes accept.
    "boolean": "xsd:boolean",
    "uri": "@id",
    "geojson_geometry": "@json",
}


# Type mappings from YAML types to JSON-LD rangeIncludes values
RANGE_INCLUDES_MAP = {
    "string": "xsd:string",
    "date": "xsd:date",
    "datetime": "xsd:dateTime",
    "integer": "xsd:integer",
    "number": "xsd:float",
    "float": "xsd:float",
    "decimal": "xsd:decimal",
    "boolean": "xsd:boolean",
    "uri": "xsd:anyURI",
    "geojson_geometry": "https://purl.org/geojson/vocab#Geometry",
}


# Map external_equivalents match values to RDF predicates.
# SKOS match predicates are the standard for asserting equivalences between
# concepts in different schemes. rdfs:seeAlso is the safe fallback when
# the match type is not specified.
MATCH_PREDICATES = {
    "exact": "skos:exactMatch",
    "close": "skos:closeMatch",
    "broad": "skos:broadMatch",
    "narrow": "skos:narrowMatch",
    "related": "skos:relatedMatch",
}
MATCH_FALLBACK = "rdfs:seeAlso"


def _external_equivalents_triples(raw_data: dict, *, informational: bool = False) -> dict[str, list[str]]:
    """Extract RDF match triples from an entity's external_equivalents.

    Returns a dict mapping predicate terms (e.g. "skos:exactMatch") to
    lists of URIs. Suitable for merging directly into a JSON-LD node.
    """
    equivalents = raw_data.get("external_equivalents")
    if not equivalents:
        return {}
    entity_id = raw_data.get("id", "<unknown>")
    triples: dict[str, list[str]] = {}
    for system, entry in equivalents.items():
        match_type = entry.get("match")
        uri = entry.get("uri")
        if not uri:
            # match: none explicitly declares "no equivalent in that system",
            # so the missing URI is intentional. Other missing URIs are bugs.
            if match_type != "none":
                print(
                    f"WARNING: external_equivalents[{system}] on {entity_id} "
                    f"is missing 'uri' field, skipping",
                    file=sys.stderr,
                )
            continue
        predicate = MATCH_FALLBACK if informational else MATCH_PREDICATES.get(match_type, MATCH_FALLBACK)
        triples.setdefault(predicate, []).append(uri)
    return triples


def _to_snake_case(name: str) -> str:
    """Convert PascalCase to snake_case. e.g. PaymentEvent -> payment_event."""
    return re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", name).lower()


def _language_tagged(texts: dict) -> list[dict]:
    """Build a list of JSON-LD language-tagged value objects from a {lang: text} dict."""
    return [
        {"@value": text, "@language": lang}
        for lang, text in texts.items()
        if text
    ]


def _resolve_range_includes(
    prop: dict, out_concepts: dict[str, dict], *, native: bool,
) -> str | list[str]:
    """Map a property to the value kind used in its JSON-LD representation."""
    prop_type = prop.get("type", "string")
    if native and prop_type == "geojson_geometry":
        return "rdf:JSON"
    if native and prop_type == "decimal":
        from build.public_vocabulary_graph import DECIMAL_DATATYPES

        return [str(datatype) for datatype in DECIMAL_DATATYPES]
    ref_id = prop_type.removeprefix("concept:") if prop_type.startswith("concept:") else None
    if native and prop_type == "uri":
        ref_id = prop.get("references")
        if not ref_id:
            return "http://www.w3.org/2002/07/owl#Thing"
    if ref_id:
        target = out_concepts.get(_resolve_concept_key(ref_id, out_concepts))
        return target["uri"] if target else ref_id
    return RANGE_INCLUDES_MAP.get(prop_type, "xsd:string")


def _concept_property_jsonld(
    prop_out: dict, prop_raw: dict, concept_uri: str,
    out_concepts: dict, out_vocabularies: dict,
    *, native: bool = False,
) -> dict:
    """Build a property node for inclusion in a concept's @graph array."""
    entry: dict = {
        "@id": prop_out["uri"],
        "@type": "rdf:Property",
        "rdfs:label": _language_tagged(prop_raw.get("label", {})) or _language_tagged({"en": prop_out["id"]}),
        "rdfs:comment": _language_tagged(prop_raw.get("definition", {})),
        "ps:maturity": prop_out["maturity"],
        "schema:domainIncludes": {"@id": concept_uri},
        "schema:rangeIncludes": _resolve_range_includes(prop_raw, out_concepts, native=native),
        "ps:cardinality": prop_out.get("cardinality"),
    }
    if prop_out.get("vocabulary"):
        vocab = out_vocabularies.get(prop_out["vocabulary"])
        entry["ps:vocabulary"] = vocab["uri"] if vocab else prop_out["vocabulary"]
    if prop_raw.get("references"):
        ref_key = _resolve_concept_key(prop_raw["references"], out_concepts)
        ref_concept = out_concepts.get(ref_key)
        entry["ps:references"] = ref_concept["uri"] if ref_concept else prop_raw["references"]
    if prop_raw.get("immutable_after_status"):
        entry["ps:immutableAfterStatus"] = prop_raw["immutable_after_status"]
    for predicate, uris in _external_equivalents_triples(prop_raw, informational=native).items():
        entry[predicate] = uris if len(uris) > 1 else uris[0]
    return entry


def _concept_to_jsonld(
    concept_out: dict, concept_raw: dict, context_url: str,
    out_concepts: dict, out_properties: dict, properties_raw: dict,
    out_vocabularies: dict,
    *, native: bool = False,
) -> dict:
    """Build a JSON-LD document for a concept using a @graph array.

    The concept class node and its property nodes are peers in the graph,
    linked by schema:domainIncludes on each property. This follows the
    schema.org pattern and produces standard RDF triples.
    """
    concept_node: dict = {
        "@id": concept_out["uri"],
        "@type": "rdfs:Class",
        "rdfs:label": concept_out["id"],
        "rdfs:comment": _language_tagged(concept_raw.get("definition", {})),
        "ps:maturity": concept_out["maturity"],
    }
    if concept_out.get("domain"):
        concept_node["ps:domain"] = concept_out["domain"]
    if concept_out.get("abstract"):
        concept_node["ps:abstract"] = True
    supertypes = concept_out.get("supertypes", [])
    if supertypes:
        concept_node["rdfs:subClassOf"] = [
            out_concepts[s]["uri"] if s in out_concepts else s
            for s in supertypes
        ]
    subtypes = concept_out.get("subtypes", [])
    if subtypes:
        concept_node["ps:subtypes"] = [
            out_concepts[s]["uri"] if s in out_concepts else s
            for s in subtypes
        ]
    for predicate, uris in _external_equivalents_triples(concept_raw, informational=native).items():
        concept_node[predicate] = uris if len(uris) > 1 else uris[0]
    graph = [concept_node]
    props = concept_out.get("properties", [])
    if props:
        for ref in props:
            if ref["id"] in out_properties and ref["id"] in properties_raw:
                graph.append(
                    _concept_property_jsonld(
                        out_properties[ref["id"]], properties_raw[ref["id"]],
                        concept_out["uri"], out_concepts, out_vocabularies,
                        native=native,
                    )
                )
    return {"@context": context_url, "@graph": graph}


def _property_to_jsonld(
    prop_out: dict, prop_raw: dict, context_url: str,
    out_concepts: dict, out_vocabularies: dict,
    *, native: bool = False,
) -> dict:
    """Build a complete JSON-LD document for a standalone property."""
    doc: dict = {
        "@context": context_url,
        "@id": prop_out["uri"],
        "@type": "rdf:Property",
        "rdfs:label": _language_tagged(prop_raw.get("label", {})) or _language_tagged({"en": prop_out["id"]}),
        "rdfs:comment": _language_tagged(prop_raw.get("definition", {})),
        "ps:maturity": prop_out["maturity"],
        "schema:rangeIncludes": _resolve_range_includes(prop_raw, out_concepts, native=native),
        "ps:cardinality": prop_out.get("cardinality"),
    }
    if prop_out.get("vocabulary"):
        vocab = out_vocabularies.get(prop_out["vocabulary"])
        doc["ps:vocabulary"] = vocab["uri"] if vocab else prop_out["vocabulary"]
    if prop_raw.get("references"):
        ref_key = _resolve_concept_key(prop_raw["references"], out_concepts)
        ref_concept = out_concepts.get(ref_key)
        doc["ps:references"] = ref_concept["uri"] if ref_concept else prop_raw["references"]
    if prop_raw.get("immutable_after_status"):
        doc["ps:immutableAfterStatus"] = prop_raw["immutable_after_status"]
    for predicate, uris in _external_equivalents_triples(prop_raw, informational=native).items():
        doc[predicate] = uris if len(uris) > 1 else uris[0]
    used_by = prop_out.get("used_by", [])
    if used_by:
        # used_by contains composite keys (set when building out_properties).
        doc["schema:domainIncludes"] = [
            out_concepts[cid]["uri"] if cid in out_concepts else cid
            for cid in used_by
        ]
    return doc


def _vocabulary_to_jsonld(
    vocab_out: dict, vocab_raw: dict, context_url: str,
    *, native: bool = False,
) -> dict:
    """Build a complete JSON-LD document for a vocabulary using SKOS."""
    doc: dict = {
        "@context": context_url,
        "@id": vocab_out["uri"],
        "@type": "skos:ConceptScheme",
        "rdfs:label": vocab_out["id"],
        "rdfs:comment": _language_tagged(vocab_raw.get("definition", {})),
        "ps:maturity": vocab_out["maturity"],
    }
    if vocab_out.get("domain"):
        doc["ps:domain"] = vocab_out["domain"]
    for predicate, uris in _external_equivalents_triples(vocab_raw, informational=native).items():
        doc[predicate] = uris if len(uris) > 1 else uris[0]
    standard = vocab_raw.get("standard")
    if standard:
        std_entry: dict = {"schema:name": standard.get("name", "")}
        if standard.get("uri"):
            std_entry["@id"] = standard["uri"]
        if standard.get("notes"):
            std_entry["ps:notes"] = standard["notes"]
        doc["ps:standardReference"] = std_entry
    values = vocab_out.get("values", [])
    if values:
        doc["skos:hasTopConcept"] = []
        by_standard_code = {}
        for value in values:
            if value.get("standard_code"):
                by_standard_code.setdefault(value["standard_code"], []).append(value["uri"])
        for v in values:
            entry: dict = {
                "@id": v["uri"],
                "@type": "skos:Concept",
                "skos:notation": v["code"],
                "skos:prefLabel": _language_tagged(v.get("label", {})),
                "skos:definition": _language_tagged(v.get("definition", {})),
                "skos:inScheme": {"@id": vocab_out["uri"]},
            }
            if v.get("standard_code"):
                entry["ps:standardCode"] = v["standard_code"]
            parent_code = v.get("parent_code") if native else None
            if parent_code is None:
                doc["skos:hasTopConcept"].append(entry)
            else:
                parents = by_standard_code.get(parent_code, [])
                if len(parents) != 1:
                    raise ValueError(f"{vocab_out['id']}: cannot resolve parent code {parent_code!r}")
                entry["skos:broader"] = {"@id": parents[0]}
                doc.setdefault("@included", []).append(entry)
    return doc


def _concept_key(domain: str | None, id_str: str) -> str:
    """Compute the internal dictionary key for a concept.

    Domain-scoped concepts use ``<domain>/<id>`` (e.g. ``sp/Enrollment``).
    Universal concepts (domain is None) use the bare ``<id>`` (e.g. ``Person``).
    This key is used internally throughout the build pipeline; the YAML ``id``
    field always remains the bare name without a domain prefix.
    """
    return f"{domain}/{id_str}" if domain else id_str


def _resolve_concept_key(ref: str, concepts: dict) -> str:
    """Return a concept reference as its internal dict key.

    Concept refs in YAML supertype/subtype lists, property ``concept:X`` type
    references, and bibliography ``informs.concepts`` entries must be either
    a bare id that matches a root concept (``Person``, ``Event``) or an
    explicit composite key for domain-scoped concepts (``crvs/Person``,
    ``sp/Enrollment``). This function is an identity pass: refs are stored
    as written, and callers handle unknown keys.

    ``concepts`` is accepted for signature parity with historical callers.
    """
    return ref


def _load_all_yaml_by_id(directory: Path) -> dict[str, dict]:
    """Load YAML files from a directory, keyed by composite concept key.

    Domain-scoped concepts (``domain`` field set) are keyed as
    ``<domain>/<id>``; universal concepts (``domain`` absent or null) are
    keyed by bare ``<id>``. This prevents silent overwrites when two concepts
    in different domains share the same short id.
    """
    result = {}
    if not directory.exists():
        return result
    for p in sorted(directory.rglob("*.yaml")):
        data = load_yaml(p)
        if "id" in data:
            key = _concept_key(data.get("domain"), data["id"])
            result[key] = data
    return result


def _load_bibliography_by_id(directory: Path) -> dict[str, dict]:
    """Load bibliography YAML files keyed by their declared bibliography id.

    Bibliography entries classify themselves by subject area, but their
    declared ids are not domain-scoped resource keys. Keep generated
    bibliography ids aligned with the source schema's kebab-case ``id`` field
    so downstream consumers can use stable reference ids directly. This does
    not affect concept or vocabulary references such as ``sp/Program`` and
    ``crvs/Person``, which remain namespace-qualified resource ids.
    """
    result = {}
    if not directory.exists():
        return result
    for p in sorted(directory.rglob("*.yaml")):
        data = load_yaml(p)
        if "id" in data:
            result[data["id"]] = data
    return result


def _load_vocabularies_indexed(directory: Path) -> dict[str, dict]:
    """Load vocabulary YAMLs keyed by their canonical reference form.

    Domain-scoped vocabularies are keyed as ``<domain>/<id>`` (matching how
    properties reference them and how the web page URLs are laid out).
    Universal vocabularies are keyed by bare ``<id>``. The domain is read
    from the YAML ``domain`` field.
    """
    result = {}
    if not directory.exists():
        return result
    for p in sorted(directory.rglob("*.yaml")):
        data = load_yaml(p)
        if "id" not in data:
            continue
        domain = data.get("domain")
        key = f"{domain}/{data['id']}" if domain else data["id"]
        result[key] = data
    return result


def _normalize_property_entry(entry) -> dict:
    """Normalize a property entry to {id}."""
    if isinstance(entry, str):
        return {"id": entry}
    return {"id": entry["id"]}


def _collect_all_properties(concept_id: str, concepts_raw: dict) -> list:
    """Collect property entries from a concept and all its supertypes.

    ``concept_id`` must be a composite key as returned by ``_concept_key``.
    Supertype references in the YAML are bare ids; they are resolved to their
    composite keys via ``_resolve_concept_key`` before recursing.
    """
    visited = set()
    all_props = []
    seen_ids = set()

    def walk(cid):
        if cid in visited or cid not in concepts_raw:
            return
        visited.add(cid)
        concept = concepts_raw[cid]
        for st in concept.get("supertypes", []):
            walk(_resolve_concept_key(st, concepts_raw))
        for entry in concept.get("properties", []):
            norm = _normalize_property_entry(entry)
            if norm["id"] not in seen_ids:
                seen_ids.add(norm["id"])
                all_props.append(entry)

    walk(concept_id)
    return all_props


def _compute_uri(base_uri: str, domain: str | None, id_str: str) -> str:
    """Compute a URI with optional domain namespace segment."""
    if domain:
        return f"{base_uri}{domain}/{id_str}"
    return f"{base_uri}{id_str}"


def _compute_path(domain: str | None, id_str: str) -> str:
    """Compute a URL path with optional domain namespace segment."""
    if domain:
        return f"/{domain}/{id_str}"
    return f"/{id_str}"


def _compute_property_domain_namespace(
    prop_id: str,
    concepts_raw: dict[str, dict],
    properties_raw: dict[str, dict] | None = None,
) -> str | None:
    """Derive a property's domain namespace from the concepts that use it.

    If the property has an explicit ``domain_override`` field, that value
    is used directly (None for universal, a domain code for domain-specific).
    Otherwise, if all concepts using this property share the same non-null
    domain, the property gets that domain. Otherwise it's universal (None).
    """
    # Check for explicit override in the property's source YAML
    if properties_raw and prop_id in properties_raw:
        prop_data = properties_raw[prop_id]
        if "domain_override" in prop_data:
            return prop_data["domain_override"]

    domains = set()
    for concept_data in concepts_raw.values():
        for entry in concept_data.get("properties", []):
            pid = entry["id"] if isinstance(entry, dict) else entry
            if pid == prop_id:
                domains.add(concept_data.get("domain"))
    # Only assign a domain if all using concepts share exactly one non-null domain
    if len(domains) == 1:
        sole_domain = next(iter(domains))
        if sole_domain is not None:
            return sole_domain
    return None


def _property_to_json_schema(
    prop_data: dict,
    vocabularies: dict,
    out_vocabularies: dict | None = None,
    concept_schema_uris: dict | None = None,
    inline_only: frozenset[str] = frozenset(),
    descendants: dict[str, list[str]] | None = None,
) -> dict:
    """Convert a property definition to a JSON Schema property definition.

    ``concept_schema_uris`` is keyed by composite concept key
    (``<domain>/<id>`` or bare ``<id>``). Concept refs in ``prop_data`` must
    already be written in the same form (explicit ``crvs/Person`` for
    domain-scoped concepts, bare ``Person`` for root concepts).
    """
    prop_type = prop_data.get("type", "string")
    cardinality = prop_data.get("cardinality", "single")
    vocab_ref = prop_data.get("vocabulary")

    # If property has a vocabulary, generate enum constraint
    if vocab_ref and vocab_ref in vocabularies:
        vocab = vocabularies[vocab_ref]
        codes = [v["code"] for v in vocab.get("values", [])]
        item_schema: dict = {"type": "string"}
        if descendants is not None or len(codes) <= BESPOKE_VOCAB_SIZE_THRESHOLD:
            item_schema["enum"] = codes
        if out_vocabularies and vocab_ref in out_vocabularies:
            item_schema["$comment"] = out_vocabularies[vocab_ref]["uri"]
    elif prop_type.startswith("concept:"):
        # Reference to another concept: use oneOf with $ref when URI is known.
        ref_concept_id = prop_type.removeprefix("concept:")
        resolved_key = (
            _resolve_concept_key(ref_concept_id, concept_schema_uris)
            if concept_schema_uris is not None
            else ref_concept_id
        )
        if concept_schema_uris and resolved_key in inline_only:
            # A value type has no identity, so a reference string cannot stand for it.
            item_schema = {"$ref": concept_schema_uris[resolved_key]}
        elif concept_schema_uris and resolved_key in concept_schema_uris:
            if descendants is None:
                options = [
                    {"$ref": concept_schema_uris[resolved_key]},
                    {"type": "string", "description": "URI or identifier reference"},
                ]
                item_schema = {"oneOf": options}
            else:
                options = [
                    {"$ref": concept_schema_uris[key]}
                    for key in [resolved_key, *descendants[resolved_key]]
                ]
                inline_shape = options[0] if len(options) == 1 else {"anyOf": options}
                item_schema = {"oneOf": [inline_shape, dict(IRI_REFERENCE)]}
        else:
            item_schema = {"type": ["object", "string"]}
    elif prop_type == "any":
        item_schema = {}
    elif prop_type == "uri" and descendants is not None:
        item_schema = dict(IRI_REFERENCE)
    else:
        item_schema = dict(TYPE_MAP.get(prop_type, {"type": "string"}))

    if prop_data.get("any_of"):
        alternatives = [
            _property_to_json_schema(branch, vocabularies, out_vocabularies,
                                     concept_schema_uris, inline_only, descendants)
            for branch in prop_data["any_of"]
        ]
        union = {"anyOf": alternatives}
        item_schema = {"allOf": [item_schema, union]} if item_schema else union

    # Add description from English definition if available
    description = prop_data.get("definition", {}).get("en", "")
    if description:
        item_schema["description"] = description

    # Value constraints apply to each value, so they sit on the item schema.
    for key in ("minimum", "maximum", "pattern"):
        if prop_data.get(key) is not None:
            item_schema[key] = prop_data[key]
    if "allowed_strings" in prop_data:
        item_schema["enum"] = prop_data["allowed_strings"]

    if cardinality == "multiple":
        schema = {"type": "array", "items": item_schema}
        for key, keyword in (("minimum_cardinality", "minItems"), ("maximum_cardinality", "maxItems")):
            if prop_data.get(key) is not None:
                schema[keyword] = prop_data[key]
        if prop_data.get("required"):
            schema["minItems"] = max(1, schema.get("minItems", 0))
        return schema
    return item_schema


def _jsonld_coercion(prop: dict) -> str | None:
    """Choose one compact representation for the authored slot range."""
    prop_type = prop.get("type", "string")
    if prop_type == "any" and prop.get("any_of"):
        alternatives = {_jsonld_coercion(branch) for branch in prop["any_of"]}
        if len(alternatives) == 1:
            return alternatives.pop()
        # JSON-LD uses RDF integers and booleans for native JSON values without
        # coercion, so those can share a term with untyped literal strings.
        if alternatives <= {None, "xsd:integer", "xsd:boolean"}:
            return None
        raise ValueError(f"{prop['id']}: compact JSON-LD cannot choose coercion for its union")
    if prop_type.startswith("concept:"):
        return "@id"
    return JSONLD_TYPE_COERCION.get(prop_type)


def _concept_descendants(concepts: dict[str, dict]) -> dict[str, list[str]]:
    result = {}
    for key, concept in concepts.items():
        pending = list(concept.get("subtypes", []))
        visited = {key}
        while pending:
            subtype = pending.pop()
            if subtype in visited or subtype not in concepts:
                continue
            visited.add(subtype)
            pending.extend(concepts[subtype].get("subtypes", []))
        result[key] = sorted(visited - {key})
    return result


def _add_document_fields(
    schema: dict, class_uri: str, context: dict, aliases: dict[str, str], required: list[str]
):
    """Allow compact JSON-LD metadata and validate aliases exactly once."""
    type_terms = [class_uri]
    type_terms.extend(term for term, value in context.items() if value == class_uri)
    allowed_type = {"enum": list(dict.fromkeys(type_terms))}
    patterns = {
        r"^@(?:context)$": {},
        r"^@id$": dict(IRI_REFERENCE),
        r"^(?:@type|type)$": {
            "anyOf": [allowed_type, {"type": "array", "items": {"type": "string"},
                                    "contains": allowed_type}],
        },
    }
    clauses = [{"not": {"required": ["type", "@type"]}}]
    for name in list(schema["properties"]):
        alias = aliases.get(name)
        if not alias:
            continue
        patterns[f"^{re.escape(alias)}$"] = schema["properties"][name]
        clauses.append({"not": {"required": [name, alias]}})
        if name in required:
            required.remove(name)
            clauses.append({"anyOf": [{"required": [name]}, {"required": [alias]}]})
    schema["patternProperties"] = patterns
    schema["additionalProperties"] = False
    schema["allOf"] = clauses


def _disclosure_digest_array_schema() -> dict:
    return {"type": "array", "items": {"type": "string", "minLength": 1}}


def _credential_claim_shape(properties: dict, selected: list[str], subject_type: str) -> dict:
    if not isinstance(selected, list) or not all(isinstance(field, str) for field in selected):
        raise ValueError(f"{subject_type}: credential claim fields must be a list of names")
    unknown = set(selected) - properties.keys()
    if unknown:
        raise ValueError(f"{subject_type}: unknown credential claim fields {sorted(unknown)}")
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "type": {"const": subject_type},
            "_sd": _disclosure_digest_array_schema(),
            **{name: properties[name] for name in selected},
        },
    }


def _apply_credential_claim_profile(
    schema: dict, profile: dict, subject: str, included: list[str]
):
    """Constrain visible claims to the named credential profile."""
    subject_fields = profile["subject"]
    nested_fields = profile["included"]
    if not isinstance(nested_fields, dict) or set(nested_fields) != set(included):
        raise ValueError(f"{schema['title']}: claim profiles must cover exactly the included concepts")

    envelope = schema["properties"]
    raw_claims = envelope["credentialSubject"]["properties"]
    claims = _credential_claim_shape(raw_claims, subject_fields, subject.split("/")[-1])
    required_nested = []
    for concept, selection in nested_fields.items():
        class_name = concept.split("/")[-1]
        key = _to_snake_case(class_name)
        if key not in raw_claims:
            raise ValueError(f"{schema['title']}: unknown included credential concept {concept}")
        nested = _credential_claim_shape(raw_claims[key]["properties"], selection["fields"], class_name)
        required = selection["required"]
        if not isinstance(required, list) or not set(required) <= set(selection["fields"]):
            raise ValueError(f"{class_name}: required credential claims must be selected fields")
        if required:
            nested["required"] = required
        claims["properties"][key] = nested
        required_nested.append(key)

    if required_nested:
        claims["required"] = required_nested
    else:
        claims["anyOf"] = [{"required": [name]} for name in subject_fields]
    envelope["credentialSubject"] = claims
    envelope["iss"] = {**IRI_REFERENCE, "format": "uri", "description": "Issuer identifier (DID or URL)"}
    envelope.update(
        {
            "aud": {
                "description": "Intended JWT audience",
                "oneOf": [
                    {"type": "string", "minLength": 1},
                    {"type": "array", "minItems": 1, "items": {"type": "string", "minLength": 1}},
                ],
            },
            "jti": {"type": "string", "minLength": 1, "description": "JWT identifier"},
            "vct#integrity": {
                "type": "string",
                "minLength": 1,
                "description": "Integrity metadata for the credential type",
            },
            "_sd": _disclosure_digest_array_schema(),
            "status": {
                "type": "object",
                "description": "Token Status List reference for this credential",
                "required": ["status_list"],
                "additionalProperties": False,
                "properties": {
                    "status_list": {
                        "type": "object",
                        "required": ["idx", "uri"],
                        "additionalProperties": False,
                        "properties": {
                            "idx": {"type": "integer", "minimum": 0},
                            "uri": {
                                **IRI_REFERENCE,
                                "format": "uri",
                                "description": "Status List Token URI",
                            },
                        },
                    },
                },
            },
        }
    )
    schema["required"].append("credentialSubject")
    schema["additionalProperties"] = False


def _legacy_mapping_candidates(mappings: dict | None) -> dict | None:
    """Retain reader annotations for review without publishing them as lookups."""
    if not mappings:
        return mappings
    result = {}
    for system, mapping in mappings.items():
        candidates = []
        for row in mapping.get("values", []):
            candidate = dict(row)
            candidate.pop("lookup_review", None)
            candidate["canonical_value"] = row.get("canonical_value", row.get("maps_to"))
            candidate["maps_to"] = None
            candidate["direction"] = "unspecified"
            candidates.append(candidate)
        result[system] = {**mapping, "values": candidates}
    return result


def _load_bespoke_raw(schema_dir: Path) -> dict:
    """Load per-element raw dicts from the bespoke ``schema/**`` tree.

    Returns the same shape that ``build/linkml_reader.load_raw_from_linkml``
    returns: ``{meta, concepts, properties, vocabularies, bibliography,
    credentials, categories}``. Keeping the two source-of-truth paths
    behind a common dict shape lets ``build_vocabulary`` consume either
    input identically.
    """
    return {
        "meta": load_yaml(schema_dir / "_meta.yaml"),
        "concepts": _load_all_yaml_by_id(schema_dir / "concepts"),
        "properties": _load_all_yaml_by_id(schema_dir / "properties"),
        "vocabularies": _load_vocabularies_indexed(schema_dir / "vocabularies"),
        "bibliography": _load_bibliography_by_id(schema_dir / "bibliography"),
        "credentials": _load_all_yaml_by_id(schema_dir / "credentials"),
        "categories": (
            load_yaml(schema_dir / "categories.yaml")
            if (schema_dir / "categories.yaml").exists() else {}
        ),
    }


def build_vocabulary(
    schema_dir: Path | None = None,
    *,
    raws: dict | None = None,
    crosswalks_dir: Path | None = None,
    strict_crosswalks: bool = False,
) -> dict:
    """Build the full vocabulary output from a schema directory.

    The directory layout selects the reader: ``schema_dir/publicschema.yaml``
    triggers the LinkML reader (the post-cutover canonical shape); otherwise
    the bespoke per-element YAML loaders are used (legacy / tests).

    Pass ``raws`` to bypass file I/O and feed a pre-loaded dict.

    ``crosswalks_dir`` overrides where authored value_crosswalks are read
    from; defaults to ``<schema_dir>/value_crosswalks``. Authored
    crosswalks are the post-cutover source of truth for per-system
    ``system_mappings`` blocks; where one exists for a given
    (vocabulary/property, target_system), it replaces whatever the
    reader produced. Set ``strict_crosswalks=True`` to fail the build
    on any crosswalk whose ``standard:`` block contains a literal
    ``"TODO"`` placeholder.

    Returns a dict with keys: meta, concepts, properties, vocabularies,
    bibliography, categories, context, concept_schemas, credential_schemas,
    jsonld_docs.
    """
    if raws is None:
        if schema_dir is None:
            schema_dir = Path("schema")
        schema_dir = Path(schema_dir)
        if (schema_dir / "publicschema.yaml").exists():
            from build.linkml_reader import load_raw_from_linkml
            raws = load_raw_from_linkml(schema_dir)
        else:
            raws = _load_bespoke_raw(schema_dir)

    if crosswalks_dir is None and schema_dir is not None:
        crosswalks_dir = Path(schema_dir) / "value_crosswalks"

    meta = raws.get("meta") or {}
    base_uri = meta.get("base_uri", "https://publicschema.org/")

    native = raws.get("linkml", False)
    concepts_raw: dict[str, dict] = raws.get("concepts") or {}
    properties_raw: dict[str, dict] = raws.get("properties") or {}
    vocabularies_raw: dict[str, dict] = raws.get("vocabularies") or {}
    bibliography_raw: dict[str, dict] = raws.get("bibliography") or {}
    categories_raw: dict[str, dict] = raws.get("categories") or {}
    credentials_raw_preloaded: dict[str, dict] = raws.get("credentials") or {}

    # Compute property domains (which concepts use each property)
    property_domains: dict[str, list[str]] = {
        pid: [] for pid in properties_raw
    }
    for concept_id, concept_data in concepts_raw.items():
        for entry in concept_data.get("properties", []):
            prop_id = entry["id"] if isinstance(entry, dict) else entry
            if prop_id in property_domains:
                property_domains[prop_id].append(concept_id)

    # Build output concepts.
    # Keys are composite (``<domain>/<id>`` for domain-scoped, bare ``<id>``
    # for universal). The ``id`` field inside each entry is always the bare
    # short name; the key is used only for internal lookups.
    # Supertype/subtype refs from YAML are bare ids; they are resolved to
    # composite keys here so downstream lookups work without re-resolving.
    out_concepts = {}
    for concept_id, data in concepts_raw.items():
        domain = data.get("domain")
        bare_id = data["id"]
        out_concepts[concept_id] = {
            "id": bare_id,
            "domain": domain,
            "uri": data.get("uri") or _compute_uri(base_uri, domain, bare_id),
            "path": _compute_path(domain, bare_id),
            "maturity": data.get("maturity"),
            "abstract": data.get("abstract", False),
            "featured": bool(data.get("featured", False)),
            "label": data.get("label", {}),
            "definition": data.get("definition", {}),
            "properties": [
                _normalize_property_entry(e)
                for e in data.get("properties", [])
            ],
            # Supertype/subtype refs are stored as written (bare for root,
            # composite for domain-scoped concepts). Downstream iteration
            # (rdf_export, SHACL, JSON-LD) looks them up directly in
            # out_concepts.
            "subtypes": list(data.get("subtypes", [])),
            "supertypes": list(data.get("supertypes", [])),
            "convergence": data.get("convergence"),
            "external_equivalents": data.get("external_equivalents"),
            "property_groups": data.get("property_groups"),
        }

    # Build output properties
    out_properties = {}
    for prop_id, data in properties_raw.items():
        prop_ns = _compute_property_domain_namespace(prop_id, concepts_raw, properties_raw)
        system_mappings = data.get("system_mappings")
        out_properties[prop_id] = {
            "id": prop_id,
            "domain": prop_ns,
            "uri": data.get("uri") or _compute_uri(base_uri, prop_ns, prop_id),
            "path": _compute_path(prop_ns, prop_id),
            "maturity": data.get("maturity"),
            "label": data.get("label", {}),
            "definition": data.get("definition", {}),
            "type": data.get("type"),
            "cardinality": data.get("cardinality"),
            "vocabulary": data.get("vocabulary"),
            "references": data.get("references"),
            "minimum": data.get("minimum"),
            "maximum": data.get("maximum"),
            "pattern": data.get("pattern"),
            "used_by": property_domains.get(prop_id, []),
            "schema_org_equivalent": data.get("schema_org_equivalent"),
            "sensitivity": data.get("sensitivity"),
            "system_mappings": _legacy_mapping_candidates(system_mappings) if native else system_mappings,
            "external_equivalents": data.get("external_equivalents"),
            "convergence": data.get("convergence"),
            "category": data.get("category"),
            "core": data.get("core"),
            "age_applicability": data.get("age_applicability"),
            "valid_instruments": data.get("valid_instruments"),
            "immutable_after_status": data.get("immutable_after_status"),
        }

    # Build output vocabularies. Vocabularies are keyed by their canonical
    # reference form: '<domain>/<id>' for domain-scoped vocabularies,
    # bare '<id>' for universal ones. The key format matches how properties
    # reference the vocabulary (property's `vocabulary:` field) and how
    # the site route at /<domain>/vocab/<id> or /vocab/<id> is laid out.
    out_vocabularies = {}
    for vocab_key, data in vocabularies_raw.items():
        vocab_id = data["id"]
        vocab_ns = data.get("domain")
        system_mappings = data.get("system_mappings")
        # Vocabulary URI/path are /vocab/<domain>/<id> for domain-scoped vocabs
        # and /vocab/<id> for universal. This keeps all vocabularies under a
        # single /vocab/ namespace on the site while preserving the domain
        # segment to prevent cross-domain name collisions.
        vocab_base = f"{base_uri}vocab/{vocab_key}"
        vocab_path = f"/vocab/{vocab_key}"
        values = []
        for v in data.get("values", []):
            value_out = {
                "code": v["code"],
                "uri": f"{vocab_base}/{v['code']}",
                "label": v.get("label", {}),
                "standard_code": v.get("standard_code"),
                "definition": v.get("definition", {}),
            }
            if v.get("group_type_applicability") is not None:
                value_out["group_type_applicability"] = list(v["group_type_applicability"])
            if v.get("level") is not None:
                value_out["level"] = v["level"]
            if v.get("parent_code") is not None:
                value_out["parent_code"] = v["parent_code"]
            values.append(value_out)
        out_vocabularies[vocab_key] = {
            "id": vocab_id,
            "domain": vocab_ns,
            "uri": vocab_base,
            "path": vocab_path,
            "maturity": data.get("maturity"),
            "label": data.get("label", {}),
            "definition": data.get("definition", {}),
            "standard": data.get("standard"),
            "values": values,
            "system_mappings": _legacy_mapping_candidates(system_mappings) if native else system_mappings,
            "external_equivalents": data.get("external_equivalents"),
            "same_standard_systems": data.get("same_standard_systems"),
            "external_values": data.get("external_values", False),
            "references": data.get("references", []),
        }

    # Overlay authored value_crosswalks back onto out_vocabularies and
    # out_properties as the canonical post-cutover source of truth for
    # ``system_mappings``. Authored crosswalks (under
    # schema/value_crosswalks/) replace whatever system_mappings the
    # reader produced for the same (source, target_system) pair: this
    # restores per-(vocab, system) ``vocabulary_name``,
    # ``unmapped_canonical``, and per-pair notes that the lossy LinkML
    # migration dropped, and keeps property crosswalks in sync with the
    # same authoring path the vocabularies now use.
    #
    # The overlay merges per target_system_id rather than replacing
    # wholesale: reader-side mappings for target systems that have no
    # authored crosswalk yet remain visible as candidates. Only reviewed
    # crosswalks can publish automatic lookups in a native build.
    if crosswalks_dir is not None:
        from build.value_crosswalks import (
            load_crosswalks,
            synthesize_system_mappings,
        )
        cw_index = load_crosswalks(crosswalks_dir, strict=strict_crosswalks)
        for vocab_key in out_vocabularies:
            synth = synthesize_system_mappings(cw_index, "vocabulary", vocab_key)
            if synth is not None:
                existing = out_vocabularies[vocab_key].get("system_mappings") or {}
                out_vocabularies[vocab_key]["system_mappings"] = {**existing, **synth}
        for prop_id in out_properties:
            synth = synthesize_system_mappings(cw_index, "property", prop_id)
            if synth is not None:
                existing = out_properties[prop_id].get("system_mappings") or {}
                out_properties[prop_id]["system_mappings"] = {**existing, **synth}

    # Build bibliography output and reverse indexes. Each entry's `informs`
    # block points at concepts/vocabularies/properties; we mirror those edges
    # back onto each entity as `bibliography_refs` so the site can render
    # per-entity reference sections without re-scanning the whole catalog.
    out_bibliography = {}
    concept_bib_refs: dict[str, list[str]] = {cid: [] for cid in out_concepts}
    vocab_bib_refs: dict[str, list[str]] = {vid: [] for vid in out_vocabularies}
    property_bib_refs: dict[str, list[str]] = {pid: [] for pid in out_properties}

    for bib_id, data in bibliography_raw.items():
        informs = data.get("informs") or {"concepts": [], "vocabularies": [], "properties": []}
        out_bibliography[bib_id] = {
            "id": bib_id,
            "title": data.get("title"),
            "short_title": data.get("short_title"),
            "standard_number": data.get("standard_number"),
            "publisher": data.get("publisher"),
            "authors": data.get("authors", []),
            "year": data.get("year"),
            "version": data.get("version"),
            "type": data.get("type"),
            "domain": data.get("domain"),
            "uri": data.get("uri"),
            "access": data.get("access"),
            "status": data.get("status"),
            "informs": {
                "concepts": list(informs.get("concepts", [])),
                "vocabularies": list(informs.get("vocabularies", [])),
                "properties": list(informs.get("properties", [])),
            },
        }
        for cid in informs.get("concepts", []):
            # Bibliography entries reference concepts by the same key form used
            # in out_concepts: bare ids for root concepts, composite
            # ``domain/id`` keys for domain-scoped concepts.
            resolved_cid = _resolve_concept_key(cid, out_concepts)
            if resolved_cid in concept_bib_refs:
                concept_bib_refs[resolved_cid].append(bib_id)
            else:
                print(
                    f"WARNING: bibliography {bib_id!r} informs concept {cid!r} which is not defined",
                    file=sys.stderr,
                )
        for vid in informs.get("vocabularies", []):
            if vid in vocab_bib_refs:
                vocab_bib_refs[vid].append(bib_id)
            else:
                print(
                    f"WARNING: bibliography {bib_id!r} informs vocabulary {vid!r} which is not defined",
                    file=sys.stderr,
                )
        for pid in informs.get("properties", []):
            if pid in property_bib_refs:
                property_bib_refs[pid].append(bib_id)
            else:
                print(
                    f"WARNING: bibliography {bib_id!r} informs property {pid!r} which is not defined",
                    file=sys.stderr,
                )

    for cid, refs in concept_bib_refs.items():
        out_concepts[cid]["bibliography_refs"] = sorted(refs)
    for vid, refs in vocab_bib_refs.items():
        out_vocabularies[vid]["bibliography_refs"] = sorted(refs)
    for pid, refs in property_bib_refs.items():
        out_properties[pid]["bibliography_refs"] = sorted(refs)

    # Build JSON-LD context. Concept URIs are bare (the HTML page URL IS the
    # concept URI, following the schema.org pattern). The .jsonld representation
    # is discoverable via <link rel="alternate"> on the HTML page.
    context_map: dict[str, object] = {
        "@vocab": base_uri,
        "xsd": "http://www.w3.org/2001/XMLSchema#",
        "schema": "https://schema.org/",
        "ps": "https://publicschema.org/meta/",
        "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
        "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
        "skos": "http://www.w3.org/2004/02/skos/core#",
        "dpv": "https://w3id.org/dpv#",
        "dpv-pd": "https://w3id.org/dpv/pd#",
        "dpv-gdpr": "https://w3id.org/dpv/legal/eu/gdpr#",
        "dpv-tech": "https://w3id.org/dpv/tech#",
        "dpv-loc": "https://w3id.org/dpv/loc#",
        "type": "@type",
    }
    # URI-valued predicates need @type:@id so JSON-LD processors
    # treat values as URI references, not plain strings.
    context_map["schema:domainIncludes"] = {
        "@id": "https://schema.org/domainIncludes",
        "@type": "@id",
    }
    context_map["schema:rangeIncludes"] = {
        "@id": "https://schema.org/rangeIncludes",
        "@type": "@id",
    }
    context_map["rdfs:subClassOf"] = {
        "@id": "http://www.w3.org/2000/01/rdf-schema#subClassOf",
        "@type": "@id",
        "@container": "@set",
    }
    context_map["ps:subtypes"] = {
        "@id": "https://publicschema.org/meta/subtypes",
        "@type": "@id",
        "@container": "@set",
    }
    context_map["ps:references"] = {
        "@id": "https://publicschema.org/meta/references",
        "@type": "@id",
    }
    context_map["ps:vocabulary"] = {
        "@id": "https://publicschema.org/meta/vocabulary",
        "@type": "@id",
    }
    # SKOS match predicates and rdfs:seeAlso need explicit @id expansions
    # and @type:@id coercion so JSON-LD processors treat values as URI
    # references. CURIE keys alone are not valid context terms; the full
    # IRI must be provided via @id.
    skos_base = "http://www.w3.org/2004/02/skos/core#"
    for skos_pred in MATCH_PREDICATES.values():
        local = skos_pred.split(":", 1)[1]
        context_map[skos_pred] = {"@id": f"{skos_base}{local}", "@type": "@id"}
    context_map["rdfs:seeAlso"] = {
        "@id": "http://www.w3.org/2000/01/rdf-schema#seeAlso",
        "@type": "@id",
    }
    concepts_by_name: dict[str, list[dict]] = {}
    for concept_key in sorted(out_concepts):
        concept_out = out_concepts[concept_key]
        concepts_by_name.setdefault(concept_out["id"], []).append(concept_out)
        if concept_out.get("domain"):
            context_map[f"{concept_out['domain']}/{concept_out['id']}"] = concept_out["uri"]
    for name, candidates in concepts_by_name.items():
        # Root concepts own their established bare names. Domain concepts keep
        # a bare alias only when unambiguous, and always have a qualified alias.
        # Import traversal order must never choose a different RDF identity.
        root = next((candidate for candidate in candidates if not candidate.get("domain")), None)
        if root is not None:
            context_map[name] = root["uri"]
        elif len(candidates) == 1:
            context_map[name] = candidates[0]["uri"]
    jsonld_aliases = {}
    for prop_id, prop_out in out_properties.items():
        prop_uri = prop_out["uri"]
        coercion = _jsonld_coercion(properties_raw[prop_id])
        cardinality = properties_raw[prop_id].get("cardinality", "single")
        if coercion:
            entry: dict[str, str] = {"@id": prop_uri, "@type": coercion}
        elif cardinality == "multiple":
            # Multi-valued properties need an object entry for @container
            entry = {"@id": prop_uri}
        else:
            context_map[prop_id] = prop_uri
            entry = None
        if entry is not None:
            if cardinality == "multiple":
                entry["@container"] = "@set"
            context_map[prop_id] = entry
        # Add camelCase alias for schema.org equivalent properties
        schema_eq = properties_raw[prop_id].get("schema_org_equivalent")
        if schema_eq and schema_eq.startswith("schema:"):
            alias = schema_eq.split(":", 1)[1]
            # Alias points to the same context entry as the original property
            context_map[alias] = context_map[prop_id]
            if alias != prop_id:
                jsonld_aliases[prop_id] = alias
    # Add credential types to context with explicit URIs.
    # credentials_raw is supplied via raws (bespoke loader or linkml_reader);
    # both produce the same per-id dict shape ({id, subject_concept, included_concepts}).
    credentials_raw = credentials_raw_preloaded
    for cred_id in credentials_raw:
        context_map[cred_id] = f"{base_uri}credentials/{cred_id}"
    version = meta.get("version", "0.1.0")
    maturity = meta.get("maturity", "draft")
    # Use "draft" as version label while unreleased; major.minor once stable
    version_label = "draft" if maturity == "draft" else ".".join(version.split(".")[:2])
    context = {
        "@context": context_map,
    }

    # Pre-compute concept schema URIs for $ref lookups, keyed by the same
    # composite key (``<domain>/<id>``) used for out_concepts. Property type
    # fields must reference concepts in that same form (explicit
    # ``crvs/Person`` for domain-scoped, bare ``Person`` for root).
    concept_schema_uris: dict[str, str] = {}
    for concept_id, data in concepts_raw.items():
        bare_id = data["id"]
        concept_domain = data.get("domain")
        concept_path = _compute_path(concept_domain, bare_id)
        concept_schema_uris[concept_id] = f"{base_uri.rstrip('/')}{concept_path}.schema.json"

    # Build JSON Schema per concept. Keys are composite (matching out_concepts).
    inline_only = frozenset(key for key, data in concepts_raw.items() if data.get("inline_only"))
    descendants = _concept_descendants(out_concepts) if raws.get("linkml") else None
    concept_schemas = {}
    for concept_id, data in concepts_raw.items():
        bare_id = data["id"]
        all_props_entries = _collect_all_properties(concept_id, concepts_raw)
        schema_props = {}
        slot_overrides = data.get("slot_overrides", {})
        effective_props = {**properties_raw, **slot_overrides}
        for entry in all_props_entries:
            norm = _normalize_property_entry(entry)
            prop_id = norm["id"]
            if prop_id in effective_props:
                schema_props[prop_id] = _property_to_json_schema(
                    effective_props[prop_id], vocabularies_raw, out_vocabularies,
                    concept_schema_uris, inline_only, descendants,
                )

        # Extract repeated vocab enums into $defs
        # Count how many times each vocab ref appears across properties
        vocab_usage: dict[str, int] = {}
        for entry in all_props_entries:
            norm = _normalize_property_entry(entry)
            prop_id = norm["id"]
            if prop_id in effective_props:
                vref = effective_props[prop_id].get("vocabulary")
                if vref and vref in vocabularies_raw:
                    if descendants is not None or len(vocabularies_raw[vref].get("values", [])) <= BESPOKE_VOCAB_SIZE_THRESHOLD:
                        vocab_usage[vref] = vocab_usage.get(vref, 0) + 1

        defs: dict[str, dict] = {}
        for vref, count in vocab_usage.items():
            if count < 2:
                continue
            vocab = vocabularies_raw[vref]
            codes = [v["code"] for v in vocab.get("values", [])]
            def_entry: dict = {"type": "string", "enum": codes}
            if out_vocabularies and vref in out_vocabularies:
                def_entry["$comment"] = out_vocabularies[vref]["uri"]
            vocab_desc = vocab.get("definition", {}).get("en", "")
            if vocab_desc:
                def_entry["description"] = vocab_desc
            defs[vref] = def_entry

        # Replace inline occurrences with $ref for deduped vocabs
        for prop_key, prop_schema in schema_props.items():
            for vref in defs:
                if prop_schema.get("type") == "array":
                    items = prop_schema.get("items", {})
                    if items.get("enum") and items.get("$comment", "").endswith(f"/vocab/{vref}"):
                        if raws.get("linkml"):
                            items.pop("enum")
                            items["$ref"] = f"#/$defs/{vref}"
                        else:
                            prop_schema["items"] = {"$ref": f"#/$defs/{vref}"}
                elif prop_schema.get("enum") and prop_schema.get("$comment", "").endswith(f"/vocab/{vref}"):
                    if raws.get("linkml"):
                        prop_schema.pop("enum")
                        prop_schema["$ref"] = f"#/$defs/{vref}"
                    else:
                        schema_props[prop_key] = {"$ref": f"#/$defs/{vref}"}

        concept_domain = data.get("domain")
        concept_path = _compute_path(concept_domain, bare_id)
        concept_schema: dict = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": f"{base_uri.rstrip('/')}{concept_path}.schema.json",
            "title": bare_id,
        }
        concept_desc = data.get("definition", {}).get("en", "")
        if concept_desc:
            concept_schema["description"] = concept_desc
        concept_schema["type"] = "object"
        if defs:
            concept_schema["$defs"] = defs
        concept_schema["properties"] = schema_props
        required = [
            prop_id for prop_id in schema_props
            if effective_props[prop_id].get("required") or (effective_props[prop_id].get("minimum_cardinality") or 0) > 0
        ]
        if descendants is not None:
            _add_document_fields(concept_schema, out_concepts[concept_id]["uri"], context_map, jsonld_aliases, required)
        if required:
            concept_schema["required"] = required
        concept_schemas[concept_id] = concept_schema

    # Build SD-JWT VC credential schemas
    # credentials_raw was already loaded above for context generation
    from build.credential_artifacts import CREDENTIAL_DIRECTORY, bundle_claim_schema

    credential_schemas = {}
    schemas_by_uri = {schema["$id"]: schema for schema in concept_schemas.values()}
    for cred_id, cred_data in credentials_raw.items():
        subject_concept_id = cred_data.get("subject_concept")
        subject_key = (
            _resolve_concept_key(subject_concept_id, concept_schemas)
            if subject_concept_id
            else None
        )
        if not subject_key or subject_key not in concept_schemas:
            continue

        # Start with the subject concept's properties as credentialSubject
        subject_schema = dict(concept_schemas[subject_key])
        subject_props = dict(subject_schema.get("properties", {}))

        # Merge $defs from subject concept and included concepts
        cred_defs: dict = {}
        if "$defs" in subject_schema:
            cred_defs.update(subject_schema["$defs"])

        # Add nested included concepts as sub-objects
        for included_id in cred_data.get("included_concepts", []):
            included_key = _resolve_concept_key(included_id, concept_schemas)
            if included_key in concept_schemas:
                nested = dict(concept_schemas[included_key])
                nested_obj: dict = {
                    "type": "object",
                    "properties": nested.get("properties", {}),
                }
                if "required" in nested:
                    nested_obj["required"] = nested["required"]
                # Use snake_case of the bare concept name (without the
                # "domain/" prefix) as the property key on the credential.
                bare_id = included_id.split("/")[-1]
                subject_props[_to_snake_case(bare_id)] = nested_obj
                # Merge $defs from included concept
                if "$defs" in nested:
                    cred_defs.update(nested["$defs"])

        claim_profile = cred_data.get("claim_fields")
        credential_directory = CREDENTIAL_DIRECTORY
        if native:
            if claim_profile is None:
                raise ValueError(f"{cred_id}: a published credential requires claim_fields_json")
            profile_version = cred_data.get("claim_profile_version")
            if not isinstance(profile_version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", profile_version):
                raise ValueError(f"{cred_id}: claim_profile_version must be a major.minor.patch version")
            credential_directory /= profile_version
        vct = f"{base_uri}{credential_directory.as_posix()}/{cred_id}"

        # Build SD-JWT VC schema
        credential_schema: dict = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": f"{vct}.schema.json",
            "title": cred_id,
            "type": "object",
            "required": ["vct", "iss", "iat"],
        }
        if cred_defs:
            credential_schema["$defs"] = cred_defs
        credential_schema["properties"] = {
            "vct": {
                "type": "string",
                "const": vct,
                "description": "Verifiable credential type identifier",
            },
            "iss": {
                "type": "string",
                "description": "Issuer identifier (DID or URL)",
            },
            "sub": {
                "type": "string",
                "description": "Subject identifier",
            },
            "iat": {
                "type": "integer",
                "description": "Issued at (Unix timestamp)",
            },
            "nbf": {
                "type": "integer",
                "description": "Not before (Unix timestamp)",
            },
            "exp": {
                "type": "integer",
                "description": "Expiration time (Unix timestamp)",
            },
            "cnf": {
                "type": "object",
                "description": "Confirmation claim for key binding",
            },
            "_sd_alg": {
                "type": "string",
                "description": "Selective disclosure hash algorithm",
            },
            "credentialSubject": {
                "type": "object",
                "properties": subject_props,
            },
        }
        if claim_profile is not None:
            _apply_credential_claim_profile(
                credential_schema, claim_profile, subject_key, cred_data["included_concepts"],
            )
            credential_schema = bundle_claim_schema(credential_schema, schemas_by_uri)
        credential_schemas[cred_id] = credential_schema

    # Build JSON-LD documents for concepts, properties, and vocabularies.
    # These are written to dist/jsonld/ and served as static files.
    context_url = f"{base_uri}ctx/{version_label}.jsonld"
    jsonld_docs: dict[str, dict] = {}

    for concept_id, concept_out in out_concepts.items():
        domain = concept_out.get("domain")
        bare_id = concept_out["id"]
        key = f"concepts/{domain}/{bare_id}.jsonld" if domain else f"concepts/{bare_id}.jsonld"
        jsonld_docs[key] = _concept_to_jsonld(
            concept_out, concepts_raw[concept_id], context_url,
            out_concepts, out_properties, properties_raw,
            out_vocabularies,
            native=native,
        )

    for prop_id, prop_out in out_properties.items():
        prop_ns = _compute_property_domain_namespace(prop_id, concepts_raw, properties_raw)
        key = f"properties/{prop_ns}/{prop_id}.jsonld" if prop_ns else f"properties/{prop_id}.jsonld"
        jsonld_docs[key] = _property_to_jsonld(
            prop_out, properties_raw[prop_id], context_url,
            out_concepts, out_vocabularies,
            native=native,
        )

    for vocab_key, vocab_out in out_vocabularies.items():
        # vocab_key is '<domain>/<id>' for domain-scoped vocabs, bare '<id>'
        # otherwise. The path mirrors the site's /vocab/... URL structure.
        key = f"vocab/{vocab_key}.jsonld"
        jsonld_docs[key] = _vocabulary_to_jsonld(
            vocab_out, vocabularies_raw[vocab_key], context_url,
            native=native,
        )

    # Build categories output for vocabulary.json
    out_categories = {}
    for cat_id, cat_data in categories_raw.items():
        out_categories[cat_id] = {"label": cat_data.get("label", {})}

    return {
        "meta": meta,
        "concepts": out_concepts,
        "properties": out_properties,
        "vocabularies": out_vocabularies,
        "bibliography": out_bibliography,
        "categories": out_categories,
        "context": context,
        "concept_schemas": concept_schemas,
        "credential_schemas": credential_schemas,
        "jsonld_docs": jsonld_docs,
    }


def _output_path(path: str) -> Path | None:
    """Return a safe relative path for a generated artifact URL."""
    if not isinstance(path, str) or not path:
        return None
    relative = Path(path.lstrip("/"))
    if relative == Path(".") or relative.is_absolute() or ".." in relative.parts:
        return None
    return relative


def _path_below(path: str, root: Path) -> Path | None:
    """Return a safe path relative to one expected generated URL root."""
    relative = _output_path(path)
    if relative is None:
        return None
    try:
        return relative.relative_to(root)
    except ValueError:
        return None


def _object_values(value: object):
    """Return mapping values, or no values when prior JSON has the wrong shape."""
    return value.values() if isinstance(value, dict) else ()


def _generated_outputs(manifest: dict, vocabulary: dict) -> dict[str, set[Path]]:
    """List dynamic artifacts owned by one completed build.

    The existing manifest identifies downloads, schemas, and vocabulary
    documents. vocabulary.json supplies the corresponding concept and property
    paths, including property JSON-LD documents which predate manifest entries.
    """
    dist_paths: set[Path] = set()
    public_paths: set[Path] = set()
    artifacts = manifest.get("artifacts")
    if isinstance(artifacts, dict) and artifacts.get("linkml_source") == "/linkml-source.zip":
        dist_paths.add(Path("linkml-source.zip"))

    for concept in _object_values(manifest.get("concepts")):
        if not isinstance(concept, dict):
            continue
        for key, root in (("schema", "schemas"), ("jsonld", "jsonld/concepts")):
            relative = _output_path(concept.get(key, ""))
            if relative is not None:
                dist_paths.add(Path(root) / relative)
        for key in ("csv", "xlsx_definition", "xlsx_template"):
            relative = _path_below(concept.get(key, ""), Path("downloads"))
            if relative is not None:
                dist_paths.add(Path("downloads") / relative)
                public_paths.add(relative)
                public_paths.add(Path("downloads") / relative)

    for credential in _object_values(manifest.get("credentials")):
        if not isinstance(credential, dict):
            continue
        legacy = credential.get("legacy", [])
        for profile in (credential, *(legacy if isinstance(legacy, list) else [])):
            if not isinstance(profile, dict):
                continue
            relative = _path_below(profile.get("schema", ""), Path("schemas/credentials"))
            if relative is not None:
                dist_paths.add(Path("schemas/credentials") / relative)
                public_paths.add(Path("schemas/credentials") / relative)

    for vocab in _object_values(manifest.get("vocabularies")):
        if not isinstance(vocab, dict):
            continue
        relative = _path_below(vocab.get("jsonld", ""), Path("vocab"))
        if relative is not None:
            dist_paths.add(Path("jsonld/vocab") / relative)

    for property_data in _object_values(vocabulary.get("properties")):
        if not isinstance(property_data, dict):
            continue
        relative = _output_path(property_data.get("path", ""))
        if relative is not None:
            dist_paths.add(Path("jsonld/properties") / relative.with_suffix(".jsonld"))

    for concept_data in _object_values(vocabulary.get("concepts")):
        if not isinstance(concept_data, dict):
            continue
        relative = _output_path(concept_data.get("path", ""))
        if relative is not None:
            public_paths.add(relative.with_suffix(".schema.json"))
        concept_id = concept_data.get("id")
        domain = concept_data.get("domain")
        if isinstance(concept_id, str) and concept_id and (
            domain is None or isinstance(domain, str)
        ):
            download_dir = _output_path(domain) if domain else Path()
            if download_dir is None:
                continue
            for suffix in (".csv", "-definition.xlsx", "-template.xlsx"):
                filename = _output_path(f"{concept_id}{suffix}")
                if filename is None or len(filename.parts) != 1:
                    continue
                download = download_dir / filename
                public_paths.add(download)
                public_paths.add(Path("downloads") / download)

    for name in ("vocabulary.json", "system_matchings.json"):
        public_paths.add(Path(name))
    for locale in ("en", "fr", "es"):
        public_paths.add(Path("preview") / f"{locale}.json")

    return {"dist": dist_paths, "public": public_paths}


def _read_generated_index(*paths: Path) -> list[dict] | None:
    """Read a prior build's JSON ownership files; ``None`` skips pruning.

    A missing file is a first build. A malformed one leaves stale files in
    place, so say so rather than silently skipping the cleanup.
    """
    documents = []
    for path in paths:
        try:
            document = json.loads(path.read_text())
        except FileNotFoundError:
            return None
        except json.JSONDecodeError as error:
            reason = str(error)
        else:
            if isinstance(document, dict):
                documents.append(document)
                continue
            reason = f"expected a JSON object, got {type(document).__name__}"
        print(
            f"WARNING: {path} is not a usable generated-artifact index ({reason}); "
            "stale generated files from the previous build are not pruned",
            file=sys.stderr,
        )
        return None
    return documents


def _read_generated_outputs(dist_dir: Path) -> dict[str, set[Path]]:
    """Read the previous build's ownership data without trusting malformed JSON."""
    documents = _read_generated_index(dist_dir / "manifest.json", dist_dir / "vocabulary.json")
    if documents is None:
        return {"dist": set(), "public": set()}
    return _generated_outputs(*documents)


def _read_public_generated_outputs(public_dir: Path) -> dict[str, set[Path]]:
    """Recover copied-artifact ownership from the prior public vocabulary."""
    documents = _read_generated_index(public_dir / "vocabulary.json")
    if documents is None:
        return {"dist": set(), "public": set()}
    return _generated_outputs({}, *documents)


def _remove_generated_files(root: Path, paths: set[Path]) -> int:
    """Remove obsolete files identified by a prior generated-artifact index.

    Directories left empty below ``root`` are removed too. Nothing is followed
    through a symlink. Returns the number of files removed.
    """
    if root.is_symlink():
        return 0
    removed = 0
    for relative in sorted(paths):
        target = root / relative
        if any((root / Path(*relative.parts[:index])).is_symlink()
               for index in range(1, len(relative.parts))):
            continue
        if target.is_symlink() or target.is_file():
            target.unlink()
            removed += 1
            parent = target.parent
            while parent != root and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent
    if removed:
        print(f"Pruned {removed} stale generated files from {root}")
    return removed


def write_outputs(
    result: dict,
    dist_dir: Path,
    schema_dir: Path | None = None,
    external_dir: Path | None = None,
    *,
    rdf_composite: Path | None = None,
    source: str = "linkml",
):
    """Write build outputs to the dist directory.

    ``schema_dir`` is used to locate the sibling ``external/`` tree for
    system_matchings.json when ``external_dir`` is not supplied; defaults
    to ``Path("schema")``. ``external_dir`` overrides that derivation
    (useful for LinkML-driven builds that don't sit next to the bespoke
    schema tree). ``rdf_composite`` selects the same LinkML source used for
    the vocabulary; ``source="bespoke"`` uses the historical RDF renderer.
    """
    from build import linkml_rdf_export
    from build.credential_artifacts import write_credential_schemas
    from build.export import generate_all_downloads
    from build.linkml_package import write_linkml_source_bundle
    from build.metrics_catalog import write_metrics_catalog
    from build.preview_export import build_preview
    from build.system_matchings import build_system_matchings

    if schema_dir is None:
        schema_dir = Path("schema")
    if external_dir is None:
        external_dir = schema_dir.parent / "external"

    previous_outputs = _read_generated_outputs(dist_dir)
    dist_dir.mkdir(parents=True, exist_ok=True)
    write_metrics_catalog(
        schema_dir, dist_dir / "metrics_catalog.json",
        result["meta"].get("base_uri", "https://publicschema.org/"),
    )
    schemas_dir = dist_dir / "schemas"
    schemas_dir.mkdir(exist_ok=True)

    # vocabulary.json (everything except context and concept_schemas)
    vocabulary = {
        "meta": result["meta"],
        "concepts": result["concepts"],
        "properties": result["properties"],
        "vocabularies": result["vocabularies"],
        "bibliography": result.get("bibliography", {}),
        "categories": result.get("categories", {}),
    }
    (dist_dir / "vocabulary.json").write_text(
        json.dumps(vocabulary, indent=2, ensure_ascii=False) + "\n"
    )

    # preview/{locale}.json — compact per-locale lookup consumed by the
    # site's hover cards. Keyed by entity site path.
    preview = build_preview(result)
    preview_dir = dist_dir / "preview"
    preview_dir.mkdir(exist_ok=True)
    for locale in ("en", "fr", "es"):
        per_locale = {
            key: entry[locale]
            for key, entry in preview.items()
            if locale in entry
        }
        (preview_dir / f"{locale}.json").write_text(
            json.dumps(per_locale, ensure_ascii=False) + "\n"
        )

    # system_matchings.json — projected from external/<system>/matching.yaml
    # for the site's system detail pages (concept matches + documented gaps).
    # The bespoke ``external/<system>/matching.yaml`` partial schemas are
    # the source-of-truth for system matchings regardless of whether the
    # rest of the build reads from ``schema/**`` or ``dist/linkml/``: the
    # matching files are hand-curated and were never derived from the
    # legacy YAML.
    system_matchings = build_system_matchings(external_dir)
    (dist_dir / "system_matchings.json").write_text(
        json.dumps(system_matchings, indent=2, ensure_ascii=False) + "\n"
    )

    # context.jsonld
    (dist_dir / "context.jsonld").write_text(
        json.dumps(result["context"], indent=2, ensure_ascii=False) + "\n"
    )

    # Per-concept JSON Schemas (domain-scoped concepts go into subdirs)
    for concept_id, schema in result["concept_schemas"].items():
        concept = result["concepts"][concept_id]
        domain = concept.get("domain")
        bare_id = concept["id"]
        if domain:
            domain_dir = schemas_dir / domain
            domain_dir.mkdir(exist_ok=True)
            out_path = domain_dir / f"{bare_id}.schema.json"
        else:
            out_path = schemas_dir / f"{bare_id}.schema.json"
        out_path.write_text(
            json.dumps(schema, indent=2, ensure_ascii=False) + "\n"
        )

    # Credential schemas (SD-JWT VC)
    credential_entries = write_credential_schemas(
        result.get("credential_schemas", {}),
        schema_dir / "credential_contracts" if source == "linkml" else None,
        dist_dir,
        result["meta"].get("base_uri", "https://publicschema.org/"),
    )

    # Per-concept/property/vocabulary JSON-LD documents
    jsonld_docs = result.get("jsonld_docs", {})
    if jsonld_docs:
        jsonld_dir = dist_dir / "jsonld"
        jsonld_dir.mkdir(exist_ok=True)
        for rel_path, doc in jsonld_docs.items():
            out_path = jsonld_dir / rel_path
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(
                json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
            )

    # The native vocabulary graph and validation shapes share a LinkML source
    # composite. Keep the vocabulary serializations semantically identical.
    meta_for_rdf = result["meta"]
    base_uri_for_rdf = meta_for_rdf.get("base_uri", "https://publicschema.org/")
    rdf_version = meta_for_rdf.get("version", "0.1.0")
    rdf_maturity = meta_for_rdf.get("maturity", "draft")
    rdf_version_label = (
        "draft" if rdf_maturity == "draft" else ".".join(rdf_version.split(".")[:2])
    )
    rdf_context_url = f"{base_uri_for_rdf}ctx/{rdf_version_label}.jsonld"
    if source == "bespoke":
        from build import rdf_export_legacy

        rdf_export_legacy.write_turtle(result, dist_dir)
        rdf_export_legacy.write_full_jsonld(result, dist_dir)
        rdf_export_legacy.write_shacl(result, dist_dir)
    else:
        composite = rdf_composite if rdf_composite is not None else schema_dir / "publicschema.yaml"
        # Turtle and full JSON-LD are two serializations of one OWL graph.
        owl_graph = linkml_rdf_export.generate_owl_graph(composite)
        linkml_rdf_export.write_turtle(dist_dir / "publicschema.ttl", graph=owl_graph)
        linkml_rdf_export.write_full_jsonld(
            dist_dir / "publicschema.jsonld", context_url=rdf_context_url,
            graph=owl_graph,
        )
        linkml_rdf_export.write_shacl(dist_dir / "publicschema.shacl.ttl", composite=composite)
        write_linkml_source_bundle(composite.parent, dist_dir / "linkml-source.zip")

    # CSV and Excel downloads per concept
    downloads_dir = dist_dir / "downloads"
    generate_all_downloads(result, downloads_dir)

    # Machine-readable artifact index
    meta = result["meta"]
    base_uri = meta.get("base_uri", "https://publicschema.org/")
    version = meta.get("version", "0.1.0")
    maturity = meta.get("maturity", "draft")
    version_label = "draft" if maturity == "draft" else ".".join(version.split(".")[:2])

    manifest = {
        "name": meta.get("name", "PublicSchema"),
        "version": version,
        "maturity": maturity,
        "base_uri": base_uri,
        "artifacts": {
            "context": f"/ctx/{version_label}.jsonld",
            "vocabulary": "/vocabulary.json",
            "turtle": f"/v/{version_label}/publicschema.ttl",
            "jsonld": f"/v/{version_label}/publicschema.jsonld",
            "shacl": f"/v/{version_label}/publicschema.shacl.ttl",
        },
        "concepts": {},
        "vocabularies": {},
        "credentials": credential_entries,
    }
    if source == "linkml":
        manifest["artifacts"]["linkml_source"] = "/linkml-source.zip"

    for concept_id, concept in result["concepts"].items():
        path = concept["path"]
        domain = concept.get("domain")
        bare_id = concept["id"]
        dl_prefix = f"/downloads/{domain}" if domain else "/downloads"
        manifest["concepts"][concept_id] = {
            "schema": f"{path}.schema.json",
            "jsonld": f"{path}.jsonld",
            "csv": f"{dl_prefix}/{bare_id}.csv",
            "xlsx_definition": f"{dl_prefix}/{bare_id}-definition.xlsx",
            "xlsx_template": f"{dl_prefix}/{bare_id}-template.xlsx",
        }

    for vocab_id, _vocab in result["vocabularies"].items():
        manifest["vocabularies"][vocab_id] = {
            "jsonld": f"/vocab/{vocab_id}.jsonld",
        }

    (dist_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    )
    current_outputs = _generated_outputs(manifest, vocabulary)
    _remove_generated_files(
        dist_dir, previous_outputs["dist"] - current_outputs["dist"],
    )


def prepare_site_artifacts(dist_dir: Path, public_dir: Path):
    """Copy generated downloads to their public URLs for local and CI builds.

    Astro serves the context, RDF, manifest and per-term JSON-LD directly from
    dist through its existing endpoints. Only static downloads belong here.
    """
    previous_outputs = _read_public_generated_outputs(public_dir)
    current_outputs = _read_generated_outputs(dist_dir)
    _remove_generated_files(
        public_dir, previous_outputs["public"] - current_outputs["public"],
    )

    def copy_file(source: Path, relative: Path):
        target = public_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)

    for source in sorted((dist_dir / "downloads").rglob("*")):
        if source.is_file() and source.suffix in {".csv", ".xlsx"}:
            relative = source.relative_to(dist_dir / "downloads")
            copy_file(source, relative)
            # The artifact manifest also exposes a stable /downloads/ prefix.
            copy_file(source, Path("downloads") / relative)
    for source in sorted((dist_dir / "schemas").rglob("*.schema.json")):
        relative = source.relative_to(dist_dir / "schemas")
        if relative.parts[0] == "credentials":
            relative = Path("schemas") / relative
        copy_file(source, relative)
    for name in ("vocabulary.json", "system_matchings.json"):
        copy_file(dist_dir / name, Path(name))
    for source in sorted((dist_dir / "preview").glob("*.json")):
        copy_file(source, Path("preview") / source.name)


def published_class_aliases(result: dict) -> dict[str, str]:
    """Return each bare class alias in the built context with the URI it expands to."""
    context = result["context"]["@context"]
    return {
        concept["id"]: context[concept["id"]]
        for concept in result["concepts"].values()
        if concept["id"] in context
    }


def check_published_class_aliases(result: dict, published: dict[str, str]) -> None:
    """Raise if a published bare class alias is missing or expands to another URI."""
    current = published_class_aliases(result)
    broken = [
        f"{alias}: {uri}, now {current[alias] if alias in current else 'absent'}"
        for alias, uri in sorted(published.items())
        if current.get(alias) != uri
    ]
    if broken:
        raise ValueError(
            "Published JSON-LD class aliases would disappear or change meaning:\n  "
            + "\n  ".join(broken)
            + f"\nDocuments using them would stop resolving or change type. Rename the new class, "
            f"or retire the alias deliberately by removing it from schema/{PUBLISHED_CLASS_ALIASES} "
            "and recording the change in the release notes."
        )


def main():
    """CLI entry point for build.

    Reads the LinkML source tree at ``schema/`` (post-cutover canonical
    location) and produces the renderer outputs (``vocabulary.json``,
    ``preview/``, ``system_matchings.json``, the three RDF artifacts,
    JSON Schema files, etc.).

    ``--source bespoke`` is retained for historical bespoke YAML trees,
    e.g. when restoring an old release; it reads single-file
    per-element YAML from ``schema_dir``.
    """
    import argparse

    parser = argparse.ArgumentParser(description="Build PublicSchema outputs.")
    parser.add_argument(
        "schema_dir", nargs="?", default="schema",
        help="LinkML source directory (or bespoke tree when --source=bespoke).",
    )
    parser.add_argument(
        "dist_dir", nargs="?", default="dist",
        help="Output directory for build artifacts.",
    )
    parser.add_argument(
        "--source", choices=("bespoke", "linkml"), default="linkml",
        help="Which source tree to read element definitions from.",
    )
    parser.add_argument(
        "--linkml-dir", default=None,
        help="Path to the LinkML domain files (defaults to schema_dir when --source=linkml).",
    )
    parser.add_argument(
        "--external-dir", default=None,
        help=(
            "Path to the external/<system>/matching.yaml tree. Defaults to "
            "the sibling 'external/' directory next to schema_dir."
        ),
    )
    parser.add_argument(
        "--site-public-dir", type=Path, default=None,
        help="Copy fresh static downloads to this site's public directory after building.",
    )
    args = parser.parse_args()
    if args.source == "bespoke" and args.linkml_dir:
        parser.error("--linkml-dir cannot be used with --source=bespoke")

    schema_dir = Path(args.schema_dir)
    dist_dir = Path(args.dist_dir)
    external_dir = (
        Path(args.external_dir) if args.external_dir is not None
        else schema_dir.parent / "external"
    )

    rdf_composite = None
    if args.source == "bespoke":
        raws = _load_bespoke_raw(schema_dir)
        result = build_vocabulary(raws=raws)
    else:
        # The default --source=linkml path: build_vocabulary reads schema_dir
        # (or args.linkml_dir if explicitly supplied) via load_raw_from_linkml.
        # crosswalks_dir is always derived from schema_dir so that an
        # --linkml-dir override (e.g. restoring an old release) does not
        # silently skip crosswalks.
        linkml_dir = Path(args.linkml_dir) if args.linkml_dir else schema_dir
        result = build_vocabulary(linkml_dir, crosswalks_dir=schema_dir / "value_crosswalks")
        rdf_composite = linkml_dir / "publicschema.yaml"
        # A restored release is checked against its own history, not today's aliases.
        # A schema directory without a baseline has published nothing to protect;
        # the repository's baseline is kept present by its own test.
        baseline = schema_dir / PUBLISHED_CLASS_ALIASES
        if args.linkml_dir is None and baseline.exists():
            published = json.loads(baseline.read_text(encoding="utf-8"))
            check_published_class_aliases(result, published)

    write_outputs(
        result, dist_dir, schema_dir=schema_dir, external_dir=external_dir,
        rdf_composite=rdf_composite, source=args.source,
    )
    if args.site_public_dir is not None:
        prepare_site_artifacts(dist_dir, args.site_public_dir)
    print(f"Built {len(result['concepts'])} concepts, "
          f"{len(result['properties'])} properties, "
          f"{len(result['vocabularies'])} vocabularies, "
          f"{len(result.get('bibliography', {}))} bibliography entries "
          f"(source={args.source}).")


if __name__ == "__main__":
    main()
