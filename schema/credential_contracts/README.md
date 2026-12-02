# Retained credential claim schemas

The `0.3.0` files preserve the claim schemas generated from the [0.3.0 PublicSchema source](https://github.com/PublicSchema/publicschema.org/tree/7352b360706c4002033e6db2919d9d3b6d13e7a8). They retain the original schema and credential type identifiers for validating earlier payloads. The build lists them under `legacy` in `/manifest.json` and serves them at the unversioned credential schema URLs.

The archive embeds the transitive PublicSchema record schemas from the same build as JSON Schema resources. Internal references were updated to address those resources. The old GeoJSON reference retains its external URI. A validator that encounters that reference needs the GeoJSON Geometry schema.

To retain a current contract before introducing an incompatible profile version, save its built schema under its version in this directory. Keep its schema ID, `vct` and embedded resources. Give the new profile its own `claim_profile_version` in `schema/credentials.yaml`.
