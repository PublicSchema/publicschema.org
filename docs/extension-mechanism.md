# Extending PublicSchema

## Define an exchange profile

Start from the data the receiver needs for a specific task. Reuse terms that carry the intended meaning. The profile chooses required fields, code sets, record boundaries and evidence rules. Publish its definition and validation artifacts together with positive and negative examples.

Download the [LinkML source archive](/linkml-source.zip), unpack it in `publicschema/` next to your schema and pin the archive digest. The following LinkML profile specializes `PublicService`, requires its existing `name` slot and adds a local `intake_route` field. The `class_uri` and `slot_uri` establish ownership of the local terms.

```yaml
id: https://services.example/profile/permit-catalogue
name: permit-catalogue
prefixes:
  local: https://services.example/terms/
default_prefix: local
imports:
  - publicschema/publicschema
classes:
  PermitCatalogueEntry:
    class_uri: local:PermitCatalogueEntry
    is_a: PublicService
    slots: [intake_route]
    slot_usage:
      name:
        required: true
slots:
  intake_route:
    slot_uri: local:intake_route
    range: string
    required: true
```

Use the profile's schema to validate JSON. If you also exchange RDF, publish a context that expands the local terms and a shapes graph targeting the agreed record classes. A context defines the IRI of `intake_route`. Its validation rule belongs in the profile. Combining independent closed SHACL shapes targeting the same node makes each shape's permitted property list apply. Validate with the selected profile shapes and include typed target nodes for linked values that the shapes constrain. [LinkML imports](https://linkml.io/linkml/schemas/imports.html), [SHACL closed shapes](https://www.w3.org/TR/shacl/#ClosedConstraintComponent).

Use a distinct name and IRI for each local declaration. Refine an inherited slot with `slot_usage` on the local class. Native LinkML generators can reject redefining an imported name. Use native LinkML tools to build your profile. The PublicSchema site build serves the reference catalogue.

## Keep local codes scoped

Code slots such as `enrollment_status` take strings from an agreed set. The string `myorg:waitlisted` is still a literal when placed in a code slot. Preserve an unmatched code in a dedicated local field using `CodedValue` with `code_value` and `code_scheme`, or publish a local code slot with a profile-defined binding. Emit the PublicSchema value when a reviewed directional crosswalk supports it.

## Scope credential extensions separately

The draft credential schemas allow selected claims. An extension that discloses more data needs its own credential profile, field allowlist and verifier agreement. The [claim and disclosure guide](/docs/selective-disclosure/) describes the current examples.
