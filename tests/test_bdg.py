import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.bdg import (
    DRAW_INVERSE,
    DRAW_OVER,
    MIRROR_X,
    MIRROR_Y,
    BdgError,
    CommandStreamBuilder,
    Entry,
    Font,
    build_bundle,
    encode_block_to,
    encode_call_subroutine,
    encode_end,
    encode_fill_rel,
    encode_line_rel,
    encode_move_abs,
    encode_move_rel,
    encode_plot_abs,
    encode_set_ink,
    encode_set_paper,
    encode_shade_rel,
    encode_text,
    _run_cli,
    _decode_stream,
    validate_bytes,
)


SAMPLE_STREAM = bytes.fromhex("01 00 00 02 00 00 00")
END = b"\x00"


def sample_bundle() -> bytes:
    font = Font(font_id=0, cell_width=6, bitmap=bytes(2048))
    picture = Entry(entry_id=0, kind=0, stream=SAMPLE_STREAM)
    return build_bundle((picture,), (font,), default_text_font_id=0)


class BdgFormatTests(unittest.TestCase):
    def test_packed_ninth_bits_and_flags_round_trip_without_larger_commands(self):
        for x in (0, 127, 128, 255, 256, 319):
            for flags in range(4):
                command = encode_plot_abs(x, 254, flags)
                self.assertEqual(len(command), 3)
                self.assertEqual(_decode_stream(0, command + END)[0].args, (x, 254, flags))
            for encode in (encode_move_abs, encode_block_to):
                command = encode(x, 255)
                self.assertEqual(len(command), 3)
                self.assertEqual(_decode_stream(0, command + END)[0].args, (x, 255))
            text = encode_text(255, x, 1)
            self.assertEqual(len(text), 4)
            self.assertEqual(_decode_stream(0, text + END)[0].args, (255, x, 1))
        for dx in (-256, -255, -129, -128, -1, 0, 127, 128, 255):
            for dy in (-256, -128, 0, 128, 255):
                for flags in range(4):
                    for encode in (encode_line_rel, encode_fill_rel):
                        command = encode(dx, dy, flags)
                        self.assertEqual(len(command), 3)
                        self.assertEqual(_decode_stream(0, command + END)[0].args, (dx, dy, flags))
                    command = encode_shade_rel(dx, dy, 255, flags)
                    self.assertEqual(len(command), 4)
                    self.assertEqual(_decode_stream(0, command + END)[0].args, (dx, dy, 255, flags))

    def test_invalid_packed_bits_and_out_of_range_absolute_x_are_rejected(self):
        for stream in (b"\x80", b"\x11\x00\x00", b"\x42\x00\x00",
                       b"\x8B\x00\x00\x00", b"\x81\x40\x00", b"\x8A\xFF\x40\x00"):
            with self.subTest(stream=stream), self.assertRaises(BdgError):
                _decode_stream(0, stream + END)
        old = bytearray(sample_bundle())
        old[4] = 1
        with self.assertRaisesRegex(BdgError, "version 2.0"):
            validate_bytes(old)

    def test_typed_helpers_encode_every_v2_command(self) -> None:
        actual = b"".join(
            (
                encode_move_abs(1, 2),
                encode_plot_abs(3, 4, DRAW_INVERSE | DRAW_OVER),
                encode_move_rel(-1, 2),
                encode_line_rel(3, -4),
                encode_fill_rel(-5, 6, DRAW_OVER),
                encode_shade_rel(7, -8, 0x41, DRAW_INVERSE),
                encode_block_to(10, 11),
                encode_set_ink(3),
                encode_set_paper(2),
                encode_text(0x41, 2, 3),
                encode_call_subroutine(9, 4, MIRROR_X | MIRROR_Y),
                encode_end(),
            )
        )
        expected = bytes.fromhex(
            "01 01 02 "
            "32 03 04 "
            "83 FF 02 "
            "44 03 FC "
            "A5 FB 06 "
            "56 07 F8 41 "
            "07 0A 0B "
            "08 03 09 02 "
            "0A 41 02 03 "
            "0B 09 04 03 00"
        )
        self.assertEqual(actual, expected)

    def test_stream_builder_appends_end_and_rejects_reuse(self) -> None:
        builder = CommandStreamBuilder().move_abs(0, 0).plot_abs(0, 0)
        stream = builder.finish()
        self.assertEqual(stream, SAMPLE_STREAM)
        with self.assertRaisesRegex(BdgError, "already finished"):
            builder.move_rel(1, 1)
        with self.assertRaisesRegex(BdgError, "already finished"):
            builder.finish()

    def test_typed_helpers_reject_out_of_range_values(self) -> None:
        invalid_calls = (
            lambda: encode_move_abs(320, 0),
            lambda: encode_move_rel(256, 0),
            lambda: encode_fill_rel(0, -257),
            lambda: encode_fill_rel(0, 0, 4),
            lambda: encode_set_ink(4),
            lambda: encode_set_paper(-1),
            lambda: encode_text(65, 320, 0),
            lambda: encode_call_subroutine(1, 8),
        )
        for call in invalid_calls:
            with self.subTest(call=call), self.assertRaises(BdgError):
                call()

    def test_writer_matches_documented_minimal_layout(self) -> None:
        data = sample_bundle()

        self.assertEqual(len(data), 2111)
        self.assertEqual(
            data[:24],
            bytes.fromhex(
                "42 42 43 47 02 00 01 00 01 00 18 00 00 05 00 04 "
                "01 28 20 04 2C 00 00 00"
            ),
        )
        self.assertEqual(
            data[24:44],
            bytes.fromhex(
                "00 00 00 FF 00 07 03 04 01 00 00 00 20 28 38 08 "
                "07 00 00 00"
            ),
        )
        self.assertEqual(data[44:56], bytes.fromhex("00 06 08 00 01 01 00 01 38 00 00 08"))
        self.assertEqual(data[-7:], SAMPLE_STREAM)

        parsed = validate_bytes(data)
        self.assertEqual(parsed.file_size, 2111)
        self.assertEqual(parsed.entries[0].entry_id, 0)
        self.assertEqual(parsed.fonts[0].cell_width, 6)

    def test_writer_sorts_entries_and_fonts(self) -> None:
        fonts = (
            Font(font_id=1, cell_width=8, bitmap=bytes([1]) * 2048),
            Font(font_id=0, cell_width=6, bitmap=bytes(2048)),
        )
        entries = (
            Entry(entry_id=2, kind=1, stream=END, font_id=0xFF, palette=(0, 0, 0, 0),
                  initial_ink=0, initial_paper=0, line=0, column=0, height=0, width=0),
            Entry(entry_id=0, kind=0, stream=END),
        )

        parsed = validate_bytes(build_bundle(entries, fonts, default_text_font_id=0))

        self.assertEqual([entry.entry_id for entry in parsed.entries], [0, 2])
        self.assertEqual([font.font_id for font in parsed.fonts], [0, 1])

    def test_accepts_subroutine_only_default_bundle(self) -> None:
        subroutine = Entry(
            entry_id=0,
            kind=1,
            stream=END,
            palette=(0, 0, 0, 0),
            initial_ink=0,
            initial_paper=0,
            line=0,
            column=0,
            height=0,
            width=0,
        )
        font = Font(font_id=0, cell_width=6, bitmap=bytes(2048))

        parsed = validate_bytes(build_bundle((subroutine,), (font,), default_text_font_id=0))

        self.assertEqual(len(parsed.entries), 1)
        self.assertEqual(parsed.entries[0].kind, 1)
        self.assertEqual(parsed.entries[0].stream, END)

    def test_default_cli_writes_bundle_and_protects_existing_output(self) -> None:
        with TemporaryDirectory() as directory:
            font_path = Path(directory) / "font.chr"
            output_path = Path(directory) / "default.BDG"
            font_path.write_bytes(bytes(range(256)) * 8)

            with redirect_stdout(StringIO()):
                result = _run_cli(["default", str(output_path), "--font", str(font_path)])

            self.assertEqual(result, 0)
            bundle = validate_bytes(output_path.read_bytes())
            self.assertEqual(len(bundle.entries), 1)
            self.assertEqual(bundle.entries[0].entry_id, 0)
            self.assertEqual(bundle.entries[0].kind, 1)
            self.assertEqual(bundle.entries[0].stream, END)
            self.assertEqual(bundle.fonts[0].bitmap, font_path.read_bytes())

            original = output_path.read_bytes()
            error_output = StringIO()
            with redirect_stderr(error_output):
                result = _run_cli(["default", str(output_path), "--font", str(font_path)])

            self.assertEqual(result, 2)
            self.assertIn("pass --force", error_output.getvalue())
            self.assertEqual(output_path.read_bytes(), original)

    def test_rejects_bad_magic(self) -> None:
        data = bytearray(sample_bundle())
        data[0:4] = b"NOPE"
        with self.assertRaisesRegex(BdgError, "BBCG version 2.0"):
            validate_bytes(data)

    def test_rejects_mode_four_profile_in_v1(self) -> None:
        data = bytearray(sample_bundle())
        data[6] = 4
        with self.assertRaisesRegex(BdgError, "invalid display profile"):
            validate_bytes(data)

    def test_rejects_palette_entry_outside_bbc_physical_colours(self) -> None:
        data = bytearray(sample_bundle())
        data[24 + 6] = 8
        with self.assertRaisesRegex(BdgError, "palette values must be 0..7"):
            validate_bytes(data)

    def test_rejects_corrupt_set_ink_above_four_colour_range(self) -> None:
        data = bytearray(
            build_bundle(
                (Entry(entry_id=0, kind=0, stream=bytes.fromhex("08 03 00")),),
                (Font(font_id=0, cell_width=6, bitmap=bytes(2048)),),
                0,
            )
        )
        stream_offset = int.from_bytes(data[24 + 14 : 24 + 16], "little")
        data[stream_offset + 1] = 4
        with self.assertRaisesRegex(BdgError, "pixel_value must be 0..3"):
            validate_bytes(data)

    def test_rejects_truncated_command(self) -> None:
        data = bytearray(sample_bundle())
        stream_offset = int.from_bytes(data[24 + 14 : 24 + 16], "little")
        data[stream_offset + 6] = 0x01
        with self.assertRaisesRegex(BdgError, "truncated command"):
            validate_bytes(data)

    def test_rejects_end_before_last_stream_byte(self) -> None:
        data = bytearray(sample_bundle())
        stream_offset = int.from_bytes(data[24 + 14 : 24 + 16], "little")
        data[stream_offset + 3] = 0x00
        with self.assertRaisesRegex(BdgError, "END must be the final byte"):
            validate_bytes(data)

    def test_rejects_window_outside_grid(self) -> None:
        data = bytearray(sample_bundle())
        data[24 + 10] = 33
        with self.assertRaisesRegex(BdgError, "picture window"):
            validate_bytes(data)

    def test_rejects_relative_cursor_leaving_byte_coordinate_grid(self) -> None:
        font = Font(font_id=0, cell_width=8, bitmap=bytes(2048))
        for start, delta in ((0, -1), (319, 1)):
            with self.subTest(start=start, delta=delta):
                picture = Entry(
                    entry_id=0, kind=0,
                    stream=(CommandStreamBuilder().move_abs(start, 0)
                            .move_rel(delta, 0).finish()),
                )
                with self.assertRaisesRegex(BdgError, "leaves the 320×256 pixel grid"):
                    build_bundle((picture,), (font,), 0)

    def test_rejects_subroutine_relative_cursor_leaving_byte_grid(self) -> None:
        font = Font(font_id=0, cell_width=8, bitmap=bytes(2048))
        picture = Entry(
            entry_id=0, kind=0,
            stream=(CommandStreamBuilder().move_abs(319, 0)
                    .call_subroutine(1).finish()),
        )
        subroutine = Entry(
            entry_id=1, kind=1,
            stream=CommandStreamBuilder().move_rel(1, 0).finish(),
            palette=(0, 0, 0, 0), initial_ink=0, initial_paper=0,
            line=0, column=0, height=0, width=0,
        )
        with self.assertRaisesRegex(BdgError, "leaves the 320×256 pixel grid"):
            build_bundle((picture, subroutine), (font,), 0)

    def test_accepts_eight_pixel_default_font(self) -> None:
        data = bytearray(sample_bundle())
        data[44 + 1] = 8
        self.assertEqual(validate_bytes(data).fonts[0].cell_width, 8)

    def test_rejects_missing_default_font(self) -> None:
        data = bytearray(sample_bundle())
        data[22] = 254
        with self.assertRaisesRegex(BdgError, "default text font"):
            validate_bytes(data)

    def test_rejects_call_to_a_picture_entry(self) -> None:
        picture = Entry(
            entry_id=0,
            kind=0,
            stream=bytes.fromhex("0B 01 00 00 00"),
        )
        subroutine = Entry(
            entry_id=1,
            kind=1,
            stream=END,
            palette=(0, 0, 0, 0),
            initial_ink=0,
            initial_paper=0,
            line=0,
            column=0,
            height=0,
            width=0,
        )
        font = Font(font_id=0, cell_width=6, bitmap=bytes(2048))
        data = bytearray(build_bundle((picture, subroutine), (font,), 0))

        # Turn the call target into the caller itself, which is a picture.
        first_stream_offset = int.from_bytes(data[24 + 14 : 24 + 16], "little")
        data[first_stream_offset + 1] = 0
        with self.assertRaisesRegex(BdgError, "is not a subroutine"):
            validate_bytes(data)

    def test_rejects_recursive_subroutine_graph(self) -> None:
        picture = Entry(entry_id=0, kind=0, stream=bytes.fromhex("0B 01 00 00 00"))
        first_subroutine = Entry(
            entry_id=1,
            kind=1,
            stream=bytes.fromhex("0B 02 00 00 00"),
            palette=(0, 0, 0, 0),
            initial_ink=0,
            initial_paper=0,
            line=0,
            column=0,
            height=0,
            width=0,
        )
        second_subroutine = Entry(
            entry_id=2,
            kind=1,
            stream=END,
            palette=(0, 0, 0, 0),
            initial_ink=0,
            initial_paper=0,
            line=0,
            column=0,
            height=0,
            width=0,
        )
        font = Font(font_id=0, cell_width=6, bitmap=bytes(2048))
        data = bytearray(build_bundle((picture, first_subroutine, second_subroutine), (font,), 0))

        first_subroutine_directory = 24 + 20
        first_subroutine_stream = int.from_bytes(
            data[first_subroutine_directory + 14 : first_subroutine_directory + 16], "little"
        )
        data[first_subroutine_stream + 1] = 1
        with self.assertRaisesRegex(BdgError, "recursive subroutine cycle"):
            validate_bytes(data)


if __name__ == "__main__":
    unittest.main()
