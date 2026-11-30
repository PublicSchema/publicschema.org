"""Creates versioned release snapshots from build output.

Copies the contents of dist/ into releases/{version}/ and maintains
a releases/versions.json index. Refuses to overwrite an existing
version (safety check).
"""

import hashlib
import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import yaml

from build.linkml_package import read_linkml_source_files


def _check_linkml_build(directory: Path, schema_dir: Path, version: str) -> None:
    vocabulary = directory / "vocabulary.json"
    if not vocabulary.is_file():
        raise ValueError("Missing vocabulary.json in the LinkML build")
    found = json.loads(vocabulary.read_bytes()).get("meta", {}).get("version")
    if found != version:
        raise ValueError(f"vocabulary.json version {found!r} differs from LinkML source {version!r}")
    manifest = directory / "manifest.json"
    if manifest.is_file():
        metadata = json.loads(manifest.read_bytes())
        found = metadata.get("version")
        if found != version:
            raise ValueError(f"manifest.json version {found!r} differs from LinkML source {version!r}")
        if metadata.get("artifacts", {}).get("linkml_source") and not (directory / "linkml-source.zip").is_file():
            raise ValueError("manifest.json advertises a missing linkml-source.zip")
    bundle = directory / "linkml-source.zip"
    if bundle.is_file():
        expected = read_linkml_source_files(schema_dir)
        with ZipFile(bundle) as archive:
            if sorted(archive.namelist()) != sorted(expected):
                raise ValueError("linkml-source.zip members differ from the selected LinkML source")
            for name, data in expected.items():
                if archive.read(name) != data:
                    raise ValueError(f"linkml-source.zip {name} differs from the selected LinkML source")


def _write_checksums(directory: Path) -> None:
    output = directory / "SHA256SUMS"
    if output.exists():
        raise ValueError("The build already contains the reserved snapshot file SHA256SUMS")
    entries = []
    for path in sorted(directory.rglob("*")):
        if path.is_file():
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            entries.append(f"{digest}  {path.relative_to(directory).as_posix()}\n")
    output.write_text("".join(entries), encoding="utf-8")


def create_release(schema_dir: Path, dist_dir: Path, releases_dir: Path) -> Path:
    """Stage a checksummed local snapshot and add its version to the local release index."""
    meta_path = schema_dir / "publicschema.yaml"
    linkml_source = meta_path.is_file()
    if linkml_source:
        from build.linkml_reader import load_linkml_metadata

        meta = load_linkml_metadata(schema_dir)
        if not yaml.safe_load(meta_path.read_bytes()).get("version"):
            raise ValueError("publicschema.yaml must declare a release version")
    else:
        meta_path = schema_dir / "_meta.yaml"
        meta = yaml.safe_load(meta_path.read_text())
    version = meta.get("version")
    if not isinstance(version, str) or not version or version in {".", ".."} or Path(version).name != version:
        raise ValueError(f"Invalid release version {version!r} in {meta_path}")
    if not dist_dir.is_dir() or not any(dist_dir.iterdir()):
        raise FileNotFoundError(
            f"dist directory {dist_dir} does not exist or is empty. Run the build first."
        )
    if releases_dir.resolve().is_relative_to(dist_dir.resolve()):
        raise ValueError("The releases directory must be outside the build output directory")

    releases_dir.mkdir(parents=True, exist_ok=True)
    release_path = releases_dir / version
    index_path = releases_dir / "versions.json"
    # Serialize index updates when two local builds stage different versions.
    # An OS advisory lock is released automatically if the staging process exits.
    with (releases_dir / ".snapshot.lock").open("a+b") as lock:
        if sys.platform == "win32":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
        if release_path.exists():
            raise ValueError(f"Release {version} already exists at {release_path}")
        index = json.loads(index_path.read_bytes()) if index_path.is_file() else {"releases": []}
        if any(entry["version"] == version for entry in index["releases"]):
            raise ValueError(f"Release {version} already exists in {index_path}")
        index["releases"].append({
            "version": version,
            "date": datetime.now(UTC).strftime("%Y-%m-%d"),
            "maturity": meta.get("maturity", "draft"),
        })
        with TemporaryDirectory(dir=releases_dir) as temp:
            staged = Path(temp) / "snapshot"
            shutil.copytree(dist_dir, staged)
            if linkml_source:
                _check_linkml_build(staged, schema_dir, version)
            _write_checksums(staged)
            next_index = Path(temp) / "versions.json"
            next_index.write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            staged.rename(release_path)
            try:
                next_index.replace(index_path)
            except OSError:
                release_path.rename(staged)
                raise
    return release_path


def main():
    """CLI entry point for release creation."""
    schema_dir = Path("schema")
    dist_dir = Path("dist")
    releases_dir = Path("releases")

    if len(sys.argv) > 1:
        schema_dir = Path(sys.argv[1])
    if len(sys.argv) > 2:
        dist_dir = Path(sys.argv[2])
    if len(sys.argv) > 3:
        releases_dir = Path(sys.argv[3])

    release_path = create_release(schema_dir, dist_dir, releases_dir)
    print(f"Release created at {release_path}")


if __name__ == "__main__":
    main()
