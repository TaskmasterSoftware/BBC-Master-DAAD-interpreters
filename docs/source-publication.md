# Source-only GitHub publication

The public source repository is:

https://github.com/TaskmasterSoftware/BBC-Master-DAAD-interpreters

It is a filtered source publication, **not a mirror of the development
workspace or its checkpoint history**. Do not push the workspace's existing
Git history into it: older history may contain assets excluded from the
current source tree.

## Included

- Root README, the preserved MIT license, Python/Node manifests and lockfiles.
- Assembly, includes, linker configuration, BASIC listings, the Makefile
  and budget checker under `src/master128/`.
- Python/JavaScript tools, the emulator patch source, and tool documentation.
- Python test source.
- Markdown documentation under `docs/`.
- A restrictive `.gitignore` generated for the public source tree.

## Excluded

All uploaded files and original-platform/game material; fonts, ROMs and
reference interpreter images; generated binaries/maps/labels/objects;
SSD/DSK images and ZIP packages; screenshots/other binary documentation
fixtures; caches, dependencies, editor backups, Replit configuration,
agent records and workspace history.

Exclusion does **not** delete these files from the development workspace.
It also does not make the complete private-reference test suite runnable
without its separately supplied inputs.

## Make a clean snapshot

```sh
python3 tools/export_github_source.py \
  --output generated-artifacts/github-source-export
```

Use a new/empty destination for every export. The command refuses a nonempty
destination rather than leaving stale files mixed into a purported clean tree.
The snapshot contains only allowlisted source/documentation files. A sibling
`github-source-export-manifest.json` records each file's SHA-256, Git blob SHA
and byte count; the manifest is build output and is not published as source.

Build and run the portable tests **inside the snapshot** before publication,
as described in [building](building.md). Its generated output remains ignored
and is not in the publication manifest.

## Update GitHub safely

Use the connected GitHub account to publish the manifest's exact files, or
copy the clean source snapshot into a separate clone of this repository and
review its changes before committing. Preserve remote work; do not force-push
or use the workspace checkpoint history.

The source import preserves the repository's existing README/license history,
but includes none of the workspace's earlier development history. This document
does not configure automatic background synchronization: future updates
must deliberately repeat the filtered export/review process.

If you intentionally add a new source directory or file type, update the
exporter's allowlist, its generated ignore rules and its tests together.
Do not broaden the export to whole workspace directories.
