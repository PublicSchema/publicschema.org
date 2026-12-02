"""Bundle and publish JSON Schema contracts for current and historical credential types."""

import json
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlsplit

CREDENTIAL_DIRECTORY = Path("schemas/credentials")


def bundle_claim_schema(schema: dict, record_schemas: dict[str, dict]) -> dict:
    """Embed the referenced PublicSchema records under document-specific schema IDs."""
    root = deepcopy(schema)
    vct = root["properties"]["vct"]["const"]
    embedded: dict[str, dict] = {}
    pending = [root]

    def rewrite(value):
        if isinstance(value, dict):
            reference = value.get("$ref")
            if reference in record_schemas:
                if reference not in embedded:
                    resource = deepcopy(record_schemas[reference])
                    path = urlsplit(reference).path.lstrip("/")
                    resource["$id"] = f"{vct}/resources/{path}"
                    embedded[reference] = resource
                    pending.append(resource)
                value["$ref"] = embedded[reference]["$id"]
            for child in value.values():
                rewrite(child)
        elif isinstance(value, list):
            for child in value:
                rewrite(child)

    while pending:
        rewrite(pending.pop())
    if embedded:
        root.setdefault("$defs", {}).update(embedded)
    return root


def write_credential_schemas(
    schemas: dict, archived: Path | None, directory: Path, base_uri: str
) -> dict:
    """Write the current schema and its retained predecessors, indexed by credential name."""
    entries = {}
    written: set[Path] = set()
    prefix = f"{base_uri}{CREDENTIAL_DIRECTORY.as_posix()}/"

    def write(schema):
        vct = schema["properties"]["vct"]["const"]
        identifier = schema["$id"]
        if identifier != f"{vct}.schema.json" or not identifier.startswith(prefix):
            raise ValueError(f"Invalid credential schema ID {identifier!r}")
        path = CREDENTIAL_DIRECTORY / identifier.removeprefix(prefix)
        if not path.is_relative_to(CREDENTIAL_DIRECTORY) or ".." in path.parts:
            raise ValueError(f"Invalid credential schema path {path}")
        if path in written:
            raise ValueError(f"Duplicate credential schema path {path}")
        written.add(path)
        output = directory / path
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return {"schema": f"/{path.as_posix()}", "vct": vct}

    for identifier, schema in schemas.items():
        entry = write(schema)
        legacy = []
        if archived is not None:
            for path in sorted(archived.glob(f"*/{identifier}.schema.json")):
                previous = json.loads(path.read_text(encoding="utf-8"))
                if previous["$id"].startswith(prefix):
                    legacy.append({"version": path.parent.name, **write(previous)})
        if legacy:
            entry["legacy"] = legacy
        entries[identifier] = entry
    return entries
