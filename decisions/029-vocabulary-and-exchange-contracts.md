# ADR 029. Separate vocabulary, mappings and exchange validation

**Status** Proposed for the 0.4.0 draft

## Context

The 0.3.0 build published OWL object properties for slots whose wire, JSON-LD and SHACL values were strings. It included external modeling surrogates in the public ontology. The historic draft context expanded every `alternateName` to `preferred_name`, even when the name was a former name or another alias. Value crosswalks could publish a usable-looking target for a lossy or reverse-only mapping. Together, these behaviors made structurally similar records look semantically equivalent. SKOS `exactMatch` is transitive, so asserting equivalence on both sides of a shared target carries consequences beyond a single pair. [SKOS mapping properties](https://www.w3.org/TR/skos-reference/#mapping).

## Decision

- Use LinkML as the authored reference model. Publish a native RDF vocabulary with explicit class and property IRIs, internal hierarchy and the property kinds that agree with the compact RDF representation. Publish controlled concepts with SKOS identifiers, scheme membership and declared hierarchy. In records, a controlled code is a literal string interpreted by its slot and profile. Preserve existing record IRIs and literal wire codes. [RDF 1.1 Concepts](https://www.w3.org/TR/rdf11-concepts/).
- Include external comparisons as qualified catalogue data and informational `rdfs:seeAlso` links in the native graph. Keep external partial schemas in the LinkML import closure for adapters. Automatic translations require an exact match, a row-level review tied to the specified source version and an explicit import direction. Retain the evidence and gaps for other comparisons. [RDFS `seeAlso`](https://www.w3.org/TR/rdf-schema/#ch_seealso).
- Treat the reference JSON Schema and SHACL outputs as validation artifacts. JSON validation selects an individual record schema and checks its fields and reference syntax. Graph validation operates on typed focus nodes and may require linked typed nodes to be present. Run profile rules separately for decisions about time, disclosure, authority and evidence. A profile can reuse terms, add local fields, choose required data and check agreed graph boundaries. [SHACL targets and validation](https://www.w3.org/TR/shacl/#targets), [W3C Profiles Vocabulary Working Group Note](https://www.w3.org/TR/dx-prof/).
- Scope credential claim schemas to explicitly selected fields. Give incompatible revisions distinct `vct` values and preserve earlier claim schemas with their PublicSchema dependencies. Choose the visible and selectively disclosable fields in each issuance profile. Apply SD-JWT VC protocol processing, holder and issuer checks, disclosure verification and trust policy in the issuer or verifier implementation. [SD-JWT VC draft guidance on credential types](https://www.ietf.org/archive/id/draft-ietf-oauth-sd-jwt-vc-28.html#section-2.2.2.1).
- Ship the relative LinkML import closure and preserve the 0.3.0 JSON-LD context bytes. Record the exact source version and hashes when staging releases. Identify evolving outputs by `draft`. [LinkML schema imports](https://linkml.io/linkml/schemas/imports.html).

DCAT-AP+ provides a precedent for layered constraints around reused vocabularies. ChemDCAT-AP illustrates why extensions need an explicit selection of validation resources. Including every independently authored closed shape for the same target class can force an instance to satisfy unintended constraints. Each profile needs positive and negative fixtures and a stated boundary. [DCAT-AP+ source](https://github.com/nfdi-de/dcat-ap-plus/tree/c86c566d8d30d8b64c5b3d015c2d5083a76594a3), [ChemDCAT-AP source](https://github.com/nfdi-de/chem-dcat-ap/tree/c809441709fe054533f8bfd67b4a63dad08fc612).

## Alternatives considered

- Generate a direct OWL projection of every LinkML source. This would preserve more LinkML metadata and external nodes. The same export would need the property kind, code representation and axis of each alignment reconciled before consumers could use its entailments.
- Represent every controlled code as a resource IRI in RDF instances. This would support direct joins to code-list concepts. It would also require changes to the existing wire format or an explicit, tested transformation and a migration for stored RDF graphs.
- Discontinue public RDF and ship only LinkML and JSON Schema. This would simplify the toolchain. It would remove stable RDF term definitions and graph validation useful for prototype exchanges.

## Compatibility and adoption

Use the [versioning guidance](../docs/versioning-and-maturity.md) to replay legacy context expansions. Replace inbound `alternateName` only after deciding whether it gives a preferred name. Refresh graphs that cached the old ontology and index mappings by the source version and direction. Where JSON validation stops at an absolute IRI, supply the related node in the graph before testing an SHACL class constraint. See [the changelog](../CHANGELOG.md) for record and credential migration details.

The two synthetic workflows exercise public-service decisions and social-protection enrollment. They provide tests for exchange design. Before promoting a profile, ask two independent operators to reproduce an exchange, identify why the retained local terms are needed, agree on its minimum disclosure and reproduce a correction from the referenced evidence. Seek specialist review of any entailment, legal-status classification or crosswalk on which a production decision would depend.
