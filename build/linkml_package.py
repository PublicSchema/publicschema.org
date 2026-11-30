"""Write an offline archive of the public composite and its local LinkML imports."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import yaml


def read_linkml_source_files(schema_dir: Path) -> dict[str, bytes]:
    """Collect source paths and original bytes, omitting runtime-supplied linkml:types."""
    root = schema_dir.resolve()
    pending = [root / "publicschema.yaml"]
    files = {}
    while pending:
        path = pending.pop()
        if not path.is_relative_to(root) or not path.resolve().is_relative_to(root):
            raise ValueError(f"LinkML import outside the source directory: {path}")
        name = path.relative_to(root).as_posix()
        if name in files:
            continue
        if not path.is_file():
            raise FileNotFoundError(f"LinkML import not found: {path}")
        data = path.read_bytes()
        files[name] = data
        schema = yaml.load(data, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        for imported in schema.get("imports", []):
            if imported == "linkml:types":
                continue
            if not isinstance(imported, str) or ":" in imported or Path(imported).is_absolute():
                raise ValueError(f"Expected a relative LinkML import in {name}, got {imported!r}")
            # LinkML resolves an extensionless import against its declaring file.
            pending.append(Path(os.path.normpath(path.parent / f"{imported}.yaml")))

    return files


def write_linkml_source_bundle(schema_dir: Path, output_path: Path) -> Path:
    """Write a deterministic importable archive, replacing the destination only on success."""
    files = read_linkml_source_files(schema_dir)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_path.parent) as temp:
        staged = Path(temp) / "linkml-source.zip"
        with ZipFile(staged, "w") as archive:
            for name, data in sorted(files.items()):
                # Fixed ZIP timestamp, host and permissions keep packaging independent
                # of checkout metadata. Every member is a regular, non-executable file.
                member = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                member.create_system = 3
                member.external_attr = 0o100644 << 16
                archive.writestr(member, data, compress_type=ZIP_DEFLATED, compresslevel=9)
        staged.replace(output_path)
    return output_path
