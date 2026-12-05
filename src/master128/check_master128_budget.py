#!/usr/bin/env python3
"""Validate resident allocation limits and report linked segment sizes."""

from __future__ import annotations

import re
import sys
from pathlib import Path

RESIDENT_START = 0x0E00
MAIN_RAM_TOP = 0x8000
FONT_SIZE = 0x0800
FONT_START = MAIN_RAM_TOP - FONT_SIZE
GROWTH_RESERVE = 0x1000
LOADER_RESERVE = 0x0600
RESIDENT_LIMIT = (
    FONT_START - RESIDENT_START - GROWTH_RESERVE - LOADER_RESERVE
)
CODE_TABLE_LIMIT = 0x4000
MIN_PROCESS_STACK_BYTES = 88  # 11 eight-byte frames, including Process 0.
WORKSPACE_LIMITS = {
    "FLAGS": 256,
    "OBJECTS": 255,
    "PARSER": 0x0800,
    "IOBUF": 0x0C00,
    "PROCESS_STACK": 0x0400,
    "PROCESS_CONTINUATIONS": 0x0080,
    "RUNTIME_ARGS": 0x0100,
    "RAM_SNAPSHOT": 0x0200,
}
STATE_SEGMENTS = {"FLAGS", "OBJECTS", "PARSER", "RAM_SNAPSHOT"}
CODE_TABLE_SEGMENTS = {"CODE", "TABLES"}
WORKSPACE_SEGMENTS = set(WORKSPACE_LIMITS)


def parse_segments(map_text: str) -> dict[str, tuple[int, int]]:
    lines = map_text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == "Segment list:")
    except StopIteration as exc:
        raise ValueError("ld65 map is missing its segment list") from exc

    segments: dict[str, tuple[int, int]] = {}
    row = re.compile(r"^(\S+)\s+([0-9A-Fa-f]{6})\s+([0-9A-Fa-f]{6})\s+([0-9A-Fa-f]{6})\s+[0-9A-Fa-f]{5}$")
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


def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {Path(sys.argv[0]).name} MAP", file=sys.stderr)
        return 2

    map_path = Path(sys.argv[1])
    segments = parse_segments(map_path.read_text(encoding="utf-8"))
    missing = (CODE_TABLE_SEGMENTS | WORKSPACE_SEGMENTS) - segments.keys()
    if missing:
        raise SystemExit(f"missing expected linker segments: {', '.join(sorted(missing))}")

    code_tables = sum(segments[name][1] for name in CODE_TABLE_SEGMENTS)
    workspace = sum(segments[name][1] for name in WORKSPACE_SEGMENTS)
    allocated = code_tables + workspace
    state = sum(segments[name][1] for name in STATE_SEGMENTS)
    if state > 0x0800:
        raise SystemExit(f"DAAD and parser state use {state} bytes; limit is 2048")
    for name, limit in WORKSPACE_LIMITS.items():
        size = segments[name][1]
        if size > limit:
            raise SystemExit(f"{name} uses {size} bytes; its limit is {limit}")
    if segments["PROCESS_STACK"][1] < MIN_PROCESS_STACK_BYTES:
        raise SystemExit(
            f"PROCESS_STACK uses {segments['PROCESS_STACK'][1]} bytes; "
            f"the 10-call limit requires at least {MIN_PROCESS_STACK_BYTES}"
        )

    for name, (address, size) in segments.items():
        if not size:
            continue
        end = address + size
        if address < RESIDENT_START or end > RESIDENT_START + RESIDENT_LIMIT:
            raise SystemExit(
                f"{name} at &{address:04X}..&{end - 1:04X} exceeds "
                f"the resident allocation ending at &{RESIDENT_START + RESIDENT_LIMIT - 1:04X}"
            )

    if code_tables > CODE_TABLE_LIMIT:
        raise SystemExit(
            f"code and tables use {code_tables} bytes; limit is {CODE_TABLE_LIMIT}"
        )
    if allocated > RESIDENT_LIMIT:
        raise SystemExit(
            f"resident allocations use {allocated} bytes; limit is {RESIDENT_LIMIT}"
        )

    allocation_end = RESIDENT_START + RESIDENT_LIMIT
    growth_start = allocation_end
    growth_end = growth_start + GROWTH_RESERVE
    loader_reserve_end = growth_end + LOADER_RESERVE
    if loader_reserve_end != FONT_START:
        raise SystemExit("resident reserves do not end at the active-font slot")

    if "v3raster" in map_path.name:
        image_kind = "MODE 129 V3 raster image"
    elif "v3text" in map_path.name:
        image_kind = "MODE 129 V3 text-only image"
    else:
        image_kind = "MODE 129 renderer-enabled image"
    print(f"{image_kind}: {map_path}")
    for name in segments:
        address, size = segments[name]
        print(f"  {name:14s} {size:5d} bytes at &{address:04X}")
    print(f"  {'CODE + TABLES':14s} {code_tables:5d} / {CODE_TABLE_LIMIT} bytes")
    print(
        f"  {'CODE HEADROOM':14s} {CODE_TABLE_LIMIT - code_tables:5d} bytes"
    )
    print(f"  {'WORKSPACE':14s} {workspace:5d} bytes")
    print(f"  {'TOTAL':14s} {allocated:5d} / {RESIDENT_LIMIT} bytes")
    print(
        f"  {'GROWTH RESERVE':14s} {GROWTH_RESERVE:5d} bytes protected at "
        f"&{growth_start:04X}-&{growth_end - 1:04X}"
    )
    print(
        f"  {'LOADER RESERVE':14s} {LOADER_RESERVE:5d} bytes protected at "
        f"&{growth_end:04X}-&{FONT_START - 1:04X}"
    )
    print(
        f"  {'ACTIVE FONT':14s} {FONT_SIZE:5d} bytes reserved at "
        f"&{FONT_START:04X}-&{MAIN_RAM_TOP - 1:04X}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
