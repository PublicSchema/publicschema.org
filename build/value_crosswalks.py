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
from collections import Counter
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import urlsplit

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

    The direct lookup requires an unambiguous exact pair with an explicit
    import direction and a review tied to the version in its evidence.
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


def _valid_evidence_uri(uri: Any) -> bool:
    if not isinstance(uri, str) or any(char.isspace() for char in uri):
        return False
    try:
        parsed = urlsplit(uri)
        return parsed.scheme == "https" and bool(parsed.hostname) and parsed.username is None
    except ValueError:
        return False


def lookup_review_errors(pairs: list[dict], version: str | None) -> dict[int, str]:
    """Explain why any proposed automatic lookup cannot be published."""
    # CSV and JSON object keys can give a numeric code and its string spelling the same key.
    source_uses = Counter(
        str(pair["source_value"]) for pair in pairs if pair["source_value"] is not None
    )
    target_uses = Counter(
        str(pair["target_value"]) for pair in pairs if pair["target_value"] is not None
    )

    errors = {}
    for index, pair in enumerate(pairs):
        if "lookup_review" not in pair:
            continue
        review = pair["lookup_review"]
        source, target = pair["source_value"], pair["target_value"]
        direction = pair.get("direction")
        if not isinstance(review, dict):
            errors[index] = "lookup_review requires an evidence record"
        elif not version or review.get("version") != version:
            errors[index] = "lookup_review.version must match standard.version"
        elif not _valid_evidence_uri(review.get("evidence_uri")):
            errors[index] = "lookup_review requires an HTTPS evidence_uri"
        elif not isinstance(review.get("rationale"), str) or not review["rationale"].strip() or _has_todo(review):
            errors[index] = "lookup_review requires a completed rationale"
        elif source is None or target is None or pair["quality"] != "exact":
            errors[index] = "lookup_review requires an exact pair with both codes"
        elif direction not in {"external_to_publicschema", "bidirectional"}:
            errors[index] = "lookup_review requires an explicit import direction"
        elif any(pair.get(field) for field in ("note", "migration_note", "condition", "unmapped_reason")):
            errors[index] = "lookup_review requires a pair without qualifications"
        elif target_uses[str(target)] != 1 or (
            direction == "bidirectional" and source_uses[str(source)] != 1
        ):
            errors[index] = "lookup_review requires unambiguous codes in its authored direction"
    return errors


def _doc_to_system_mapping(doc: dict[str, Any]) -> dict[str, Any]:
    source_set = doc["source_value_set"]
    target_set = doc["target_value_set"]
    pairs = doc["pairs"]
    blocked = lookup_review_errors(pairs, doc["standard"].get("version"))

    values: list[dict[str, Any]] = []
    unmapped_source_values: list[dict[str, Any]] = []
    for index, pair in enumerate(pairs):
        source_code, target_code = pair["source_value"], pair["target_value"]
        details = {
            key: value
            for key, value in pair.items()
            if key not in {"source_value", "target_value", "target_label"}
        }
        if target_code is None:
            unmapped_source_values.append({"canonical_value": source_code, **details})
            continue

        maps_to = source_code if "lookup_review" in pair and index not in blocked else None
        values.append({
            **details,
            "code": target_code,
            "label": pair.get("target_label") or str(target_code),
            "canonical_value": source_code,
            "maps_to": maps_to,
            "direction": pair.get("direction") or "unspecified",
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
