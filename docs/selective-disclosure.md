# Selective Disclosure Design for PublicSchema Credentials

## Overview

PublicSchema credentials are designed for use with SD-JWT VC (Selective Disclosure JWT Verifiable Credentials), enabling holders to reveal only the claims needed for a specific interaction.

## Data Classification Approach

Whether data identifies or reveals something about a person depends on the record, its links and its use. A status, date, issuer or program reference may expose sensitive circumstances even when names are hidden. Aggregation alone does not establish anonymity.

The published JSON schemas define allowed visible claims. They do not set a universal disclosure policy or determine lawful collection, processing or access. Issuer and verifier policy must agree on purpose, minimum data, freshness, retention and any holder-binding requirement. A wallet choice does not establish consent or another legal basis.

Property-level `sensitivity` annotations are design signals, not authorization controls. See [Schema Design: Sensitivity annotations](/docs/schema-design/#9-sensitivity-annotations).

## Vocabulary values in credentials

Not every vocabulary value is appropriate for every credential.

**Time-bounded facts.** Eligibility, enrollment and payment states can change. Issuers and verifiers need an agreed effective time, freshness, expiry and status-check policy. A signature does not make an old state current.

**Pin draft definitions.** These claim profiles are draft. Pin the schema and vocabulary versions, review their meaning and test the exchange. Candidate or normative vocabulary maturity alone is not institutional approval for production use.

**Identifier type alone is insufficient.** `identifier_type: national_id_number` does not establish assignment, issuer or validity. Preserve the scheme and, where needed, the qualified assignment facts. Do not infer identity assurance from a bare identifier.

## Credential Structure for SD-JWT VC

Only `IdentityCredential`, `EnrollmentCredential` and `PaymentCredential` have published draft claim schemas, selected explicitly in `schema/credentials.yaml`. A credential is not a full Person or case-record export. Visible fields outside the selected profile are rejected.

The current contracts use versioned `vct` values. Select the exact received type in the [artifact manifest](/manifest.json). Its `legacy` entries identify the previous contracts for validating earlier credentials. Use the current version for new issuance. The PublicSchema record schemas referenced by each claim contract are bundled with it.

Every schema requires `vct`, `iss`, `iat` and `credentialSubject`. The issuer identifier must have absolute-URI syntax. The verifier determines who controls it and whether to trust that issuer. An optional `type` must match the subject or nested record type.

The envelope accepts optional `aud` as a string or an array of strings, `jti`, `vct#integrity`, and a Token Status List reference under `status.status_list`. The reference contains a non-negative `idx` and an absolute `uri`. An `_sd` array at the envelope, subject or nested record may be empty. Its entries are non-empty strings. Apply the claim allowlists to the visible claims after the verifier processes disclosures. [JWT claims](https://www.rfc-editor.org/rfc/rfc7519.html#section-4.1), [SD-JWT disclosure digests](https://www.rfc-editor.org/rfc/rfc9901.html#section-4.2.4.1), [SD-JWT VC claims](https://datatracker.ietf.org/doc/html/draft-ietf-oauth-sd-jwt-vc-28#section-2.2.2.3), [Token Status List reference](https://datatracker.ietf.org/doc/html/draft-ietf-oauth-status-list-21#section-6.2).

The required visible fields below are schema requirements, not a complete privacy policy. Optional claims may be omitted or disclosed under an agreed policy. A field being optional does not make every way of hiding it interoperable.

### IdentityCredential

Allowed Person claims:

- `given_name`, `family_name`, `name`
- `date_of_birth`
- `identifiers`

At least one of these claim keys must be present. The schema does not establish that it is sufficient identity evidence. `gender`, `sex`, nationality, marital status, education and phone details are outside this credential profile.

**Use case:** a holder may disclose a date of birth for an age check without disclosing a name. The date still reveals more than an over-18 result. A derived age-threshold claim would need its own agreed profile and is not supplied by this schema.

### EnrollmentCredential

Allowed Person claims are `given_name`, `family_name` and `name`. The nested `enrollment` object is required.

Required visible enrollment claim:

- `enrollment_status`

Optional enrollment claims:

- `enrollment_date`
- `program_ref`
- `is_enrolled`

`start_date`, `beneficiary` and Person `date_of_birth` are outside this credential profile. The schema does not enforce agreement between `is_enrolled` and the status, determine eligibility or compute current participation. The exchange must define the indicator and its as-of time.

**Use case:** a clinic may request proof of active enrollment while the holder withholds the optional program reference and name. The issuer, credential type or other visible metadata can still reveal the program or its context. This is not a guarantee of anonymous service access.

### PaymentCredential

Allowed Person claims are `given_name`, `family_name` and `name`. The nested `payment_event` object is required.

Required visible payment claims:

- `payment_status`
- `payment_date`

Optional payment claims:

- `payment_amount`, `payment_currency`
- `delivery_channel`
- `identifiers`

`entitlement_ref`, `enrollment_ref` and `failure_reason` are outside this credential profile. A transaction reference can be included as an identifier value with its scheme in `identifiers`, not as an undeclared claim.

**Use case:** a holder may present a payment date, status, amount and transaction identifier without a name. This is the issuer's payment assertion. It does not by itself establish beneficiary credit, settlement or finality. A dispute explanation needs a separately agreed exchange instead of adding `failure_reason` to this profile.

### VoucherCredential

Illustration only. This section proposes a possible design, not a published credential type or schema. Required and disclosable fields need a separately agreed profile, issuer policy and verifier tests.

Illustrative visible fields (not enforced by a published schema):

- `type` (Voucher)
- `voucher_status`
- `serial_number`
- `expiry_date`

Illustrative disclosure candidates:

- `entitlement_ref`
- `issued_to`
- `redeemable_by`
- `amount`, `currency`
- `voucher_format`
- `items` (each delivery item can be disclosed independently)
- `issue_date`
- `redemption_date`, `redeemed_by`, `redemption_agent`

**Use case**: Voucher redemption at a vendor. The holder presents the voucher credential. The vendor needs to confirm the voucher is valid (status), identify it (serial number), and check it has not expired (expiry date). The holder can selectively disclose the face value or commodity basket (items) while keeping their identity hidden. Post-redemption fields (redemption_date, redeemed_by) support audit without requiring re-presentation of identity claims.

### EntitlementCredential

Illustration only. This section proposes a possible design, not a published credential type or schema. Required and disclosable fields need a separately agreed profile, issuer policy and verifier tests.

Illustrative visible fields (not enforced by a published schema):

- `type` (Entitlement)
- `entitlement_status`
- `coverage_period_start`, `coverage_period_end`

Illustrative disclosure candidates:

- `enrollment_ref`
- `schedule_ref`
- `benefit_modality`
- `benefit_description`
- `amount`, `currency`
- `document_expiry_date`
- Person identity claims (via enrollment chain)

**Use case**: Proof of benefit entitlement. A beneficiary needs to demonstrate they are entitled to a benefit for a specific period (e.g., to access a complementary service). The holder discloses entitlement_status (approved) and coverage period, keeping program details and identity hidden. A future profile must distinguish entitlement coverage from credential expiry, for example the envelope `exp`, and choose its own rotation rules.

### ProfileCredential (SocioEconomicProfile, FunctioningProfile, plus humanitarian subtypes such as AnthropometricProfile)

Illustration only. This section proposes a possible design, not a published credential type or schema. Required and disclosable fields need a separately agreed profile, issuer policy and verifier tests.

SocioEconomicProfile and FunctioningProfile remain native PublicSchema concepts. AnthropometricProfile belongs to a separately governed sibling schema, not the current native catalogue. The DisabilityIdentifierCredential name in the example below is also illustrative, not another published credential type.

A Profile record can be used as a credential in two patterns, and adopters choose based on use case.

**Pattern A: Profile-as-subject.** The credential subject is the Profile itself. The Person (via `subject` reference) is one claim among the administrative context. Suitable when a holder wants to present evidence of a specific administration (a WG-SS interview with an enumerator, an anthropometric screening), with the item-level answers as disclosable claims.

**Pattern B: Profile-as-evidence.** The credential subject is the Person. The Profile is included as evidence backing a separately scored claim on the Person (e.g., "this person meets the WG cutoff 3 disability identifier"), produced by a ScoringEvent that references the Profile in `inputs`. Suitable when the verifier only needs the derived band and can treat the raw responses as restricted.

Illustrative visible fields (not enforced by a published schema):

- `type` (Profile subtype)
- `instrument_used` (identity and version of the instrument)
- `observation_date`

Illustrative disclosure candidates:

- `subject` (Person identity)
- `performed_by`, `respondent`, `respondent_relationship`
- `administration_mode`
- All item-level properties (each WG/CFM item, each anthropometric measurement, each socio-economic item disclosed independently)
- Derived fields (z-scores, status bands)

**Use case**: A case worker requests a WG-SS administration as part of a disability-informed service decision. With Pattern A, the holder discloses the instrument used, date, and the relevant item answers (for example, only the seeing and hearing items) while keeping the other functioning items hidden. With Pattern B, the holder presents a DisabilityIdentifierCredential whose subject is the Person and whose `evidence` points to a FunctioningProfile held by the issuer. The verifier sees the derived identifier, not the items.

Because Profile subtypes carry potentially sensitive data (health, nutrition, poverty), every item-level claim should default to selectively disclosable. Verifiers should request the minimum set of items needed and should not assume a positive response on any item implies a classification without the corresponding ScoringEvent.

## SD-JWT VC Payload Structure

The following EnrollmentCredential claim sketch keeps the schema-required status visible and hides only optional selected claims. Timestamps, digest strings and key coordinates are synthetic placeholders. This is not a signed JWT, a valid set of Disclosures or a cryptographically verifiable presentation.

```json
{
  "iss": "did:web:registry.example.gov.sn",
  "sub": "did:web:registry.example.gov.sn:persons:4421",
  "iat": 1706745600,
  "nbf": 1706745600,
  "exp": 1738435200,
  "vct": "https://publicschema.org/schemas/credentials/0.4.0/EnrollmentCredential",
  "_sd_alg": "sha-256",
  "cnf": {
    "jwk": { "kty": "EC", "crv": "P-256", "x": "...", "y": "..." }
  },

  "credentialSubject": {
    "type": "Person",
    "_sd": [
      "...hash(given_name)...",
      "...hash(family_name)...",
      "...hash(name)..."
    ],
    "enrollment": {
      "type": "Enrollment",
      "enrollment_status": "active",
      "is_enrolled": true,
      "enrollment_date": "2025-01-15",
      "_sd": [
        "...hash(program_ref)..."
      ]
    }
  }
}
```

The published schemas validate the visible JSON claim shape, not a signed token or W3C VCDM envelope. A syntactically valid `iss` is not a trusted issuer. `cnf` is only checked as an object, and its presence alone proves no possession of a holder key. `_sd_alg` and `_sd` strings do not prove that the correct algorithm, digest or disclosure was used.

Use a compatible implementation to verify the issuer signature and disclosed digests, reconstruct the presented claims and apply the accepted claim profile. If holder binding is required, verify that proof as well. See [RFC 9901, verification](https://www.rfc-editor.org/rfc/rfc9901.html#section-7). Apply the deployment's issuer-trust, freshness, audience and nonce policies where applicable. These schemas do not perform those checks or inspect claims that remain undisclosed.

## Traditional Data Handling Guidance

Data handling follows the purpose and deployment context, not a universal property classification.

- Program statuses, dates and issuer metadata can reveal personal or sensitive information through their links.
- Identity and case records need access controls, protected storage and defined retention according to the exchange's policy.
- Health, poverty and vulnerability information require a justified purpose and a minimum field set. A digest or omitted name does not remove linkage or correlation risk.
- Whether consent is appropriate, which other legal basis applies and whether a privacy impact assessment is needed are decisions for the responsible institution under its applicable rules. PublicSchema neither makes nor enforces those decisions.

### Consent Receipt VC

A `ConsentRecord` with `consent_record_type = receipt` could inform a future wallet-held receipt. This is an illustration, not a shipped `ConsentReceiptCredential` or an implemented converter. A signed receipt could preserve what an issuer recorded about a notice and agreement. It would not by itself prove current consent, legal validity or permission for another use.

**Illustrative visible fields (not enforced by a published schema):**

- `data_subject` (a subject reference whose form a future profile must define)
- `controllers` (the organisations responsible for the processing)
- `purposes` (the DPV purpose URIs that were agreed)
- `legal_basis` (the legal basis code, e.g., `consent`, `public_interest`)
- `signed_date` (the date the data subject indicated agreement)
- `status` (the current status of the consent, e.g., `given`, `withdrawn`)

**Illustrative disclosure candidates:**

- `evidence_ref` (the holder may not wish to expose where evidence artefacts are stored)
- `witnessed_by` (the identities of witnesses, the holder may choose not to disclose)
- Individual values within `personal_data_categories` (each DPV URI may be disclosed independently, the holder might disclose health-data categories to a health provider without exposing financial-data categories)
- `recipients` (specific recipient organisation identities, disclosure per recipient is possible)
- `expiry_date` and `effective_date` (validity dates are disclosable independently)
- `notice_ref` and `notice_version` (reference to the notice, a holder might disclose these to a verifier who needs to inspect the full notice)
- `special_category_basis` (only relevant when special-category data is involved)
- `jurisdiction`

**Implementation note.** The field lists are design candidates. A future profile must agree on the subject, mandatory claims, disclosure granularity, status and withdrawal handling, and its `vct`. No published ConsentReceiptCredential claim schema or automatic lossless conversion from ConsentRecord is provided. A registry receipt and a wallet-held credential are different delivery choices.

## Implementation Guidance

1. **Issuers** select and pin one of the three published profiles, verify their full source claims and test the visible payload. Adding a full Person record or case history violates these allowlists. Hiding fields behind `_sd` does not validate their names or values.
2. **Holders** inspect issuer claims and use a wallet that constructs and displays the actual disclosures. The interface should distinguish required visible metadata from optional disclosures and show correlation risks.
3. **Verifiers** verify the signed credential and disclosures, reconstruct claims, validate the agreed profile, and enforce their trust, purpose, freshness and holder-binding policy. Request only the data justified for that interaction.
4. **Maintainers** use the explicit claim selections in `schema/credentials.yaml` and the generated schemas as the structural contract. `vocabulary.json` sensitivity metadata and the illustrations in this guide are not executable wallet or privacy policies.
