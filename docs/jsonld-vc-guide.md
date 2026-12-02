# JSON-LD & Verifiable Credentials Guide

This guide covers how to use PublicSchema with JSON-LD contexts and SD-JWT Verifiable Credentials. This is one of several ways to use PublicSchema. See [Use Cases](/docs/use-cases/) for a broader overview of integration patterns, many of which do not require JSON-LD or VCs.

## What this path uses

This integration path builds on the following PublicSchema artifacts:

- **JSON-LD context**: maps property names to stable URIs with type information
- **JSON Schemas**: per-concept and per-credential validation schemas
- **Credential types**: SD-JWT VC schemas for IdentityCredential, EnrollmentCredential, PaymentCredential

For the full list of available artifacts, see [Available artifacts](#available-artifacts) below.

## Quick start

### 1. Reference the context

Add the PublicSchema context to your JSON-LD documents:

```json
{
  "@context": "https://publicschema.org/ctx/draft.jsonld",
  "type": "Person",
  "given_name": "Amina",
  "family_name": "Diallo",
  "date_of_birth": "1988-03-15"
}
```

This makes your data machine-readable. Any system that understands the PublicSchema context can process it.

### 2. Validate your data

Choose the generated schema for the record type and enable JSON Schema format checks.

```python
import json
from jsonschema import Draft202012Validator, FormatChecker

with open("Person.schema.json", encoding="utf-8") as file:
    schema = json.load(file)

data = {"type": "Person", "given_name": "Amina", "date_of_birth": "1988-03-15"}
Draft202012Validator(schema, format_checker=FormatChecker()).validate(data)
```

Download [Person.schema.json](/Person.schema.json) for this example. The [manifest](/manifest.json) lists paths for other types. Install any referenced schemas in your local validator registry. The JSON Schema checks fields, code values and absolute IRI syntax, including Unicode in record IDs and links. SHACL validates the RDF graph. For a class constraint on a link, include the related node with its RDF type in the supplied graph. Use a typed focus node and the shapes selected by your profile.

### 3. Use canonical vocabulary codes

When your system stores enrollment status, payment status, gender, etc., map your internal codes to PublicSchema's canonical codes:

| Your system | PublicSchema | Vocabulary |
|---|---|---|
| `ACTV` | `active` | enrollment-status |
| `M` | `male` | gender-type |
| `BANK` | `bank_transfer` | delivery-channel |

The `vocabulary.json` file contains the full list of vocabularies with all codes, definitions, and system mappings.

### 4. Issue Verifiable Credentials

The example shows the JSON claims used by the draft `EnrollmentCredential` profile. The claim schema checks structure and allowed fields. A compatible SD-JWT VC issuer signs and delivers the credential. The issuer and verifier handle signature, issuer trust, holder binding and disclosures. The manifest identifies the current `vct` and schema and lists the retained legacy contracts. Choose the contract that matches the received `vct` exactly. See the [manifest](/manifest.json).

```json
{
  "iss": "did:web:your-system.example.gov",
  "sub": "did:web:your-system.example.gov:persons:4421",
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
    "_sd": ["...hash(given_name)...", "...hash(family_name)..."],
    "enrollment": {
      "type": "Enrollment",
      "enrollment_status": "active",
      "is_enrolled": true,
      "enrollment_date": "2025-01-15",
      "_sd": ["...hash(program_ref)..."]
    }
  }
}
```

### 5. Implement selective disclosure

Agree on the fields the verifier needs and the rules for disclosure. Test the disclosed claim set as well as the issuer payload. See the [Selective Disclosure guide](/docs/selective-disclosure/).

## System mapping

The vocabulary download includes versioned value crosswalks. An automatic `maps_to` requires a reviewed exact match for the stated source version and explicit permission in the external-to-PublicSchema direction. Other rows retain their candidates, caveats and gaps. A common standard alone cannot establish compatible code formats or equivalent coverage. See the [mapping guide](/handbook/map-existing-systems/).

## Available artifacts

| Artifact | URL | Description |
|---|---|---|
| JSON-LD Context | [`/ctx/draft.jsonld`](/ctx/draft.jsonld) | Map property names to URIs |
| Full Vocabulary (JSON-LD) | [`/v/draft/publicschema.jsonld`](/v/draft/publicschema.jsonld) | Complete vocabulary as a single JSON-LD @graph |
| Full Vocabulary (Turtle) | [`/v/draft/publicschema.ttl`](/v/draft/publicschema.ttl) | Complete vocabulary as RDF/Turtle |
| SHACL Shapes | [`/v/draft/publicschema.shacl.ttl`](/v/draft/publicschema.shacl.ttl) | Validation shapes for all concepts |
| Vocabulary JSON | [`/vocabulary.json`](/vocabulary.json) | Full vocabulary with all concepts, properties, vocabularies |
| Concept Schemas | `/{Concept}.schema.json` | JSON Schema per concept, with a domain path where applicable |
| Credential schemas | `/schemas/credentials/{version}/{Type}.schema.json` | Draft JSON claim contracts. The manifest lists the current and legacy identifiers and downloads. |
| LinkML source | [`/linkml-source.zip`](/linkml-source.zip) | Relative import closure for the draft source model |

## schema.org interoperability

The JSON-LD context accepts selected camelCase aliases for overlapping properties.

- `given_name` and `givenName` both resolve to `https://publicschema.org/given_name`
- `date_of_birth` and `birthDate` both resolve to `https://publicschema.org/date_of_birth`
- `start_date` and `startDate` both resolve to `https://publicschema.org/start_date`

Use one spelling per field in each JSON record.

## `@vocab` fallback behavior

The PublicSchema context declares `"@vocab": "https://publicschema.org/"`. This means any JSON key that is not explicitly defined in the context will silently expand to `https://publicschema.org/{key}`. For example, a typo like `"givn_name"` would expand to `https://publicschema.org/givn_name` instead of raising an error.

JSON-LD processors will not flag this. To catch typos and undeclared properties, validate your data against the JSON Schema for the concept you are using. The JSON Schema only allows declared properties, so `"givn_name"` would fail validation.

## schema.org `alternateName` mapping

Use `preferred_name` when the source identifies the name the person wishes to be called. Schema.org `alternateName` includes other aliases, such as a former name or abbreviation. Verify its intended meaning before mapping the field. For a 0.3.0 document, preserve its original expansion by using the [archived context](/ctx/0.3.0.jsonld).

## Extending PublicSchema

See the [Extension Mechanism](/docs/extension-mechanism/) for how to add custom properties, vocabulary values, and concepts using your own namespace alongside PublicSchema terms.

## Next steps

- For a lighter approach that does not require JSON-LD, see the [Vocabulary Adoption Guide](/docs/vocabulary-adoption-guide/).
- To map fields between existing systems, see the [Interoperability & Mapping Guide](/docs/interoperability-guide/).
- To design a new system for compatibility, see the [Data Model Design Guide](/docs/data-model-guide/).
- For concrete scenarios showing how PublicSchema is used, see [Use Cases](/docs/use-cases/).
