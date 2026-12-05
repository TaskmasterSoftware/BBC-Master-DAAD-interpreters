"""Convert 8-bit PNGs into BBC V3 B3R1 MODE 1, MODE 2 or mixed picture packs."""

from __future__ import annotations

import argparse
import json
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from tools.daad_v3_raster import validate_bytes


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
DEFAULT_PALETTE = (0, 7, 3, 4)
DEFAULT_MODE2_PALETTE = (0, 7, 1, 2, 3, 4, 5, 6) * 2
ULA_RGB = {
    0: (0, 0, 0),
    1: (255, 0, 0),
    2: (0, 255, 0),
    3: (255, 255, 0),
    4: (0, 0, 255),
    5: (255, 0, 255),
    6: (0, 255, 255),
    7: (255, 255, 255),
}


class RasterConvertError(ValueError):
    """The source PNG or MODE 1 image cannot be converted."""


@dataclass(frozen=True)
class ConversionReport:
    source_bytes: int
    packed_bytes: int
    uncompressed_screen_size: int


def _paeth(left: int, up: int, upper_left: int) -> int:
    estimate = left + up - upper_left
    distances = (abs(estimate - left), abs(estimate - up),
                 abs(estimate - upper_left))
    return (left, up, upper_left)[distances.index(min(distances))]


def read_png(path: str | Path) -> tuple[int, int, tuple[tuple[int, int, int], ...]]:
    """Read non-interlaced 8-bit grayscale, RGB, indexed, or RGBA PNG pixels."""
    raw = Path(path).read_bytes()
    if not raw.startswith(PNG_SIGNATURE):
        raise RasterConvertError("input is not a PNG file")

    width = height = bit_depth = colour_type = interlace = None
    palette: list[tuple[int, int, int]] = []
    transparency: bytes | None = None
    compressed = bytearray()
    offset = len(PNG_SIGNATURE)
    saw_header = saw_end = False
    while offset < len(raw):
        if offset + 12 > len(raw):
            raise RasterConvertError("truncated PNG chunk")
        length = int.from_bytes(raw[offset:offset + 4], "big")
        chunk_type = raw[offset + 4:offset + 8]
        end = offset + 12 + length
        if end > len(raw):
            raise RasterConvertError("PNG chunk extends past end of file")
        payload = raw[offset + 8:offset + 8 + length]
        expected_crc = int.from_bytes(raw[offset + 8 + length:end], "big")
        actual_crc = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise RasterConvertError("PNG chunk checksum mismatch")
        offset = end

        if chunk_type == b"IHDR":
            if saw_header or length != 13:
                raise RasterConvertError("invalid PNG header")
            width, height, bit_depth, colour_type, compression, filtering, interlace = (
                struct.unpack(">IIBBBBB", payload)
            )
            if not width or not height:
                raise RasterConvertError("PNG dimensions must be nonzero")
            if width > 320 or height > 256:
                raise RasterConvertError("MODE 1 PNG dimensions must not exceed 320x256")
            if compression != 0 or filtering != 0:
                raise RasterConvertError("unsupported PNG compression or filter method")
            saw_header = True
        elif chunk_type == b"PLTE":
            if length == 0 or length % 3 or length > 768:
                raise RasterConvertError("invalid PNG palette")
            palette = [tuple(payload[i:i + 3]) for i in range(0, length, 3)]
        elif chunk_type == b"tRNS":
            transparency = payload
        elif chunk_type == b"IDAT":
            if not saw_header:
                raise RasterConvertError("PNG image data precedes its header")
            compressed.extend(payload)
        elif chunk_type == b"IEND":
            if length != 0:
                raise RasterConvertError("invalid PNG end chunk")
            saw_end = True
            break
        elif chunk_type[0] & 0x20 == 0:
            raise RasterConvertError(
                f"unsupported critical PNG chunk {chunk_type.decode('ascii', 'replace')}"
            )

    if not saw_header or not saw_end:
        raise RasterConvertError("PNG is missing a required header or end chunk")
    assert width is not None and height is not None
    assert bit_depth is not None and colour_type is not None
    assert interlace is not None
    if bit_depth != 8 or interlace != 0:
        raise RasterConvertError("PNG must use 8-bit, non-interlaced pixels")
    channels_by_type = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    if colour_type not in channels_by_type:
        raise RasterConvertError("unsupported PNG colour type")
    if colour_type == 3 and not palette:
        raise RasterConvertError("indexed PNG has no colour palette")
    if transparency is not None:
        if colour_type == 3 and any(value != 255 for value in transparency):
            raise RasterConvertError("transparent PNG pixels are not supported")
        if colour_type in (4, 6):
            raise RasterConvertError("transparent PNG pixels are not supported")
        if colour_type in (0, 2):
            raise RasterConvertError("transparent PNG colour keys are not supported")

    channels = channels_by_type[colour_type]
    stride = width * channels
    try:
        scanlines = zlib.decompress(compressed)
    except zlib.error as error:
        raise RasterConvertError("invalid PNG compressed image data") from error
    if len(scanlines) != height * (stride + 1):
        raise RasterConvertError("PNG decompressed size does not match its dimensions")

    pixels: list[tuple[int, int, int]] = []
    previous = bytearray(stride)
    cursor = 0
    for _ in range(height):
        filter_type = scanlines[cursor]
        cursor += 1
        source = scanlines[cursor:cursor + stride]
        cursor += stride
        row = bytearray(stride)
        for index, value in enumerate(source):
            left = row[index - channels] if index >= channels else 0
            up = previous[index]
            upper_left = previous[index - channels] if index >= channels else 0
            if filter_type == 0:
                predictor = 0
            elif filter_type == 1:
                predictor = left
            elif filter_type == 2:
                predictor = up
            elif filter_type == 3:
                predictor = (left + up) // 2
            elif filter_type == 4:
                predictor = _paeth(left, up, upper_left)
            else:
                raise RasterConvertError("unsupported PNG row filter")
            row[index] = (value + predictor) & 0xFF
        previous = row
        for x in range(width):
            start = x * channels
            if colour_type == 0:
                gray = row[start]
                rgb = (gray, gray, gray)
            elif colour_type == 2:
                rgb = tuple(row[start:start + 3])
            elif colour_type == 3:
                palette_index = row[start]
                if palette_index >= len(palette):
                    raise RasterConvertError("PNG pixel refers to a missing palette entry")
                rgb = palette[palette_index]
            elif colour_type == 4:
                if row[start + 1] != 255:
                    raise RasterConvertError("transparent PNG pixels are not supported")
                gray = row[start]
                rgb = (gray, gray, gray)
            else:
                rgb = tuple(row[start:start + 3])
                if row[start + 3] != 255:
                    raise RasterConvertError("transparent PNG pixels are not supported")
            pixels.append(rgb)
    return width, height, tuple(pixels)


def _nearest_pen(rgb: tuple[int, int, int], palette: tuple[int, ...]) -> int:
    return min(
        range(len(palette)),
        key=lambda pen: sum(
            (rgb[channel] - ULA_RGB[palette[pen]][channel]) ** 2
            for channel in range(3)
        ),
    )


def _pack_mode1_row(pens: tuple[int, ...]) -> bytes:
    if len(pens) % 4:
        raise RasterConvertError("MODE 1 image width must align to four pixels")
    result = bytearray()
    for start in range(0, len(pens), 4):
        packed = 0
        for pixel, pen in enumerate(pens[start:start + 4]):
            packed |= ((pen >> 1) & 1) << (7 - pixel)
            packed |= (pen & 1) << (3 - pixel)
        result.append(packed)
    return bytes(result)


def _pack_mode2_row(pens: tuple[int, ...]) -> bytes:
    if len(pens) % 2:
        raise RasterConvertError("MODE 2 image width must align to two pixels")
    return bytes(
        sum(((pens[start + pixel] >> bit) & 1) << (2 * bit + 1 - pixel)
            for pixel in range(2) for bit in range(4))
        for start in range(0, len(pens), 2)
    )


def encode_row(row: bytes) -> bytes:
    """Encode a row with repeat/literal tokens, preferring smaller literals."""
    encoded = bytearray()
    cursor = 0
    while cursor < len(row):
        run = 1
        while cursor + run < len(row) and row[cursor + run] == row[cursor] and run < 128:
            run += 1
        if run >= 2:
            encoded.extend((0x80 | (run - 1), row[cursor]))
            cursor += run
            continue

        literal_start = cursor
        cursor += 1
        while cursor < len(row) and cursor - literal_start < 128:
            next_run = 1
            while (cursor + next_run < len(row)
                   and row[cursor + next_run] == row[cursor]
                   and next_run < 128):
                next_run += 1
            if next_run >= 2:
                break
            cursor += 1
        literal = row[literal_start:cursor]
        encoded.append(len(literal) - 1)
        encoded.extend(literal)

    # A row must be represented by its smallest available PackBits form.
    literal = bytearray()
    for start in range(0, len(row), 128):
        chunk = row[start:start + 128]
        literal.append(len(chunk) - 1)
        literal.extend(chunk)
    return bytes(encoded) if len(encoded) < len(literal) else bytes(literal)


def build_mode1_pack(
    width: int,
    height: int,
    pixels: tuple[tuple[int, int, int], ...],
    *,
    picture_id: int = 0,
    palette: tuple[int, ...] = DEFAULT_PALETTE,
) -> tuple[bytes, bytes]:
    """Build a one-picture B3R1 pack and return its native screen rows."""
    return build_mode1_pictures(
        ((picture_id, width, height, pixels, palette),),
    )


def build_mode1_pictures(
    pictures: Iterable[
        tuple[int, int, int, tuple[tuple[int, int, int], ...]]
        | tuple[int, int, int, tuple[tuple[int, int, int], ...], tuple[int, ...]]
    ],
    *,
    palette: tuple[int, ...] = DEFAULT_PALETTE,
) -> tuple[bytes, bytes]:
    return build_raster_pictures(pictures, palette=palette, mode=1)


def build_mode2_pack(
    width: int, height: int, pixels: tuple[tuple[int, int, int], ...],
    *, picture_id: int = 0, palette: tuple[int, ...] = DEFAULT_MODE2_PALETTE,
) -> tuple[bytes, bytes]:
    return build_raster_pictures(
        ((picture_id, width, height, pixels, palette),), mode=2, palette=palette,
    )


def build_raster_pictures(
    pictures: Iterable[tuple],
    *, palette: tuple[int, ...] | None = None, mode: int = 1,
) -> tuple[bytes, bytes]:
    """Build a sorted B3R1 pack from (ID, width, height, RGB pixels) images."""
    images = list(pictures)
    if not images:
        raise RasterConvertError("at least one picture is required")
    if mode not in (1, 2):
        raise RasterConvertError("picture mode must be 1 or 2")
    if palette is not None:
        _validate_palette(palette, mode)

    seen_ids: set[int] = set()
    prepared = []
    for image in images:
        picture_mode = mode
        if len(image) == 4:
            picture_id, width, height, pixels = image
            picture_palette = palette
        elif len(image) == 5:
            picture_id, width, height, pixels, picture_palette = image
        elif len(image) == 6:
            picture_id, width, height, pixels, picture_palette, picture_mode = image
        else:
            raise RasterConvertError(
                "picture must include dimensions, pixels, and optional palette"
            )
        if picture_mode not in (1, 2):
            raise RasterConvertError("picture mode must be 1 or 2")
        if picture_palette is None:
            picture_palette = DEFAULT_PALETTE if picture_mode == 1 else DEFAULT_MODE2_PALETTE
        _validate_palette(picture_palette, picture_mode)
        if not 0 <= picture_id <= 254:
            raise RasterConvertError("picture ID must be in the range 0..254")
        if picture_id in seen_ids:
            raise RasterConvertError(f"duplicate picture ID {picture_id}")
        seen_ids.add(picture_id)
        max_width, max_height, alignment = (320, 256, 4) if picture_mode == 1 else (160, 96, 2)
        if not 0 < width <= max_width or width % alignment or not 0 < height <= max_height:
            raise RasterConvertError(
                f"MODE {picture_mode} dimensions must be byte-aligned and at most {max_width}x{max_height}")
        if len(pixels) != width * height:
            raise RasterConvertError("pixel count does not match image dimensions")

        rows = []
        for y in range(height):
            start = y * width
            pens = tuple(
                _nearest_pen(pixel, picture_palette)
                for pixel in pixels[start:start + width]
            )
            rows.append((_pack_mode1_row if picture_mode == 1 else _pack_mode2_row)(pens))
        screen = b"".join(rows)
        row_data = bytearray()
        for row in rows:
            encoded = encode_row(row)
            row_data.extend(len(encoded).to_bytes(2, "little"))
            row_data.extend(encoded)
        prepared.append((
            picture_id, width, height, picture_palette, screen, bytes(row_data), picture_mode,
        ))

    prepared.sort(key=lambda picture: picture[0])
    directory_offset = 16
    metadata_end = directory_offset + len(prepared) * 16
    if metadata_end > 0xFFFF:
        raise RasterConvertError("B3R1 directory exceeds the 65535-byte extent limit")
    palette_offsets: dict[tuple[int, bytes], int] = {}
    palette_keys = {(picture[6], bytes(picture[3])) for picture in prepared}
    file_size = metadata_end + sum(len(key[1]) for key in palette_keys) + sum(
        len(picture[5]) for picture in prepared
    )
    if file_size > 0xFFFF:
        raise RasterConvertError(
            "combined B3R1 pack exceeds the 65535-byte file limit"
        )

    output = bytearray(file_size)
    output[:4] = b"B3R1"
    output[4] = 1
    output[6:8] = len(prepared).to_bytes(2, "little")
    output[8:10] = directory_offset.to_bytes(2, "little")
    output[10:12] = file_size.to_bytes(2, "little")
    cursor = metadata_end
    for index, (
        picture_id, width, height, picture_palette, _screen, row_data, picture_mode,
    ) in enumerate(prepared):
        entry = directory_offset + index * 16
        palette_key = (picture_mode, bytes(picture_palette))
        if palette_key not in palette_offsets:
            palette_offsets[palette_key] = cursor
            output[cursor:cursor + len(picture_palette)] = palette_key[1]
            cursor += len(picture_palette)
        palette_offset = palette_offsets[palette_key]
        rows_offset = cursor
        output[rows_offset:rows_offset + len(row_data)] = row_data
        cursor += len(row_data)
        output[entry:entry + 2] = bytes((picture_id, picture_mode))
        output[entry + 2:entry + 4] = width.to_bytes(2, "little")
        output[entry + 4:entry + 6] = height.to_bytes(2, "little")
        output[entry + 6:entry + 8] = palette_offset.to_bytes(2, "little")
        output[entry + 8:entry + 10] = rows_offset.to_bytes(2, "little")
        output[entry + 10:entry + 12] = len(row_data).to_bytes(2, "little")

    packed = bytes(output)
    validate_bytes(packed)
    return packed, b"".join(picture[4] for picture in prepared)


def convert_png(
    source: str | Path,
    *,
    picture_id: int = 0,
    palette: tuple[int, ...] | None = None,
    mode: int = 1,
) -> tuple[bytes, ConversionReport]:
    """Convert one PNG using the same multi-picture pack path as batch input."""
    return convert_pngs(((picture_id, source),), palette=palette, mode=mode)


def convert_pngs(
    sources: Iterable[
        tuple[int, str | Path]
        | tuple[int, str | Path, tuple[int, ...]]
    ],
    *,
    palette: tuple[int, ...] | None = None,
    mode: int = 1,
) -> tuple[bytes, ConversionReport]:
    """Convert sources into B3R1; optional third tuple item selects each palette."""
    inputs = list(sources)
    if not inputs:
        raise RasterConvertError("at least one picture is required")
    seen_ids: set[int] = set()
    pictures = []
    source_bytes = 0
    for item in inputs:
        picture_mode = mode
        if len(item) == 2:
            picture_id, source = item
            picture_palette = palette
        elif len(item) == 3:
            picture_id, source, picture_palette = item
        elif len(item) == 4:
            picture_id, source, picture_palette, picture_mode = item
        else:
            raise RasterConvertError(
                "source must include a picture ID, PNG path, and optional palette"
            )
        if not 0 <= picture_id <= 254:
            raise RasterConvertError("picture ID must be in the range 0..254")
        if picture_id in seen_ids:
            raise RasterConvertError(f"duplicate picture ID {picture_id}")
        seen_ids.add(picture_id)
        source_path = Path(source)
        width, height, pixels = read_png(source_path)
        source_bytes += source_path.stat().st_size
        pictures.append((picture_id, width, height, pixels, picture_palette, picture_mode))
    pack, screen = build_raster_pictures(pictures, palette=palette, mode=mode)
    return pack, ConversionReport(
        source_bytes=source_bytes,
        packed_bytes=len(pack),
        uncompressed_screen_size=len(screen),
    )


def _parse_picture_arg(value: str) -> tuple[int, Path]:
    try:
        picture_id_text, source_text = value.split("=", 1)
        picture_id = int(picture_id_text, 0)
    except (ValueError, TypeError) as error:
        raise argparse.ArgumentTypeError(
            "picture must be specified as ID=PNG"
        ) from error
    if not 0 <= picture_id <= 254 or not source_text:
        raise argparse.ArgumentTypeError(
            "picture must be specified as an ID from 0..254 and a PNG path"
        )
    return picture_id, Path(source_text)


def _convert_cli_inputs(
    args: argparse.Namespace,
) -> tuple[bytes, ConversionReport, Path]:
    if args.picture:
        if len(args.paths) != 1:
            raise RasterConvertError(
                "with --picture, provide only the output path"
            )
        if args.picture_id is not None:
            raise RasterConvertError(
                "--picture-id cannot be combined with --picture"
            )
        sources = _apply_picture_palettes(
            args.picture, args.picture_palette, args.palette,
        )
        sources = _apply_picture_modes(sources, args.picture_mode, args.mode)
        packed, report = convert_pngs(sources, palette=args.palette, mode=args.mode)
        return packed, report, args.paths[0]
    if len(args.paths) != 2:
        raise RasterConvertError(
            "provide a source PNG and output path, or an output path with --picture"
        )
    source, output = args.paths
    picture_id = args.picture_id or 0
    sources = _apply_picture_palettes(
        [(picture_id, source)], args.picture_palette, args.palette,
    )
    sources = _apply_picture_modes(sources, args.picture_mode, args.mode)
    packed, report = convert_pngs(sources, palette=args.palette, mode=args.mode)
    return packed, report, output


def _validate_palette(palette: tuple[int, ...], mode: int = 1) -> None:
    count = 4 if mode == 1 else 16
    if len(palette) != count or any(not 0 <= colour <= 7 for colour in palette):
        raise RasterConvertError(f"MODE {mode} palette must contain {count} ULA colours 0..7")


def _palette_arg(value: str) -> tuple[int, ...]:
    try:
        result = tuple(int(part, 0) for part in value.split(","))
    except ValueError as error:
        raise argparse.ArgumentTypeError("palette must be four or sixteen comma-separated values") from error
    if len(result) not in (4, 16) or any(not 0 <= colour <= 7 for colour in result):
        raise argparse.ArgumentTypeError(
            "palette must contain four or sixteen ULA colour values 0..7"
        )
    return result


def _picture_palette_arg(value: str) -> tuple[int, tuple[int, ...]]:
    try:
        picture_id_text, palette_text = value.split("=", 1)
        picture_id = int(picture_id_text, 0)
        palette = _palette_arg(palette_text)
    except (ValueError, argparse.ArgumentTypeError) as error:
        raise argparse.ArgumentTypeError(
            "picture palette must be specified as ID=COLOUR,COLOUR,COLOUR,COLOUR"
        ) from error
    if not 0 <= picture_id <= 254:
        raise argparse.ArgumentTypeError("picture palette ID must be in the range 0..254")
    return picture_id, palette


def _apply_picture_palettes(
    sources: Iterable[tuple[int, str | Path]],
    picture_palettes: Iterable[tuple[int, tuple[int, ...]]],
    default_palette: tuple[int, ...],
) -> list[tuple[int, str | Path, tuple[int, ...]]]:
    palette_by_id: dict[int, tuple[int, ...]] = {}
    for picture_id, picture_palette in picture_palettes:
        if picture_id in palette_by_id:
            raise RasterConvertError(f"duplicate palette for picture ID {picture_id}")
        palette_by_id[picture_id] = picture_palette
    sources = list(sources)
    source_ids = {picture_id for picture_id, _source in sources}
    unused_ids = palette_by_id.keys() - source_ids
    if unused_ids:
        unused_id = min(unused_ids)
        raise RasterConvertError(
            f"palette specified for missing picture ID {unused_id}"
        )
    return [
        (picture_id, source, palette_by_id.get(picture_id, default_palette))
        for picture_id, source in sources
    ]


def _picture_mode_arg(value: str) -> tuple[int, int]:
    try:
        picture_id, mode = (int(part, 0) for part in value.split("="))
        if not 0 <= picture_id <= 254 or mode not in (1, 2):
            raise ValueError
        return picture_id, mode
    except ValueError as error:
        raise argparse.ArgumentTypeError("picture mode must be ID=1 or ID=2") from error


def _apply_picture_modes(sources, overrides, default):
    modes = {}
    for picture_id, mode in overrides:
        if picture_id in modes:
            raise RasterConvertError(f"duplicate mode for picture ID {picture_id}")
        modes[picture_id] = mode
    missing = modes.keys() - {item[0] for item in sources}
    if missing:
        raise RasterConvertError(f"mode specified for missing picture ID {min(missing)}")
    return [(*item, modes.get(item[0], default)) for item in sources]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths", type=Path, nargs="+",
        help="legacy SOURCE OUTPUT, or OUTPUT when using --picture",
    )
    parser.add_argument(
        "--picture", type=_parse_picture_arg, action="append", default=[],
        metavar="ID=PNG", help="add one PNG source with its DAAD picture ID",
    )
    parser.add_argument("--picture-id", type=int, choices=range(255))
    parser.add_argument("--mode", type=int, choices=(1, 2), default=1)
    parser.add_argument("--picture-mode", type=_picture_mode_arg, action="append", default=[],
                        metavar="ID=MODE", help="override the mode for one picture")
    parser.add_argument("--palette", type=_palette_arg,
                        help="logical pen mapping: four MODE 1 or sixteen MODE 2 ULA colours")
    parser.add_argument(
        "--picture-palette", type=_picture_palette_arg, action="append", default=[],
        metavar="ID=COLOURS",
        help="override one picture's palette (four or sixteen ULA colours 0..7)",
    )
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    args = parser.parse_args()
    try:
        packed, report, output = _convert_cli_inputs(args)
        if output.exists() and not args.force:
            parser.error(f"{output} already exists; pass --force to replace it")
        output.write_bytes(packed)
    except (OSError, RasterConvertError) as error:
        parser.error(str(error))
    print(json.dumps({
        "source_bytes": report.source_bytes,
        "packed_bytes": report.packed_bytes,
        "uncompressed_screen_size": report.uncompressed_screen_size,
    }, indent=2))


if __name__ == "__main__":
    main()
