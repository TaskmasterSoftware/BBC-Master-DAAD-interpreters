"""Software preview renderer and PNG encoder for DAAD BBCG/.BDG v2."""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

from .bdg import (
    BdgError,
    Bundle,
    Command,
    Entry,
    INHERIT_FONT,
    _decode_stream,
    _transformed_delta,
    validate_bytes,
)

WIDTH = 320
HEIGHT = 256
BBC_RGB = (
    (0, 0, 0),        # black
    (255, 0, 0),      # red
    (0, 255, 0),      # green
    (255, 255, 0),    # yellow
    (0, 0, 255),      # blue
    (255, 0, 255),    # magenta
    (0, 255, 255),    # cyan
    (255, 255, 255),  # white
)


@dataclass(frozen=True)
class RenderedFrame:
    """A MODE 1 frame with top-left-origin, row-major logical pixels."""

    width: int
    height: int
    pixels: bytes
    palette: tuple[int, int, int, int]

    def to_rgb(self) -> bytes:
        rgb = bytearray()
        for pixel_value in self.pixels:
            red, green, blue = BBC_RGB[self.palette[pixel_value]]
            rgb.extend((red, green, blue))
        return bytes(rgb)

    def to_png(self) -> bytes:
        return encode_png(self.width, self.height, self.to_rgb())


@dataclass
class _DrawState:
    pixels: bytearray
    ink: int
    paper: int
    font_id: int
    clip_left: int
    clip_right: int
    clip_bottom: int
    clip_top: int
    command_count: int = 0


def _png_chunk(tag: bytes, payload: bytes) -> bytes:
    body = tag + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def encode_png(width: int, height: int, rgb: bytes) -> bytes:
    """Encode packed top-left-origin RGB pixels as an 8-bit PNG."""
    if width < 1 or height < 1 or len(rgb) != width * height * 3:
        raise BdgError("PNG requires positive dimensions and exactly width×height×3 RGB bytes")
    scanlines = bytearray()
    row_bytes = width * 3
    for row in range(height):
        scanlines.append(0)  # PNG filter type 0: none
        start = row * row_bytes
        scanlines.extend(rgb[start : start + row_bytes])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(scanlines)))
        + _png_chunk(b"IEND", b"")
    )


def render_picture(bundle: Bundle, picture_id: int) -> RenderedFrame:
    """Render a validated bundle's location picture to a 320×256 logical frame."""
    entries = {entry.entry_id: entry for entry in bundle.entries}
    fonts = {font.font_id: font for font in bundle.fonts}
    picture = entries.get(picture_id)
    if picture is None or picture.kind != 0:
        raise BdgError(f"picture ID {picture_id} is missing or is not a location picture")
    if bundle.default_text_font_id not in fonts:
        raise BdgError("bundle default text font is missing")

    clip_left = picture.column * 8
    clip_right = (picture.column + picture.width) * 8
    clip_bottom = HEIGHT - (picture.line + picture.height) * 8
    clip_top = HEIGHT - picture.line * 8
    state = _DrawState(
        pixels=bytearray(WIDTH * HEIGHT),
        ink=picture.initial_ink,
        paper=picture.initial_paper,
        font_id=bundle.default_text_font_id,
        clip_left=clip_left,
        clip_right=clip_right,
        clip_bottom=clip_bottom,
        clip_top=clip_top,
    )
    # V2 DISPLAY clears the location rectangle to its initial paper first.
    for y in range(clip_bottom, clip_top):
        start = y * WIDTH + clip_left
        state.pixels[start:start + clip_right - clip_left] = (
            bytes((picture.initial_paper,)) * (clip_right - clip_left)
        )
    command_cache = {
        entry.entry_id: _decode_stream(entry.entry_id, entry.stream)
        for entry in bundle.entries
    }

    def pixel_index(x: int, y: int) -> int:
        return y * WIDTH + x

    def to_pixel(x: int, y: int) -> tuple[int, int]:
        return x, y

    def is_visible(x: int, y: int) -> bool:
        return (
            state.clip_left <= x < state.clip_right
            and state.clip_bottom <= y < state.clip_top
            and 0 <= x < WIDTH
            and 0 <= y < HEIGHT
        )

    def plot_source(x: int, y: int, source_bit: int, flags: int) -> None:
        if not is_visible(x, y):
            return
        bit = source_bit ^ (1 if flags & 0x01 else 0)
        index = pixel_index(x, y)
        if flags & 0x02:
            state.pixels[index] ^= bit
        else:
            state.pixels[index] = state.ink if bit else state.paper

    def draw_line(x0: int, y0: int, x1: int, y1: int, flags: int) -> None:
        dx = abs(x1 - x0)
        sx = 1 if x0 < x1 else -1
        dy = -abs(y1 - y0)
        sy = 1 if y0 < y1 else -1
        error = dx + dy
        while True:
            plot_source(x0, y0, 1, flags)
            if (x0, y0) == (x1, y1):
                return
            doubled_error = 2 * error
            if doubled_error >= dy:
                error += dy
                x0 += sx
            if doubled_error <= dx:
                error += dx
                y0 += sy

    def fill_region(seed_x: int, seed_y: int, glyph_id: int | None, flags: int) -> None:
        if not is_visible(seed_x, seed_y):
            return
        seed_index = pixel_index(seed_x, seed_y)
        target_value = state.pixels[seed_index]
        visited = bytearray(WIDTH * HEIGHT)
        visited[seed_index] = 1
        pending = [seed_index]
        region: list[int] = []
        while pending:
            index = pending.pop()
            region.append(index)
            x = index % WIDTH
            y = index // WIDTH
            for next_x, next_y in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if not is_visible(next_x, next_y):
                    continue
                next_index = pixel_index(next_x, next_y)
                if not visited[next_index] and state.pixels[next_index] == target_value:
                    visited[next_index] = 1
                    pending.append(next_index)

        font_id = state.font_id
        bitmap = fonts[font_id].bitmap if glyph_id is not None else b""
        for index in region:
            x = index % WIDTH
            y = index // WIDTH
            if glyph_id is None:
                pattern_bit = 1
            else:
                glyph_row = (HEIGHT - 1 - y) % 8
                glyph_column = x % 8
                row_bits = bitmap[glyph_id * 8 + glyph_row]
                pattern_bit = (row_bits >> (7 - glyph_column)) & 1
            pattern_bit ^= 1 if flags & 0x01 else 0
            if flags & 0x02:
                if pattern_bit:
                    state.pixels[index] ^= 1
            else:
                state.pixels[index] = state.ink if pattern_bit else state.paper

    def draw_text(glyph_id: int, left: int, top: int) -> None:
        bitmap = fonts[state.font_id].bitmap
        for glyph_row in range(8):
            bits = bitmap[glyph_id * 8 + glyph_row]
            y = top - glyph_row
            for glyph_column in range(8):
                x = left + glyph_column
                source_bit = (bits >> (7 - glyph_column)) & 1
                if is_visible(x, y):
                    state.pixels[pixel_index(x, y)] = state.ink if source_bit else state.paper

    def execute_entry(
        entry_id: int,
        point: tuple[int, int],
        scale_code: int,
        mirror_flags: int,
        active_calls: int,
    ) -> tuple[int, int]:
        entry = entries[entry_id]
        if entry.kind == 1:
            active_calls += 1
            if active_calls > 10:
                raise BdgError("render exceeded ten active subroutine calls")

        previous_font_id = state.font_id
        state.font_id = (
            bundle.default_text_font_id
            if entry.font_id == INHERIT_FONT
            else entry.font_id
        )
        if state.font_id not in fonts:
            raise BdgError(f"entry {entry_id} references missing font {state.font_id}")

        x, y = point
        for command in command_cache[entry_id]:
            state.command_count += 1
            if state.command_count > 65_535:
                raise BdgError("render exceeded the 65,535-command DISPLAY budget")
            opcode, args = command.opcode, command.args

            if opcode == 0x01:  # MOVE_ABS
                x, y = args
            elif opcode == 0x02:  # PLOT_ABS
                x, y, flags = args
                pixel_x, pixel_y = to_pixel(x, y)
                plot_source(pixel_x, pixel_y, 1, flags)
            elif opcode == 0x03:  # MOVE_REL
                dx, dy = _transformed_delta(args[0], args[1], scale_code, mirror_flags)
                x, y = x + dx, y + dy
            elif opcode == 0x04:  # LINE_REL
                dx, dy = _transformed_delta(args[0], args[1], scale_code, mirror_flags)
                next_x, next_y = x + dx, y + dy
                start_pixel = to_pixel(x, y)
                end_pixel = to_pixel(next_x, next_y)
                draw_line(*start_pixel, *end_pixel, args[2])
                x, y = next_x, next_y
            elif opcode == 0x05:  # FILL_REL
                dx, dy = _transformed_delta(args[0], args[1], scale_code, mirror_flags)
                seed_pixel = to_pixel(x + dx, y + dy)
                fill_region(*seed_pixel, None, args[2])
            elif opcode == 0x06:  # SHADE_REL
                dx, dy = _transformed_delta(args[0], args[1], scale_code, mirror_flags)
                seed_pixel = to_pixel(x + dx, y + dy)
                fill_region(*seed_pixel, args[2], args[3])
            elif opcode == 0x07:  # BLOCK_TO
                x0, y0 = to_pixel(x, y)
                x1, y1 = to_pixel(args[0], args[1])
                left = max(min(x0, x1), state.clip_left)
                right = min(max(x0, x1), state.clip_right - 1)
                bottom = max(min(y0, y1), state.clip_bottom)
                top = min(max(y0, y1), state.clip_top - 1)
                for pixel_y in range(max(0, bottom), min(HEIGHT - 1, top) + 1):
                    start = max(0, left)
                    stop = min(WIDTH - 1, right)
                    if start <= stop:
                        row_start = pixel_index(start, pixel_y)
                        state.pixels[row_start : row_start + stop - start + 1] = bytes(
                            [state.ink]
                        ) * (stop - start + 1)
            elif opcode == 0x08:  # SET_INK
                state.ink = args[0]
            elif opcode == 0x09:  # SET_PAPER
                state.paper = args[0]
            elif opcode == 0x0A:  # TEXT
                draw_text(*args)
            elif opcode == 0x0B:  # CALL_SUBROUTINE
                target_id, child_scale, child_mirror = args
                x, y = execute_entry(
                    target_id,
                    (x, y),
                    child_scale,
                    child_mirror,
                    active_calls,
                )
                state.font_id = (
                    bundle.default_text_font_id
                    if entry.font_id == INHERIT_FONT
                    else entry.font_id
                )

        state.font_id = previous_font_id
        return x, y

    execute_entry(picture_id, (0, 0), 0, 0, 0)
    top_origin_pixels = bytearray(WIDTH * HEIGHT)
    for row in range(HEIGHT):
        source_start = (HEIGHT - 1 - row) * WIDTH
        target_start = row * WIDTH
        top_origin_pixels[target_start : target_start + WIDTH] = state.pixels[
            source_start : source_start + WIDTH
        ]
    return RenderedFrame(WIDTH, HEIGHT, bytes(top_origin_pixels), picture.palette)


def render_bytes(data: bytes | bytearray | memoryview, picture_id: int) -> RenderedFrame:
    """Validate a bundle and render one location picture."""
    return render_picture(validate_bytes(data), picture_id)


def write_png(path: str | Path, frame: RenderedFrame) -> None:
    Path(path).write_bytes(frame.to_png())
