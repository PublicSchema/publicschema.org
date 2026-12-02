# Versioning and maturity

To interpret an earlier record, a receiver needs the context that expanded its field names, the vocabulary that defined its codes and the profile used for validation. Record the source revision and retain those artifacts with the exchange. A term IRI alone identifies none of these versions.

## Per-element maturity

The catalogue reports maturity for concepts, properties and vocabularies. A release can contain all three levels.

![A snapshot can contain elements at different maturity levels](/images/versioning-axes.svg)

| Level | Change policy |
|---|---|
| Draft | Definitions and identifiers can change with notice. |
| Candidate | Implementers should receive advance notice before a breaking change and a migration path when an identifier is retired. |
| Normative | A change of meaning requires a new identifier. |

A property and the concept that uses it can have different maturity levels. For example, an exchange can keep the definition of its enrollment date while changing which fields an enrollment record requires. The published code lists report the vocabulary's maturity. An exchange that needs review or approval for individual codes must record that decision in its profile.

## Changes and compatibility

The source version is the `version` field of `schema/publicschema.yaml`. Patches cover corrections and translations. Minor versions can introduce terms and revise draft material. Breaking changes to candidate or normative terms require explicit migration guidance.

Adding a code preserves the identifiers of existing codes. A receiver using an earlier closed enumeration will reject records containing the new code. Agree which list version applies, whether a receiver may retain an unfamiliar code, and when producers may start sending it. Renaming, removing or reinterpreting a code requires an explicit migration. An aligned term from another scheme can have a different scope.

Candidate publication begins the project's URI persistence commitment. Check the term and migration record for the replacement, the date and any change of meaning. A replacement entry alone cannot establish equivalence. [Domain migration dispositions](domain-migration.md)

## Context versions

The draft context at `/ctx/draft.jsonld` is mutable. Archive the bytes used to interpret a historical document. The archived 0.3.0 context at `/ctx/0.3.0.jsonld` comes from a build of PublicSchema commit `7352b36`. Its SHA-256 digest is `231382b4daee6fbb1b48f7a3789a03eba2a213240e31429044db5e8a512b96ac`. Use the digest to check which bytes a historical deployment used. [Source commit](https://github.com/PublicSchema/publicschema.org/tree/7352b360706c4002033e6db2919d9d3b6d13e7a8).

In that context, `alternateName` expands to `https://publicschema.org/preferred_name`. When replaying an original document that referenced the draft URL, configure the JSON-LD document loader to return the archived context for that URL. This preserves the source document and its original interpretation. Check artifact availability on the deployment you use.

## Credential claim versions

Credential profiles declare their own `claim_profile_version` in `schema/credentials.yaml`. Each incompatible revision gets a new `vct` and JSON Schema ID. The [artifact manifest](/manifest.json) lists the current type and schema and any `legacy` versions for validating earlier payloads. Verifiers select the schema by the exact received `vct`. The earlier unversioned types retain their 0.3.0 claim schemas. Bundles include the PublicSchema record schemas referenced by each claim schema. External schema references keep their original URLs.

## Source and release snapshots

Unpack `linkml-source.zip` and open its root `publicschema.yaml` with LinkML. The archive retains the relative paths of the imported source modules, including external partial models used for authoring. The LinkML runtime supplies `linkml:types`. The public RDF vocabulary and record shapes have a narrower scope than the source composite.

After building, `uv run --locked python -m build.release schema dist releases` stages a local snapshot in `releases/<version>/`. Staging checks the build version and compares every file in the source archive with the selected LinkML source tree. If you built with `--linkml-dir`, pass that directory as the first argument to `build.release`. Staging writes a `SHA256SUMS` entry for each artifact. Run `shasum -a 256 -c SHA256SUMS` in the snapshot directory to verify its bytes. The local index is `releases/versions.json`. Publishing that snapshot at a retained public URL is a separate operator action.

## Licensing

The reference model in `schema/` is licensed under **CC-BY-4.0**. Build tooling and tests are licensed under **Apache-2.0**.
