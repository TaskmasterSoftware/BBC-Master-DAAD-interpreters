"""Reader and validator for the BBC DAAD V3 B3R1 raster pack."""

from __future__ import annotations

from dataclasses import dataclass


HEADER_SIZE = 16
ENTRY_SIZE = 16
MODE_LIMITS = {
    1: (320, 256, 4, 4),
    2: (160, 96, 2, 16),
}


class RasterPackError(ValueError):
    """A B3R1 pack or one of its picture streams is malformed."""


@dataclass(frozen=True)
class RasterPicture:
    picture_id: int
    mode: int
    width: int
    height: int
    palette: bytes
    rows: tuple[bytes, ...]


@dataclass(frozen=True)
class RasterPack:
    file_size: int
    pictures: tuple[RasterPicture, ...]

    def picture(self, picture_id: int) -> RasterPicture | None:
        return next((picture for picture in self.pictures
                     if picture.picture_id == picture_id), None)


def _u16(data: bytes, offset: int) -> int:
    return data[offset] | data[offset + 1] << 8


def decode_row(encoded: bytes, expected_size: int) -> bytes:
    """Decode one scanline, requiring exact input consumption and expansion."""
    if not 0 <= expected_size <= 80:
        raise RasterPackError("row output exceeds the 80-byte buffer")
    output = bytearray()
    cursor = 0
    while cursor < len(encoded):
        token = encoded[cursor]
        cursor += 1
        count = (token & 0x7F) + 1
        if len(output) + count > expected_size:
            raise RasterPackError("row expands past its declared width")
        if token < 0x80:
            if cursor + count > len(encoded):
                raise RasterPackError("truncated literal run")
            output.extend(encoded[cursor:cursor + count])
            cursor += count
        else:
            if cursor >= len(encoded):
                raise RasterPackError("truncated repeated run")
            output.extend((encoded[cursor],) * count)
            cursor += 1
    if len(output) != expected_size:
        raise RasterPackError("row expands to fewer bytes than its declared width")
    return bytes(output)


def validate_bytes(data: bytes | bytearray | memoryview) -> RasterPack:
    """Validate the full file, directory, extents, palettes, and every row."""
    raw = bytes(data)
    if len(raw) < HEADER_SIZE:
        raise RasterPackError("file is shorter than the B3R1 header")
    if raw[:4] != b"B3R1":
        raise RasterPackError("invalid B3R1 magic")
    if raw[4] != 1 or raw[5] != 0 or raw[12:16] != b"\0\0\0\0":
        raise RasterPackError("unsupported version, flags, or reserved header bytes")
    count = _u16(raw, 6)
    directory = _u16(raw, 8)
    declared_size = _u16(raw, 10)
    if directory != HEADER_SIZE:
        raise RasterPackError("directory offset must be 16")
    if declared_size != len(raw) or not 1 <= declared_size <= 0xFFFF:
        raise RasterPackError("declared file length does not match the file")
    directory_end = directory + count * ENTRY_SIZE
    if directory_end > len(raw):
        raise RasterPackError("directory extends past the file")

    metadata_end = directory_end
    ranges: list[tuple[int, int, str, int]] = []
    pictures: list[RasterPicture] = []
    previous_id = -1
    for index in range(count):
        entry = directory + index * ENTRY_SIZE
        picture_id, mode = raw[entry], raw[entry + 1]
        width, height = _u16(raw, entry + 2), _u16(raw, entry + 4)
        palette_offset = _u16(raw, entry + 6)
        rows_offset = _u16(raw, entry + 8)
        rows_length = _u16(raw, entry + 10)
        if raw[entry + 12:entry + 16] != b"\0\0\0\0":
            raise RasterPackError("directory reserved bytes must be zero")
        if picture_id == 255 or picture_id <= previous_id:
            raise RasterPackError("picture IDs must be unique and ascending")
        previous_id = picture_id
        if mode not in MODE_LIMITS:
            raise RasterPackError("unsupported picture mode")
        max_width, max_height, pixels_per_byte, palette_count = MODE_LIMITS[mode]
        if not 0 < width <= max_width or not 0 < height <= max_height:
            raise RasterPackError("picture dimensions exceed the selected mode")
        if width % pixels_per_byte:
            raise RasterPackError("picture width is not byte-aligned")
        row_size = width // pixels_per_byte
        if row_size > 80:
            raise RasterPackError("row output exceeds the 80-byte buffer")
        palette_end = palette_offset + palette_count
        rows_end = rows_offset + rows_length
        if palette_offset < metadata_end or palette_end > len(raw):
            raise RasterPackError("palette extent overlaps metadata or leaves the file")
        if rows_offset < metadata_end or rows_end > len(raw):
            raise RasterPackError("row data extent overlaps metadata or leaves the file")
        palette = raw[palette_offset:palette_end]
        if any(colour > 7 for colour in palette):
            raise RasterPackError("palette colours must be physical ULA values 0..7")

        cursor = rows_offset
        rows: list[bytes] = []
        for _ in range(height):
            if cursor + 2 > rows_end:
                raise RasterPackError("missing row length word")
            encoded_length = _u16(raw, cursor)
            cursor += 2
            if encoded_length > rows_end - cursor:
                raise RasterPackError("row stream crosses its declared extent")
            rows.append(decode_row(raw[cursor:cursor + encoded_length], row_size))
            cursor += encoded_length
        if cursor != rows_end:
            raise RasterPackError("unused bytes remain in the picture row extent")
        ranges.extend(((palette_offset, palette_end, "palette", mode),
                       (rows_offset, rows_end, "row data", mode)))
        pictures.append(RasterPicture(
            picture_id, mode, width, height, palette, tuple(rows),
        ))

    # Collapse only exact same-mode palette aliases, never row-data aliases.
    palettes = {extent for extent in ranges if extent[2] == "palette"}
    # Keep row ranges in a list so duplicate row extents remain invalid.
    ranges = list(palettes) + [extent for extent in ranges if extent[2] == "row data"]
    ranges.sort()
    for previous, current in zip(ranges, ranges[1:]):
        if current[0] < previous[1]:
            raise RasterPackError(
                f"{previous[2]} and {current[2]} extents overlap"
            )
    return RasterPack(declared_size, tuple(pictures))
