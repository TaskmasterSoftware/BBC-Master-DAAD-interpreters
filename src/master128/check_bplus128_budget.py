#!/usr/bin/env python3
"""Validate B+ 128 banked-code, low-memory, and font allocations."""

from __future__ import annotations

import re
import sys
from pathlib import Path

CODE_START = 0x8000
CODE_SIZE = 0x4000
ENTRY_START = 0x0E00
ENTRY_END = 0x0E20
WORK_START = 0x0E20
WORK_END = 0x2100
LOW_START = 0x2100
LOW_END = 0x23FE
FONT_START = 0x2400
FONT_END = 0x2C00
WORKSPACE_SEGMENTS = {
    "FLAGS", "OBJECTS", "PARSER", "IOBUF", "PROCESS_STACK",
    "PROCESS_CONTINUATIONS", "RUNTIME_ARGS", "RAM_SNAPSHOT",
}


def parse_segments(map_text: str) -> dict[str, tuple[int, int]]:
    lines = map_text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == "Segment list:")
    except StopIteration as exc:
        raise ValueError("ld65 map is missing its segment list") from exc

    segments: dict[str, tuple[int, int]] = {}
    row = re.compile(
        r"^(\S+)\s+([0-9A-Fa-f]{6})\s+([0-9A-Fa-f]{6})\s+"
        r"([0-9A-Fa-f]{6})\s+[0-9A-Fa-f]{5}$"
    )
    for line in lines[start + 1 :]:
        match = row.match(line)
        if not match:
            if segments:
                break
            continue
        name, address, _end, size = match.groups()
        segments[name] = (int(address, 16), int(size, 16))
    if not segments:
        raise ValueError("ld65 map contains no segment rows")
    return segments


def validate_map(map_path: Path) -> dict[str, tuple[int, int]]:
    segments = parse_segments(map_path.read_text(encoding="utf-8"))
    required = {"CODE", "BPLUS_ENTRY", "LOWCODE", "TABLES", *WORKSPACE_SEGMENTS}
    missing = required - segments.keys()
    if missing:
        raise ValueError(f"missing linker segments: {', '.join(sorted(missing))}")

    for name, (address, size) in segments.items():
        if not size:
            continue
        end = address + size
        if name == "CODE":
            if address != CODE_START or end > CODE_START + CODE_SIZE:
                raise ValueError(
                    f"CODE at &{address:04X}..&{end - 1:04X} exceeds "
                    "the 16 KiB B+ sideways slot"
                )
        elif name == "BPLUS_ENTRY":
            if address < ENTRY_START or end > ENTRY_END:
                raise ValueError("B+ entry stubs overlap runtime workspace")
        elif name in ("LOWCODE", "TABLES"):
            if address < LOW_START or end > LOW_END:
                raise ValueError(
                    f"{name} at &{address:04X}..&{end - 1:04X} overlaps "
                    "the bank-argument or font area"
                )
        elif name in WORKSPACE_SEGMENTS:
            if address < WORK_START or end > WORK_END:
                raise ValueError(
                    f"{name} at &{address:04X}..&{end - 1:04X} "
                    "does not fit below the B+ display memory"
                )

    lowcode = segments["LOWCODE"]
    tables = segments["TABLES"]
    if lowcode[0] + lowcode[1] > tables[0]:
        raise ValueError("LOWCODE overlaps TABLES")
    if tables[0] + tables[1] > LOW_END:
        raise ValueError("LOWCODE and TABLES exceed the reserved low-memory area")

    stem = map_path.stem
    outputs = (
        (map_path.with_suffix(".bin"), segments["CODE"][1], "interpreter bank"),
        (map_path.with_name(f"{stem}_entry.bin"), segments["BPLUS_ENTRY"][1], "entry stubs"),
        (
            map_path.with_name(f"{stem}_lowram.bin"),
            segments["LOWCODE"][1] + segments["TABLES"][1],
            "low-memory routines",
        ),
    )
    for path, expected_size, label in outputs:
        if not path.is_file():
            raise ValueError(f"missing {label} image: {path}")
        if path.stat().st_size != expected_size:
            raise ValueError(
                f"{label} image is {path.stat().st_size} bytes; "
                f"link map requires {expected_size}"
            )
    return segments


def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {Path(sys.argv[0]).name} MAP", file=sys.stderr)
        return 2
    map_path = Path(sys.argv[1])
    segments = validate_map(map_path)
    code = segments["CODE"][1]
    workspace = sum(segments[name][1] for name in WORKSPACE_SEGMENTS)
    lowcode = segments["LOWCODE"][1]
    tables = segments["TABLES"][1]
    print(f"B+ 128 profile: {map_path}")
    print(f"  Interpreter bank  {code:5d} / {CODE_SIZE} bytes at &8000")
    print(f"  Low routines      {lowcode:5d} bytes at &{segments['LOWCODE'][0]:04X}")
    print(f"  Tables            {tables:5d} bytes at &{segments['TABLES'][0]:04X}")
    print(f"  Runtime workspace {workspace:5d} / {WORK_END - WORK_START} bytes")
    print(f"  Font reserve            2048 bytes at &{FONT_START:04X}-&{FONT_END - 1:04X}")
    print("  Screen             MODE 1 main RAM at &3000-&7FFF")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
