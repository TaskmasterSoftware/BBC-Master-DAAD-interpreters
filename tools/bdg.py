#!/usr/bin/env python3
"""Reference reader, validator, and writer for pixel-native BBCG/.BDG v2."""

from __future__ import annotations

import argparse
import struct
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Sequence

MAGIC = b"BBCG"
MAJOR_VERSION = 2
MINOR_VERSION = 0
PROFILE_MODE_1 = 1
MAX_FILE_SIZE = 65_535
FONT_BITMAP_SIZE = 2_048
INHERIT_FONT = 0xFF

HEADER = struct.Struct("<4sBBBBHHHHBBBBHBB")
ENTRY = struct.Struct("<BBBBBBBBBBBBBBHHH")
FONT = struct.Struct("<BBBBBBHHH")

COMMAND_LENGTHS = {
    0x00: 1,  # END
    0x01: 3,  # MOVE_ABS
    0x02: 3,  # PLOT_ABS
    0x03: 3,  # MOVE_REL
    0x04: 3,  # LINE_REL
    0x05: 3,  # FILL_REL
    0x06: 4,  # SHADE_REL (flags packed in opcode)
    0x07: 3,  # BLOCK_TO
    0x08: 2,  # SET_INK
    0x09: 2,  # SET_PAPER
    0x0A: 4,  # TEXT
    0x0B: 4,  # CALL_SUBROUTINE
}


class BdgError(ValueError):
    """Raised when a bundle cannot be read or does not conform to v2."""


@dataclass(frozen=True)
class Font:
    font_id: int
    cell_width: int
    bitmap: bytes


@dataclass(frozen=True)
class Entry:
    entry_id: int
    kind: int
    stream: bytes
    font_id: int = INHERIT_FONT
    palette: tuple[int, int, int, int] = (0, 7, 3, 4)
    initial_ink: int = 1
    initial_paper: int = 0
    line: int = 0
    column: int = 0
    height: int = 32
    width: int = 40


@dataclass(frozen=True)
class Command:
    opcode: int
    args: tuple[int, ...]
    offset: int


@dataclass(frozen=True)
class Bundle:
    entries: tuple[Entry, ...]
    fonts: tuple[Font, ...]
    default_text_font_id: int
    file_size: int


@dataclass(frozen=True)
class SizeReport:
    graphics_bytes: int
    database_bytes: int
    available_banks: int
    saved_bytes: int = 0

    @property
    def total_bytes(self) -> int:
        return self.graphics_bytes + self.database_bytes

    @property
    def capacity(self) -> int:
        return min(MAX_FILE_SIZE, self.available_banks * 16_384)

    @property
    def required_banks(self) -> int:
        return (self.total_bytes + 16_383) // 16_384

    def __str__(self) -> str:
        remaining = self.capacity - self.total_bytes
        return (
            f"DB {self.database_bytes} + GR {self.graphics_bytes} = {self.total_bytes} bytes; "
            f"capacity {self.capacity}; "
            f"{'free' if remaining >= 0 else 'over'} {abs(remaining)} bytes; "
            f"{self.required_banks} banks required / {self.available_banks} available; "
            f"saved {self.saved_bytes} bytes"
        )

    def require_fit(self) -> None:
        if self.total_bytes > self.capacity:
            raise BdgError(
                f"assets do not fit: {self}. Fonts and artwork were not replaced; "
                "reduce assets explicitly or provide more free banks (maximum four)"
            )


def size_report(
    graphics_bytes: int, database_bytes: int = 0, *, available_banks: int = 4,
    saved_bytes: int = 0,
) -> SizeReport:
    """Report the existing loader's combined 16-bit and sideways-RAM limits."""
    _integer(graphics_bytes, "graphics size", 1, MAX_FILE_SIZE)
    _integer(database_bytes, "database size", 0, MAX_FILE_SIZE)
    _integer(available_banks, "available banks", 1, 4)
    return SizeReport(graphics_bytes, database_bytes, available_banks, saved_bytes)


def compact_bundle(data: bytes) -> bytes:
    """Factor identical, call-free picture sequences into v2 subroutines.

    Work only at command boundaries, after coordinate conversion. Each helper
    selects the exact original picture font and uses scale 0 / no mirroring.
    Existing subroutines are left alone, so their incoming transforms and call
    depths cannot change. No fonts, picture metadata, or glyph IDs are removed.
    """
    bundle = validate_bytes(data)
    free_ids = iter(sorted(set(range(256)) - {e.entry_id for e in bundle.entries}))
    commands_by_id = {
        e.entry_id: _decode_stream(e.entry_id, e.stream) for e in bundle.entries
    }
    counts: dict[int, int] = {}

    def expanded_count(entry_id: int) -> int:
        if entry_id not in counts:
            commands = commands_by_id[entry_id]
            counts[entry_id] = len(commands) + sum(
                expanded_count(c.args[0]) for c in commands if c.opcode == 0x0B
            )
        return counts[entry_id]

    command_counts = {e.entry_id: expanded_count(e.entry_id) for e in bundle.entries}
    # Keep candidate lengths bounded: this is lossless best-effort compaction,
    # not an exhaustive search for the smallest possible program.
    candidates: dict[tuple[int, tuple[bytes, ...]], list[tuple[int, int]]] = {}
    streams: dict[int, tuple[bytes, ...]] = {}
    for entry in bundle.entries:
        if entry.kind != 0:
            continue
        commands = commands_by_id[entry.entry_id]
        parts = tuple(
            entry.stream[c.offset:c.offset + COMMAND_LENGTHS[c.opcode]] for c in commands
        )
        streams[entry.entry_id] = parts
        font_id = (bundle.default_text_font_id
                   if entry.font_id == INHERIT_FONT else entry.font_id)
        for length in (4, 8, 12, 16, 24, 32):
            for start in range(len(parts) - length + 1):
                sequence = parts[start:start + length]
                if any(part[0] == 0x0B for part in sequence):
                    continue
                candidates.setdefault((font_id, sequence), []).append((entry.entry_id, start))

    def savings(item: tuple) -> int:
        (_, sequence), occurrences = item
        length = sum(map(len, sequence))
        return len(occurrences) * (length - 4) - length - 1 - ENTRY.size

    occupied = {entry_id: set() for entry_id in streams}
    replacements: dict[tuple[int, int], tuple[int, bytes]] = {}
    helpers = []
    for (font_id, sequence), occurrences in sorted(
        candidates.items(), key=savings, reverse=True
    ):
        length = len(sequence)
        selected = []
        last_end: dict[int, int] = {}
        added_calls: dict[int, int] = {}
        for entry_id, start in occurrences:
            if start < last_end.get(entry_id, 0):
                continue
            if any(p in occupied[entry_id] for p in range(start, start + length)):
                continue
            if command_counts[entry_id] + added_calls.get(entry_id, 0) >= 65_535:
                continue
            selected.append((entry_id, start))
            last_end[entry_id] = start + length
            added_calls[entry_id] = added_calls.get(entry_id, 0) + 1
        raw = b"".join(sequence)
        if len(selected) * (len(raw) - 4) <= len(raw) + 1 + ENTRY.size:
            continue
        helper_id = next(free_ids, None)
        if helper_id is None:
            break
        helpers.append(Entry(
            helper_id, 1, raw + encode_end(), font_id=font_id,
            palette=(0, 0, 0, 0), initial_ink=0, initial_paper=0,
            line=0, column=0, height=0, width=0,
        ))
        for entry_id, start in selected:
            command_counts[entry_id] += 1
            occupied[entry_id].update(range(start, start + length))
            replacements[entry_id, start] = (length, encode_call_subroutine(helper_id))

    entries = []
    for entry in bundle.entries:
        if entry.entry_id not in streams:
            entries.append(entry)
            continue
        parts = streams[entry.entry_id]
        output = []
        position = 0
        while position < len(parts):
            length, raw = replacements.get(
                (entry.entry_id, position), (1, parts[position])
            )
            output.append(raw)
            position += length
        entries.append(replace(entry, stream=b"".join(output) + encode_end()))
    result = build_bundle(entries + helpers, bundle.fonts, bundle.default_text_font_id)
    return result if len(result) < len(data) else data


DRAW_INVERSE = 0x01
DRAW_OVER = 0x02
MIRROR_X = 0x01
MIRROR_Y = 0x02


def _integer(value: int, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise BdgError(f"{field} must be an integer in {minimum}..{maximum}")
    return value


def _draw_flags(flags: int) -> int:
    return _integer(flags, "draw_flags", 0, 3)


def encode_end() -> bytes:
    return b"\x00"


def _absolute_opcode(opcode: int, x: int) -> int:
    """Pack the ninth X bit into the opcode without enlarging commands."""
    return opcode | ((_integer(x, "x", 0, 319) >> 8) << 7)


def encode_move_abs(x: int, y: int) -> bytes:
    return struct.pack("<BBB", _absolute_opcode(0x01, x), x & 255, _integer(y, "y", 0, 255))


def encode_plot_abs(x: int, y: int, draw_flags: int = 0) -> bytes:
    return struct.pack(
        "<BBB", _absolute_opcode(0x02, x) | (_draw_flags(draw_flags) << 4), x & 255, _integer(y, "y", 0, 255)
    )


def _relative_opcode(opcode: int, dx: int, dy: int, draw_flags: int = 0) -> int:
    _integer(dx, "dx", -256, 255)
    _integer(dy, "dy", -256, 255)
    return opcode | ((dx & 256) >> 1) | ((dy & 256) >> 2) | (_draw_flags(draw_flags) << 4)


def encode_move_rel(dx: int, dy: int) -> bytes:
    return bytes((_relative_opcode(0x03, dx, dy), dx & 255, dy & 255))


def encode_line_rel(dx: int, dy: int, draw_flags: int = 0) -> bytes:
    return bytes((_relative_opcode(0x04, dx, dy, draw_flags), dx & 255, dy & 255))


def encode_fill_rel(seed_dx: int, seed_dy: int, draw_flags: int = 0) -> bytes:
    return bytes((_relative_opcode(0x05, seed_dx, seed_dy, draw_flags), seed_dx & 255, seed_dy & 255))


def encode_shade_rel(seed_dx: int, seed_dy: int, glyph_id: int, draw_flags: int = 0) -> bytes:
    return struct.pack(
        "<BBBB",
        _relative_opcode(0x06, seed_dx, seed_dy, draw_flags),
        seed_dx & 255,
        seed_dy & 255,
        _integer(glyph_id, "glyph_id", 0, 255),
    )


def encode_block_to(x: int, y: int) -> bytes:
    return struct.pack("<BBB", _absolute_opcode(0x07, x), x & 255, _integer(y, "y", 0, 255))


def encode_set_ink(pixel_value: int) -> bytes:
    return struct.pack("<BB", 0x08, _integer(pixel_value, "pixel_value", 0, 3))


def encode_set_paper(pixel_value: int) -> bytes:
    return struct.pack("<BB", 0x09, _integer(pixel_value, "pixel_value", 0, 3))


def encode_text(glyph_id: int, x: int, y: int) -> bytes:
    """Place an opaque 8×8 glyph's top-left pixel at bottom-origin (x,y)."""
    return struct.pack(
        "<BBBB",
        _absolute_opcode(0x0A, x),
        _integer(glyph_id, "glyph_id", 0, 255),
        x & 255,
        _integer(y, "y", 0, 255),
    )


def encode_call_subroutine(entry_id: int, scale_code: int = 0, mirror_flags: int = 0) -> bytes:
    return struct.pack(
        "<BBBB",
        0x0B,
        _integer(entry_id, "entry_id", 0, 255),
        _integer(scale_code, "scale_code", 0, 7),
        _integer(mirror_flags, "mirror_flags", 0, 3),
    )


class CommandStreamBuilder:
    """Chain typed commands and append the mandatory final END with finish()."""

    def __init__(self) -> None:
        self._parts: list[bytes] = []
        self._finished = False

    def _append(self, command: bytes) -> CommandStreamBuilder:
        if self._finished:
            raise BdgError("command stream is already finished")
        self._parts.append(command)
        return self

    def move_abs(self, x: int, y: int) -> CommandStreamBuilder:
        return self._append(encode_move_abs(x, y))

    def plot_abs(self, x: int, y: int, draw_flags: int = 0) -> CommandStreamBuilder:
        return self._append(encode_plot_abs(x, y, draw_flags))

    def move_rel(self, dx: int, dy: int) -> CommandStreamBuilder:
        return self._append(encode_move_rel(dx, dy))

    def line_rel(self, dx: int, dy: int, draw_flags: int = 0) -> CommandStreamBuilder:
        return self._append(encode_line_rel(dx, dy, draw_flags))

    def fill_rel(self, seed_dx: int, seed_dy: int, draw_flags: int = 0) -> CommandStreamBuilder:
        return self._append(encode_fill_rel(seed_dx, seed_dy, draw_flags))

    def shade_rel(
        self, seed_dx: int, seed_dy: int, glyph_id: int, draw_flags: int = 0
    ) -> CommandStreamBuilder:
        return self._append(encode_shade_rel(seed_dx, seed_dy, glyph_id, draw_flags))

    def block_to(self, x: int, y: int) -> CommandStreamBuilder:
        return self._append(encode_block_to(x, y))

    def set_ink(self, pixel_value: int) -> CommandStreamBuilder:
        return self._append(encode_set_ink(pixel_value))

    def set_paper(self, pixel_value: int) -> CommandStreamBuilder:
        return self._append(encode_set_paper(pixel_value))

    def text(self, glyph_id: int, x: int, y: int) -> CommandStreamBuilder:
        return self._append(encode_text(glyph_id, x, y))

    def call_subroutine(
        self, entry_id: int, scale_code: int = 0, mirror_flags: int = 0
    ) -> CommandStreamBuilder:
        return self._append(encode_call_subroutine(entry_id, scale_code, mirror_flags))

    def finish(self) -> bytes:
        if self._finished:
            raise BdgError("command stream is already finished")
        self._parts.append(encode_end())
        self._finished = True
        return b"".join(self._parts)


def _error(where: str, message: str) -> BdgError:
    return BdgError(f"{where}: {message}")


def _decode_stream(entry_id: int, stream: bytes) -> tuple[Command, ...]:
    commands: list[Command] = []
    offset = 0

    while offset < len(stream):
        encoded_opcode = stream[offset]
        opcode = encoded_opcode & 0x0F
        x_high = (encoded_opcode >> 7) << 8
        allowed_bits = (
            0x80 if opcode in (0x01, 0x07, 0x0A) else
            0xB0 if opcode == 0x02 else
            0xC0 if opcode == 0x03 else
            0xF0 if opcode in (0x04, 0x05, 0x06) else 0
        )
        if encoded_opcode & ~(0x0F | allowed_bits):
            raise _error(f"entry {entry_id} stream+0x{offset:04X}", "reserved opcode bits")
        length = COMMAND_LENGTHS.get(opcode)
        if length is None:
            raise _error(f"entry {entry_id} stream+0x{offset:04X}", f"unknown opcode 0x{opcode:02X}")
        if offset + length > len(stream):
            raise _error(f"entry {entry_id} stream+0x{offset:04X}", "truncated command")

        if opcode == 0x00:
            if offset != len(stream) - 1:
                raise _error(f"entry {entry_id} stream+0x{offset:04X}", "END must be the final byte")
            return tuple(commands)

        if opcode in (0x01, 0x02, 0x07):
            x, y = struct.unpack_from("<BB", stream, offset + 1)
            x |= x_high
            if x > 319:
                raise _error(f"entry {entry_id} stream+0x{offset:04X}", "X coordinate exceeds 319")
            if opcode == 0x02:
                flags = (encoded_opcode >> 4) & 3
                args = (x, y, flags)
            else:
                args = (x, y)
        elif opcode in (0x03, 0x04, 0x05):
            dx, dy = stream[offset + 1:offset + 3]
            dx -= 256 if encoded_opcode & 0x80 else 0
            dy -= 256 if encoded_opcode & 0x40 else 0
            if opcode == 0x03:
                args = (dx, dy)
            else:
                flags = (encoded_opcode >> 4) & 3
                args = (dx, dy, flags)
        elif opcode == 0x06:
            dx, dy = stream[offset + 1:offset + 3]
            dx -= 256 if encoded_opcode & 0x80 else 0
            dy -= 256 if encoded_opcode & 0x40 else 0
            glyph_id = stream[offset + 3]
            flags = (encoded_opcode >> 4) & 3
            args = (dx, dy, glyph_id, flags)
        elif opcode in (0x08, 0x09):
            pixel_value = stream[offset + 1]
            if pixel_value > 3:
                raise _error(f"entry {entry_id} stream+0x{offset:04X}", "pixel_value must be 0..3")
            args = (pixel_value,)
        elif opcode == 0x0A:
            glyph_id, x, y = stream[offset + 1 : offset + 4]
            x |= x_high
            if x > 319:
                raise _error(f"entry {entry_id} stream+0x{offset:04X}", "TEXT X coordinate exceeds 319")
            args = (glyph_id, x, y)
        elif opcode == 0x0B:
            target_id, scale_code, mirror_flags = stream[offset + 1 : offset + 4]
            if scale_code > 7:
                raise _error(f"entry {entry_id} stream+0x{offset:04X}", "scale_code must be 0..7")
            if mirror_flags & 0xFC:
                raise _error(f"entry {entry_id} stream+0x{offset:04X}", "mirror_flags has reserved bits set")
            args = (target_id, scale_code, mirror_flags)
        else:
            args = ()

        commands.append(Command(opcode, tuple(args), offset))
        offset += length

    raise _error(f"entry {entry_id}", "stream is missing its final END")


def _transformed_delta(dx: int, dy: int, scale_code: int, mirror_flags: int) -> tuple[int, int]:
    numerator = 8 if scale_code == 0 else scale_code
    scaled_x = (dx * numerator) // 8
    scaled_y = (dy * numerator) // 8
    if mirror_flags & 1:
        scaled_x = -scaled_x
    if mirror_flags & 2:
        scaled_y = -scaled_y
    return scaled_x, scaled_y


def _check_render_paths(entries: dict[int, Entry], commands: dict[int, tuple[Command, ...]]) -> None:
    calls: dict[int, list[int]] = {}
    for entry_id, stream_commands in commands.items():
        targets: list[int] = []
        for command in stream_commands:
            if command.opcode != 0x0B:
                continue
            target_id = command.args[0]
            target = entries.get(target_id)
            if target is None:
                raise _error(f"entry {entry_id} stream+0x{command.offset:04X}", f"subroutine ID {target_id} does not exist")
            if target.kind != 1:
                raise _error(f"entry {entry_id} stream+0x{command.offset:04X}", f"target ID {target_id} is not a subroutine")
            targets.append(target_id)
        calls[entry_id] = targets

    visit_state: dict[int, int] = {}
    max_subroutine_depth: dict[int, int] = {}

    def check_depth(entry_id: int) -> int:
        state = visit_state.get(entry_id, 0)
        if state == 1:
            raise _error(f"entry {entry_id}", "recursive subroutine cycle exceeds the v2 nesting limit")
        if state == 2:
            return max_subroutine_depth[entry_id]

        visit_state[entry_id] = 1
        own_depth = 1 if entries[entry_id].kind == 1 else 0
        child_depth = max((check_depth(target_id) for target_id in calls[entry_id]), default=0)
        depth = own_depth + child_depth
        if depth > 10:
            raise _error(f"entry {entry_id}", "subroutine nesting exceeds ten active calls")
        max_subroutine_depth[entry_id] = depth
        visit_state[entry_id] = 2
        return depth

    for entry_id in entries:
        check_depth(entry_id)

    expanded_counts: dict[int, int] = {}

    def command_count(entry_id: int) -> int:
        if entry_id in expanded_counts:
            return expanded_counts[entry_id]
        total = len(commands[entry_id])
        for target_id in calls[entry_id]:
            total += command_count(target_id)
            if total > 65_535:
                raise _error(f"entry {entry_id}", "expanded stream exceeds the 65,535-command DISPLAY budget")
        expanded_counts[entry_id] = total
        return total

    for entry_id in entries:
        if command_count(entry_id) > 65_535:
            raise _error(f"entry {entry_id}", "expanded stream exceeds the 65,535-command DISPLAY budget")

    int32_min = -(1 << 31)
    int32_max = (1 << 31) - 1

    def check_i32(entry_id: int, command: Command, x: int, y: int) -> None:
        if not (int32_min <= x <= int32_max and int32_min <= y <= int32_max):
            raise _error(f"entry {entry_id} stream+0x{command.offset:04X}", "relative point state overflows signed 32-bit coordinates")

    def check_cursor(entry_id: int, command: Command, x: int, y: int) -> None:
        if not (0 <= x <= 319 and 0 <= y <= 255):
            raise _error(
                f"entry {entry_id} stream+0x{command.offset:04X}",
                "relative cursor leaves the 320×256 pixel grid",
            )

    def execute(
        entry_id: int,
        point: tuple[int, int],
        scale_code: int,
        mirror_flags: int,
        active_calls: int,
    ) -> tuple[int, int]:
        if entries[entry_id].kind == 1:
            active_calls += 1
            if active_calls > 10:
                raise _error(f"entry {entry_id}", "subroutine nesting exceeds ten active calls")

        x, y = point
        for command in commands[entry_id]:
            opcode, args = command.opcode, command.args
            if opcode in (0x01, 0x02):
                x, y = args[0], args[1]
            elif opcode in (0x03, 0x04):
                dx, dy = _transformed_delta(args[0], args[1], scale_code, mirror_flags)
                x, y = x + dx, y + dy
                check_cursor(entry_id, command, x, y)
            elif opcode in (0x05, 0x06):
                dx, dy = _transformed_delta(args[0], args[1], scale_code, mirror_flags)
                check_i32(entry_id, command, x + dx, y + dy)
            elif opcode == 0x0B:
                target_id, child_scale, child_mirror = args
                x, y = execute(target_id, (x, y), child_scale, child_mirror, active_calls)
        return x, y

    for entry_id, entry in entries.items():
        if entry.kind == 0:
            execute(entry_id, (0, 0), 0, 0, 0)


def validate_bytes(data: bytes | bytearray | memoryview) -> Bundle:
    """Parse and validate a complete v2 bundle; return its entries and fonts."""
    data = bytes(data)
    if len(data) > MAX_FILE_SIZE:
        raise _error("file", f"size exceeds {MAX_FILE_SIZE} bytes")
    if len(data) < HEADER.size:
        raise _error("file", "shorter than the 24-byte header")

    (
        magic,
        major,
        minor,
        profile,
        header_flags,
        entry_count,
        entry_offset,
        coordinate_width,
        coordinate_height,
        font_count,
        columns,
        rows,
        units_per_pixel,
        font_directory_offset,
        default_font_id,
        reserved,
    ) = HEADER.unpack_from(data)

    if magic != MAGIC or major != MAJOR_VERSION or minor != MINOR_VERSION:
        raise _error("header", "expected BBCG version 2.0")
    if profile != PROFILE_MODE_1 or header_flags != 0 or reserved != 0:
        raise _error("header", "invalid display profile, flags, or reserved byte")
    if not 1 <= entry_count <= 256:
        raise _error("header", "entry_count must be 1..256")
    if entry_offset != HEADER.size:
        raise _error("header", "entry-directory offset must be 24")
    if (coordinate_width, coordinate_height, columns, rows, units_per_pixel) != (1280, 1024, 40, 32, 4):
        raise _error("header", "dimensions, cell grid, or PLOT units do not match the v2 MODE 1 profile")
    if not 1 <= font_count <= 255:
        raise _error("header", "font_count must be 1..255")
    expected_font_directory = HEADER.size + entry_count * ENTRY.size
    if font_directory_offset != expected_font_directory:
        raise _error("header", f"font-directory offset must be {expected_font_directory}")

    entry_directory_end = entry_offset + entry_count * ENTRY.size
    if entry_directory_end > len(data):
        raise _error("file", "entry directory runs beyond end of file")
    font_directory_end = font_directory_offset + font_count * FONT.size
    if font_directory_end > len(data):
        raise _error("file", "font directory runs beyond end of file")

    fonts: list[Font] = []
    font_by_id: dict[int, Font] = {}
    bitmap_offset = font_directory_end
    previous_font_id = -1
    for index in range(font_count):
        descriptor_offset = font_directory_offset + index * FONT.size
        font_id, cell_width, cell_height, flags, bits_per_pixel, bytes_per_scanline, glyph_count, data_offset, data_length = FONT.unpack_from(
            data, descriptor_offset
        )
        where = f"font descriptor {index}"
        if font_id > 254 or font_id <= previous_font_id:
            raise _error(where, "font IDs must be unique, sorted, and in 0..254")
        previous_font_id = font_id
        if cell_width not in (6, 8) or cell_height != 8:
            raise _error(where, "cell dimensions must be 6×8 or 8×8")
        if (flags, bits_per_pixel, bytes_per_scanline, glyph_count) != (0, 1, 1, 256):
            raise _error(where, "font flags or bitmap geometry do not match v2")
        if data_length != FONT_BITMAP_SIZE or data_offset != bitmap_offset:
            raise _error(where, f"bitmap must be {FONT_BITMAP_SIZE} bytes at canonical offset {bitmap_offset}")
        bitmap_end = data_offset + data_length
        if bitmap_end > len(data):
            raise _error(where, "font bitmap runs beyond end of file")
        font = Font(font_id, cell_width, data[data_offset:bitmap_end])
        fonts.append(font)
        font_by_id[font_id] = font
        bitmap_offset = bitmap_end

    if default_font_id not in font_by_id:
        raise _error("header", "default text font must reference a font descriptor")

    entries: list[Entry] = []
    entry_by_id: dict[int, Entry] = {}
    decoded_commands: dict[int, tuple[Command, ...]] = {}
    expected_stream_offset = bitmap_offset
    previous_entry_id = -1
    for index in range(entry_count):
        directory_offset = entry_offset + index * ENTRY.size
        (
            entry_id,
            kind,
            flags,
            font_id,
            palette_0,
            palette_1,
            palette_2,
            palette_3,
            initial_ink,
            initial_paper,
            line,
            column,
            height,
            width,
            stream_offset,
            stream_length,
            reserved,
        ) = ENTRY.unpack_from(data, directory_offset)
        where = f"entry directory record {index}"
        if entry_id <= previous_entry_id:
            raise _error(where, "entry IDs must be unique and sorted")
        previous_entry_id = entry_id
        if kind not in (0, 1) or flags != 0 or reserved != 0:
            raise _error(where, "invalid kind, flags, or reserved field")
        if font_id != INHERIT_FONT and font_id not in font_by_id:
            raise _error(where, f"font ID {font_id} does not exist")
        if any(value > 7 for value in (palette_0, palette_1, palette_2, palette_3)):
            raise _error(where, "palette values must be 0..7")
        if stream_length < 1 or stream_offset != expected_stream_offset:
            raise _error(where, f"stream must begin at canonical offset {expected_stream_offset} and include END")
        stream_end = stream_offset + stream_length
        if stream_end > len(data):
            raise _error(where, "stream runs beyond end of file")

        if kind == 0:
            if initial_ink > 3 or initial_paper > 3:
                raise _error(where, "picture initial ink and paper must be 0..3")
            if height < 1 or width < 1 or line + height > 32 or column + width > 40:
                raise _error(where, "picture window is empty or outside the 40 × 32 grid")
        elif any(
            (
                palette_0,
                palette_1,
                palette_2,
                palette_3,
                initial_ink,
                initial_paper,
                line,
                column,
                height,
                width,
            )
        ):
            raise _error(where, "subroutine palette, initial colours, and window fields must be zero")

        stream = data[stream_offset:stream_end]
        entry = Entry(
            entry_id=entry_id,
            kind=kind,
            stream=stream,
            font_id=font_id,
            palette=(palette_0, palette_1, palette_2, palette_3),
            initial_ink=initial_ink,
            initial_paper=initial_paper,
            line=line,
            column=column,
            height=height,
            width=width,
        )
        entries.append(entry)
        entry_by_id[entry_id] = entry
        decoded_commands[entry_id] = _decode_stream(entry_id, stream)
        expected_stream_offset = stream_end

    if expected_stream_offset != len(data):
        raise _error("file", "trailing bytes follow the final command stream")
    _check_render_paths(entry_by_id, decoded_commands)
    return Bundle(tuple(entries), tuple(fonts), default_font_id, len(data))


def build_bundle(entries: Sequence[Entry], fonts: Sequence[Font], default_text_font_id: int) -> bytes:
    """Serialize entries and fonts in canonical v2 order, then validate the result."""
    entries = tuple(sorted(entries, key=lambda item: item.entry_id))
    fonts = tuple(sorted(fonts, key=lambda item: item.font_id))
    if not 1 <= len(entries) <= 256:
        raise BdgError("writer: provide 1..256 entries")
    if not 1 <= len(fonts) <= 255:
        raise BdgError("writer: provide 1..255 fonts")

    file_size = (
        HEADER.size
        + len(entries) * ENTRY.size
        + len(fonts) * FONT.size
        + len(fonts) * FONT_BITMAP_SIZE
        + sum(len(entry.stream) for entry in entries)
    )
    if file_size > MAX_FILE_SIZE:
        raise BdgError(f"writer: output exceeds {MAX_FILE_SIZE} bytes")

    def pack(record: struct.Struct, *values: int | bytes) -> bytes:
        try:
            return record.pack(*values)
        except struct.error as error:
            raise BdgError(f"writer: field value is outside its binary range: {error}") from error

    entry_directory_offset = HEADER.size
    font_directory_offset = entry_directory_offset + len(entries) * ENTRY.size
    bitmap_offset = font_directory_offset + len(fonts) * FONT.size
    font_descriptors = bytearray()
    font_bitmaps = bytearray()
    for font in fonts:
        if len(font.bitmap) != FONT_BITMAP_SIZE:
            raise BdgError(f"writer: font {font.font_id} bitmap must be exactly {FONT_BITMAP_SIZE} bytes")
        font_descriptors.extend(
            pack(FONT, font.font_id, font.cell_width, 8, 0, 1, 1, 256, bitmap_offset, FONT_BITMAP_SIZE)
        )
        font_bitmaps.extend(font.bitmap)
        bitmap_offset += FONT_BITMAP_SIZE

    stream_offset = bitmap_offset
    entry_descriptors = bytearray()
    streams = bytearray()
    for entry in entries:
        if len(entry.palette) != 4:
            raise BdgError(f"writer: entry {entry.entry_id} palette must contain four physical colours")
        entry_descriptors.extend(
            pack(
                ENTRY,
                entry.entry_id,
                entry.kind,
                0,
                entry.font_id,
                *entry.palette,
                entry.initial_ink,
                entry.initial_paper,
                entry.line,
                entry.column,
                entry.height,
                entry.width,
                stream_offset,
                len(entry.stream),
                0,
            )
        )
        streams.extend(entry.stream)
        stream_offset += len(entry.stream)

    file_size = stream_offset
    if file_size > MAX_FILE_SIZE:
        raise BdgError(f"writer: output exceeds {MAX_FILE_SIZE} bytes")

    header = pack(
        HEADER,
        MAGIC,
        MAJOR_VERSION,
        MINOR_VERSION,
        PROFILE_MODE_1,
        0,
        len(entries),
        entry_directory_offset,
        1280,
        1024,
        len(fonts),
        40,
        32,
        4,
        font_directory_offset,
        default_text_font_id,
        0,
    )
    result = (
        header
        + bytes(entry_descriptors)
        + bytes(font_descriptors)
        + bytes(font_bitmaps)
        + bytes(streams)
    )
    validate_bytes(result)
    return result


def write_bundle(path: str | Path, entries: Sequence[Entry], fonts: Sequence[Font], default_text_font_id: int) -> Bundle:
    output = Path(path)
    data = build_bundle(entries, fonts, default_text_font_id)
    output.write_bytes(data)
    return validate_bytes(data)


def _example_stream() -> bytes:
    return encode_move_abs(0, 0) + encode_plot_abs(0, 0) + encode_end()


def _run_cli(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate, write, or preview DAAD BBCG/.BDG v2 bundles.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser("validate", help="validate a .BDG file")
    validate_parser.add_argument("file", type=Path)

    for command, help_text in (
        ("size", "report DB/GR sizes against the Master loader limits"),
        ("compact", "losslessly compact repeated picture commands"),
    ):
        size_parser = subparsers.add_parser(command, help=help_text)
        size_parser.add_argument("file", type=Path)
        size_parser.add_argument("--database", type=Path, help="DDB to load with this graphics file")
        size_parser.add_argument("--banks", type=int, default=4, help="free 16 KB banks, 1..4 (default 4)")
        if command == "compact":
            size_parser.add_argument("output", type=Path)
            size_parser.add_argument("--force", action="store_true")

    default_parser = subparsers.add_parser(
        "default", help="write a font bundle with an ignored END-only subroutine"
    )
    default_parser.add_argument("output", type=Path)
    default_parser.add_argument("--font", required=True, type=Path, help="2,048-byte 8×8 font file")
    default_parser.add_argument("--force", action="store_true", help="replace output if it already exists")

    render_parser = subparsers.add_parser("render", help="render a picture to a 320×256 PNG preview")
    render_parser.add_argument("file", type=Path)
    render_parser.add_argument("output", type=Path)
    render_parser.add_argument("--picture", required=True, type=int, help="location-picture entry ID")
    render_parser.add_argument("--force", action="store_true", help="replace output if it already exists")

    example_parser = subparsers.add_parser("example", help="write a minimal full-screen sample bundle")
    example_parser.add_argument("output", type=Path)
    example_parser.add_argument("--font", required=True, type=Path, help="2,048-byte 6×8 font file")
    example_parser.add_argument("--force", action="store_true", help="replace output if it already exists")

    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            bundle = validate_bytes(args.file.read_bytes())
            print(f"Valid BBCG v2 bundle: {len(bundle.entries)} entries, {len(bundle.fonts)} fonts, {bundle.file_size} bytes")
            return 0

        if args.command in ("size", "compact"):
            original = args.file.read_bytes()
            validate_bytes(original)
            result = compact_bundle(original) if args.command == "compact" else original
            report = size_report(
                len(result), args.database.stat().st_size if args.database else 0,
                available_banks=args.banks, saved_bytes=len(original) - len(result),
            )
            print(report)
            report.require_fit()
            if args.command == "compact":
                if args.output.exists() and not args.force:
                    raise BdgError(f"{args.output} already exists; pass --force to replace it")
                args.output.write_bytes(result)
                print(f"Wrote {args.output}; all selected fonts and picture IDs preserved")
            return 0

        if args.command == "render":
            if args.output.exists() and not args.force:
                raise BdgError(f"{args.output} already exists; pass --force to replace it")
            bundle = validate_bytes(args.file.read_bytes())
            from .bdg_render import render_picture

            frame = render_picture(bundle, args.picture)
            args.output.write_bytes(frame.to_png())
            print(f"Rendered picture {args.picture} to {args.output} ({frame.width}×{frame.height} PNG)")
            return 0

        if args.output.exists() and not args.force:
            raise BdgError(f"{args.output} already exists; pass --force to replace it")
        font_data = args.font.read_bytes()
        if len(font_data) != FONT_BITMAP_SIZE:
            raise BdgError(f"{args.font} must be exactly {FONT_BITMAP_SIZE} bytes")
        font = Font(font_id=0, cell_width=8, bitmap=font_data)
        if args.command == "default":
            placeholder = Entry(
                entry_id=0,
                kind=1,
                stream=encode_end(),
                font_id=INHERIT_FONT,
                palette=(0, 0, 0, 0),
                initial_ink=0,
                initial_paper=0,
                line=0,
                column=0,
                height=0,
                width=0,
            )
            bundle = write_bundle(args.output, (placeholder,), (font,), default_text_font_id=0)
            print(
                f"Wrote default bundle {args.output}: END-only subroutine and 1 font, "
                f"{bundle.file_size} bytes"
            )
            return 0

        picture = Entry(
            entry_id=0,
            kind=0,
            stream=_example_stream(),
            font_id=INHERIT_FONT,
        )
        bundle = write_bundle(args.output, (picture,), (font,), default_text_font_id=0)
        print(f"Wrote {args.output}: {len(bundle.entries)} entry, {len(bundle.fonts)} font, {bundle.file_size} bytes")
        return 0
    except (OSError, BdgError) as error:
        print(f"bdg: error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(_run_cli())
