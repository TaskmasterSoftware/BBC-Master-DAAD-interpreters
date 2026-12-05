"""Export an allowlisted source-only snapshot, never workspace Git history."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROOT_FILES = (
    "README.md", "LICENSE", "pyproject.toml", "uv.lock", "package.json", "package-lock.json",
)
DIRECTORIES = {
    "src/master128": ({".s", ".inc", ".cfg", ".bas", ".py"}, {"Makefile", "README.md"}),
    "tools": ({".py", ".mjs", ".patch"}, {"README.md"}),
    "tests": ({".py"}, set()),
    "docs": ({".md"}, set()),
}


def public_ignore() -> str:
    lines = [
        "# Source-only publication; generated/private inputs stay untracked.",
        "/*", "!/.gitignore",
        *(f"!/{name}" for name in ROOT_FILES),
        "!/src/", "/src/*", "!/src/master128/",
    ]
    for directory, (suffixes, names) in DIRECTORIES.items():
        if directory != "src/master128":
            lines.append(f"!/{directory}/")
        lines.append(f"/{directory}/*")
        lines.extend(f"!/{directory}/*{suffix}" for suffix in sorted(suffixes))
        lines.extend(f"!/{directory}/{name}" for name in sorted(names))
    lines.extend((
        "# Editor backups/hidden files are not source inputs.",
        "**/.*", "!/.gitignore", "**/*~", "**/*.pyc", "**/__pycache__/",
    ))
    return "\n".join(lines) + "\n"


def source_files(root: Path) -> list[Path]:
    root = root.resolve()
    paths = [root / name for name in ROOT_FILES if (root / name).is_file()]
    for directory, (suffixes, names) in DIRECTORIES.items():
        folder = root / directory
        if not folder.is_dir():
            continue
        paths.extend(path for path in folder.iterdir()
                     if path.is_file() and not path.name.startswith(".")
                     and (path.suffix in suffixes or path.name in names))
    for path in paths:
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError(f"Refusing linked/out-of-tree source: {path}")
    return sorted(paths, key=lambda path: path.relative_to(root).as_posix())


def export_source(root: Path, destination: Path) -> dict:
    root, destination = root.resolve(), destination.resolve()
    if root == destination or root.is_relative_to(destination):
        raise ValueError("Destination cannot replace or contain the source tree")
    if destination.is_relative_to(root) and not destination.is_relative_to(
            root / "generated-artifacts"):
        raise ValueError("In-workspace exports must be under generated-artifacts")
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Use a new or empty export destination")

    contents = {path.relative_to(root).as_posix(): path.read_bytes()
                for path in source_files(root)}
    contents[".gitignore"] = public_ignore().encode()
    # Reject binary/mislabelled input before writing anything.
    for name, raw in contents.items():
        raw.decode("utf-8")
        if b"\0" in raw:
            raise ValueError(f"Refusing binary content in source file: {name}")

    files = []
    for name, raw in sorted(contents.items()):
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        files.append({
            "path": name, "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "git_blob_sha": hashlib.sha1(
                b"blob " + str(len(raw)).encode() + b"\0" + raw,
            ).hexdigest(),
        })
    return {"files": files, "total_bytes": sum(file["bytes"] for file in files)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "generated-artifacts/github-source-export")
    args = parser.parse_args()
    manifest = export_source(ROOT, args.output)
    path = args.output.resolve().with_name(args.output.name + "-manifest.json")
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Exported {len(manifest['files'])} files / {manifest['total_bytes']} bytes")
    print(f"Source: {args.output.resolve()}")
    print(f"Manifest: {path}")


if __name__ == "__main__":
    main()
