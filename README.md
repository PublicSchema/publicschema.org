# PublicSchema

**[publicschema.org](https://publicschema.org)**

An open draft reference model for registry and public-service data exchange.

## What this is

PublicSchema documents terms for selected registry and public-service exchanges. Its examples cover registry records, identifiers, program enrollment and public-service decisions. Sector models and system crosswalks have their own maturity and evidence. To specify an exchange, agree on a profile that selects fields, code sets, validation rules and the authorities that can issue the data.

## What's in the vocabulary

- **Concepts and properties** describe entities, records, assertions and events with named terms and documented meanings.
- **Controlled vocabularies** define code sets and link to source standards where applicable. System comparisons document scope, gaps and reviewed translations.
- **Validation artifacts** include JSON Schemas for individual records, SHACL shapes for RDF graphs and draft claim schemas for three SD-JWT VC use cases.

The RDF vocabulary defines terms independently of record constraints. The JSON Schema and SHACL downloads implement the draft reference shapes. Use a named profile for your exchange and pin the artifact versions used to validate it. See [the publication decision](decisions/029-vocabulary-and-exchange-contracts.md) and [the extension guide](docs/extension-mechanism.md).

## Quick start

### Browse the vocabulary

Visit [publicschema.org](https://publicschema.org) to explore concepts, properties, and vocabularies.

After building, unpack `dist/linkml-source.zip` and import its root `publicschema.yaml` with LinkML. The archive is also served at `/linkml-source.zip` by the built site. See [Versioning and maturity](docs/versioning-and-maturity.md).

### Build locally

Requires Python 3.12+ ([uv](https://docs.astral.sh/uv/)), Node.js 22.12+ and [just](https://just.systems/).

```bash
just setup      # install Python and Node dependencies
just build      # generate exports and site data from authored LinkML
just dev        # start the dev server
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for full development setup and how to add or modify vocabulary entries.

## Project structure

```
schema/                 Authored reference model and supporting data
  publicschema.yaml     Composite LinkML schema and module imports
  core.yaml, ...        Modular LinkML classes, slots, and enums
  credentials.yaml      Credential descriptors
  external/             LinkML partial schemas for external systems
  value_crosswalks/     Authored mappings between value sets
  metric_catalog/       Metric catalog sources
build/                  Python validation and build tools
dist/                   Generated exports (do not edit)
site/                   Astro site, including generated data and public artifacts
tests/                  Python test suite
docs/                   Documentation (rendered on the site)
examples/               Example Verifiable Credentials
```

For source conventions and examples, see [Authoring PublicSchema in LinkML](docs/authoring-linkml.md). Edit the source files and regenerate outputs with `just build`.

## License

This project uses a dual license:

- **Reference model** (everything under `schema/`): [Creative Commons Attribution 4.0](LICENSE-VOCABULARY)
- **Code** (build tools, site, tests, configuration): [Apache License 2.0](LICENSE)

See [publicschema.org/terms/](https://publicschema.org/terms/) for full details.
