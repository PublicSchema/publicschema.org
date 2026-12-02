# Native identity and enrollment migration

These changes apply to the 0.4.0 draft. Preserve the context and vocabulary release
used to interpret previously issued data. The [archived 0.3.0 context](/ctx/0.3.0.jsonld)
is available for replay. Follow the [versioning guidance](/docs/versioning-and-maturity/)
when an original document names the mutable draft URL.

Older aggregate RDF exports linked scoped terms to root-level aliases with
`skos:exactMatch`. Query native terms by their declared IRIs, such as
`https://publicschema.org/sp/Enrollment`. Review queries and cached entailments
that relied on the old links before switching to the current vocabulary.

## Names and exact-day dates

`preferred_name` keeps its predicate. Schema.org `alternateName` is no longer an
input alias or an exact mapping for it: an alternate name may be historical,
unwanted or simply different. Use `preferred_name` only when the source explicitly
identifies preferred usage. A legacy document that used `alternateName` under the
old PublicSchema context needs the original context to retain its old graph. For a
migration, expand against that context, inspect the source's intended name usage,
then emit the appropriate predicate. Do not silently relabel every alternate name
as preferred. The remaining close mapping is descriptive correspondence.

`date_of_birth` and `date_of_death` retain their IRIs, `xsd:date` value kind and full
calendar-day input. Existing `birthDate` and `deathDate` compact aliases still mean
those exact-day predicates. Existing exact-day data needs no rename or datatype
change.

Use the additive `date_of_birth_known` or `date_of_death_known` when only a year or
year and month is known. Following ADR-026's lexical convention, these fields carry
`1980`, `1980-09` or `1980-09-20` as strings. Unknown parts are omitted. Use one field
for the fact, not both exact-day and known-precision fields. No day is invented, and
reduced precision alone does not mean estimation. The base lexical pattern checks
parts and bounds, while a profile must check calendar validity such as 29 February.

SEMIC Core Person permits reduced precision. Its mappings from the exact-day slots
are now close, with the narrower range documented. A transform chooses the upstream
date datatype appropriate to the recorded precision. A source containing a partial
date cannot be round-tripped through the exact-day slot alone. A programme deciding
age eligibility when the known interval straddles a threshold needs its own policy.

## Applicant and identifier qualification

`EligibilityDecision.applicant` ranges over `Party`, which includes Person, Group
and Organization. This is the party assessed by the decision, not necessarily its
submitter. Existing Person references remain valid. Household references now have
the correct semantic range. A programme profile still decides which parties it can
assess and must retain the assessed household instead of substituting its head or
proxy. The added range does not make organizations eligible for every programme.

`Identifier` and `identifiers` remain valid bare value-and-scheme claims. Their ADMS
and DCI mappings are close, rather than exact. They do not establish issuer,
assignment or validity. Where these facts matter, preserve `IdentifierAssignment`
with `subject_uri`, `assigned_identifier`, `identifier_issuer` and its stated period.
Optional `recorded_at` and `evidence_assertions` retain recording and source context.
Do not fabricate them when converting an unqualified identifier. On reissue, retain
the original assignment and its expiry, and add the replacement assignment.

## Enrollment identity and status history

`Enrollment` now describes enduring programme participation. Its IRI remains
`https://publicschema.org/sp/Enrollment`, its existing fields remain available and
`identifiers` is explicitly retained. Existing records using the prior model's
declared fields and value kinds remain structurally representable without adding
history. The complete-history requirement belongs to the named example profile.
**The `Enrollment rdfs:subClassOf Event` inference is removed.**
Consumers that discovered enrollments through generic Event queries must query
Enrollment directly. Do not interpret all old enrollment records as occurrences
merely because their previous superclass did so. If a source recorded only the
administrative act, retain its source meaning and model the participation separately.

`EnrollmentStatusAssertion` is a new statement class with its own identity, linked
through `enrollment_status_history`. It names the enrollment through `enrollment_ref`
and carries `enrollment_status`, `effective_at`, `recorded_at` and `authority`.
An assertion states a status from a time. It does not purport to represent the act
that caused it. Optional evidence must be about the same assertion in a named
profile. Do not manufacture earlier transitions from a current snapshot.

The native vocabulary does not choose a universal correction or state-machine
policy. The synthetic profile selects the latest effective assertion not after
`as_of`, using only assertions recorded by `known_at`. For assertions with the same
effective instant, the latest recording wins as a correction. A tie is rejected,
and all originals remain available to earlier recording-time views. This policy
requires a complete history from its configured authority and does not resolve
competing authorities or a correction that moves an effective instant.

`enrollment_status` and `is_enrolled` on Enrollment remain optional summaries.
An exchange supplying them declares its as-of time and derivation. The synthetic
profile derives `is_enrolled` as true only for `active`. Other programmes may treat
suspension differently and need their own named rule. Exit and subsequent
re-enrollment retain distinct participation identities in this example. Existing
booleans are not silently reinterpreted under this policy.

## Conformance boundary

The catalogue still permits partial descriptions. `Event` supplies classification
and identifiers, not a generic timeline query contract. Collection conditions,
minimum personal data, identifier assurance, proof association, household roles,
registration subject types and status precedence belong to named exchange profiles.
The [synthetic profile](../examples/social-protection-exchange/README.md) supplies
positive and negative local tests for the subset it claims. It supplies no legal,
privacy, identity-proofing or national programme conformance decision.
