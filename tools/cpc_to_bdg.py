"""Convert original DAAD CPC graphics databases into BBC testing bundles.

The original CPC interpreter is authoritative where Builder's guide differs.
Calls are expanded with the source cursor/scale state before mapping to native
BBC pixels. Sub-pixel CPC positions are rounded down only at raster endpoints.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from . import bdg


class CpcError(ValueError):
    """Invalid or unsupported CPC source data."""


@dataclass(frozen=True)
class CpcDatabase:
    streams: tuple[bytes, ...]
    records: tuple[bytes, ...]
    font: bytes
    text_palette: bytes


def read_cpc(raw: bytes) -> CpcDatabase:
    if len(raw) < 128 + 2048 + 32:
        raise CpcError("file is too short for a CPC graphics database")
    header = raw[:128]
    if sum(header[:0x43]) & 0xFFFF != int.from_bytes(header[0x43:0x45], "little"):
        raise CpcError("invalid AMSDOS header checksum")
    size = int.from_bytes(header[0x40:0x43], "little")
    if size != len(raw) - 128 or size != int.from_bytes(header[0x18:0x1A], "little"):
        raise CpcError("AMSDOS data lengths do not match the file")
    data = raw[128:]
    location_size = size - 2048
    load = int.from_bytes(header[0x15:0x17], "little")
    if load + location_size != 0x9E00:
        raise CpcError("location section does not end at CPC address &9E00")
    suffix = data[location_size - 32:location_size]
    count = suffix[29]
    if not count or suffix[27:29] != b"\xff\xff" or suffix[30:] not in (b"\x00\x00", b"\x01\x00"):
        raise CpcError("invalid CPC graphics suffix")
    offsets = tuple(int.from_bytes(suffix[p:p + 2], "little") - load for p in range(15, 27, 2))
    start, pointers, records, terminator, shade, config = offsets
    if (
        start != 0
        or not 0 < pointers < records < terminator < location_size
        or records != pointers + (count + 2) * 2
        or terminator != records + count * 8
        or shade != terminator + 1
        or shade != location_size - 32
        or config != shade + 8
        or data[terminator] != 255
        or data[records - 2:records] != b"\xff\xff"
    ):
        raise CpcError("invalid CPC section addresses or table sizes")
    starts = tuple(
        int.from_bytes(data[pointers + p * 2:pointers + p * 2 + 2], "little") - load
        for p in range(count + 1)
    )
    if starts[0] != 0 or starts[-1] != pointers or any(a >= b for a, b in zip(starts, starts[1:])):
        raise CpcError("invalid CPC stream pointers")
    streams = tuple(data[a:b] for a, b in zip(starts, starts[1:]))
    for index, stream in enumerate(streams):
        decode_stream(stream, index)
    return CpcDatabase(
        streams,
        tuple(data[records + i * 8:records + (i + 1) * 8] for i in range(count)),
        data[location_size:],
        data[config + 1:config + 5],
    )


def decode_stream(stream: bytes, entry_id: int = 0) -> tuple[tuple[int, bytes], ...]:
    commands = []
    position = 0
    while position < len(stream):
        opcode = stream[position]
        family = opcode & 14
        length = (1, 4, 2, 3, 2 if opcode & 1 else 3, 3, 4, 5)[family // 2]
        if position + length > len(stream):
            raise CpcError(f"entry {entry_id}, offset {position}: truncated command")
        if family == 0 and opcode & 64:
            if position != len(stream) - 1:
                raise CpcError(f"entry {entry_id}: data follows END")
            return tuple(commands)
        commands.append((opcode, stream[position + 1:position + length]))
        position += length
    raise CpcError(f"entry {entry_id}: missing END")


def firmware_colour(value: int) -> int:
    """Nearest BBC RGB primary; medium CPC components round upward."""
    value &= 127
    if 64 <= value <= 90:
        raise CpcError("As-text colour must be resolved before palette conversion")
    if not 0 <= value <= 26:
        raise CpcError(f"invalid CPC firmware colour {value}")
    # CPC firmware enumeration is G*9 + R*3 + B, each component 0..2.
    return (2 if value // 9 else 0) | (1 if value // 3 % 3 else 0) | (4 if value % 3 else 0)


def convert(
    source: CpcDatabase, text_font: bytes, *, text_font_width: int = 8,
    outlines_only: bool = False, compact: bool = False,
) -> bytes:
    if len(text_font) != 2048:
        raise CpcError("BBC text font must contain exactly 2048 bytes")
    if text_font_width not in (6, 8):
        raise CpcError("BBC text font cell width must be 6 or 8")
    decoded = tuple(decode_stream(stream, i) for i, stream in enumerate(source.streams))
    entries = []
    for entry_id, record in enumerate(source.records):
        if record[0] & 128:
            continue
        line, column, height, width = record[4:]
        if not height or not width or line + height > 23 or column + width > 40:
            raise CpcError(f"picture {entry_id}: unsupported CPC window")
        palette = []
        for pen, value in enumerate(record[:4]):
            value &= 127
            if 64 <= value <= 90:
                value = source.text_palette[pen]
            palette.append(firmware_colour(value))
        builder = _PictureConverter(source, decoded)
        builder.execute(entry_id)
        stream = b"".join(builder.output) + bdg.encode_end()
        if outlines_only:
            # The originals draw black contours on backgrounds painted by
            # FILL/SHADE. Without those backgrounds, pen 0 would erase the
            # contours on the BBC's cleared black screen. Use visible pen 1
            # for those strokes in this diagnostic variant only.
            stream = b"".join(
                (bdg.encode_set_ink(1) if c.opcode == 8 and c.args == (0,)
                 else stream[c.offset:c.offset + bdg.COMMAND_LENGTHS[c.opcode]])
                for c in bdg._decode_stream(entry_id, stream) if c.opcode not in (5, 6)
            ) + bdg.encode_end()
        entries.append(bdg.Entry(
            entry_id, 0, stream,
            font_id=1, palette=tuple(palette),
            line=line, column=column, height=height, width=width,
        ))
    if not entries:
        raise CpcError("source contains no location pictures")
    result = bdg.build_bundle(
        entries,
        (
            bdg.Font(0, text_font_width, text_font),
            bdg.Font(1, 8, source.font),
        ),
        0,
    )
    return bdg.compact_bundle(result) if compact else result


class _PictureConverter:
    def __init__(self, source: CpcDatabase, decoded: tuple):
        self.source, self.decoded = source, decoded
        self.output: list[bytes] = []
        self.x = self.y = 0  # Original doubled CPC coordinates.
        self.target_point = (0, 0)
        self.ink, self.paper = 1, 0
        self.budget = 0

    @staticmethod
    def target(x: int, y: int) -> tuple[int, int]:
        # Keep the 184-row CPC viewport top-aligned; BBC has 72 extra rows.
        return (x // 2, y // 2 + 72)

    def move(self, point: tuple[int, int]) -> None:
        if point == self.target_point:
            return
        x, y = point
        if 0 <= x <= 319 and 0 <= y <= 255:
            self.output.append(bdg.encode_move_abs(x, y))
            self.target_point = point
            return
        while self.target_point != point:
            px, py = self.target_point
            dx, dy = max(-256, min(255, x - px)), max(-256, min(255, y - py))
            self.output.append(bdg.encode_move_rel(dx, dy))
            self.target_point = (px + dx, py + dy)

    def line(self, point: tuple[int, int]) -> None:
        start_x, start_y = self.target_point
        dx, dy = point[0] - start_x, point[1] - start_y
        steps = max(1, (abs(dx) + 254) // 255, (abs(dy) + 254) // 255)
        for step in range(1, steps + 1):
            next_point = (start_x + dx * step // steps, start_y + dy * step // steps)
            px, py = self.target_point
            self.output.append(bdg.encode_line_rel(next_point[0] - px, next_point[1] - py))
            self.target_point = next_point

    def fill_at(
        self,
        seed: tuple[int, int],
        source_delta: tuple[int, int],
        *,
        glyph: int | None = None,
    ) -> None:
        """Emit a CPC fill without changing the source drawstring cursor."""
        base = self.target(self.x, self.y)
        self.move(base)
        source_dx, source_dy = source_delta
        base_pixel = (self.x // 2, self.y // 2)
        seed_pixel = (
            (self.x + source_dx) // 2,
            (self.y + source_dy) // 2,
        )
        pixel_dx = seed_pixel[0] - base_pixel[0]
        dx = pixel_dx
        dy = seed_pixel[1] - base_pixel[1]
        if -256 <= dx <= 255 and -256 <= dy <= 255:
            command = (
                bdg.encode_fill_rel(dx, dy)
                if glyph is None
                else bdg.encode_shade_rel(dx, dy, glyph)
            )
            self.output.append(command)
            return

        # BDG fill deltas are signed nine-bit fields. For a farther CPC seed, position
        # at the seed for the fill and restore the original base cursor.
        self.move(seed)
        self.output.append(
            bdg.encode_fill_rel(0, 0)
            if glyph is None
            else bdg.encode_shade_rel(0, 0, glyph)
        )
        self.move(base)

    @staticmethod
    def delta(opcode: int, args: bytes, scale: int, mirrors: int, compact: bool = False) -> tuple[int, int]:
        if compact and opcode & 1:
            x, y = args[0] >> 4, args[0] & 15
        else:
            x, y = args[0] + (256 if opcode & 128 else 0), args[1]
        signs = opcode ^ mirrors
        x, y = x * (-2 if signs & 32 else 2), y * (-2 if signs & 16 else 2)
        return ((x * scale) // 8, (y * scale) // 8) if scale else (x, y)

    def execute(self, entry_id: int, scale: int = 0, mirrors: int = 0, stack: tuple = ()) -> None:
        if entry_id >= len(self.decoded):
            raise CpcError(f"missing CPC subroutine {entry_id}")
        if entry_id in stack or len(stack) > 10:
            raise CpcError("CPC subroutine cycle or excessive nesting")
        for opcode, args in self.decoded[entry_id]:
            self.budget += 1
            if self.budget > 65535:
                raise CpcError("expanded CPC picture exceeds the command budget")
            family = opcode & 14
            if family == 0:
                pen = ((opcode >> 7) & 1) | ((opcode & 1) << 1)
                if opcode & 16:
                    self.paper = pen
                    self.output.append(bdg.encode_set_paper(pen))
                else:
                    self.ink = pen
                    self.output.append(bdg.encode_set_ink(pen))
            elif family == 2:
                # Original &18F4: save GRA cursor, move to the command's
                # absolute pixel position, GRA WR CHAR, then restore cursor.
                x = args[0] + (256 if opcode & 128 else 0)
                self.output.append(bdg.encode_text(args[2], x, args[1] + 72))
            elif family == 4:
                child_scale = ((opcode << 2) | (opcode >> 6)) & 7
                self.execute(args[0], child_scale, mirrors ^ (opcode & 48), stack + (entry_id,))
                # The original interpreter clears half-pixel cursor bits on return.
                self.x &= ~1
                self.y &= ~1
                self.move(self.target(self.x, self.y))
            elif family == 6:
                self.x, self.y = (args[0] + (256 if opcode & 128 else 0)) * 2, args[1] * 2
                point = self.target(self.x, self.y)
                self.move(point)
                if opcode & 64:
                    if not (0 <= point[0] <= 319 and 0 <= point[1] <= 255):
                        raise CpcError("absolute CPC plot outside BDG coordinate range")
                    self.output.append(bdg.encode_plot_abs(*point))
            elif family == 8:
                self.move(self.target(self.x, self.y))
                dx, dy = self.delta(opcode, args, scale, mirrors, compact=True)
                self.x, self.y = self.x + dx, self.y + dy
                if opcode & 64:
                    self.line(self.target(self.x, self.y))
                else:
                    self.move(self.target(self.x, self.y))
            elif family in (10, 12):
                dx, dy = self.delta(opcode, args, scale, mirrors)
                seed = self.target(self.x + dx, self.y + dy)
                if family == 10:
                    self.fill_at(seed, (dx, dy))
                else:
                    glyph = args[2]
                    rows = self.source.font[glyph * 8:glyph * 8 + 8]
                    if any((row >> 4) != (row & 15) for row in rows):
                        raise CpcError(f"CPC shade glyph {glyph} contains multicolour pixels, unsupported by BDG")
                    background = (opcode & 1) | ((opcode >> 5) & 2)
                    self.output.append(bdg.encode_set_paper(background))
                    self.fill_at(seed, (dx, dy), glyph=glyph)
                    self.output.append(bdg.encode_set_paper(self.paper))
                # FILL/SHADE do not move the CPC base cursor.
            else:
                # Original &1A41 passes the stored screen address and extent
                # directly to SCR FILL BOX. Decode that already-rounded box;
                # do not snap it again to a text-character grid.
                left, top, right, bottom = decode_block(args)
                base = self.target_point
                self.move((left, top + 72))
                self.output.append(bdg.encode_block_to(right, bottom + 72))
                self.move(base)


def decode_block(args: bytes) -> tuple[int, int, int, int]:
    """Return CPC pixel bounds (left, top, right, bottom), bottom-origin Y."""
    address = int.from_bytes(args[:2], "little")
    if not 0xC000 <= address <= 0xFFFF:
        raise CpcError("CPC BLOCK screen address is outside &C000..&FFFF")
    offset = address - 0xC000
    scanline, row_offset = divmod(offset, 2048)
    char_row, byte_column = divmod(row_offset, 80)
    height, byte_width = args[2:]
    left, top_row = byte_column * 4, char_row * 8 + scanline
    if not height or not byte_width or left + byte_width * 4 > 320 or top_row + height > 184:
        raise CpcError("CPC BLOCK has empty or out-of-viewport bounds")
    return left, 183 - top_row, left + byte_width * 4 - 1, 184 - top_row - height


def build_viewer_ddb(picture_ids: tuple[int, ...], title: str) -> bytes:
    """Make a tiny Process-0 slideshow; a key advances, last key returns to BASIC."""
    if not picture_ids or len(picture_ids) > 255 or any(not 0 <= i <= 255 for i in picture_ids):
        raise CpcError("viewer needs 1..255 byte-sized picture IDs")
    data = bytearray(60)
    data[:8] = bytes((3, 0x10, 0, 0, 0, len(picture_ids), 17, 1))

    def pointer(offset: int) -> bytes:
        return (0x8400 + offset).to_bytes(2, "little")

    def store(payload: bytes) -> int:
        offset = len(data)
        data.extend(payload)
        return offset

    def text(value: str) -> int:
        return store(bytes(c ^ 255 for c in value.encode("ascii")) + b"\xf5")

    data[22:24] = pointer(store(b"\x00"))  # Empty vocabulary.
    empty = text("")
    messages = [text(f"{title}: picture {i}.") for i in picture_ids]
    prompt = text("Press a key for next, last key exits.")
    data[16:18] = pointer(store(b"".join(pointer(p) for p in messages)))
    data[18:20] = pointer(store(b"".join(pointer(prompt if i == 16 else empty) for i in range(17))))
    streams = []
    for index, picture_id in enumerate(picture_ids):
        # Full-window clear before drawing; messages stay below the source art.
        stream = bytes((
            78, 0, 82, 0, 0, 107, 32, 40, 29,
            78, 1, 82, 15, 0, 107, 17, 40,
            38, index, 78, 0, 84, picture_id, 28, 0, 78, 1, 24,
        ))
        if index == len(picture_ids) - 1:
            stream += bytes((22,))  # DONE returns from Process 0.
        streams.append(store(stream + b"\xff"))
    table = store(b"".join(b"\xff\xff" + pointer(p) for p in streams) + b"\x00")
    data[10:12] = pointer(store(pointer(table)))
    data[32:34] = pointer(len(data))
    return bytes(data)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--font", type=Path, required=True, help="2048-byte ordinary-text font (retained separately from the CPC picture font)")
    parser.add_argument("--font-cell-width", type=int, choices=(6, 8), default=8, help="source font's declared cell width (default: 8)")
    parser.add_argument("--viewer", type=Path, help="also write a picture-slideshow test DDB")
    parser.add_argument("--outlines-only", action="store_true", help="omit FILL/SHADE for native line-drawing tests")
    parser.add_argument("--compact", action="store_true", help="losslessly factor repeated converted commands; never replace fonts")
    parser.add_argument("--size-report", action="store_true", help="report and enforce the combined Master loading limit")
    parser.add_argument("--database", type=Path, help="DDB to include in size checks (otherwise the viewer, if requested)")
    parser.add_argument("--banks", type=int, default=4, help="available 16 KB RAM banks, 1..4")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.output.exists() and not args.force:
        parser.error("output already exists; use --force to replace it")
    if args.viewer and args.viewer.exists() and not args.force:
        parser.error("viewer output already exists; use --force to replace it")
    if args.viewer and args.database:
        parser.error("use either --viewer or --database, not both")
    try:
        result = convert(
            read_cpc(args.source.read_bytes()),
            args.font.read_bytes(),
            text_font_width=args.font_cell_width,
            outlines_only=args.outlines_only,
        )
        original_size = len(result)
        if args.compact:
            result = bdg.compact_bundle(result)
        bundle = bdg.validate_bytes(result)
        viewer = build_viewer_ddb(
            tuple(e.entry_id for e in bundle.entries if e.kind == 0), args.output.stem
        ) if args.viewer else None
        report = bdg.size_report(
            len(result), args.database.stat().st_size if args.database else len(viewer or b""),
            available_banks=args.banks, saved_bytes=original_size - len(result),
        )
        if args.size_report or args.compact or args.database or args.banks != 4:
            print(report)
            report.require_fit()
        args.output.write_bytes(result)
        if args.viewer:
            args.viewer.write_bytes(viewer)
    except (CpcError, bdg.BdgError, OSError) as error:
        parser.exit(1, f"conversion failed: {error}\n")
    bundle = bdg.validate_bytes(result)
    print(f"Wrote {sum(e.kind == 0 for e in bundle.entries)} pictures, {len(result)} bytes: {args.output}")


if __name__ == "__main__":
    main()
