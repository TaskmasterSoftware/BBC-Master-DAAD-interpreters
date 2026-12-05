import unittest
import struct
import zlib

from tools.bdg import BdgError, CommandStreamBuilder, Entry, Font, build_bundle, validate_bytes
from tools.bdg_render import render_bytes, render_picture


def make_font() -> Font:
    bitmap = bytearray(2048)
    bitmap[0x41 * 8] = 0x80  # glyph A: one pixel at its top-left
    return Font(font_id=0, cell_width=6, bitmap=bytes(bitmap))


def make_picture_bundle(stream: bytes, **overrides: object) -> bytes:
    values: dict[str, object] = {
        "entry_id": 0,
        "kind": 0,
        "stream": stream,
    }
    values.update(overrides)
    return build_bundle((Entry(**values),), (make_font(),), default_text_font_id=0)


class BdgRenderTests(unittest.TestCase):
    def test_renders_plot_to_bottom_left_and_encodes_png(self) -> None:
        stream = CommandStreamBuilder().move_abs(0, 0).plot_abs(0, 0).finish()
        frame = render_bytes(make_picture_bundle(stream), picture_id=0)
        bottom_left = (frame.height - 1) * frame.width

        self.assertEqual((frame.width, frame.height), (320, 256))
        self.assertEqual(frame.pixels[bottom_left], 1)
        self.assertEqual(frame.pixels[0], 0)
        self.assertEqual(frame.to_rgb()[bottom_left * 3 : bottom_left * 3 + 3], b"\xff\xff\xff")
        png = frame.to_png()
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", png[16:24]), (320, 256))
        compressed = bytearray()
        cursor = 8
        while cursor < len(png):
            length = struct.unpack(">I", png[cursor : cursor + 4])[0]
            tag = png[cursor + 4 : cursor + 8]
            payload_start = cursor + 8
            payload_end = payload_start + length
            payload = png[payload_start:payload_end]
            crc = struct.unpack(">I", png[payload_end : payload_end + 4])[0]
            self.assertEqual(crc, zlib.crc32(tag + payload) & 0xFFFFFFFF)
            if tag == b"IDAT":
                compressed.extend(payload)
            cursor = payload_end + 4
            if tag == b"IEND":
                break
        raw_scanlines = zlib.decompress(compressed)
        self.assertEqual(len(raw_scanlines), 256 * (1 + 320 * 3))
        self.assertEqual(raw_scanlines[0], 0)

    def test_clips_drawing_to_picture_window(self) -> None:
        stream = CommandStreamBuilder().plot_abs(0, 0).finish()
        bundle = make_picture_bundle(
            stream,
            line=31,
            column=1,
            height=1,
            width=1,
        )
        frame = render_bytes(bundle, picture_id=0)
        self.assertEqual(frame.pixels[(frame.height - 1) * frame.width], 0)

    def test_native_coordinates_reach_all_screen_edges(self) -> None:
        stream = (
            CommandStreamBuilder()
            .plot_abs(0, 255)
            .plot_abs(319, 0)
            .finish()
        )
        frame = render_bytes(make_picture_bundle(stream), picture_id=0)

        self.assertEqual(frame.pixels[0], 1)
        self.assertEqual(frame.pixels[(frame.height - 1) * frame.width + frame.width - 1], 1)

    def test_renders_all_four_logical_colours(self) -> None:
        stream = (
            CommandStreamBuilder()
            .set_ink(1)
            .plot_abs(0, 0)
            .set_ink(2)
            .plot_abs(1, 0)
            .set_ink(3)
            .plot_abs(2, 0)
            .finish()
        )
        frame = render_bytes(make_picture_bundle(stream), picture_id=0)
        bottom_left = (frame.height - 1) * frame.width

        self.assertEqual(frame.pixels[bottom_left : bottom_left + 4], bytes((1, 2, 3, 0)))
        rgb = frame.to_rgb()
        self.assertEqual(rgb[bottom_left * 3 : bottom_left * 3 + 3], b"\xff\xff\xff")
        self.assertEqual(rgb[bottom_left * 3 + 3 : bottom_left * 3 + 6], b"\xff\xff\x00")
        self.assertEqual(rgb[bottom_left * 3 + 6 : bottom_left * 3 + 9], b"\x00\x00\xff")

    def test_subroutine_only_bundle_has_no_renderable_picture(self) -> None:
        placeholder = Entry(
            entry_id=0,
            kind=1,
            stream=b"\x00",
            palette=(0, 0, 0, 0),
            initial_ink=0,
            initial_paper=0,
            line=0,
            column=0,
            height=0,
            width=0,
        )
        bundle = validate_bytes(build_bundle((placeholder,), (make_font(),), 0))

        with self.assertRaisesRegex(BdgError, "not a location picture"):
            render_picture(bundle, picture_id=0)

    def test_fills_four_connected_interior(self) -> None:
        stream = (
            CommandStreamBuilder()
            .move_abs(4, 4)
            .line_rel(16, 0)
            .line_rel(0, 16)
            .line_rel(-16, 0)
            .line_rel(0, -16)
            .fill_rel(8, 8)
            .finish()
        )
        frame = render_bytes(make_picture_bundle(stream), picture_id=0)
        inside = (255 - 12) * frame.width + 15
        outside = (255 - 0) * frame.width + 0
        self.assertEqual(frame.pixels[inside], 1)
        self.assertEqual(frame.pixels[outside], 0)

    def test_text_uses_all_eight_graphics_columns(self) -> None:
        stream = CommandStreamBuilder().text(0x41, 0, 255).finish()
        frame = render_bytes(make_picture_bundle(stream), picture_id=0)
        self.assertEqual(frame.pixels[0], 1)
        self.assertEqual(frame.pixels[1], 0)

    def test_shade_uses_full_glyph_pattern_and_screen_alignment(self) -> None:
        stream = CommandStreamBuilder().move_abs(0, 255).shade_rel(0, 0, 0x41).finish()
        frame = render_bytes(make_picture_bundle(stream), picture_id=0)
        self.assertEqual(frame.pixels[0], 1)
        self.assertEqual(frame.pixels[1], 0)

    def test_subroutine_mirror_applies_to_relative_movement(self) -> None:
        picture = Entry(
            entry_id=0,
            kind=0,
            stream=(
                CommandStreamBuilder()
                .move_abs(8, 8)
                .call_subroutine(1, scale_code=0, mirror_flags=1)
                .finish()
            ),
        )
        subroutine = Entry(
            entry_id=1,
            kind=1,
            stream=CommandStreamBuilder().move_rel(8, 0).line_rel(0, 8).finish(),
            palette=(0, 0, 0, 0),
            initial_ink=0,
            initial_paper=0,
            line=0,
            column=0,
            height=0,
            width=0,
        )
        bundle = validate_bytes(build_bundle((picture, subroutine), (make_font(),), 0))
        frame = render_picture(bundle, picture_id=0)
        # Pixel x=0, y=12 is in the vertical line after the mirrored move.
        self.assertEqual(frame.pixels[(255 - 12) * frame.width], 1)
        self.assertEqual(bundle.entries[1].kind, 1)


if __name__ == "__main__":
    unittest.main()
