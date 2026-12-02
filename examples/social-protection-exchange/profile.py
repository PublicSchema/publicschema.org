"""SyntheticSocialProtectionExchangeV1: one local household/individual exchange.

Apply the generated JSON Schema or SHACL first. These checks add local policy:
minimum identity disclosure, complete local references and bitemporal status
selection. They do not decide eligibility, verify evidence or authorize access.
"""

import argparse
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
from profile_support import check_evidence_target, parse_day  # noqa: E402

NAME = "SyntheticSocialProtectionExchangeV1"
BASE = "https://example.org/social-protection/"
CONTEXT_URL = "https://publicschema.org/ctx/draft.jsonld"
PARTIES = {"Person", "Household"}
ORGANIZATIONS = {"Organization", "PublicOrganization"}
STATUSES = {"pending_verification", "waitlisted", "active", "suspended", "closed", "graduated"}
MINIMUM_PERSON_FIELDS = {
    "@id",
    "@type",
    "@context",
    "given_name",
    "family_name",
    "name",
    "preferred_name",
    "date_of_birth",
    "date_of_birth_known",
    "date_of_death",
    "date_of_death_known",
}
REQUIRED = {
    "Person": (),
    "Household": ("name",),
    "Program": ("name",),
    "EligibilityDecision": ("applicant", "program_ref", "eligibility_status", "decision_date"),
    "Enrollment": (
        "beneficiary",
        "program_ref",
        "eligibility_decision_ref",
        "enrollment_status_history",
    ),
    "EnrollmentStatusAssertion": (
        "enrollment_ref",
        "enrollment_status",
        "effective_at",
        "recorded_at",
        "authority",
    ),
    "FunctioningProfile": (
        "subject",
        "observation_date",
        "performed_by",
        "instrument_used",
        "administration_mode",
    ),
    "IdentifierAssignment": (
        "subject_uri",
        "assigned_identifier",
        "identifier_issuer",
        "start_date",
        "recorded_at",
    ),
}


REFERENCE_FIELDS = {"@id", "@type"}
SUPPORTED_RECORD_TYPES = (
    set(REQUIRED)
    | ORGANIZATIONS
    | {
        "SoftwareAgent",
        "Instrument",
        "EvidenceAssertion",
        "GroupMembership",
    }
)
INLINE_FIELDS = {
    "assigned_identifier": (
        "Identifier",
        {
            "@type",
            "identifier_value",
            "identifier_scheme_id",
            "identifier_scheme_name",
            "identifier_type",
        },
    ),
    "evidence_assertions": (
        "EvidenceAssertion",
        {
            "@type",
            "assertion_uri",
            "evidence_source",
            "evidence_role",
            "assertion_authority",
            "recorded_at",
        },
    ),
}


class ProfileError(ValueError):
    """An addressed failure of the named synthetic exchange profile."""


def required(record, fields):
    for field in fields:
        if record.get(field) in (None, "", []):
            raise ProfileError(f"{record.get('@id')}.{field}: required by {NAME}")


def index_records(records):
    index = {}
    for record in records:
        required(record, ("@id", "@type"))
        key = record["@id"]
        # JSON-LD expansion preserves identifiers with a scheme and a // authority.
        try:
            absolute_http = (
                isinstance(key, str)
                and key.lower().startswith(("https://", "http://"))
                and bool(urlsplit(key).hostname)
            )
        except ValueError:
            absolute_http = False
        if not absolute_http:
            raise ProfileError(f"{key!r}: record @id must be an absolute HTTP(S) IRI")
        if key in index:
            raise ProfileError(f"{key}: duplicate record identity")
        index[key] = record
    return index


def identity(value):
    return value.get("@id") if isinstance(value, dict) else value


def reference(index, value, allowed, path):
    if isinstance(value, dict) and ("@id" not in value or set(value) - REFERENCE_FIELDS):
        raise ProfileError(
            f"{path}: identity-only reference required; describe the entity in a top-level record"
        )
    key = identity(value)
    if not isinstance(key, str) or key not in index:
        raise ProfileError(f"{path}: missing referenced record {key}")
    target = index[key]
    if isinstance(value, dict) and value.get("@type") not in (None, target["@type"]):
        raise ProfileError(f"{path}: declared type disagrees with referenced record")
    if allowed is not None and target["@type"] not in allowed:
        raise ProfileError(f"{path}: wrong referenced type {target['@type']}")
    return target


def check_nested_input(index, value, path, field):
    """Keep entity descriptions out of links, including optional or unhandled links."""
    if isinstance(value, list):
        for position, item in enumerate(value):
            check_nested_input(index, item, f"{path}[{position}]", field)
    elif isinstance(value, dict):
        if field in INLINE_FIELDS and "@id" not in value:
            kind, fields = INLINE_FIELDS[field]
            if set(value) - fields or value.get("@type") not in (None, kind):
                raise ProfileError(
                    f"{path}: only an anonymous inline {kind} with its declared fields is permitted"
                )
            for child_field, child_value in value.items():
                check_nested_input(index, child_value, f"{path}.{child_field}", child_field)
        else:
            reference(index, value, None, path)


def check_input_boundary(index):
    """Apply this example's compact, fixed-context document boundary before field checks."""
    for key, record in index.items():
        kind = record["@type"]
        if not isinstance(kind, str) or kind not in SUPPORTED_RECORD_TYPES:
            raise ProfileError(f"{key}.@type: supported compact record type required")
        for field, value in record.items():
            path = f"{key}.{field}"
            if field == "@context":
                if value != CONTEXT_URL:
                    raise ProfileError(f"{path}: use the fixed native context {CONTEXT_URL}")
            elif field.startswith("@") and field not in REFERENCE_FIELDS:
                raise ProfileError(
                    f"{path}: JSON-LD document keyword is outside this example's input boundary"
                )
            elif field == "type" or ":" in field:
                raise ProfileError(f"{path}: use compact native fields and declare types with @type")
            else:
                check_nested_input(index, value, path, field)


def timestamp(value, path):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.utcoffset() is None:
            raise ValueError("missing timezone")
    except (AttributeError, TypeError, ValueError) as exc:
        raise ProfileError(f"{path}: timezone-qualified timestamp required") from exc
    return parsed


def day(value, path):
    try:
        return parse_day(value, path)
    except (TypeError, ValueError) as exc:
        raise ProfileError(f"{path}: calendar date required") from exc


def status_history(index, enrollment):
    required(enrollment, ("enrollment_status_history",))
    assertions = []
    for value in enrollment["enrollment_status_history"]:
        assertion = reference(
            index,
            value,
            {"EnrollmentStatusAssertion"},
            f"{enrollment['@id']}.enrollment_status_history",
        )
        required(assertion, REQUIRED["EnrollmentStatusAssertion"])
        if identity(assertion["enrollment_ref"]) != enrollment["@id"]:
            raise ProfileError(
                f"{assertion['@id']}.enrollment_ref: history is about a different enrollment"
            )
        if assertion["enrollment_status"] not in STATUSES:
            raise ProfileError(f"{assertion['@id']}.enrollment_status: unsupported status")
        assertions.append(
            (
                timestamp(assertion["effective_at"], assertion["@id"] + ".effective_at"),
                timestamp(assertion["recorded_at"], assertion["@id"] + ".recorded_at"),
                assertion,
            )
        )
    return assertions


def status_at(records, enrollment_uri, *, as_of, known_at):
    """Latest effective assertion, then latest recording for that same effective time.

    This is this profile's correction rule. A later recording supersedes a prior
    assertion only at the identical effective instant. All original assertions
    remain available to an earlier known_at view.
    """
    index = index_records(records)
    enrollment = reference(index, enrollment_uri, {"Enrollment"}, enrollment_uri)
    effective_cutoff, recording_cutoff = timestamp(as_of, "as_of"), timestamp(known_at, "known_at")
    candidates = [
        (eff, rec, assertion)
        for eff, rec, assertion in status_history(index, enrollment)
        if eff <= effective_cutoff and rec <= recording_cutoff
    ]
    if not candidates:
        return None
    precedence = [(eff, rec) for eff, rec, _ in candidates]
    if len(set(precedence)) != len(precedence):
        raise ProfileError(f"{enrollment_uri}: ambiguous status precedence")
    return max(candidates, key=lambda row: row[:2])[2]["enrollment_status"]


def identifiers_at(records, subject_uri, on_day):
    """Select qualified identifiers with inclusive dates, without proving ownership."""
    target_day = day(on_day, "on_day")
    result = []
    for record in records:
        if (
            record.get("@type") != "IdentifierAssignment"
            or identity(record.get("subject_uri")) != subject_uri
        ):
            continue
        required(record, REQUIRED["IdentifierAssignment"])
        start = day(record["start_date"], record["@id"] + ".start_date")
        end = (
            day(record["end_date"], record["@id"] + ".end_date")
            if "end_date" in record
            else date.max
        )
        if end < start:
            raise ProfileError(f"{record['@id']}: reversed assignment period")
        value = record["assigned_identifier"]
        required(value, ("identifier_value", "identifier_scheme_id"))
        if start <= target_day <= end:
            result.append((value["identifier_scheme_id"], value["identifier_value"]))
    return result


def validate_exchange(records, *, as_of, known_at):
    """Check complete local data for this profile and its configured synthetic authority."""
    index = index_records(records)
    check_input_boundary(index)
    if not any(record["@type"] == "Enrollment" for record in records):
        raise ProfileError(f"{NAME}: at least one enrollment is required")
    timestamp(as_of, "as_of")
    timestamp(known_at, "known_at")
    attached_assertions = []
    for record in records:
        key, kind = record["@id"], record["@type"]
        required(record, REQUIRED.get(kind, ()))
        if kind == "Person":
            if set(record) - MINIMUM_PERSON_FIELDS:
                raise ProfileError(f"{key}: fields outside the minimum identity profile")
            for fact in ("birth", "death"):
                exact, known = f"date_of_{fact}", f"date_of_{fact}_known"
                if exact in record and known in record:
                    raise ProfileError(f"{key}: both exact and known precision dates supplied")
                if exact in record:
                    day(record[exact], key + "." + exact)
                if known in record:
                    value = record[known]
                    # Calendar validity supplements the vocabulary's lexical pattern.
                    if not isinstance(value, str) or not re.fullmatch(
                        r"[0-9]{4}(-[0-9]{2}(-[0-9]{2})?)?", value
                    ):
                        raise ProfileError(
                            f"{key}.{known}: year, year-month or calendar date required"
                        )
                    parts = [int(part) for part in value.split("-")]
                    try:
                        if len(parts) == 1:
                            date(parts[0], 1, 1)
                        elif len(parts) == 2:
                            date(parts[0], parts[1], 1)
                        else:
                            day(value, key + "." + known)
                    except ValueError as exc:
                        raise ProfileError(f"{key}.{known}: calendar date required") from exc
        if kind == "EligibilityDecision":
            reference(index, record["applicant"], PARTIES, key + ".applicant")
            reference(index, record["program_ref"], {"Program"}, key + ".program_ref")
            day(record["decision_date"], key + ".decision_date")
        if kind == "Enrollment":
            beneficiary = reference(index, record["beneficiary"], PARTIES, key + ".beneficiary")
            decision = reference(
                index,
                record["eligibility_decision_ref"],
                {"EligibilityDecision"},
                key + ".eligibility_decision_ref",
            )
            reference(index, record["program_ref"], {"Program"}, key + ".program_ref")
            if identity(decision["applicant"]) != beneficiary["@id"] or identity(
                decision["program_ref"]
            ) != identity(record["program_ref"]):
                raise ProfileError(
                    f"{key}: decision subject disagrees with enrollment beneficiary or program"
                )
            history = status_history(index, record)
            attached_assertions.extend(assertion["@id"] for _, _, assertion in history)
            selected = status_at(records, key, as_of=as_of, known_at=known_at)
            if "enrollment_status" in record and record["enrollment_status"] != selected:
                raise ProfileError(
                    f"{key}.enrollment_status: summary disagrees with history at as_of/known_at"
                )
            if "is_enrolled" in record and (
                selected is None or record["is_enrolled"] != (selected == "active")
            ):
                raise ProfileError(
                    f"{key}.is_enrolled: indicator disagrees with active-only profile rule"
                )
        if kind == "EnrollmentStatusAssertion":
            reference(index, record["enrollment_ref"], {"Enrollment"}, key + ".enrollment_ref")
            authority = reference(index, record["authority"], ORGANIZATIONS, key + ".authority")
            if authority["@id"] != BASE + "authority":
                raise ProfileError(
                    f"{key}.authority: not the configured synthetic programme authority"
                )
        if kind == "FunctioningProfile":
            reference(index, record["subject"], {"Person"}, key + ".subject")
            reference(
                index,
                record["performed_by"],
                ORGANIZATIONS | {"Person", "SoftwareAgent"},
                key + ".performed_by",
            )
            reference(index, record["instrument_used"], {"Instrument"}, key + ".instrument_used")
            day(record["observation_date"], key + ".observation_date")
            if record["administration_mode"] in {"proxy", "assisted"}:
                required(record, ("respondent", "respondent_relationship"))
                reference(index, record["respondent"], {"Person"}, key + ".respondent")
        if kind == "IdentifierAssignment":
            reference(index, record["subject_uri"], PARTIES, key + ".subject_uri")
            reference(index, record["identifier_issuer"], ORGANIZATIONS, key + ".identifier_issuer")
            timestamp(record["recorded_at"], key + ".recorded_at")
            identifiers_at([record], identity(record["subject_uri"]), "2026-01-01")
        for value in record.get("evidence_assertions", []):
            evidence = (
                value
                if isinstance(value, dict) and "@id" not in value
                else reference(index, value, {"EvidenceAssertion"}, key + ".evidence_assertions")
            )
            required(
                evidence,
                (
                    "assertion_uri",
                    "evidence_source",
                    "evidence_role",
                    "assertion_authority",
                    "recorded_at",
                ),
            )
            try:
                check_evidence_target(evidence, key)
            except ValueError as exc:
                raise ProfileError(f"{key}.evidence_assertions: {exc}") from exc
            reference(
                index, evidence["assertion_authority"], ORGANIZATIONS, key + ".assertion_authority"
            )
            timestamp(evidence["recorded_at"], key + ".evidence_assertions.recorded_at")
    expected = {r["@id"] for r in records if r["@type"] == "EnrollmentStatusAssertion"}
    if (
        len(attached_assertions) != len(set(attached_assertions))
        or set(attached_assertions) != expected
    ):
        raise ProfileError(
            "enrollment_status_history: each supplied status assertion must occur in exactly one history"
        )


def main():
    parser = argparse.ArgumentParser(description=NAME)
    parser.add_argument("records", type=Path)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--known-at", required=True)
    args = parser.parse_args()
    validate_exchange(
        json.loads(args.records.read_text()), as_of=args.as_of, known_at=args.known_at
    )
    print(f"{NAME}: valid local exchange")


if __name__ == "__main__":
    main()
