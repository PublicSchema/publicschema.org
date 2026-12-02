"""Adapter: read ``schema/*.yaml`` (LinkML) and re-project to the renderer shape.

The website renderer (``build/build.py``) ultimately consumes
``dist/vocabulary.json`` plus ``dist/preview/*.json`` and
``dist/system_matchings.json``. Its internal model is per-element raw dicts
(``concepts_raw``, ``properties_raw``, ``vocabularies_raw``,
``bibliography_raw``, ``categories_raw``, ``credentials_raw``).

The canonical source-of-truth at ``schema/`` is a LinkML composite where each
domain file contains many classes/slots/enums. This module bridges the gap:
it reads those domain files and re-projects them into per-element dicts.

Field-by-field mapping follows ``docs/migration-cheatsheet.md``. Where
structured data lives under ``annotations.<name>_json`` the adapter parses
the JSON back into the original shape; lossy areas (e.g. domain-prefixed
``vocabulary:`` references that don't round-trip through LinkML's ``range``
slot) get best-effort fallbacks that keep the public site shape stable.

The adapter is read-only.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

# Reverse of STATUS_MAP from build/migrate_to_linkml.py.
STATUS_REVERSE_MAP = {
    "bibo:draft": "draft",
    "bibo:status/forthcoming": "candidate",
    "bibo:status/published": "normative",
}

# Reverse of SOURCE_DOMAIN_MAP from build/migrate_to_linkml.py. The bespoke
# YAML's ``domain:`` field uses short codes (crvs, sp, …); ``source_domain``
# annotations on LinkML elements preserve those codes verbatim, so we read
# them as-is and only fall back to LinkML's split-domain (civil_status, …)
# when the annotation is absent.
LINKML_DOMAIN_TO_BESPOKE = {
    "civil_status": "crvs",
    "program": "sp",
    # core / identity / payment / assessment share the same code on both sides
}

# Reverse of PRIMITIVE_TYPE_MAP. Most LinkML ranges map back 1:1; "float"
# came from PublicSchema's "number" / "float" (ambiguous), so we prefer
# "number" since it's the more common original. The lossy direction here
# is acceptable: build.py treats both interchangeably for JSON Schema
# emission.
LINKML_RANGE_TO_BESPOKE_TYPE = {
    "string": "string",
    "boolean": "boolean",
    "integer": "integer",
    "float": "number",
    "decimal": "decimal",
    "date": "date",
    "datetime": "datetime",
    "uri": "uri",
}

AUTHORING_ONLY_SCHEMA_IDS = frozenset({
    "https://publicschema.org/linkml/extensions",
})
AUTHORING_ONLY_SCHEMA_PREFIXES = (
    "https://publicschema.org/linkml/external/",
)


def _load_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open() as f:
        data = yaml.safe_load(f)
    return data or {}


def _parse_json_annotation(value: Any) -> Any:
    """Annotations are stored as compact LinkML annotation values.

    LinkML lets a scalar annotation be either a plain string (when authored
    via the compact form ``key: value``) or a dict with ``tag``/``value``
    (full form). Both shapes appear in the migrated output. Structured
    payloads are always JSON-stringified.
    """
    if isinstance(value, dict):
        # Full LinkML annotation form: {tag: <name>, value: <payload>}
        value = value.get("value", value.get("@value"))
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            snippet = value[:80] + "..." if len(value) > 80 else value
            print(
                f"WARNING: _parse_json_annotation: invalid JSON annotation value"
                f" (returning None): {snippet!r}",
                file=sys.stderr,
            )
            return None
    return value


def _scalar_annotation(value: Any) -> Any:
    """Unwrap the full LinkML annotation form to its scalar payload."""
    if isinstance(value, dict) and "value" in value:
        return value["value"]
    return value


def _split_multilingual(
    en_text: str | None,
    annotations: dict,
    prefix: str,
) -> dict[str, str]:
    """Reconstruct a ``{en, fr, es, ...}`` dict from title/description and
    ``label_<lang>`` / ``description_<lang>`` annotations.

    When ``en_text`` ends with a newline (block scalar style in source),
    normalise translated values to also end with a newline. The bespoke
    schema authored fr/es definitions with folded block scalars that
    preserved the trailing newline; LinkML round-trip can drop it for
    plain/folded scalars, so we re-attach it to keep emitted output
    consistent across languages.
    """
    out: dict[str, str] = {}
    if en_text:
        out["en"] = en_text
    en_has_trailing_nl = isinstance(en_text, str) and en_text.endswith("\n")
    for key, val in (annotations or {}).items():
        if not isinstance(key, str) or not key.startswith(prefix):
            continue
        lang = key[len(prefix):]
        if not lang:
            continue
        text = _scalar_annotation(val)
        if isinstance(text, str):
            if en_has_trailing_nl and text and not text.endswith("\n"):
                text = text + "\n"
            out[lang] = text
    return out


def _maturity_from_status(status: str | None) -> str:
    if not status:
        return "draft"
    return STATUS_REVERSE_MAP.get(status, "draft")


def _normalise_annotations(annotations: dict | None) -> dict:
    """Flatten LinkML annotations into a name->scalar/parsed dict.

    LinkML compact form: ``annotations: {key: value}``. Full form:
    ``annotations: {key: {tag: key, value: <payload>}}``. We coalesce both.
    JSON-stringified annotations remain as raw strings here; callers parse
    them via ``_parse_json_annotation`` when needed.
    """
    out: dict[str, Any] = {}
    for key, val in (annotations or {}).items():
        if isinstance(val, dict) and "value" in val:
            out[key] = val["value"]
        else:
            out[key] = val
    return out


def _split_external_alignments(
    alignments_json: Any,
) -> dict[str, dict]:
    """Reconstruct bespoke ``external_equivalents`` from
    ``external_alignments_json``.

    The annotation payload is a list of records keyed by ``vocabulary_id``
    in the original schema (one record per external vocabulary); the
    bespoke shape is a dict ``{vocab_id: {label, uri, match, vocabulary, note}}``.
    """
    parsed = _parse_json_annotation(alignments_json)
    if not isinstance(parsed, list):
        return {}
    out: dict[str, dict] = {}
    for record in parsed:
        if not isinstance(record, dict):
            continue
        vid = record.get("vocabulary_id")
        if not vid:
            continue
        entry: dict[str, Any] = {}
        for k in ("label", "uri", "match", "vocabulary", "note"):
            if k in record:
                entry[k] = record[k]
        out[vid] = entry
    return out


def _domain_from_source(source_domain: Any) -> str | None:
    if not isinstance(source_domain, str) or not source_domain:
        return None
    # The annotation stores the bespoke short code verbatim ("crvs", "sp",
    # "core", "identity", …). Leave it as-is.
    return source_domain


# ---------------------------------------------------------------------------
# Enum reverse mapping (PascalCase enum name -> kebab-case vocab id)
# ---------------------------------------------------------------------------

_PASCAL_RE = re.compile(r"(?<=[a-z0-9])([A-Z])")


def _pascal_to_kebab(name: str) -> str:
    """Reverse of ``pascal_case`` for typical PublicSchema enum names.

    Not all PascalCase round-trips cleanly back to the original (e.g.
    ``DhsAgrep`` would lose the original ``-``/``_`` distinction). For the
    115 vocabularies in the catalogue this heuristic works because vocab
    ids are kebab-case ASCII words.
    """
    s = _PASCAL_RE.sub(r"-\1", name).lower()
    return s


# ---------------------------------------------------------------------------
# Conversion: LinkML enum -> bespoke vocabulary
# ---------------------------------------------------------------------------


def _convert_enum_to_vocabulary(
    enum_name: str, enum_def: dict,
) -> tuple[str, dict] | None:
    """Return ``(composite_key, vocab_dict)`` in the bespoke shape.

    ``composite_key`` is ``<domain>/<id>`` for domain-scoped vocabularies
    (those whose source had a ``domain:`` field), bare ``<id>`` otherwise.
    The bespoke ``id`` value is the original kebab-case vocabulary id —
    derived heuristically from the PascalCase enum name and rendered as
    the local filename stem in the LinkML schema.
    """
    if not isinstance(enum_def, dict):
        return None
    annotations = _normalise_annotations(enum_def.get("annotations"))
    domain = _domain_from_source(annotations.get("source_domain"))
    kebab_id = _pascal_to_kebab(enum_name)
    composite_key = f"{domain}/{kebab_id}" if domain else kebab_id

    title = enum_def.get("title")
    description = enum_def.get("description")
    label = _split_multilingual(title, annotations, "label_")
    definition = _split_multilingual(description, annotations, "description_")

    values: list[dict] = []
    for code, pv in (enum_def.get("permissible_values") or {}).items():
        if not isinstance(pv, dict):
            continue
        pv_ann = _normalise_annotations(pv.get("annotations"))
        v_title = pv.get("title")
        v_desc = pv.get("description")
        original_code = pv_ann.get("standard_code")
        # The PV key is the canonical bespoke ``code``. When the migration
        # had to slugify a non-identifier source (e.g. ``"M-1"`` -> ``m_1``
        # or ``"self"`` -> ``self_``), the original verbatim form is in
        # ``standard_code``; reveal that as the canonical only when the
        # PV key was a slug-mangle of the original.
        sc_str = str(original_code) if original_code is not None else None
        is_mangled = (
            sc_str is not None and sc_str.strip() and sc_str != code
            and (
                code == "self_"
                or (not sc_str.replace("_", "").replace("-", "").isalnum())
                or sc_str.startswith(("-", "+"))
            )
        )
        if is_mangled:
            display_code: Any = sc_str
        else:
            display_code = code

        v_entry: dict[str, Any] = {
            "code": display_code,
            "label": _split_multilingual(v_title, pv_ann, "label_"),
            "definition": _split_multilingual(v_desc, pv_ann, "description_"),
        }
        if original_code is not None:
            v_entry["standard_code"] = sc_str
        for opt_key in ("parent_code", "level", "unmapped_reason",
                        "migration_note", "note"):
            if opt_key in pv_ann and pv_ann[opt_key] is not None:
                v_entry[opt_key] = pv_ann[opt_key]
        gta = _parse_json_annotation(pv_ann.get("group_type_applicability_json"))
        if isinstance(gta, list):
            v_entry["group_type_applicability"] = gta
        domain_on_value = _domain_from_source(pv_ann.get("source_domain"))
        if domain_on_value:
            v_entry["domain"] = domain_on_value
        values.append(v_entry)

    vocab: dict[str, Any] = {
        "id": kebab_id,
        "maturity": _maturity_from_status(enum_def.get("status")),
        "label": label,
        "definition": definition,
        "values": values,
    }
    if domain:
        vocab["domain"] = domain

    # Restore JSON-stringified structured fields.
    for src_key, dest_key in (
        ("standard_json", "standard"),
        ("sync_json", "sync"),
        ("same_standard_systems_json", "same_standard_systems"),
        ("convergence_json", "convergence"),
        ("vocab_references_json", "references"),
        ("vc_guidance_json", "vc_guidance"),
        ("see_also_json", "see_also"),
        ("tags_json", "tags"),
        ("system_mappings_json", "system_mappings"),
    ):
        parsed = _parse_json_annotation(annotations.get(src_key))
        if parsed is not None:
            vocab[dest_key] = parsed

    if "external_values" in annotations:
        ev = annotations.get("external_values")
        ev_val = _scalar_annotation(ev)
        if isinstance(ev_val, str):
            vocab["external_values"] = ev_val.lower() == "true"
        else:
            vocab["external_values"] = bool(ev_val)

    # external_equivalents reconstituted from the alignments record.
    eqs = _split_external_alignments(annotations.get("external_alignments_json"))
    if eqs:
        vocab["external_equivalents"] = eqs

    return composite_key, vocab


# ---------------------------------------------------------------------------
# Conversion: LinkML slot -> bespoke property
# ---------------------------------------------------------------------------


def _resolve_class_ref(
    bare_name: str,
    class_name_to_composite: dict[str, list[str]],
    linkml_name_to_composite: dict[str, str] | None = None,
) -> str:
    """Pick the best composite key for a bare class reference.

    Bespoke ``concept:<X>`` references and ``references: <X>`` fields can
    point at either a root concept (bare key) or a domain-scoped concept
    (composite key). The migration script strips domain prefixes from
    ``range:`` values, so the reverse pass has to re-attach them when
    only one domain-scoped class with that name exists. When both a
    universal and a domain-scoped class share the name we prefer the
    universal — that matches the original schema's most common case.

    ``linkml_name_to_composite`` lets the caller resolve directly by the
    LinkML class identifier (e.g. ``CrvsPerson``) when the authored name
    differs from the bespoke bare id (here ``Person``). Direct hits take
    priority over the heuristic bare-name lookup.
    """
    if linkml_name_to_composite is not None:
        direct = linkml_name_to_composite.get(bare_name)
        if direct is not None:
            return direct
    candidates = class_name_to_composite.get(bare_name, [])
    if not candidates:
        return bare_name
    if bare_name in candidates:
        return bare_name
    # Only domain-scoped candidates: pick the lexicographically first
    # for deterministic output. There is currently no concept where two
    # domain-scoped classes share a name, so this branch typically yields
    # a single candidate.
    return sorted(candidates)[0]


def _convert_slot_to_property(
    slot_name: str,
    slot_def: dict,
    enum_to_vocab_key: dict[str, str],
    class_names: set[str],
    class_name_to_composite: dict[str, list[str]] | None = None,
    linkml_name_to_composite: dict[str, str] | None = None,
    base_uri: str = "https://publicschema.org/",
    any_types: frozenset[str] = frozenset(),
) -> tuple[str, dict]:
    annotations = _normalise_annotations(slot_def.get("annotations"))
    title = slot_def.get("title")
    description = slot_def.get("description")
    label = _split_multilingual(title, annotations, "label_")
    definition = _split_multilingual(description, annotations, "description_")

    range_val = slot_def.get("range")
    vocabulary: str | None = None
    references: str | None = None
    bespoke_type: str = "string"

    if isinstance(range_val, str):
        if range_val in any_types:
            bespoke_type = "any"
        elif range_val in enum_to_vocab_key:
            vocabulary = enum_to_vocab_key[range_val]
            bespoke_type = "string"
        elif range_val in class_names:
            # Re-attach a domain prefix if the bare class name resolves
            # uniquely to a domain-scoped composite key. Without this, the
            # JSON-LD ``schema:rangeIncludes`` and JSON Schema $ref
            # generation would dangle off the bare URI instead of the
            # ``/sp/Program``-style URI the site expects.
            resolved = (
                _resolve_class_ref(
                    range_val, class_name_to_composite,
                    linkml_name_to_composite=linkml_name_to_composite,
                )
                if class_name_to_composite is not None else range_val
            )
            bespoke_type = f"concept:{resolved}"
            references = resolved
        elif range_val in LINKML_RANGE_TO_BESPOKE_TYPE:
            bespoke_type = LINKML_RANGE_TO_BESPOKE_TYPE[range_val]
        else:
            bespoke_type = "string"

    # ``bespoke_type`` annotation overrides the inferred bespoke type.
    # Used when LinkML's range vocabulary can't express the bespoke type
    # directly (e.g. ``geojson_geometry`` on a ``range: string`` slot, or
    # ``uri`` on a slot whose ``range`` points at a class to retain the
    # ``references`` link without switching the JSON Schema shape).
    bespoke_type_override = _scalar_annotation(annotations.get("bespoke_type"))
    if isinstance(bespoke_type_override, str) and bespoke_type_override:
        bespoke_type = bespoke_type_override

    cardinality = "multiple" if slot_def.get("multivalued") else "single"

    prop: dict[str, Any] = {
        "id": slot_name,
        "maturity": _maturity_from_status(slot_def.get("status")),
        "label": label,
        "definition": definition,
        "type": bespoke_type,
        "cardinality": cardinality,
    }
    if slot_def.get("slot_uri"):
        prop["uri"] = slot_def["slot_uri"]
    if vocabulary is not None:
        prop["vocabulary"] = vocabulary
    if references is not None:
        prop["references"] = references
    if slot_def.get("required"):
        prop["required"] = True

    # Scalar annotations restored verbatim. ``domain_override`` is special:
    # the bespoke shape distinguishes "no override" (key absent) from
    # "explicit universal" (key present with value ``None``). LinkML
    # annotations can't carry a ``None`` value, so the literal string
    # ``"null"`` is the encoded form for explicit universal.
    for scalar_key in (
        "category", "sensitivity", "vc_guidance", "immutable_after_status",
    ):
        if scalar_key in annotations and annotations[scalar_key] is not None:
            val = _scalar_annotation(annotations[scalar_key])
            prop[scalar_key] = val
    if "domain_override" in annotations and annotations["domain_override"] is not None:
        val = _scalar_annotation(annotations["domain_override"])
        if isinstance(val, str) and val == "null":
            prop["domain_override"] = None
        else:
            prop["domain_override"] = val

    # The authored property URI owns its namespace. Deriving it from current
    # consumers would move a shared property's page when its only consumer
    # moves domains, even though its RDF identity remains unchanged. Keep the
    # legacy inference only for sources without an explicit PublicSchema URI.
    # An authored domain_override must agree with that namespace.
    slot_uri = slot_def.get("slot_uri", "")
    for prefix in (base_uri, "publicschema:"):
        if slot_uri.startswith(prefix):
            local = slot_uri[len(prefix):]
            domain = local.split("/", 1)[0] if "/" in local else None
            if "domain_override" in prop and prop["domain_override"] != domain:
                authored = "null" if prop["domain_override"] is None else prop["domain_override"]
                namespace = f"the {domain} namespace" if domain else "the root namespace"
                raise ValueError(
                    f"{slot_name}: domain_override {authored!r} disagrees with slot_uri "
                    f"{slot_uri!r}, which places the property in {namespace}; "
                    "correct the slot_uri or the annotation"
                )
            prop["domain_override"] = domain
            break

    # JSON-stringified structured annotations.
    for src_key, dest_key in (
        ("convergence_json", "convergence"),
        ("system_mappings_json", "system_mappings"),
        ("valid_instruments_json", "valid_instruments"),
        ("age_applicability_json", "age_applicability"),
        ("see_also_json", "see_also"),
        ("tags_json", "tags"),
    ):
        parsed = _parse_json_annotation(annotations.get(src_key))
        if parsed is not None:
            prop[dest_key] = parsed

    # LinkML value constraints keep their meaning under bespoke names.
    for src_key, dest_key in (
        ("minimum_value", "minimum"),
        ("maximum_value", "maximum"),
        ("pattern", "pattern"),
        ("minimum_cardinality", "minimum_cardinality"),
        ("maximum_cardinality", "maximum_cardinality"),
    ):
        if slot_def.get(src_key) is not None:
            prop[dest_key] = slot_def[src_key]

    unsupported = [field for field in (
        "equals_number", "equals_expression", "all_of", "none_of", "exactly_one_of",
        "has_member", "all_members", "structured_pattern",
    ) if slot_def.get(field) not in (None, [], {})]
    if unsupported:
        raise ValueError(f"{slot_name}: PublicSchema validation export does not support {', '.join(unsupported)}")
    equals_string = slot_def.get("equals_string")
    equals_string_in = slot_def.get("equals_string_in") or []
    if equals_string is not None or equals_string_in:
        if range_val != "string" or slot_def.get("any_of") or equals_string == "" or (
            equals_string is not None and equals_string_in
        ):
            raise ValueError(f"{slot_name}: use one non-empty string constraint on a string range")
        prop["allowed_strings"] = [equals_string] if equals_string is not None else equals_string_in

    if slot_def.get("any_of"):
        if any(set(branch) != {"range"} for branch in slot_def["any_of"]):
            raise ValueError(f"{slot_name}: PublicSchema validation export supports only range alternatives in any_of")
        prop["any_of"] = [
            _convert_slot_to_property(
                slot_name, alternative, enum_to_vocab_key, class_names,
                class_name_to_composite, linkml_name_to_composite, base_uri, any_types,
            )[1]
            for alternative in slot_def["any_of"]
        ]

    eqs = _split_external_alignments(annotations.get("external_alignments_json"))
    if eqs:
        prop["external_equivalents"] = eqs

    # The JSON-LD context aliases this term to the property, so schema.org
    # data using it expands to PublicSchema; only an exact match is safe.
    for mapping in slot_def.get("exact_mappings") or []:
        if isinstance(mapping, str) and mapping.startswith("schema:"):
            prop["schema_org_equivalent"] = mapping
            break

    return slot_name, prop


# ---------------------------------------------------------------------------
# Conversion: LinkML class -> bespoke concept
# ---------------------------------------------------------------------------


def _bespoke_id_and_domain_from_class(
    cls_name: str, class_uri: str, annotation_domain: str | None,
) -> tuple[str, str | None]:
    """Resolve the bespoke ``id`` and domain code for a LinkML class.

    When ``class_uri`` has the shape ``publicschema:<domain>/<BareId>``,
    the LinkML class name is a fused identifier (e.g. ``CrvsPerson``) and
    the bespoke catalog stores it as bare ``Person`` under domain ``crvs``.
    The URI is the canonical source for both. A plain
    ``publicschema:<BareId>`` URI supplies the id while ``source_domain``
    supplies its domain. Without a product URI, fall back to the LinkML name.
    """
    prefix = "publicschema:"
    if class_uri.startswith(prefix):
        local = class_uri[len(prefix):]
        if "/" in local:
            uri_domain, bare = local.split("/", 1)
            if uri_domain and bare:
                return bare, uri_domain
        elif local:
            return local, annotation_domain
    return cls_name, annotation_domain


def _convert_class_to_concept(
    cls_name: str, cls_def: dict,
    class_name_to_composite: dict[str, list[str]] | None = None,
    linkml_name_to_composite: dict[str, str] | None = None,
) -> tuple[str, dict] | None:
    """Return ``(composite_key, concept_dict)`` for a class.

    Skips abstract supertypes that never appeared in the bespoke catalog
    (``Citation``, ``Credential``). Concrete classes — including ``Agent``,
    ``Party``, ``Thing`` — pass through.
    """
    if not isinstance(cls_def, dict):
        return None
    class_uri = cls_def.get("class_uri", "")
    # Bibliography Citation subclasses are detected by class_uri pattern
    # ("publicschema:Citation/<biblio-id>") rather than name. Skip them
    # here; bibliography is loaded separately.
    if class_uri.startswith("publicschema:Citation/"):
        return None
    # Abstract umbrella classes that only exist in the LinkML view.
    if cls_name in {"Citation", "Credential"}:
        return None

    unsupported = [field for field in ("rules", "classification_rules", "unique_keys") if cls_def.get(field)]
    if unsupported:
        raise ValueError(f"{cls_name}: PublicSchema validation export does not support {', '.join(unsupported)}")

    annotations = _normalise_annotations(cls_def.get("annotations"))
    title = cls_def.get("title")
    description = cls_def.get("description")
    label = _split_multilingual(title, annotations, "label_")
    definition = _split_multilingual(description, annotations, "description_")
    annotation_domain = _domain_from_source(annotations.get("source_domain"))
    bespoke_id, domain = _bespoke_id_and_domain_from_class(
        cls_name, class_uri, annotation_domain,
    )
    composite_key = f"{domain}/{bespoke_id}" if domain else bespoke_id

    # Supertypes: is_a + mixins; both are bare class names in LinkML. The
    # bespoke ``supertypes:`` field stores composite keys for domain-scoped
    # supertypes (e.g. ``crvs/VitalEvent``); we re-attach the prefix when
    # the bare name resolves unambiguously. Direct hits via the LinkML
    # class name index take priority (handles ``CrvsPerson`` -> ``crvs/Person``).
    def _resolve_super(name: str) -> str:
        if linkml_name_to_composite is not None:
            direct = linkml_name_to_composite.get(name)
            if direct is not None:
                return direct
        if class_name_to_composite is None:
            return name
        candidates = class_name_to_composite.get(name, [])
        if not candidates or name in candidates:
            return name
        return sorted(candidates)[0]

    supertypes: list[str] = []
    is_a = cls_def.get("is_a")
    if isinstance(is_a, str) and is_a:
        supertypes.append(_resolve_super(is_a))
    for m in cls_def.get("mixins") or []:
        if isinstance(m, str) and m:
            supertypes.append(_resolve_super(m))

    slots = [s for s in (cls_def.get("slots") or []) if isinstance(s, str)]

    concept: dict[str, Any] = {
        "id": bespoke_id,
        "maturity": _maturity_from_status(cls_def.get("status")),
        "label": label,
        "definition": definition,
        "properties": slots,
        "supertypes": supertypes,
        "subtypes": [],  # build.py reads subtypes from out_concepts only
    }
    if domain:
        concept["domain"] = domain
    if cls_def.get("abstract"):
        concept["abstract"] = True
    # A value type has no identity of its own, so it is only ever written inline.
    if _scalar_annotation(annotations.get("inline_only")) is True:
        concept["inline_only"] = True
    if _scalar_annotation(annotations.get("featured")):
        featured_val = _scalar_annotation(annotations.get("featured"))
        if isinstance(featured_val, str):
            concept["featured"] = featured_val.lower() == "true"
        else:
            concept["featured"] = bool(featured_val)

    # JSON-stringified structured annotations.
    for src_key, dest_key in (
        ("convergence_json", "convergence"),
        ("property_groups_json", "property_groups"),
        ("see_also_json", "see_also"),
        ("tags_json", "tags"),
        ("vc_guidance_json", "vc_guidance"),
    ):
        parsed = _parse_json_annotation(annotations.get(src_key))
        if parsed is not None:
            concept[dest_key] = parsed

    eqs = _split_external_alignments(annotations.get("external_alignments_json"))
    if eqs:
        concept["external_equivalents"] = eqs

    return composite_key, concept


# ---------------------------------------------------------------------------
# Bibliography / credentials / categories
# ---------------------------------------------------------------------------


def _convert_citation_to_bibliography(
    cls_def: dict,
) -> tuple[str, dict] | None:
    annotations = _normalise_annotations(cls_def.get("annotations"))
    biblio_id = _scalar_annotation(annotations.get("citation_id"))
    if not isinstance(biblio_id, str) or not biblio_id:
        return None
    entry: dict[str, Any] = {"id": biblio_id}
    for key in (
        "title", "short_title", "standard_number", "publisher",
        "year", "version", "type", "domain", "uri", "access", "status",
    ):
        val = _scalar_annotation(annotations.get(key))
        if val is not None:
            entry[key] = val
    authors = _parse_json_annotation(annotations.get("authors_json"))
    if isinstance(authors, list):
        entry["authors"] = authors
    informs = _parse_json_annotation(annotations.get("informs_json"))
    if isinstance(informs, dict):
        entry["informs"] = {
            "concepts": list(informs.get("concepts") or []),
            "vocabularies": list(informs.get("vocabularies") or []),
            "properties": list(informs.get("properties") or []),
        }
    return biblio_id, entry


def _convert_credential_class(
    cls_name: str, cls_def: dict,
) -> tuple[str, dict] | None:
    if cls_name == "Credential" or cls_def.get("abstract"):
        return None
    annotations = _normalise_annotations(cls_def.get("annotations"))
    title = cls_def.get("title")
    description = cls_def.get("description")
    label = _split_multilingual(title, annotations, "label_")
    definition = _split_multilingual(description, annotations, "description_")
    subject_concept = _scalar_annotation(annotations.get("subject_concept"))
    included = _parse_json_annotation(annotations.get("included_concepts_json"))
    if not isinstance(included, list):
        included = []
    entry: dict[str, Any] = {
        "id": cls_name,
        "maturity": _maturity_from_status(cls_def.get("status")),
        "label": label,
        "definition": definition,
        "subject_concept": subject_concept,
        "included_concepts": included,
    }
    if "claim_fields_json" in annotations:
        fields = _parse_json_annotation(annotations["claim_fields_json"])
        if not isinstance(fields, dict):
            raise ValueError(f"{cls_name}: claim_fields_json must be a JSON object")
        entry["claim_fields"] = fields
        entry["claim_profile_version"] = _scalar_annotation(annotations.get("claim_profile_version"))
    return cls_name, entry


def _convert_categories_enum(enum_def: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for code, pv in (enum_def.get("permissible_values") or {}).items():
        if not isinstance(pv, dict):
            continue
        pv_ann = _normalise_annotations(pv.get("annotations"))
        title = pv.get("title")
        label = _split_multilingual(title, pv_ann, "label_")
        out[code] = {"label": label}
    return out


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def load_linkml_metadata(linkml_dir: Path) -> dict[str, Any]:
    """Read release and renderer metadata from the canonical composite header."""
    composite = _load_yaml(linkml_dir / "publicschema.yaml")
    default_prefix = composite.get("default_prefix") or "publicschema"
    prefixes = composite.get("prefixes") or {}
    base_uri = _prefix_reference(prefixes.get(default_prefix))
    if not base_uri and isinstance(default_prefix, str) and ":" in default_prefix:
        base_uri = default_prefix
    meta = {
        "name": composite.get("name") or "PublicSchema",
        "base_uri": base_uri or "https://publicschema.org/",
        "version": str(composite.get("version") or "0.1.0"),
        "maturity": _maturity_from_status(composite.get("status")),
        "languages": ["en", "fr", "es"],
        "license": composite.get("license") or "CC-BY-4.0",
    }
    # Recover the user-facing display name from ``title`` if the
    # short ``name:`` is the lowercased package id.
    title = composite.get("title")
    if isinstance(title, str) and title:
        meta["name"] = title
    annotations = _normalise_annotations(composite.get("annotations"))
    domains = _parse_json_annotation(annotations.get("domains_json"))
    if isinstance(domains, dict):
        meta["domains"] = domains
    elif domains is not None:
        print(
            "WARNING: domains_json must be a JSON object keyed by domain; "
            f"got {type(domains).__name__}. Domain labels are omitted.",
            file=sys.stderr,
        )
    return meta


def _prefix_reference(value: Any) -> str | None:
    """Read compact and expanded LinkML prefix declarations."""
    if isinstance(value, dict):
        value = value.get("prefix_reference")
    return value if isinstance(value, str) else None


def _expand_linkml_uri(uri: str, prefixes: dict) -> str:
    """Expand an authored CURIE while preserving already absolute URIs."""
    if ":" in uri:
        prefix, local = uri.split(":", 1)
        reference = _prefix_reference(prefixes.get(prefix))
        if reference:
            return reference + local
    return uri


def require_distinct_term_iris(kind, named_iris):
    """Multiple uses of one declaration can share its IRI; different names cannot."""
    owners = {}
    for name, iri in named_iris:
        previous = owners.setdefault(iri, name)
        if previous != name:
            raise ValueError(f"Public {kind} IRI {iri!s} is claimed by both {previous!r} and {name!r}")


def _declared_iri(name, kind, definition, namespace, prefixes):
    """Resolve explicit CURIEs or LinkML's implicit class/slot spelling without loading imports."""
    if uri := definition.get(f"{kind}_uri"):
        return _expand_linkml_uri(uri, prefixes)
    local = name.strip().replace(",", "")
    if kind == "class":
        local = "".join(word[:1].upper() + word[1:] for word in local.replace("_", " ").split())
    else:
        local = "_".join(local.split()).replace("-", "_")
    return namespace + local


def _renderer_class_uri(class_uri: str, prefixes: dict, base_uri: str) -> str:
    """Normalize the selected product namespace for the existing URI decoder."""
    class_uri = _expand_linkml_uri(class_uri, prefixes)
    if class_uri.startswith(base_uri):
        return "publicschema:" + class_uri[len(base_uri):]
    return class_uri


def _load_local_imports(composite_path: Path) -> list[tuple[Path, dict]]:
    """Read the composite's local import closure in definition override order.

    Imported definitions precede their importer, so inline definitions win.
    Resolve each relative import against its declaring file, and visit cycles
    only once. PublicSchema's external partials and extension metamodel are
    authoring inputs, not entries in the product catalog. Identify those
    modules by declared schema ID so relocating the source package below a
    profile directory cannot turn them into product definitions. Built-in
    LinkML schemas likewise do not contribute product entries.

    Keep raw YAML annotations intact without requiring the LinkML runtime for
    the renderer. Other CURIE/URL imports are unsupported here; report those
    explicitly instead of silently rendering an incomplete catalog.
    """
    visited: set[Path] = set()
    documents: list[tuple[Path, dict]] = []

    def visit(path: Path) -> None:
        path = path.resolve()
        if path in visited:
            return
        visited.add(path)
        if not path.is_file():
            raise FileNotFoundError(f"LinkML schema import not found: {path}")
        doc = _load_yaml(path)
        schema_id = doc.get("id")
        if schema_id in AUTHORING_ONLY_SCHEMA_IDS or (
            isinstance(schema_id, str)
            and schema_id.startswith(AUTHORING_ONLY_SCHEMA_PREFIXES)
        ):
            return
        for imported in doc.get("imports") or []:
            if not isinstance(imported, str):
                raise ValueError(f"LinkML import must be a string in {path}: {imported!r}")
            if imported.startswith("linkml:"):
                continue
            if ":" in imported:
                raise ValueError(
                    f"Unsupported non-local LinkML import {imported!r} in {path}; "
                    "use a local schema file for product definitions"
                )
            import_path = Path(imported)
            if import_path.suffix not in {".yaml", ".yml"}:
                import_path = Path(f"{imported}.yaml")
            visit(path.parent / import_path)
        documents.append((path, doc))

    visit(composite_path)
    return documents


def load_raw_from_linkml(linkml_dir: Path) -> dict[str, Any]:
    """Load the local import closure and inline definitions of the composite.

    Returns a dict with the keys:
    ``meta``, ``concepts``, ``properties``, ``vocabularies``, ``bibliography``,
    ``credentials``, ``categories``. Each entry is shaped to match the
    bespoke loader output (see ``build/build.py``'s ``build_vocabulary``).
    """
    meta = load_linkml_metadata(linkml_dir)

    documents = _load_local_imports(linkml_dir / "publicschema.yaml")
    composite_prefixes = documents[-1][1].get("prefixes") or {}

    # First pass: index every class/enum/slot so cross-refs resolve. This
    # is necessary because slots reference enums (vocabulary look-ups) and
    # classes (concept references) across domain files.
    all_classes: dict[str, dict] = {}
    all_slots: dict[str, dict] = {}
    all_enums: dict[str, dict] = {}
    any_types: set[str] = set()
    citation_classes: dict[str, dict] = {}
    credential_classes: dict[str, dict] = {}
    categories_enum: dict | None = None

    class_iris = {}
    slot_iris = {}
    attribute_iris = {}
    for path, doc in documents:
        prefixes = {**composite_prefixes, **(doc.get("prefixes") or {})}
        default = doc.get("default_prefix")
        namespace = _prefix_reference(prefixes.get(default)) or default or doc.get("id") or meta["base_uri"]
        if not default and not namespace.endswith(("/", "#", "_", ":")):
            namespace += "/"
        for k, v in (doc.get("classes") or {}).items():
            if not isinstance(v, dict):
                continue
            expanded_uri = _expand_linkml_uri(v.get("class_uri", ""), prefixes)
            if expanded_uri == "https://w3id.org/linkml/Any":
                any_types.add(k)
                continue
            class_uri = _renderer_class_uri(expanded_uri, prefixes, meta["base_uri"])
            v = {**v, "class_uri": class_uri}
            if path.name == "bibliography.yaml" or class_uri.startswith(
                "publicschema:Citation"
            ):
                citation_classes[k] = v
            elif path.name == "credentials.yaml" or k == "Credential" or v.get("is_a") == "Credential":
                credential_classes[k] = v
            else:
                all_classes[k] = v
                class_iris[k] = expanded_uri or _declared_iri(k, "class", {}, namespace, prefixes)
                attribute_iris[k] = [
                    (name, _declared_iri(name, "slot", slot or {}, namespace, prefixes))
                    for name, slot in (v.get("attributes") or {}).items()
                ]
        for k, v in (doc.get("slots") or {}).items():
            if isinstance(v, dict):
                if v.get("slot_uri"):
                    v = {**v, "slot_uri": _expand_linkml_uri(v["slot_uri"], prefixes)}
                all_slots[k] = v
                slot_iris[k] = _declared_iri(k, "slot", v, namespace, prefixes)
        for k, v in (doc.get("enums") or {}).items():
            if not isinstance(v, dict):
                continue
            if k == "PropertyCategory":
                categories_enum = v
            else:
                all_enums[k] = v

    require_distinct_term_iris("class", class_iris.items())
    declared_slots = list(slot_iris.items())
    for attributes in attribute_iris.values():
        declared_slots.extend(attributes)

    # Build vocabulary index first so slot conversion can resolve ranges.
    vocabularies_raw: dict[str, dict] = {}
    enum_to_vocab_key: dict[str, str] = {}
    for enum_name, enum_def in all_enums.items():
        converted = _convert_enum_to_vocabulary(enum_name, enum_def)
        if not converted:
            continue
        composite_key, vocab_dict = converted
        vocabularies_raw[composite_key] = vocab_dict
        enum_to_vocab_key[enum_name] = composite_key

    # Concepts. We do a first pass without composite resolution to learn
    # which bare class names correspond to which composite keys, then a
    # second pass to re-attach domain prefixes on supertype references.
    # ``linkml_name_to_composite`` maps the authored LinkML class name
    # (e.g. ``CrvsPerson``) to its composite key (``crvs/Person``);
    # ``composite_index_first_pass`` maps the bespoke bare id (``Person``)
    # to the list of composite keys that share it.
    class_names = set(all_classes.keys())
    composite_index_first_pass: dict[str, list[str]] = {}
    linkml_name_to_composite: dict[str, str] = {}
    for cls_name, cls_def in all_classes.items():
        converted = _convert_class_to_concept(cls_name, cls_def)
        if not converted:
            continue
        composite_key, _ = converted
        bare = composite_key.split("/", 1)[-1] if "/" in composite_key else composite_key
        composite_index_first_pass.setdefault(bare, []).append(composite_key)
        linkml_name_to_composite[cls_name] = composite_key

    concepts_raw: dict[str, dict] = {}
    for cls_name, cls_def in all_classes.items():
        converted = _convert_class_to_concept(
            cls_name, cls_def,
            class_name_to_composite=composite_index_first_pass,
            linkml_name_to_composite=linkml_name_to_composite,
        )
        if not converted:
            continue
        composite_key, concept_dict = converted
        authored_uri = cls_def.get("class_uri")
        if authored_uri:
            concept_dict["uri"] = _expand_linkml_uri(authored_uri, {"publicschema": meta["base_uri"]})
        concepts_raw[composite_key] = concept_dict

    class_name_to_composite = composite_index_first_pass

    # Properties.
    def convert_slot(slot_name, slot_def):
        return _convert_slot_to_property(
            slot_name, slot_def, enum_to_vocab_key, class_names,
            class_name_to_composite=class_name_to_composite,
            linkml_name_to_composite=linkml_name_to_composite,
            base_uri=meta["base_uri"],
            any_types=frozenset(any_types),
        )

    properties_raw = dict(convert_slot(name, slot) for name, slot in all_slots.items())
    classes_with_usage = {name for name, cls in all_classes.items() if cls.get("slot_usage")}
    if classes_with_usage:
        from linkml_runtime.dumpers import json_dumper
        from linkml_runtime.utils.schemaview import SchemaView

        schema = SchemaView(str(linkml_dir / "publicschema.yaml"))
        for cls_name, key in linkml_name_to_composite.items():
            ancestors = schema.class_ancestors(cls_name)
            overridden = {
                slot
                for ancestor in ancestors
                if ancestor in classes_with_usage
                for slot in all_classes[ancestor]["slot_usage"]
            }
            if overridden:
                # The catalogue describes reusable slots. Use LinkML induction
                # for the constraints a particular class puts on those slots.
                overrides = {}
                for slot in sorted(overridden):
                    induced = schema.induced_slot(slot, cls_name)
                    declared_slots.append((slot, schema.get_uri(induced, expand=True)))
                    slot_id, converted = convert_slot(slot, json_dumper.to_dict(induced))
                    overrides[slot_id] = converted
                concepts_raw[key]["slot_overrides"] = overrides
    require_distinct_term_iris("slot", declared_slots)

    # Bibliography (one Citation subclass per entry).
    bibliography_raw: dict[str, dict] = {}
    for cls_def in citation_classes.values():
        converted = _convert_citation_to_bibliography(cls_def)
        if not converted:
            continue
        biblio_id, entry = converted
        bibliography_raw[biblio_id] = entry

    # Credentials (one class per descriptor).
    credentials_raw: dict[str, dict] = {}
    for cls_name, cls_def in credential_classes.items():
        converted = _convert_credential_class(cls_name, cls_def)
        if not converted:
            continue
        cred_id, entry = converted
        credentials_raw[cred_id] = entry

    # Categories.
    categories_raw: dict[str, dict] = {}
    if categories_enum is not None:
        categories_raw = _convert_categories_enum(categories_enum)

    # Reconstruct ``subtypes`` (the inverse of ``supertypes``). The migration
    # records the directed edge once on the child via is_a/mixins; consumers
    # that expect the bespoke shape (test_agent_hierarchy.py etc.) want the
    # reverse edge populated as well. Subtype entries use composite keys
    # (``<domain>/<id>``) so cross-domain hierarchies don't collapse.
    for child_key, child in concepts_raw.items():
        for parent in child.get("supertypes", []) or []:
            # Match only by exact composite key. After the two-pass resolution
            # above every supertypes entry is already a composite key; a
            # fuzzy short-name fallback could attach a child to the wrong
            # parent when two concepts share a bare name across domains.
            if parent in concepts_raw:
                concepts_raw[parent].setdefault("subtypes", []).append(child_key)

    return {
        "meta": meta,
        "concepts": concepts_raw,
        "properties": properties_raw,
        "vocabularies": vocabularies_raw,
        "bibliography": bibliography_raw,
        "credentials": credentials_raw,
        "categories": categories_raw,
        "linkml": True,
    }
