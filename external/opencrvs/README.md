# OpenCRVS external mapping

Vocabulary and concept mapping between PublicSchema v2 and [OpenCRVS](https://github.com/opencrvs/opencrvs-core) v2 event service.

## What's here

- `matching.yaml`: the curated mapping, with `concept_matches:`, `matches:` (vocabularies), and `no_match:`.
- `repo/`: shallow clone of `opencrvs-core` (gitignored at repo root). The v2 event-service types are in `packages/commons/src/events/`.
- `repo-farajaland/`: shallow clone of the Farajaland reference country config (gitignored). Farajaland is the canonical example of a v2 country configuration, used to illustrate how birth and death events are defined.

The authored value crosswalks are in `schema/value_crosswalks/`. Each crosswalk records its source, release, direction, match quality and caveats. The `matching.yaml` records integration notes, gaps and links to the core types or example country configuration.

## Mapping target: v2 event service

The integration targets the **v2 event service**. The two published value crosswalks reference [OpenCRVS v2.0.0 EventStatus](https://github.com/opencrvs/opencrvs-core/blob/d244255356082c3b54fd5f7455e9a8b8d7a71d50/packages/commons/src/events/EventMetadata.ts) and the [Farajaland v2.0.0 event configuration](https://github.com/opencrvs/opencrvs-farajaland/blob/61f45d7ca1c48975c8f5e8bfba6d1f597e910444/src/events/index.ts). Historical GraphQL mappings are available in Git history.

Rationale: OpenCRVS v2 is a near-total rewrite. The v1 `packages/gateway` GraphQL server proxied a FHIR-MongoDB backend and exposed typed domain fields (`BirthRegistration.child`, `DeathRegistration.deceased`, etc.). V2 replaces this with a generic event log built on PostgreSQL + Elasticsearch, with tRPC/OpenAPI at the API layer. V1 type definitions have been removed from the codebase; the `packages/client/src/tests/schema.graphql` anchor no longer exists.

## Architecture: v2 is envelope-only

The v2 event service defines:

- **`EventDocument`** (`packages/commons/src/events/EventDocument.ts`): the generic event envelope. Every registered event is an `EventDocument` with an `id`, `type` (a free string), `trackingId`, `createdAt`, `updatedAt`, and an ordered `actions` array.
- **`ActionDocument`** (`packages/commons/src/events/ActionDocument.ts`): a discriminated union of 18 action variants (CREATE, NOTIFY, DECLARE, REGISTER, REJECT, PRINT_CERTIFICATE, REQUEST_CORRECTION, APPROVE_CORRECTION, REJECT_CORRECTION, ARCHIVE, EDIT, ASSIGN, UNASSIGN, READ, DUPLICATE_DETECTED, MARK_AS_DUPLICATE, MARK_AS_NOT_DUPLICATE, CUSTOM). Each action carries a `declaration` field (a `Record<string, FieldValue>` keyed by country-specific strings) and an optional `annotation` field.
- **`EventStatus`** (`packages/commons/src/events/EventMetadata.ts`): a 5-value enum (CREATED, NOTIFIED, DECLARED, REGISTERED, ARCHIVED) derived from the action log.
- **`EventConfig`** (`packages/commons/src/events/EventConfig.ts`): the country-configurable event definition. Each country defines one `EventConfig` per event type (birth, death, marriage, etc.), specifying the `id` (the free-string type discriminator), `declaration` form fields, `actions`, and display configuration.

There are **no typed domain fields** at the v2 core level. Child name, cause of death, marriage parties, and similar data live in `EventConfig.declaration` as a `Record<string, FieldValue>` with country-specific key strings. This is why most field-level and event-type-specific mappings carry `country_config: true` in `matching.yaml`.

## Per-entry fields

| Field | Meaning |
|---|---|
| `surface` | `event_v2` (v2 core event service) or `country_config` (lives in per-country EventConfig) |
| `external_source` | Path relative to `source_repository` (event_v2 entries) or `country_config_reference.repository` (country_config entries) |
| `country_config: true` | The mapping depends on per-country EventConfig; not dictated by v2 core |
| `confidence` | `high`, `medium`, `low`, or `null` (country-configurable; cannot assess without a specific deployment) |

## Envelope-level mappings (surface: event_v2)

These concepts have clean mappings to v2 core types:

| PublicSchema concept/vocab | V2 type | Key file |
|---|---|---|
| `VitalEvent` | `EventDocument` | `packages/commons/src/events/EventDocument.ts` |
| `CivilStatusRecord` | `RegisterAction` (carries `registrationNumber`) | `packages/commons/src/events/ActionDocument.ts` |
| `Certificate` | `PrintCertificateAction` (carries `content.templateId`) | `packages/commons/src/events/ActionDocument.ts` |
| `crvs/registration-status` | `EventStatus` (5 values) | `packages/commons/src/events/EventMetadata.ts` |

`REGISTERED` maps to `registered`. A `CREATED` draft or a `NOTIFIED` event may precede declaration to the registrar. Check the event history and the local registration process for the other statuses.

## Country-configured mappings (surface: country_config)

These concepts have no fixed canonical type in v2 core; the Farajaland country config is cited as an example:

| PublicSchema concept/vocab | V2 pattern |
|---|---|
| `Birth`, `Death`, `Marriage` | Country-configured `EventDocument.type`. The pinned Farajaland v2.0.0 configuration enables `birth` and `death`. |
| `Person`, `Parent` | Declaration form fields in EventConfig; no dedicated type |
| `Location` | Location service (separate from events); UUID reference in EventDocument |
| `crvs/birth-type`, `crvs/birth-attendant`, etc. | SELECT fields in EventConfig.declaration; country-defined options |
| `crvs/civil-status-record-type` | `EventDocument.type` (free string) |

A sex or administrative-gender crosswalk requires the deployed field definition, code list and configuration version. For fee payments, use evidence from the payment system.

The following CRVS concepts have no OpenCRVS v2 or Farajaland equivalent and are in `no_match`: `FetalDeath`, `MarriageTermination`, `Adoption`, `Legitimation`, `CivilStatusAnnotation`, `FamilyRegister`.

## Refreshing the clones

From the v2 root:

```bash
git clone --depth 1 --branch develop https://github.com/opencrvs/opencrvs-core external/opencrvs/repo
git clone --depth 1 --branch develop https://github.com/opencrvs/opencrvs-farajaland external/opencrvs/repo-farajaland
```

## Cross-references with the schema

The LinkML schema links to OpenCRVS implementation files for integration reference. The generated system and vocabulary pages use `matching.yaml` and the authored crosswalks for mappings and provenance.
