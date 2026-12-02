from pathlib import Path

from linkml_runtime.utils.schemaview import SchemaView

ROOT = Path(__file__).resolve().parents[1]


def test_application_and_decision_subject_sensitivity_is_context_specific():
    view = SchemaView(str(ROOT / "schema/publicschema.yaml"))
    global_subject = view.get_slot("subject_uri")
    assert "sensitivity" not in global_subject.annotations

    subject_usages = {}
    for class_name in view.all_classes(imports=True):
        induced = {slot.name: slot for slot in view.class_induced_slots(class_name)}
        if subject := induced.get("subject_uri"):
            sensitivity = (
                subject.annotations["sensitivity"].value
                if "sensitivity" in subject.annotations
                else None
            )
            subject_usages[class_name] = (sensitivity, subject.name, subject.slot_uri)

    sensitive_contexts = {
        name for name, (sensitivity, _, _) in subject_usages.items() if sensitivity == "sensitive"
    }
    assert sensitive_contexts == {"ServiceApplication", "AdministrativeDecision"}
    assert all(
        sensitivity is None
        for name, (sensitivity, _, _) in subject_usages.items()
        if name not in sensitive_contexts
    )
    assert {(name, slot_uri) for _, name, slot_uri in subject_usages.values()} == {
        ("subject_uri", "publicschema:subject_uri")
    }
