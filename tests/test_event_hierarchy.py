"""Occurrence classification excludes enduring enrollment participation.

A grievance filing is an Event. Enrollment identifies the continuing relation
whose state is described by dated EnrollmentStatusAssertion records.
"""
from __future__ import annotations

from tests.schema_reader import concept, subtypes_of


def test_enrollment_has_no_occurrence_supertype():
    assert concept("sp/Enrollment")["supertypes"] == []
    assert "sp/Enrollment" not in subtypes_of("Event")


def test_status_assertion_is_a_statement_not_a_change_event():
    assert concept("sp/EnrollmentStatusAssertion")["supertypes"] == []
    assert "sp/EnrollmentStatusAssertion" not in subtypes_of("Event")


def test_grievance_filing_remains_an_event():
    assert concept("sp/Grievance")["supertypes"] == ["Event"]
    assert "sp/Grievance" in subtypes_of("Event")
