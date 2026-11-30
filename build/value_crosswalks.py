"""Load authored ``schema/value_crosswalks/*.yaml`` and synthesize them
back into the pre-cutover ``system_mappings`` shape that vocabulary.json
and the site renderer consume.

The value_crosswalk format is the SSSOM-flavoured org-internal format
used across publicschema-build and publicschema.com/apps/core. It is
the *source of truth* post-cutover for per-(source, system) crosswalks
that the bespoke pre-cutover schema previously expressed as inline
``system_mappings:`` blocks (and which migrate_to_linkml.py decomposed
lossily into per-PV annotations).

Synthesis is the inverse of extract_crosswalks_from_legacy.

Strict TODO policy: the build refuses to ship a crosswalk whose
``standard:`` block contains any literal ``"TODO"`` marker. Call
``load_crosswalks(..., strict=True)`` to enforce; the default
non-strict mode is for tests and one-off introspection.

Documented "no canonical artifact" exception: some upstream standards
(multi-repo assemblies, multi-country surveys, GitBook/wiki specs,
country-configured enums) have no single fetchable artifact a SHA-256
can represent. For those, the crosswalk file sets ``artifact_kind:
none`` and provides a non-empty ``artifact_notes:`` explaining why.
The JSON schema (``build/schemas/value_crosswalk.schema.json``) waives
the ``source_sha256`` requirement in that case; the strict TODO gate
still applies to every other field.
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, NamedTuple

import yaml

TODO = "TODO"


class SourceKey(NamedTuple):
    """(source_kind, source_id) — the index key for crosswalks.

    ``source_kind`` is ``"vocabulary"`` or ``"property"``; ``source_id``
    is the bespoke composite id (e.g. ``"sex"`` or
    ``"crvs/registration-status"`` for vocabs, bare property name for
    properties).
    """

    kind: str
    id: str


class StandardTodoError(RuntimeError):
    """Raised when a crosswalk's ``standard:`` block still contains
    literal ``"TODO"`` placeholders and the loader is in strict mode."""


CrosswalkIndex = dict[SourceKey, dict[str, dict[str, Any]]]


def load_crosswalks(
    crosswalks_dir: Path,
    *,
    strict: bool = False,
) -> CrosswalkIndex:
    """Load every ``*.yaml`` in ``crosswalks_dir`` and key by source.

    Returns ``{SourceKey(kind, id): {target_system_id: crosswalk_doc}}``.

    With ``strict=True``, raises ``StandardTodoError`` on the first
    crosswalk whose ``standard:`` block contains a literal ``"TODO"``
    placeholder. This is the build-time gate that enforces option (a)
    from the design discussion: the build refuses to ship until every
    standard's metadata is populated.
    """
    index: CrosswalkIndex = {}
    if not crosswalks_dir.is_dir():
        return index

    # Track which file first claimed each (SourceKey, tsid) pair so we can
    # warn deterministically when a second file targets the same pair.
    first_seen: dict[tuple[SourceKey, str], str] = {}

    for path in sorted(crosswalks_dir.glob("*.yaml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            print(
                f"value_crosswalks: skipping {path.name}: "
                "top-level document is not a YAML mapping",
                file=sys.stderr,
            )
            continue
        if strict:
            _check_no_todo(doc, path.name)

        src = doc.get("source_value_set") or {}
        tgt = doc.get("target_value_set") or {}
        kind = src.get("kind")
        sid = src.get("id")
        tsid = tgt.get("source_id")
        if not isinstance(kind, str) or not isinstance(sid, str) or not isinstance(tsid, str):
            print(
                f"value_crosswalks: skipping {path.name}: "
                "missing or non-string source_value_set.kind / source_value_set.id "
                "/ target_value_set.source_id",
                file=sys.stderr,
            )
            continue
        key = SourceKey(kind, sid)
        pair_key = (key, tsid)
        if pair_key in first_seen:
            # Keep first-loaded (alphabetical sort order is deterministic).
            print(
                f"value_crosswalks: duplicate crosswalk for "
                f"({kind!r}, {sid!r}) -> {tsid!r}: "
                f"first loaded from {first_seen[pair_key]!r}, "
                f"ignoring {path.name!r}",
                file=sys.stderr,
            )
            continue
        first_seen[pair_key] = path.name
        index.setdefault(key, {})[tsid] = doc
    return index


def _has_todo(value: Any) -> bool:
    """Return True if ``value`` contains a literal ``"TODO"`` string anywhere
    in its structure (recursively walks dicts and lists)."""
    if value == TODO:
        return True
    if isinstance(value, dict):
        return any(_has_todo(v) for v in value.values())
    if isinstance(value, list):
        return any(_has_todo(item) for item in value)
    return False


def _check_no_todo(doc: dict[str, Any], filename: str) -> None:
    std = doc.get("standard") or {}
    if not isinstance(std, dict):
        return
    bad = [k for k, v in std.items() if _has_todo(v)]
    if bad:
        raise StandardTodoError(
            f"{filename}: standard metadata still has TODO placeholders "
            f"for {', '.join(sorted(bad))}. Populate "
            "schema/external_references/<system>.yaml or fill these fields "
            "directly before shipping."
        )


def synthesize_system_mappings(
    index: CrosswalkIndex,
    source_kind: str,
    source_id: str,
) -> dict[str, dict[str, Any]] | None:
    """Project authored crosswalks into the public ``system_mappings`` shape.

    The legacy code lookup is preserved for unambiguous exact matches.
    Review candidates retain their authored association without entering
    that lookup. A source with no authored crosswalk returns ``None``.
    """
    bucket = index.get(SourceKey(source_kind, source_id))
    if not bucket:
        return None

    out: dict[str, dict[str, Any]] = {}
    for tsid, doc in bucket.items():
        out[tsid] = _doc_to_system_mapping(doc)
    return out


def _doc_to_system_mapping(doc: dict[str, Any]) -> dict[str, Any]:
    source_set = doc["source_value_set"]
    target_set = doc["target_value_set"]
    pairs = doc["pairs"]
    source_codes = defaultdict(set)
    target_codes = defaultdict(set)
    for pair in pairs:
        source_code, target_code = pair["source_value"], pair["target_value"]
        if source_code is not None and target_code is not None:
            source_codes[target_code].add(source_code)
            target_codes[source_code].add(target_code)

    values: list[dict[str, Any]] = []
    unmapped_source_values: list[dict[str, Any]] = []
    for pair in pairs:
        source_code, target_code = pair["source_value"], pair["target_value"]
        details = {
            key: value
            for key, value in pair.items()
            if key not in {"source_value", "target_value", "target_label"}
        }
        if target_code is None:
            unmapped_source_values.append({"canonical_value": source_code, **details})
            continue

        unique_source = len(source_codes[target_code]) == 1
        unique_target = len(target_codes[source_code]) == 1
        direct = pair["quality"] == "exact" and not any(
            pair.get(field) for field in ("note", "migration_note", "condition")
        )
        direction = pair.get("direction")
        if direction is None:
            if direct and unique_source and unique_target:
                direction = "bidirectional"
            elif direct and unique_source:
                direction = "external_to_publicschema"
            elif direct and unique_target:
                direction = "publicschema_to_external"
            else:
                direction = "unspecified"

        maps_to = None
        if direct and unique_source and direction in {"bidirectional", "external_to_publicschema"}:
            maps_to = source_code
        values.append({
            **details,
            "code": target_code,
            "label": pair.get("target_label") or str(target_code),
            "canonical_value": source_code,
            "maps_to": maps_to,
            "direction": direction,
        })

    mapping: dict[str, Any] = {
        "source_value_set": source_set,
        "target_value_set": target_set,
        "standard": doc["standard"],
        "values": values,
    }
    # The extractor falls back to the target system ID when the legacy
    # table has no vocabulary name. The site does not need it twice.
    if target_set["id"] != target_set["source_id"]:
        mapping["vocabulary_name"] = target_set["id"]
    if "notes" in doc:
        mapping["notes"] = doc["notes"]
    if unmapped_source_values:
        mapping["unmapped_canonical"] = [row["canonical_value"] for row in unmapped_source_values]
        mapping["unmapped_source_values"] = unmapped_source_values
    return mapping
