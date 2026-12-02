# Synthetic social-protection exchange

`SyntheticSocialProtectionExchangeV1` is one illustrative local exchange for a
household allowance. It is not a national profile or a decision engine. Its
`records.json` is synthetic. The fixed authority, permitted Person and Household
subjects, active-only enrollment indicator and field allowlist are example policy.
The native vocabulary permits other parties and partial descriptions.

Run the complete structural and local-rule tests from the repository root:

```bash
uv run --locked pytest tests/test_native_semantic_contract.py tests/test_social_protection_exchange.py
```

Run the local graph checks alone after structural validation:

```bash
uv run --locked python examples/social-protection-exchange/profile.py \
  examples/social-protection-exchange/records.json \
  --as-of 2026-06-01T12:00:00Z --known-at 2026-06-01T12:00:00Z
```

The tests exercise the real JSON Schemas, context-expanded RDF and generated SHACL.
They then apply the named profile's rules:

- A decision's assessed Person or Household agrees with the enrollment's beneficiary
  and programme. The proxy respondent remains a separate person.
- Persistent identity records contain only the fields this exchange needs. Contextual
  observations live in a dated FunctioningProfile with instrument and performer.
  Proxy and assisted administrations require respondent and relationship.
- Each participation has a complete, explicitly linked status history from the
  configured authority. Every status assertion has effective and recording times.
  Suspension, reinstatement, closure and a new participation retain their identities.
- An as-of view selects the latest effective assertion known at the recording cutoff.
  A later recording at the same effective instant corrects an earlier assertion.
  Equal precedence is an error. Historical assertions are never overwritten.
- Enrollment summaries must agree with that view. In this example `is_enrolled` is
  true only for `active`, and false for the other states. This is not a universal
  interpretation of suspension or waiting lists.
- Qualified identifier assignments retain subject, issuer, scheme, value, recording
  time and stated validity. The end day is inclusive. Expiry and reissue leave the
  earlier assignment intact. Missing issuer or dates are rejected rather than inferred.
- Embedded or locally referenced evidence must name its enclosing assertion and an
  organization available in the local graph. This reuses the permit profile's
  evidence-target check. A source citation is not evidence verification.

The profile resolves only the supplied local graph and fetches no remote records.
It does not authenticate authorities, verify source contents, calculate eligibility,
authorize disclosures or resolve conflicts between authorities. Source-version
pinning, purpose, legal basis, minimum data and programme rules need agreement with
real receivers. Group-specific membership roles and sector registration type rules
are outside this profile's claimed coverage. A Person can be identified by its local
URI without collecting a national identifier.

[Migration guidance](../../docs/native-model-migration.md) explains the retained
exact-day predicates, reduced-precision date fields and removed Enrollment to Event
inference. The catalogue's lexical date pattern does not establish calendar validity.

## Example input boundary

This named profile accepts a JSON array of separate, identified records. Use one
compact `@type` from the supported example types: `Person`, `Household`, `Program`,
`EligibilityDecision`, `Enrollment`, `EnrollmentStatusAssertion`,
`FunctioningProfile`, `IdentifierAssignment`, `Organization`, `PublicOrganization`,
`SoftwareAgent`, `Instrument`, `EvidenceAssertion` or `GroupMembership`.
Full type IRIs, type arrays and additional record kinds need a different profile or
an explicit conversion before validation.

Use an absolute HTTP(S) IRI for each record's `@id`. JSON-LD expansion preserves
that spelling, so the local index and RDF graph use the same identity. Use the
same IRI for local references. [JSON-LD 1.1 IRI expansion](https://www.w3.org/TR/json-ld11-api/#iri-expansion)

Use native field names and the same PublicSchema context used for the structural
checks. Records may omit `@context` or name
`https://publicschema.org/ctx/draft.jsonld` explicitly. Local context objects,
alias definitions and other JSON-LD document keywords are outside this example's
input boundary. The local validator does not fetch a context. A caller must supply
the matching generated context to its RDF processor.
Use `@type` as the sole type declaration. The context's `type` alias and qualified
predicate names are rejected so the structural RDF checks and local rules see the
same record type.

Entity links contain only a URI string, `{"@id": "..."}`, or
`{"@id": "...", "@type": "Person"}` with the target's matching compact type.
Do not include descriptive fields in a reference, even if that field would be
allowed on a separate record. The reference's object identity can otherwise merge
those statements onto the target during JSON-LD expansion. Put descriptions in
separate top-level records so every Person passes the minimum-field check. This
boundary also applies to optional links and nested links that have no additional
journey-specific rule.

Two anonymous inline structures remain available:

- `assigned_identifier` carries an Identifier's value, scheme ID, scheme name and
  identifier type, with optional `@type: Identifier`. It has no `@id`. The local
  assignment check still requires value and scheme ID.
- `evidence_assertions` may contain an anonymous EvidenceAssertion with
  `assertion_uri`, `evidence_source`, `evidence_role`, `assertion_authority` and
  `recorded_at`, with optional `@type: EvidenceAssertion`. Nested entity links,
  including its authority, still use identity-only references. Identified evidence
  is a separate top-level record linked by reference.

The validator rejects rich references instead of silently discarding their fields.
The native JSON Schemas and SHACL remain reusable and may accept those broader
representations. This is a local exchange rule, not a universal export or privacy
restriction. It does not replace structural validation, authorization or the
receiver's disclosure policy.
