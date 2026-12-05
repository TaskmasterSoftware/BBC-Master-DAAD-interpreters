"""Render original CPC DAAD drawstrings without converting them to BDG.

This is a comparison reference for the experimental CPC-to-BDG converter. It
uses the original doubled CPC coordinate grid and a native 320x184 pixel
surface, so converter quantization and BDG rendering cannot hide source-side
errors.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from .bdg import BdgError, validate_bytes
from .bdg_render import BBC_RGB, RenderedFrame, encode_png, render_picture
from .cpc_to_bdg import CpcDatabase, CpcError, firmware_colour, read_cpc

WIDTH = 320
HEIGHT = 184
PADDED_HEIGHT = 256


@dataclass(frozen=True)
class CpcFrame:
    """Native-size CPC picture in top-origin RGB pixels."""

    width: int
    height: int
    rgb: bytes
    palette: tuple[int, int, int, int]

    def to_png(self) -> bytes:
        return encode_png(self.width, self.height, self.rgb)

    def padded_rgb(self) -> bytes:
        """Top-align the CPC viewport as the BBC conversion does."""
        bottom_rows = PADDED_HEIGHT - self.height
        black_pen = BBC_RGB[self.palette[0]]
        return self.rgb + bytes(black_pen * (self.width * bottom_rows))


class _CpcPicture:
    def __init__(self, source: CpcDatabase):
        self.source = source
        self.commands = tuple(
            self._decode(stream, index) for index, stream in enumerate(source.streams)
        )
        self.pixels = bytearray(WIDTH * HEIGHT)
        self.clip_left = self.clip_bottom = 0
        self.clip_right, self.clip_top = WIDTH, HEIGHT
        self.x = self.y = 0  # CPC DAAD coordinates, twice physical pixels.
        self.ink = 1
        self.paper = 0
        self.palette: tuple[int, int, int, int] = (0, 7, 3, 4)

    @staticmethod
    def _decode(stream: bytes, entry_id: int) -> tuple[tuple[int, bytes], ...]:
        """Decode source command lengths independently of the BDG decoder."""
        commands = []
        pos = 0
        while pos < len(stream):
            opcode = stream[pos]
            family = opcode & 14
            size = (1, 4, 2, 3, 2 if opcode & 1 else 3, 3, 4, 5)[family // 2]
            if pos + size > len(stream):
                raise CpcError(f"entry {entry_id}, offset {pos}: truncated CPC command")
            if family == 0 and opcode & 64:
                if pos != len(stream) - 1:
                    raise CpcError(f"entry {entry_id}: bytes follow CPC END")
                return tuple(commands)
            commands.append((opcode, stream[pos + 1:pos + size]))
            pos += size
        raise CpcError(f"entry {entry_id}: missing CPC END")

    @staticmethod
    def _delta(
        opcode: int, args: bytes, scale: int, mirrors: int, *, compact: bool = False
    ) -> tuple[int, int]:
        if compact and opcode & 1:
            dx, dy = args[0] >> 4, args[0] & 15
        else:
            dx = args[0] + (256 if opcode & 128 else 0)
            dy = args[1]
        signs = opcode ^ mirrors
        dx *= -2 if signs & 32 else 2
        dy *= -2 if signs & 16 else 2
        if scale:
            dx, dy = dx * scale // 8, dy * scale // 8
        return dx, dy

    @staticmethod
    def _pixel(x: int, y: int) -> tuple[int, int]:
        # The CPC interpreter's Mode 1 drawstring units are half-pixels.
        return x // 2, y // 2

    def _put(self, x: int, y: int, pen: int) -> None:
        if (
            self.clip_left <= x < self.clip_right
            and self.clip_bottom <= y < self.clip_top
        ):
            self.pixels[y * WIDTH + x] = pen

    def _line(self, start: tuple[int, int], end: tuple[int, int]) -> None:
        x, y = start
        end_x, end_y = end
        dx, dy = abs(end_x - x), -abs(end_y - y)
        step_x = 1 if x < end_x else -1
        step_y = 1 if y < end_y else -1
        error = dx + dy
        while True:
            self._put(x, y, self.ink)
            if (x, y) == (end_x, end_y):
                return
            twice = 2 * error
            if twice >= dy:
                error += dy
                x += step_x
            if twice <= dx:
                error += dx
                y += step_y

    def _fill(self, seed_x: int, seed_y: int, glyph: int | None, background: int) -> None:
        """Fill CPC scanline runs, then inspect adjacent runs above and below.

        The original interpreter's fill routine at &1AE8–&1C8D walks runs in
        adjacent CPC screen rows; it is not the BDG host renderer's generic
        four-neighbour work-list. This reference models that directional
        scanline traversal on unpacked Mode 1 pixels.
        """
        if not (
            self.clip_left <= seed_x < self.clip_right
            and self.clip_bottom <= seed_y < self.clip_top
        ):
            return
        target = self.pixels[seed_y * WIDTH + seed_x]
        if target == self.ink and glyph is None:
            return

        pending = [(seed_x, seed_y)]
        visited = bytearray(WIDTH * HEIGHT)
        pattern = self.source.font[glyph * 8:glyph * 8 + 8] if glyph is not None else b""

        def paint_run(y: int, left: int, right: int) -> None:
            for x in range(left, right + 1):
                index = y * WIDTH + x
                if glyph is None:
                    self.pixels[index] = self.ink
                else:
                    bit = (pattern[y % 8] >> (7 - (x % 8))) & 1
                    self.pixels[index] = self.ink if bit else background

        while pending:
            x, y = pending.pop()
            index = y * WIDTH + x
            if visited[index] or self.pixels[index] != target:
                continue

            left = x
            while left > self.clip_left:
                candidate = y * WIDTH + left - 1
                if visited[candidate] or self.pixels[candidate] != target:
                    break
                left -= 1
            right = x
            while right + 1 < self.clip_right:
                candidate = y * WIDTH + right + 1
                if visited[candidate] or self.pixels[candidate] != target:
                    break
                right += 1

            for px in range(left, right + 1):
                visited[y * WIDTH + px] = 1
            paint_run(y, left, right)
            for adjacent_y in (y - 1, y + 1):
                if not self.clip_bottom <= adjacent_y < self.clip_top:
                    continue
                px = left
                while px <= right:
                    adjacent = adjacent_y * WIDTH + px
                    if not visited[adjacent] and self.pixels[adjacent] == target:
                        pending.append((px, adjacent_y))
                        while px <= right:
                            candidate = adjacent_y * WIDTH + px
                            if visited[candidate] or self.pixels[candidate] != target:
                                break
                            px += 1
                    else:
                        px += 1

    def execute(self, entry_id: int, scale: int = 0, mirrors: int = 0, stack: tuple = ()) -> None:
        if entry_id >= len(self.commands):
            raise CpcError(f"missing CPC subroutine {entry_id}")
        if entry_id in stack or len(stack) > 10:
            raise CpcError("CPC subroutine cycle or excessive nesting")

        for opcode, args in self.commands[entry_id]:
            family = opcode & 14
            if family == 0:
                pen = ((opcode >> 7) & 1) | ((opcode & 1) << 1)
                if opcode & 16:
                    self.paper = pen
                else:
                    self.ink = pen
            elif family == 2:
                left = args[0] + (256 if opcode & 128 else 0)
                top = args[1]
                glyph = args[2]
                for gy, row_bits in enumerate(self.source.font[glyph * 8:glyph * 8 + 8]):
                    for gx in range(8):
                        self._put(left + gx, top - gy,
                                  self.ink if row_bits & (128 >> gx) else self.paper)
            elif family == 4:
                child_scale = ((opcode << 2) | (opcode >> 6)) & 7
                self.execute(args[0], child_scale, mirrors ^ (opcode & 48), stack + (entry_id,))
                self.x &= ~1
                self.y &= ~1
            elif family == 6:
                self.x = (args[0] + (256 if opcode & 128 else 0)) * 2
                self.y = args[1] * 2
                if opcode & 64:
                    self._put(*self._pixel(self.x, self.y), self.ink)
            elif family == 8:
                start = self._pixel(self.x, self.y)
                dx, dy = self._delta(opcode, args, scale, mirrors, compact=True)
                self.x += dx
                self.y += dy
                end = self._pixel(self.x, self.y)
                if opcode & 64:
                    self._line(start, end)
            elif family in (10, 12):
                dx, dy = self._delta(opcode, args, scale, mirrors)
                seed_x, seed_y = self._pixel(self.x + dx, self.y + dy)
                if family == 10:
                    self._fill(seed_x, seed_y, None, self.paper)
                else:
                    glyph = args[2]
                    background = (opcode & 1) | ((opcode >> 5) & 2)
                    self._fill(seed_x, seed_y, glyph, background)
            else:
                # Interpret the physical CPC memory rectangle independently
                # of the BBC converter's helper.
                address = args[0] | (args[1] << 8)
                if not 0xC000 <= address <= 0xFFFF:
                    raise CpcError("invalid CPC block address")
                offset = address - 0xC000
                scanline = offset // 2048
                row, column = divmod(offset % 2048, 80)
                left, top = column * 4, HEIGHT - 1 - (row * 8 + scanline)
                height, width_bytes = args[2:]
                if not height or not width_bytes or left + width_bytes * 4 > WIDTH or top - height + 1 < 0:
                    raise CpcError("invalid CPC block extent")
                for y in range(top - height + 1, top + 1):
                    for x in range(left, left + width_bytes * 4):
                        self._put(x, y, self.ink)

    def frame(self, picture_id: int) -> CpcFrame:
        record = self.source.records[picture_id]
        line, column, height, width = record[4:]
        self.clip_left = column * 8
        self.clip_right = self.clip_left + width * 8
        self.clip_top = HEIGHT - line * 8
        self.clip_bottom = self.clip_top - height * 8
        palette = []
        for pen, value in enumerate(record[:4]):
            value &= 127
            if 64 <= value <= 90:
                value = self.source.text_palette[pen]
            palette.append(firmware_colour(value))
        self.palette = tuple(palette)
        self.execute(picture_id)
        rgb = bytearray()
        for top_row in range(HEIGHT):
            y = HEIGHT - 1 - top_row
            for pen in self.pixels[y * WIDTH:(y + 1) * WIDTH]:
                rgb.extend(BBC_RGB[self.palette[pen]])
        return CpcFrame(WIDTH, HEIGHT, bytes(rgb), self.palette)


def render_source_picture(source: CpcDatabase, picture_id: int) -> CpcFrame:
    if not 0 <= picture_id < len(source.records):
        raise CpcError(f"CPC picture ID {picture_id} does not exist")
    if source.records[picture_id][0] & 128:
        raise CpcError(f"CPC entry {picture_id} is a subroutine, not a location picture")
    return _CpcPicture(source).frame(picture_id)


def compare_source_to_bdg(
    source_frame: CpcFrame, bundle_data: bytes, picture_id: int
) -> tuple[int, RenderedFrame, bytes]:
    """Return differing RGB pixel count, BDG frame, and a red/black diff PNG."""
    converted = render_picture(validate_bytes(bundle_data), picture_id)
    source_rgb = source_frame.padded_rgb()
    actual_rgb = converted.to_rgb()
    differing = bytearray()
    count = 0
    for pos in range(0, len(source_rgb), 3):
        differs = source_rgb[pos:pos + 3] != actual_rgb[pos:pos + 3]
        if differs:
            differing.extend((255, 0, 0))
            count += 1
        else:
            differing.extend((0, 0, 0))
    return count, converted, encode_png(WIDTH, PADDED_HEIGHT, bytes(differing))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="original CPC graphics database")
    parser.add_argument("output", type=Path, help="native CPC PNG output")
    parser.add_argument("--picture", required=True, type=int, help="location picture ID")
    parser.add_argument("--compare-bdg", type=Path, help="also compare with a converted BDG")
    parser.add_argument("--diff", type=Path, help="write a red-on-black difference image")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    targets = (args.output,) + ((args.diff,) if args.diff else ())
    if not args.force and any(path.exists() for path in targets):
        parser.error("output already exists; use --force to replace it")
    try:
        source = read_cpc(args.source.read_bytes())
        frame = render_source_picture(source, args.picture)
        args.output.write_bytes(frame.to_png())
        if args.compare_bdg:
            count, _, diff = compare_source_to_bdg(
                frame, args.compare_bdg.read_bytes(), args.picture
            )
            if args.diff:
                args.diff.write_bytes(diff)
            print(
                f"CPC picture {args.picture}: {count} of {WIDTH * PADDED_HEIGHT} "
                "pixels differ from BDG"
            )
    except (CpcError, BdgError, OSError) as error:
        parser.exit(1, f"source rendering failed: {error}\n")
    print(f"Rendered original CPC picture {args.picture} to {args.output}")


if __name__ == "__main__":
    main()
