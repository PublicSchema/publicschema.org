"""Tests for build.value_crosswalks: loading authored value_crosswalk
YAMLs and synthesizing them back into the pre-cutover ``system_mappings``
shape that vocabulary.json and the site consume.

The synthesis is the inverse of extract_crosswalks_from_legacy: it takes
the value_crosswalk shape (declarative, normalised) and emits the legacy
``system_mappings: { <sysid>: {vocabulary_name, values, unmapped_canonical} }``
dict the renderer expects.
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest
import yaml

from build.value_crosswalks import (
    SourceKey,
    StandardTodoError,
    _check_no_todo,
    load_crosswalks,
    synthesize_system_mappings,
)

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "build" / "schemas" / "value_crosswalk.schema.json"


@pytest.fixture(scope="module")
def crosswalk_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _validator(schema: dict) -> jsonschema.Draft202012Validator:
    """Build a validator with format checking enabled (required for date formats)."""
    return jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.FormatChecker()
    )


def _write(tmp: Path, name: str, doc: dict) -> Path:
    p = tmp / name
    p.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return p


@pytest.fixture
def crosswalks_dir(tmp_path: Path) -> Path:
    d = tmp_path / "value_crosswalks"
    d.mkdir()
    _write(d, "sex--openspp.yaml", {
        "id": "sex--openspp",
        "source_value_set": {"id": "sex", "kind": "vocabulary", "source_id": "publicschema"},
        "target_value_set": {"id": "ISO 5218: Gender", "source_id": "openspp"},
        "pairs": [
            {"source_value": "not_known", "target_value": "0",
             "quality": "exact", "target_label": "Not known"},
            {"source_value": "male", "target_value": "1",
             "quality": "exact", "target_label": "Male"},
            {"source_value": "female", "target_value": "2",
             "quality": "exact", "target_label": "Female"},
        ],
        "standard": {
            "source_id": "openspp", "uri": "https://docs.openspp.org/",
            "custodian": "OpenSPP Community", "license": "Apache-2.0",
            "license_uri": "https://www.apache.org/licenses/LICENSE-2.0",
            "version": "1.3.0",
            "attribution_text": "x", "redistribution": "embed-with-attribution",
            "retrieved_at": "2026-05-07", "source_sha256": "f" * 64,
        },
    })
    _write(d, "crvs-registration-status--opencrvs.yaml", {
        "id": "crvs-registration-status--opencrvs",
        "source_value_set": {
            "id": "crvs/registration-status",
            "kind": "vocabulary",
            "source_id": "publicschema",
        },
        "target_value_set": {"id": "EventStatus", "source_id": "opencrvs"},
        "pairs": [
            {"source_value": "declared", "target_value": "CREATED",
             "quality": "exact", "target_label": "Created"},
            {"source_value": "registered", "target_value": "REGISTERED",
             "quality": "exact", "target_label": "Registered"},
            {"source_value": "cancelled", "target_value": None, "quality": "unmapped"},
            {"source_value": "corrected", "target_value": None, "quality": "unmapped"},
            {"source_value": None, "target_value": "EXTRA",
             "quality": "unmapped", "target_label": "Extra",
             "unmapped_reason": "no_equivalent"},
        ],
        "standard": {
            "source_id": "opencrvs",
            "uri": "https://documentation.opencrvs.org/",
            "custodian": "OpenCRVS Community", "license": "MPL-2.0",
            "license_uri": "https://www.mozilla.org/MPL/2.0/",
            "version": "2.0.0",
            "attribution_text": "x", "redistribution": "embed-with-attribution",
            "retrieved_at": "2026-05-07", "source_sha256": "a" * 64,
        },
    })
    _write(d, "electricity-access--dhs.yaml", {
        "id": "electricity-access--dhs",
        "source_value_set": {
            "id": "electricity_access", "kind": "property", "source_id": "publicschema",
        },
        "target_value_set": {"id": "DHS hv206", "source_id": "dhs"},
        "pairs": [
            {"source_value": "true", "target_value": "1", "quality": "exact",
             "target_label": "Yes"},
            {"source_value": "false", "target_value": "0", "quality": "exact",
             "target_label": "No"},
        ],
        "standard": {
            "source_id": "dhs", "uri": "https://dhsprogram.com/data/recode7/",
            "custodian": "DHS Program", "license": "DHS-Terms",
            "license_uri": "https://dhsprogram.com/Methodology/", "version": "DHS-7",
            "attribution_text": "x", "redistribution": "embed-with-attribution",
            "retrieved_at": "2026-05-07", "source_sha256": "b" * 64,
        },
    })
    return d


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------


class TestLoad:
    def test_loads_and_keys_by_source(self, crosswalks_dir):
        index = load_crosswalks(crosswalks_dir)
        # Keyed by (source_kind, source_id) tuples; values are
        # {target_system_id: <crosswalk doc>} dicts.
        assert SourceKey("vocabulary", "sex") in index
        assert SourceKey("vocabulary", "crvs/registration-status") in index
        assert SourceKey("property", "electricity_access") in index
        assert "openspp" in index[SourceKey("vocabulary", "sex")]
        assert "opencrvs" in index[SourceKey("vocabulary", "crvs/registration-status")]
        assert "dhs" in index[SourceKey("property", "electricity_access")]

    def test_missing_dir_returns_empty(self, tmp_path):
        # The build should tolerate the directory not existing yet.
        assert load_crosswalks(tmp_path / "does-not-exist") == {}


# ---------------------------------------------------------------------------
# Synthesis
# ---------------------------------------------------------------------------


class TestSynthesize:
    def test_unreviewed_exact_pairs_remain_review_candidates(self, crosswalks_dir):
        index = load_crosswalks(crosswalks_dir)
        out = synthesize_system_mappings(index, "vocabulary", "sex")
        assert set(out) == {"openspp"}
        sm = out["openspp"]
        assert sm["vocabulary_name"] == "ISO 5218: Gender"
        assert "unmapped_canonical" not in sm
        assert [(row["code"], row["label"], row["canonical_value"]) for row in sm["values"]] == [
            ("0", "Not known", "not_known"),
            ("1", "Male", "male"),
            ("2", "Female", "female"),
        ]
        assert all(row["maps_to"] is None and row["direction"] == "unspecified" for row in sm["values"])

    def test_version_bound_review_with_explicit_direction_allows_an_exact_lookup(self, crosswalks_dir):
        index = load_crosswalks(crosswalks_dir)
        pair = index[SourceKey("vocabulary", "sex")]["openspp"]["pairs"][1]
        pair.update(
            direction="external_to_publicschema",
            lookup_review={
                "version": "1.3.0",
                "evidence_uri": "https://example.org/evidence",
                "rationale": "The external male sex code has the same meaning.",
            },
        )

        row = synthesize_system_mappings(index, "vocabulary", "sex")["openspp"]["values"][1]
        assert row["maps_to"] == "male"
        assert row["lookup_review"] == pair["lookup_review"]

    @pytest.mark.parametrize(
        "invalid",
        [
            {"direction": "publicschema_to_external"},
            {"direction": None},
            {"quality": "close"},
            {"note": "Requires deployment evidence."},
            {"lookup_review": {"version": "1.2.0", "evidence_uri": "https://example.org/code", "rationale": "Outdated."}},
            {"lookup_review": {"version": "1.3.0", "evidence_uri": "", "rationale": "Missing citation."}},
        ],
    )
    def test_lookup_review_fails_closed_for_invalid_opt_in(self, crosswalks_dir, invalid):
        index = load_crosswalks(crosswalks_dir)
        pair = index[SourceKey("vocabulary", "sex")]["openspp"]["pairs"][1]
        pair.update(
            direction="external_to_publicschema",
            lookup_review={
                "version": "1.3.0",
                "evidence_uri": "https://example.org/evidence",
                "rationale": "The external male sex code has the same meaning.",
            },
        )
        pair.update(invalid)

        row = synthesize_system_mappings(index, "vocabulary", "sex")["openspp"]["values"][1]
        assert row["maps_to"] is None
        assert row["canonical_value"] == "male"

    def test_with_unmapped_canonical_and_external_only(self, crosswalks_dir):
        index = load_crosswalks(crosswalks_dir)
        out = synthesize_system_mappings(
            index, "vocabulary", "crvs/registration-status",
        )
        sm = out["opencrvs"]
        # vocab name pulls from target_value_set.id
        assert sm["vocabulary_name"] == "EventStatus"
        # PublicSchema PVs with no external counterpart land in unmapped_canonical
        assert sm["unmapped_canonical"] == ["cancelled", "corrected"]
        # External codes with no PublicSchema PV (maps_to: null) appear in
        # `values` with maps_to: null and roundtripped unmapped_reason.
        codes = [v["code"] for v in sm["values"]]
        assert codes == ["CREATED", "REGISTERED", "EXTRA"]
        extra = next(v for v in sm["values"] if v["code"] == "EXTRA")
        assert extra["maps_to"] is None
        assert extra["label"] == "Extra"
        assert extra["unmapped_reason"] == "no_equivalent"

    def test_property_source(self, crosswalks_dir):
        index = load_crosswalks(crosswalks_dir)
        out = synthesize_system_mappings(
            index, "property", "electricity_access",
        )
        # Property crosswalks land in the property's system_mappings dict.
        assert "dhs" in out
        sm = out["dhs"]
        assert sm["vocabulary_name"] == "DHS hv206"
        assert sm["values"][0]["code"] == "1"
        assert sm["values"][0]["maps_to"] is None
        assert sm["values"][0]["canonical_value"] == "true"

    @pytest.mark.parametrize("other_source", ["female", None])
    def test_conflicting_rows_are_excluded_from_the_direct_lookup(self, crosswalks_dir, other_source):
        index = load_crosswalks(crosswalks_dir)
        sex = index[SourceKey("vocabulary", "sex")]["openspp"]
        sex["pairs"][1].update(
            direction="external_to_publicschema",
            lookup_review={
                "version": "1.3.0",
                "evidence_uri": "https://example.org/evidence",
                "rationale": "The external male sex code has the same meaning.",
            },
        )
        sex["pairs"].append({
            "source_value": other_source,
            "target_value": "1",
            "quality": "exact" if other_source else "unmapped",
        })

        mappings = synthesize_system_mappings(index, "vocabulary", "sex")["openspp"]["values"]
        candidates = [row for row in mappings if row["code"] == "1"]
        assert {row["canonical_value"] for row in candidates} == {"male", other_source}
        assert all(row["maps_to"] is None for row in candidates)
        assert all(row["direction"] != "bidirectional" for row in candidates)

    def test_unknown_source_returns_none(self, crosswalks_dir):
        index = load_crosswalks(crosswalks_dir)
        # Source with no crosswalks yields None (vs. an empty dict), so the
        # caller can distinguish "no crosswalks authored" from "authored but
        # empty" (the latter shouldn't happen but is unambiguous when it does).
        assert synthesize_system_mappings(index, "vocabulary", "nonexistent") is None

    @pytest.mark.parametrize(
        ("direction", "approved", "other", "maps_to"),
        [
            ("external_to_publicschema", ("male", 1), ("female", "1"), None),
            ("external_to_publicschema", ("male", 1), (None, "1"), None),
            ("external_to_publicschema", ("male", 1), ("female", "01"), "male"),
            ("external_to_publicschema", ("male", "None"), ("female", None), "male"),
            ("bidirectional", (1, "A"), ("1", "B"), None),
            ("external_to_publicschema", (1, "A"), ("1", "B"), 1),
        ],
    )
    def test_reviewed_lookups_check_code_spellings_in_their_authored_direction(
        self, crosswalks_dir, direction, approved, other, maps_to
    ):
        index = load_crosswalks(crosswalks_dir)
        crosswalk = index[SourceKey("vocabulary", "sex")]["openspp"]
        crosswalk["pairs"] = [
            {
                "source_value": approved[0],
                "target_value": approved[1],
                "quality": "exact",
                "direction": direction,
                "lookup_review": {
                    "version": "1.3.0",
                    "evidence_uri": "https://example.org/evidence",
                    "rationale": "Reviewed code pair.",
                },
            },
            {
                "source_value": other[0],
                "target_value": other[1],
                "quality": "unmapped" if None in other else "exact",
            },
        ]

        values = synthesize_system_mappings(index, "vocabulary", "sex")["openspp"]["values"]
        assert values[0]["code"] == approved[1]
        assert values[0]["canonical_value"] == approved[0]
        assert values[0]["maps_to"] == maps_to
        if other[1] is not None:
            assert values[1]["code"] == other[1]
            assert values[1]["maps_to"] is None

    def test_vocab_name_equal_to_system_id_is_dropped(self, tmp_path):
        # The extractor falls back to the target system id when legacy
        # authoring had no vocabulary_name (the schema requires a non-empty
        # target_value_set.id). Synthesis must recognise that fallback and
        # *not* emit a vocabulary_name, so the site doesn't render a
        # redundant "System vocabulary: <system_id>" line.
        d = tmp_path / "cw"
        d.mkdir()
        _write(d, "x--openspp.yaml", {
            "id": "x--openspp",
            "source_value_set": {"id": "x", "kind": "vocabulary", "source_id": "publicschema"},
            # id == source_id → "no name given" in legacy.
            "target_value_set": {"id": "openspp", "source_id": "openspp"},
            "pairs": [
                {"source_value": "a", "target_value": "A",
                 "quality": "exact", "target_label": "A"},
            ],
            "standard": _ok_standard("openspp"),
        })
        index = load_crosswalks(d)
        sm = synthesize_system_mappings(index, "vocabulary", "x")["openspp"]
        assert "vocabulary_name" not in sm

    def test_label_falls_back_to_code(self, tmp_path):
        d = tmp_path / "cw"
        d.mkdir()
        _write(d, "x--y.yaml", {
            "id": "x--y",
            "source_value_set": {"id": "x", "kind": "vocabulary", "source_id": "publicschema"},
            "target_value_set": {"id": "X", "source_id": "y"},
            # No target_label -> label falls back to target_value (the code).
            "pairs": [
                {"source_value": "a", "target_value": "A", "quality": "exact"},
            ],
            "standard": _ok_standard("y"),
        })
        index = load_crosswalks(d)
        sm = synthesize_system_mappings(index, "vocabulary", "x")["y"]
        assert sm["values"][0]["label"] == "A"


# ---------------------------------------------------------------------------
# Build overlay merge: authored crosswalks override on shared target_system_id,
# but reader-side entries for other target systems must survive.
# ---------------------------------------------------------------------------


class TestBuildOverlayMerge:
    def test_reader_entries_preserved_when_crosswalk_partial(self, tmp_path):
        """A crosswalk for one target system must not wipe reader entries for
        other target systems on the same source vocabulary."""
        from build.build import build_vocabulary

        crosswalks = tmp_path / "cw"
        crosswalks.mkdir()
        _write(crosswalks, "demo--openspp.yaml", {
            "id": "demo--openspp",
            "source_value_set": {"id": "demo", "kind": "vocabulary", "source_id": "publicschema"},
            "target_value_set": {"id": "ISO 5218: Gender", "source_id": "openspp"},
            "pairs": [
                {"source_value": "m", "target_value": "1",
                 "quality": "exact", "target_label": "Male"},
            ],
            "standard": _ok_standard("openspp"),
        })

        raws = {
            "meta": {"base_uri": "https://test.example/", "languages": ["en"]},
            "concepts": {},
            "properties": {},
            "vocabularies": {
                "demo": {
                    "id": "demo",
                    "values": [
                        {"code": "m", "label": {"en": "Male"},
                         "definition": {"en": "Male"}},
                    ],
                    "system_mappings": {
                        "openspp": {
                            "vocabulary_name": "stale-reader-name",
                            "values": [{"code": "OLD", "label": "Old", "maps_to": "m"}],
                        },
                        "reader_only_sys": {
                            "vocabulary_name": "ReaderOnly",
                            "values": [{"code": "X", "label": "X-only", "maps_to": "m"}],
                        },
                    },
                },
            },
        }

        result = build_vocabulary(raws=raws, crosswalks_dir=crosswalks)
        sm = result["vocabularies"]["demo"]["system_mappings"]

        # Crosswalk overrides reader on the shared target system.
        assert sm["openspp"]["vocabulary_name"] == "ISO 5218: Gender"
        # Reader-only target system is preserved.
        assert "reader_only_sys" in sm, (
            f"reader-only target system was dropped by overlay; "
            f"got keys: {sorted(sm.keys())}"
        )
        assert sm["reader_only_sys"]["vocabulary_name"] == "ReaderOnly"


# ---------------------------------------------------------------------------
# Strict TODO option (a): the build refuses to ship TODO standards
# ---------------------------------------------------------------------------


class TestTodoStrict:
    def test_todo_in_standard_raises(self, tmp_path):
        d = tmp_path / "cw"
        d.mkdir()
        _write(d, "broken--sys.yaml", {
            "id": "broken--sys",
            "source_value_set": {"id": "broken", "kind": "vocabulary", "source_id": "publicschema"},
            "target_value_set": {"id": "Broken", "source_id": "sys"},
            "pairs": [
                {"source_value": "a", "target_value": "A",
                 "quality": "exact", "target_label": "A"},
            ],
            "standard": {
                "source_id": "sys", "uri": "https://example.org/",
                "custodian": "TODO",  # <-- the forbidden marker
                "license": "X", "license_uri": "https://x",
                "version": "1", "attribution_text": "x",
                "redistribution": "x", "retrieved_at": "2026-01-01",
                "source_sha256": "a" * 64,
            },
        })
        with pytest.raises(StandardTodoError) as excinfo:
            load_crosswalks(d, strict=True)
        assert "broken--sys" in str(excinfo.value)
        assert "custodian" in str(excinfo.value)


# ---------------------------------------------------------------------------
# artifact_kind: none — documented "no canonical artifact" exception
#
# Some upstream standards (multi-repo assemblies, multi-country surveys,
# GitBook/wiki specs, country-configured enums) have no single fetchable
# artifact that a SHA-256 can represent. For those, the crosswalk file
# sets ``artifact_kind: none`` and provides a non-empty
# ``artifact_notes:`` explaining why. The schema then waives the
# ``source_sha256`` requirement for that file.
#
# This is distinct from a literal ``TODO`` value, which still signals
# "incomplete work" and is rejected by both the JSON schema (via
# conditional required-ness) and the strict loader.
# ---------------------------------------------------------------------------


def _crosswalk_doc(standard: dict) -> dict:
    return {
        "id": "demo--sys",
        "source_value_set": {
            "id": "demo", "kind": "vocabulary", "source_id": "publicschema",
        },
        "target_value_set": {"id": "Demo", "source_id": "sys"},
        "pairs": [
            {"source_value": "a", "target_value": "A",
             "quality": "exact", "target_label": "A"},
        ],
        "standard": standard,
    }


def _standard_without_sha(sysid: str, **overrides) -> dict:
    base = _ok_standard(sysid)
    del base["source_sha256"]
    base.update(overrides)
    return base


class TestArtifactKindContract:
    """The JSON schema is the single source of truth for the
    ``standard.artifact_kind`` enum and its required-field implications.
    """

    def test_artifact_kind_none_accepts_without_source_sha256(self, crosswalk_schema):
        doc = _crosswalk_doc(_standard_without_sha(
            "sys", artifact_kind="none",
            artifact_notes="multi-repo assembly; no single canonical artifact",
        ))
        _validator(crosswalk_schema).validate(doc)

    def test_artifact_kind_none_requires_artifact_notes(self, crosswalk_schema):
        doc = _crosswalk_doc(_standard_without_sha(
            "sys", artifact_kind="none",
        ))
        with pytest.raises(jsonschema.ValidationError) as exc:
            _validator(crosswalk_schema).validate(doc)
        assert "artifact_notes" in str(exc.value)

    def test_artifact_kind_none_rejects_empty_artifact_notes(self, crosswalk_schema):
        doc = _crosswalk_doc(_standard_without_sha(
            "sys", artifact_kind="none", artifact_notes="",
        ))
        with pytest.raises(jsonschema.ValidationError):
            _validator(crosswalk_schema).validate(doc)

    def test_legacy_form_still_requires_source_sha256(self, crosswalk_schema):
        # No artifact_kind set, no source_sha256 → schema must reject.
        doc = _crosswalk_doc(_standard_without_sha("sys"))
        with pytest.raises(jsonschema.ValidationError) as exc:
            _validator(crosswalk_schema).validate(doc)
        assert "source_sha256" in str(exc.value)

    def test_artifact_kind_single_file_requires_source_sha256(self, crosswalk_schema):
        doc = _crosswalk_doc(_standard_without_sha(
            "sys", artifact_kind="single_file",
        ))
        with pytest.raises(jsonschema.ValidationError) as exc:
            _validator(crosswalk_schema).validate(doc)
        assert "source_sha256" in str(exc.value)

    def test_artifact_kind_manifest_requires_source_sha256(self, crosswalk_schema):
        doc = _crosswalk_doc(_standard_without_sha(
            "sys", artifact_kind="manifest",
        ))
        with pytest.raises(jsonschema.ValidationError) as exc:
            _validator(crosswalk_schema).validate(doc)
        assert "source_sha256" in str(exc.value)

    def test_artifact_kind_unknown_value_rejected(self, crosswalk_schema):
        doc = _crosswalk_doc({**_ok_standard("sys"), "artifact_kind": "bogus"})
        with pytest.raises(jsonschema.ValidationError):
            _validator(crosswalk_schema).validate(doc)

    def test_existing_form_with_source_sha256_still_accepted(self, crosswalk_schema):
        # Pre-existing 62 files don't carry artifact_kind; they must continue
        # to validate as-is so the conversion is non-breaking.
        doc = _crosswalk_doc(_ok_standard("sys"))
        _validator(crosswalk_schema).validate(doc)

    def test_loader_accepts_artifact_kind_none_in_strict_mode(self, tmp_path):
        # The strict-loader gate rejects literal TODO. ``artifact_kind:
        # none`` + ``artifact_notes:`` carries no TODOs and must pass.
        d = tmp_path / "cw"
        d.mkdir()
        _write(d, "ok--sys.yaml", _crosswalk_doc(_standard_without_sha(
            "sys", artifact_kind="none",
            artifact_notes="multi-repo assembly; no single canonical artifact",
        )))
        # Should not raise:
        load_crosswalks(d, strict=True)

    def test_loader_still_rejects_todo_in_strict_mode_with_artifact_kind(self, tmp_path):
        # If a file declares artifact_kind: none but leaves some other field
        # as literal TODO, the strict gate must still catch it.
        d = tmp_path / "cw"
        d.mkdir()
        std = _standard_without_sha(
            "sys", artifact_kind="none", artifact_notes="reason",
        )
        std["custodian"] = "TODO"
        _write(d, "broken--sys.yaml", _crosswalk_doc(std))
        with pytest.raises(StandardTodoError):
            load_crosswalks(d, strict=True)


# ---------------------------------------------------------------------------
# #3: load_crosswalks warns (stderr) on malformed files instead of silently
# skipping them.
# ---------------------------------------------------------------------------


class TestMalformedFileWarning:
    def test_non_dict_yaml_warns_and_is_absent(self, tmp_path, capsys):
        d = tmp_path / "cw"
        d.mkdir()
        (d / "bad.yaml").write_text("- this is a list not a dict\n", encoding="utf-8")
        index = load_crosswalks(d)
        captured = capsys.readouterr()
        assert "bad.yaml" in captured.err
        assert SourceKey("vocabulary", "bad") not in index
        # The malformed file contributed nothing to the index.
        assert index == {}

    def test_missing_required_fields_warns_and_is_absent(self, tmp_path, capsys):
        d = tmp_path / "cw"
        d.mkdir()
        # A dict but missing source_value_set.kind / id / target_value_set.source_id.
        (d / "incomplete.yaml").write_text(
            "id: incomplete\nsource_value_set: {}\ntarget_value_set: {}\n",
            encoding="utf-8",
        )
        index = load_crosswalks(d)
        captured = capsys.readouterr()
        assert "incomplete.yaml" in captured.err
        assert index == {}

    def test_valid_file_still_loads_alongside_malformed(self, tmp_path, capsys):
        d = tmp_path / "cw"
        d.mkdir()
        (d / "bad.yaml").write_text("42\n", encoding="utf-8")
        _write(d, "good--sys.yaml", _crosswalk_doc(_ok_standard("sys")))
        index = load_crosswalks(d)
        captured = capsys.readouterr()
        assert "bad.yaml" in captured.err
        assert SourceKey("vocabulary", "demo") in index


# ---------------------------------------------------------------------------
# #4: duplicate (value_set, target_system) crosswalks warn and keep first.
# ---------------------------------------------------------------------------


class TestDuplicateCrosswalkWarning:
    def test_duplicate_pair_warns_and_keeps_first(self, tmp_path, capsys):
        d = tmp_path / "cw"
        d.mkdir()
        # "aa_first" sorts before "zz_second" alphabetically, so aa_first wins.
        _write(d, "aa_first--sys.yaml", {
            "id": "aa_first--sys",
            "source_value_set": {"id": "demo", "kind": "vocabulary", "source_id": "publicschema"},
            "target_value_set": {"id": "First Vocab", "source_id": "sys"},
            "pairs": [{"source_value": "a", "target_value": "A", "quality": "exact", "target_label": "A"}],
            "standard": _ok_standard("sys"),
        })
        _write(d, "zz_second--sys.yaml", {
            "id": "zz_second--sys",
            "source_value_set": {"id": "demo", "kind": "vocabulary", "source_id": "publicschema"},
            "target_value_set": {"id": "Second Vocab", "source_id": "sys"},
            "pairs": [{"source_value": "a", "target_value": "B", "quality": "exact", "target_label": "B"}],
            "standard": _ok_standard("sys"),
        })
        index = load_crosswalks(d)
        captured = capsys.readouterr()
        # A duplicate warning must be emitted.
        assert "duplicate" in captured.err.lower() or "aa_first--sys.yaml" in captured.err
        # The first-loaded (alphabetically earliest) wins.
        sm = synthesize_system_mappings(index, "vocabulary", "demo")
        assert sm is not None
        assert sm["sys"]["vocabulary_name"] == "First Vocab"


# ---------------------------------------------------------------------------
# #9: source_value_set with wrong kind value fails JSON Schema validation.
# ---------------------------------------------------------------------------


class TestSourceValueSetSchema:
    def test_wrong_kind_value_rejected(self, crosswalk_schema):
        doc = _crosswalk_doc(_ok_standard("sys"))
        # Replace valid kind with an invalid enum value.
        doc["source_value_set"]["kind"] = "vocab"
        with pytest.raises(jsonschema.ValidationError):
            _validator(crosswalk_schema).validate(doc)

    def test_missing_id_rejected(self, crosswalk_schema):
        doc = _crosswalk_doc(_ok_standard("sys"))
        del doc["source_value_set"]["id"]
        with pytest.raises(jsonschema.ValidationError):
            _validator(crosswalk_schema).validate(doc)

    def test_missing_source_id_rejected(self, crosswalk_schema):
        doc = _crosswalk_doc(_ok_standard("sys"))
        del doc["source_value_set"]["source_id"]
        with pytest.raises(jsonschema.ValidationError):
            _validator(crosswalk_schema).validate(doc)

    def test_valid_vocabulary_kind_accepted(self, crosswalk_schema):
        doc = _crosswalk_doc(_ok_standard("sys"))
        assert doc["source_value_set"]["kind"] == "vocabulary"
        _validator(crosswalk_schema).validate(doc)

    def test_valid_property_kind_accepted(self, crosswalk_schema):
        doc = _crosswalk_doc(_ok_standard("sys"))
        doc["source_value_set"]["kind"] = "property"
        _validator(crosswalk_schema).validate(doc)


# ---------------------------------------------------------------------------
# #14: _check_no_todo detects TODOs nested inside dicts/lists, not just
# top-level standard keys.
# ---------------------------------------------------------------------------


class TestCheckNoTodoRecursive:
    def test_top_level_todo_still_caught(self):
        doc = _crosswalk_doc(_ok_standard("sys"))
        doc["standard"]["custodian"] = "TODO"
        with pytest.raises(StandardTodoError):
            _check_no_todo(doc, "test.yaml")

    def test_nested_dict_todo_caught(self):
        doc = _crosswalk_doc(_ok_standard("sys"))
        # Bury a TODO inside a nested dict under standard.
        doc["standard"]["meta"] = {"sha256": "TODO"}
        with pytest.raises(StandardTodoError):
            _check_no_todo(doc, "test.yaml")

    def test_todo_in_list_element_caught(self):
        doc = _crosswalk_doc(_ok_standard("sys"))
        doc["standard"]["artifacts"] = [{"sha256": "TODO"}]
        with pytest.raises(StandardTodoError):
            _check_no_todo(doc, "test.yaml")

    def test_todo_in_deeply_nested_list_caught(self):
        doc = _crosswalk_doc(_ok_standard("sys"))
        doc["standard"]["nested"] = [{"level2": [{"value": "TODO"}]}]
        with pytest.raises(StandardTodoError):
            _check_no_todo(doc, "test.yaml")

    def test_clean_doc_passes(self):
        doc = _crosswalk_doc(_ok_standard("sys"))
        # Should not raise.
        _check_no_todo(doc, "test.yaml")


# ---------------------------------------------------------------------------
# #15: artifact_kind: none with source_sha256 present must be rejected.
# ---------------------------------------------------------------------------


class TestArtifactKindNoneForbidsSha256:
    def test_none_with_sha256_rejected(self, crosswalk_schema):
        std = _standard_without_sha("sys")
        std["artifact_kind"] = "none"
        std["artifact_notes"] = "multi-repo assembly"
        std["source_sha256"] = "a" * 64  # must be forbidden when artifact_kind: none
        doc = _crosswalk_doc(std)
        with pytest.raises(jsonschema.ValidationError):
            _validator(crosswalk_schema).validate(doc)

    def test_none_without_sha256_still_accepted(self, crosswalk_schema):
        std = _standard_without_sha("sys")
        std["artifact_kind"] = "none"
        std["artifact_notes"] = "multi-repo assembly"
        doc = _crosswalk_doc(std)
        # Should not raise.
        _validator(crosswalk_schema).validate(doc)


# ---------------------------------------------------------------------------
# #16: retrieved_at format — schema enforces date-only strings.
# ---------------------------------------------------------------------------


class TestRetrievedAtFormat:
    def test_date_only_accepted(self, crosswalk_schema):
        doc = _crosswalk_doc(_ok_standard("sys"))
        assert doc["standard"]["retrieved_at"] == "2026-01-01"
        _validator(crosswalk_schema).validate(doc)

    def test_iso_datetime_rejected(self, crosswalk_schema):
        doc = _crosswalk_doc(_ok_standard("sys"))
        doc["standard"]["retrieved_at"] = "2026-01-01T00:00:00Z"
        with pytest.raises(jsonschema.ValidationError):
            _validator(crosswalk_schema).validate(doc)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _ok_standard(sysid: str) -> dict:
    return {
        "source_id": sysid, "uri": "https://example.org/",
        "custodian": "X", "license": "X", "license_uri": "https://x",
        "version": "1", "attribution_text": "x",
        "redistribution": "x", "retrieved_at": "2026-01-01",
        "source_sha256": "a" * 64,
    }
