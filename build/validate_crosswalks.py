"""Validate ``schema/value_crosswalks/*.yaml`` for build.

Checks source IDs, structural conformance, and pair consistency, including
version-bound approval for pairs eligible for direct lookup. The
OpenCRVS V2 and FHIR R4 cases with checked upstream code sets also require the
expected target scope, edition, and code membership. These focused checks use
checked-in facts, so validation never fetches upstream artifacts.

Run via ``uv run python -m build.validate_crosswalks`` or the
``just validate-crosswalks`` recipe. Exit code is non-zero on any
issue.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from build.value_crosswalks import _has_todo, lookup_review_errors

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "build" / "schemas" / "value_crosswalk.schema.json"
CROSSWALKS_DIR = ROOT / "schema" / "value_crosswalks"


OPENCRVS_TARGETS = {
    "crvs/registration-status": ("EventStatus", "OpencrvsEventStatus"),
    "crvs/civil-status-record-type": (
        "EventDocument.type (country-configured string)",
        "OpencrvsEventDocumentTypeCountryConfiguredString",
    ),
}

# FHIR R4 CodeSystem snapshots for the payment and administrative gender
# cases. Names, canonical identifiers, and codes come from the R4 artifacts
# linked by the corresponding crosswalks.
FHIR_R4_TARGETS = {
    "payment-status": (
        "PaymentStatusCodes",
        "http://terminology.hl7.org/CodeSystem/paymentstatus",
        {"paid", "cleared"},
    ),
    "gender-type": (
        "AdministrativeGender",
        "http://hl7.org/fhir/administrative-gender",
        {"male", "female", "other", "unknown"},
    ),
}


def _load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _known_sources(schema_dir: Path) -> tuple[set[str], set[str]]:
    """Use the catalogue reader's source IDs without building artifacts."""
    if (schema_dir / "publicschema.yaml").exists():
        from build.linkml_reader import load_raw_from_linkml
        raws = load_raw_from_linkml(schema_dir)
    else:
        from build.build import _load_bespoke_raw
        raws = _load_bespoke_raw(schema_dir)
    return set(raws["vocabularies"]), set(raws["properties"])


def _validate_target(doc: dict, opencrvs_codes: dict) -> list[str]:
    source_id = doc["source_value_set"]["id"]
    target = doc["target_value_set"]
    standard = doc["standard"]
    system_id = target["source_id"]
    errors = []
    if standard["source_id"] != system_id:
        errors.append("standard.source_id differs from target_value_set.source_id")

    if system_id == "opencrvs":
        if source_id not in OPENCRVS_TARGETS:
            return [*errors, f"{source_id!r} has no approved OpenCRVS V2 value crosswalk"]
        version = "v2.0.0"
        target_id, enum_name = OPENCRVS_TARGETS[source_id]
        codes = opencrvs_codes[enum_name]["permissible_values"].keys()
        if source_id == "crvs/civil-status-record-type":
            config = target.get("country_config") or {}
            if config.get("name") != "Farajaland" or config.get("version") != version:
                errors.append(f"target country configuration must be Farajaland {version}")
    elif system_id == "fhir_r4" and source_id in FHIR_R4_TARGETS:
        version = "4.0.1"
        target_id, system_uri, codes = FHIR_R4_TARGETS[source_id]
        if target.get("system_uri") != system_uri:
            errors.append(f"target code system must be {system_uri}")
    else:
        return errors

    if target["id"] != target_id:
        errors.append(f"target value set must be {target_id!r}")
    if standard["version"] != version:
        errors.append(f"target version must be {version!r}, found {standard['version']!r}")
    for pair in doc["pairs"]:
        code = pair["target_value"]
        if code is not None and code not in codes:
            errors.append(f"target code {code!r} is outside {target_id}")
    return errors


def _validate_pairs(pairs: list[dict]) -> list[str]:
    errors = []
    for index, pair in enumerate(pairs):
        missing = (pair["source_value"] is None) + (pair["target_value"] is None)
        if missing > 1 or (missing == 1) != (pair["quality"] == "unmapped"):
            errors.append(f"pairs/{index}: an unmapped pair must have exactly one code")
        if missing and "direction" in pair:
            errors.append(f"pairs/{index}: an unmapped pair cannot have a conversion direction")
    return errors


def validate_all(
    crosswalks_dir: Path = CROSSWALKS_DIR,
    schema_dir: Path = ROOT / "schema",
) -> list[str]:
    """Return a list of error messages; empty means clean."""
    errors: list[str] = []
    if not crosswalks_dir.is_dir():
        return [f"crosswalks directory missing: {crosswalks_dir}"]

    schema = _load_schema()
    validator = jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.FormatChecker()
    )
    known_vocabs, known_properties = _known_sources(schema_dir)
    opencrvs_path = schema_dir / "external" / "opencrvs.yaml"
    opencrvs_codes = (
        yaml.safe_load(opencrvs_path.read_text(encoding="utf-8"))["enums"]
        if opencrvs_path.is_file()
        else {}
    )
    seen: set[tuple[str, str, str]] = set()

    for path in sorted(crosswalks_dir.glob("*.yaml")):
        try:
            doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as e:
            errors.append(f"{path.name}: yaml parse error: {e}")
            continue
        if not isinstance(doc, dict):
            errors.append(f"{path.name}: top-level document is not a mapping")
            continue

        schema_errors = list(validator.iter_errors(doc))
        for err in schema_errors:
            loc = "/".join(str(p) for p in err.absolute_path) or "<root>"
            errors.append(f"{path.name}: schema violation at {loc}: {err.message}")

        if schema_errors:
            continue

        std = doc["standard"]
        if isinstance(std, dict):
            todo_fields = sorted(k for k, v in std.items() if _has_todo(v))
            if todo_fields:
                errors.append(
                    f"{path.name}: standard metadata has TODO placeholders for "
                    f"{', '.join(todo_fields)}. Populate "
                    f"schema/external_references/<system>.yaml or set these "
                    f"fields directly."
                )

        src = doc.get("source_value_set") or {}
        kind = src.get("kind")
        sid = src.get("id")
        if kind == "vocabulary" and isinstance(sid, str) and sid not in known_vocabs:
            errors.append(
                f"{path.name}: source_value_set.id {sid!r} is not a known "
                f"vocabulary key in the LinkML composite."
            )
        elif kind == "property" and isinstance(sid, str) and sid not in known_properties:
            errors.append(
                f"{path.name}: source_value_set.id {sid!r} is not a known "
                f"property key in the LinkML composite."
            )

        key = (kind, sid, doc["target_value_set"]["source_id"])
        if key in seen:
            errors.append(f"{path.name}: duplicate crosswalk for {key}")
        seen.add(key)

        if key[2] == "opencrvs" and not opencrvs_codes:
            errors.append(f"{path.name}: OpenCRVS target snapshot missing at {opencrvs_path}")
        else:
            errors.extend(f"{path.name}: {issue}" for issue in _validate_target(doc, opencrvs_codes))
        errors.extend(f"{path.name}: {issue}" for issue in _validate_pairs(doc["pairs"]))
        errors.extend(
            f"{path.name}: pairs/{index}: {issue}"
            for index, issue in lookup_review_errors(doc["pairs"], std["version"]).items()
        )

    return errors


def main(argv: list[str] | None = None) -> int:
    errors = validate_all()
    for e in errors:
        print(e, file=sys.stderr)
    if errors:
        print(
            f"\n{len(errors)} crosswalk validation error(s). "
            f"Build refuses to ship until resolved.",
            file=sys.stderr,
        )
        return 1
    print("All value_crosswalks valid.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
