"""Execute real 6502 font loading/output, observing MOS glyph definitions."""
import unittest
from unittest.mock import patch

from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb
from tests.spectrum_original import TEXT_RENDERERS, original_text_glyphs
from tests.test_master128_current_object import object_ddb
from tests.test_master128_system_messages import messages, replace_texts
from tools.bdg import CommandStreamBuilder, Entry, Font, build_bundle
from tools.daad_ddb import BankedFileReader, DdbContentReader


def text_ddb(messages, ops=(77, 0, 22), version=3, token=None, extra_entries=()):
    data = bytearray(process_ddb([[entry(*ops), *extra_entries]], version=version))
    if token is not None:
        data[8:10] = (0x8400 + len(data)).to_bytes(2, "little")
        data.append(128)  # Original DAAD reserves the first token index.
        data.extend(token[:-1] + bytes((token[-1] | 128,)))
    pointers = []
    for text in messages:
        pointers.append(0x8400 + len(data))
        data.extend(bytes(c ^ 255 for c in text) + b"\xf5")
    data[5] = len(pointers)
    data[16:18] = (0x8400 + len(data)).to_bytes(2, "little")
    for pointer in pointers:
        data.extend(pointer.to_bytes(2, "little"))
    end = 30 if version == 1 else 32
    data[end:end+2] = (0x8400 + len(data)).to_bytes(2, "little")
    return bytes(data)


BITMAP = b"".join(bytes((glyph,)) * 8 for glyph in range(256))


def bundle(bitmap=BITMAP, width=8):
    return build_bundle(
        (Entry(0, 1, b"\0", palette=(0, 0, 0, 0),
               initial_ink=0, height=0, width=0),),
        (Font(0, width, bitmap),), 0,
    )


def native(messages, ops=(77, 0, 22), version=3, profile="english",
           graphics=None, **options):
    return run_interpreter(
        text_ddb(messages, ops, version, options.pop("token", None)),
        graphics=bundle() if graphics is None else graphics,
        keys=options.pop("keys", b""), language_profile=profile,
        capture_font=True, **options,
    )


class TextFontTests(unittest.TestCase):
    def test_each_original_renderer_rejects_changed_images_and_invalid_windows(self):
        for profile, renderer in TEXT_RENDERERS.items():
            image = renderer.image.read_bytes()
            # The images' own exported jumps identify text/flush; the mapped
            # expansion must load the DDB token pointer, not an English address.
            self.assertEqual(image[0x1C:0x1F],
                             b"\xc3" + renderer.text.to_bytes(2, "little"))
            self.assertEqual(image[0x1F:0x22],
                             b"\xc3" + renderer.flush.to_bytes(2, "little"))
            offset = renderer.token_expansion - 0x6000
            self.assertEqual(image[offset:offset + 3], b"\x2a\x08\x84")
            for bad in (image[:-1], bytes((image[0] ^ 1,)) + image[1:]):
                with self.subTest(profile=profile, size=len(bad)):
                    with patch.object(type(renderer.image), "read_bytes",
                                      return_value=bad):
                        with self.assertRaisesRegex(ValueError, "unrecognized"):
                            original_text_glyphs((b"A",), profile=profile)
            for width, column in ((0, 0), (41, 0), (10, -1), (10, 10)):
                with self.subTest(profile=profile, width=width, column=column):
                    with self.assertRaisesRegex(ValueError, "invalid comparison"):
                        original_text_glyphs(
                            (b"A",), width=width, column=column, profile=profile)
            for token in (b"", b"A"*(0xF400 - 0x8500), b"\x80"):
                with self.subTest(profile=profile, token_length=len(token)):
                    with self.assertRaisesRegex(ValueError, "comparison token"):
                        original_text_glyphs((b"\x80",), token=token, profile=profile)
        with self.assertRaisesRegex(ValueError, "unknown original text profile"):
            original_text_glyphs((b"A",), profile="other")

    def test_original_spanish_buffering_has_independent_position_landmarks(self):
        # Explicit observations keep a disabled/misinitialized original buffer
        # from passing merely because both native profiles share expectations.
        for chunks, token, expected, cursor in (
            ((b"1234567 ab\x7fcd",), None,
             [(c, i, 0) for i, c in enumerate(b"1234567 ")] +
             [(c, i, 1) for i, c in enumerate(b"ab\x7fcd")], (5, 1)),
            ((b"1234567 X\x80Y",), b"a\x7fb",
             [(c, i, 0) for i, c in enumerate(b"1234567 ")] +
             [(c, i, 1) for i, c in enumerate(b"Xa\x7fbY")], (5, 1)),
            ((b"1234567890   \rZ",), None,
             [(c, i, 0) for i, c in enumerate(b"1234567890")] +
             [(90, 0, 1)], (1, 1)),
        ):
            with self.subTest(chunks=chunks, token=token):
                actual = original_text_glyphs(
                    chunks, width=10, token=token, profile="spanish")
                self.assertEqual(actual, (expected, cursor))
        # None is an actual original flush. A plain chunk boundary is not.
        for chunks, expected, cursor in (
            ((b"ab", b"cd"), [(c, i, 1) for i, c in enumerate(b"abcd")], (4, 1)),
            ((b"ab", None, b"cd"),
             [(97, 7, 0), (98, 8, 0), (99, 0, 1), (100, 1, 1)], (2, 1)),
        ):
            with self.subTest(chunks=chunks):
                self.assertEqual(original_text_glyphs(
                    chunks, width=10, column=7, profile="spanish"),
                    (expected, cursor))

    def test_spanish_accent_slots_and_alternate_glyphs_match_original(self):
        # These are font-slot IDs, not a claim about the original bitmap or
        # Unicode spelling of any particular game's accent glyphs.
        text = bytes(range(16, 32)) + b"\x7f\x0e" + bytes(range(16, 32)) + b"\x7f\x0fA"
        expected, cursor = original_text_glyphs((text,), profile="spanish")
        self.assertEqual([g[0] for g in expected],
                         list(range(16, 32)) + [127] +
                         list(range(144, 160)) + [255, 65])
        for version in (1, 2, 3):
            with self.subTest(version=version):
                result = native((text,), profile="spanish", version=version,
                                capture_screen=True)
                self.assertEqual(
                    [(g[1][0], g[2], g[3]) for g in result[-1].glyphs], expected)
                self.assertEqual(result[-2].cursor, cursor)

    def test_original_word_boundaries_controls_and_bounded_long_words(self):
        # Run the supplied Z80 renderer's real buffering, not the process
        # harness's usual character/flush replacements. The original's
        # six-pixel display is deliberately restricted to the same cell count.
        cases = (
            (40, b"1234567890 " * 3 + b"abcdefghij"),
            (10, b"1234567 abcde"),
            (10, b"1234567890   Z"),
            (10, b"123456789   Z"),
            (10, b"1234567890\r Z"),
            (10, b"1234567890\r\rZ"),
            (10, b"1234567 ab\x7fcd"),
            (10, b"1234567 ab cd"),
            (10, b"12 abc\x0edef\x0fgh Y"),
            (10, b"1234567 \x10\x11\x12\x13\x14\x15\x16"),
            (10, b"1234567 ab\x0e\x10\x11\x7f\x0fcd Z"),
            (10, b"1234567 ab\x0e \x0fcd"),
            (10, b"\x10\x11 ab\x7fcd EF"),
            (10, b"A\x0cBC\x0bDE"),
            (10, b" " + b"X"*20 + b" Z"),
            (10, b"12 " + b"X"*10 + b" Z"),
            (40, b"12 " + b"X"*40 + b" Z"),
            (40, b"A"*39 + b"\x7f" + b"B"*40 + b"  " + b"C"*40 + b" Z"),
            (10, b"12 " + b"X"*39 + b"  Z"),
            (10, b"12 " + b"X"*40 + b" Z"),
            (10, b"12 " + b"X"*41 + b" Z"),
            (10, b"12 " + b"X"*81 + b" Z"),
            (1, b"A BC\x7fDE   F\rG"),
        )
        for width, text in cases:
            for profile in ("english", "spanish"):
                # Each language now uses its own original V2 renderer.
                # Native V1/V3 remain regression checks, not original evidence.
                expected, cursor = original_text_glyphs(
                    (text,), width=width, profile=profile)
                for version in (1, 2, 3):
                    with self.subTest(width=width, text=text, profile=profile,
                                      version=version):
                        result = native(
                            (text,), (107, 32, width, 77, 0, 22),
                            profile=profile, version=version,
                            keys=b" ", capture_screen=True,
                        )
                        actual = [(g[1][0], g[2], g[3]) for g in result[-1].glyphs]
                        self.assertEqual(actual, expected)
                        self.assertEqual(result[-2].cursor, cursor)
                        self.assertEqual(result[-1].active_bitmap, BITMAP)

    def test_token_edges_are_not_word_breaks_including_forced_spaces(self):
        for token in (b"abc", b"ab\x7fcd", b"ab cd", b"ab\x0eCD\x0f",
                      b"\x10\x11\x7f", b"ab\x0e\x10\x7f\x0f"):
            text = b"1234567 X\x80Y Z"
            for profile in ("english", "spanish"):
                expected, cursor = original_text_glyphs(
                    (text,), width=10, token=token, profile=profile)
                for version in (1, 2, 3):
                    with self.subTest(token=token, profile=profile, version=version):
                        result = native(
                            (text,), (107, 32, 10, 77, 0, 22),
                            token=token, profile=profile, version=version,
                            capture_screen=True, split_at=160,
                        )
                        self.assertEqual(
                            [(g[1][0], g[2], g[3]) for g in result[-1].glyphs],
                            expected,
                        )
                        self.assertEqual(result[-2].cursor, cursor)

    def test_mes_desc_and_decimal_output_continue_the_same_word(self):
        for profile in ("english", "spanish"):
            for version in (1, 2, 3):
                with self.subTest(profile=profile, version=version):
                    data = bytearray(text_ddb(
                        (b"1234567 ab", b"c", b"e", b"f"),
                        (107, 32, 10, 77, 0, 77, 1, 19, 0, 77, 3,
                         51, 100, 42, 53, 100, 22), version=version,
                    ))
                    # DESC uses the same pointer table, selecting message 2.
                    data[4] = 1
                    table = int.from_bytes(data[16:18], "little") + 4
                    data[14:16] = table.to_bytes(2, "little")
                    result = run_interpreter(
                        bytes(data), graphics=bundle(), language_profile=profile,
                        keys=b"", capture_screen=True, capture_font=True,
                    )
                    expected, cursor = original_text_glyphs(
                        (b"1234567 ab", b"c", b"e", b"f42"), width=10,
                        profile=profile)
                    self.assertEqual(
                        [(g[1][0], g[2], g[3]) for g in result[-1].glyphs], expected)
                    self.assertEqual(result[-2].cursor, cursor)

    def test_message_adds_one_newline_but_mes_and_desc_do_not(self):
        for opcode in (38, 77, 19):
            for text in (b"AB", b"A"*10, b"A"*10+b"\r", b"AB\r"):
                with self.subTest(opcode=opcode, text=text):
                    data = bytearray(text_ddb(
                        (text, b"Z"), (107, 32, 10, opcode, 0, 77, 1, 22)))
                    data[4] = 1
                    data[14:16] = data[16:18]
                    result = run_interpreter(
                        bytes(data), graphics=bundle(), capture_screen=True,
                        capture_font=True, keys=b"",
                    )
                    expected, cursor = original_text_glyphs(
                        (text + (b"\r" if opcode == 38 else b""), b"Z"), width=10)
                    self.assertEqual(
                        [(g[1][0], g[2], g[3]) for g in result[-1].glyphs], expected)
                    self.assertEqual(result[-2].cursor, cursor)

    def test_pending_words_are_flushed_before_window_and_pen_changes(self):
        result = native(
            (b"AB", b"CD", b"EF", b"GH"),
            (77, 0, 66, 2, 77, 1, 78, 1, 82, 5, 30, 107, 2, 10,
             77, 2, 99, 1, 0, 77, 3, 22),
            capture_screen=True,
        )
        self.assertEqual(
            [(g[1][0], g[2], g[3], g[4]) for g in result[-1].glyphs],
            [(65, 0, 0, 1), (66, 1, 0, 1), (67, 2, 0, 2), (68, 3, 0, 2),
             (69, 30, 5, 1), (70, 31, 5, 1), (71, 30, 6, 1), (72, 31, 6, 1)],
        )
        self.assertEqual(result[-2].bounds, (30, 5, 39, 6))

    def test_bank_split_token_and_unbounded_words_without_a_font_bundle(self):
        data = text_ddb(
            (b"1234567 \x80",),
            (107, 32, 10, 77, 0, 22), token=b"ABCD",
        )
        token_start = int.from_bytes(data[8:10], "little") - 0x8400
        result = run_interpreter(
            data, split_at=token_start+3, keys=b"", capture_screen=True)
        self.assertEqual(result[-1].rows, ("1234567", "ABCD"))
        self.assertEqual(result[-1].cursor, (4, 1))
        # A malicious/very long word must not overflow the 40-byte buffer,
        # change native bounds, or borrow the live input line.
        text = b"123 " + b"X"*1000 + b" END"
        result = native((text,), (81, 2, 107, 32, 10, 77, 0, 22), capture_screen=True)
        self.assertNotIn(b"BAD DDB", result[0])
        self.assertEqual(len(result[-1].glyphs), len(text))
        self.assertEqual(result[-2].bounds, (0, 0, 9, 31))
        self.assertTrue(all(0 <= g[2] <= 9 and 0 <= g[3] <= 31
                            for g in result[-1].glyphs))

    def test_object_substitution_joins_words_and_keeps_token_context(self):
        for profile in ("english", "spanish"):
            for version in (1, 2, 3):
                with self.subTest(profile=profile, version=version):
                    data = object_ddb(
                        [[entry(107, 32, 10, 51, 37, 9, 56, 0, 40, 0, 22)]],
                        positions=(0,), version=version,
                    )
                    data = replace_texts(data, 12, 1, {0: b"a red\x7fball."})
                    data = messages(data, {36: b"1234567 X_.Y"})
                    # Substitute inside a token as well as literal text.
                    token = b"1234567 X_.Y"
                    data = bytearray(messages(data, {36: b"\x80"}))
                    data[8:10] = (0x8400 + len(data)).to_bytes(2, "little")
                    data.extend(b"\x80" + token[:-1] + bytes((token[-1] | 128,)))
                    end = 30 if version == 1 else 32
                    data[end:end+2] = (0x8400 + len(data)).to_bytes(2, "little")
                    result = run_interpreter(
                        bytes(data), graphics=bundle(), language_profile=profile,
                        capture_font=True, keys=b"",
                    )
                    expected, _ = original_text_glyphs(
                        (b"1234567 Xred\x7fball.Y\r",), width=10,
                        profile=profile)
                    self.assertEqual(
                        [(g[1][0], g[2], g[3]) for g in result[-1].glyphs], expected)

    def test_complete_text_sets_both_languages_all_versions(self):
        low = bytes(range(16, 128))
        for profile in ("english", "spanish"):
            for version in (1, 2, 3):
                with self.subTest(profile=profile, version=version):
                    # Object descriptions are literal glyph text; in a message
                    # '_' and Spanish '@' are now correctly substitutions.
                    data = object_ddb([[entry(74, 0, 22)]], (0,), version=version)
                    data = replace_texts(data, 12, 1, {
                        0: low + b"\x0e" + low + b"\x0fA"})
                    output, *_, font = run_interpreter(
                        data, graphics=bundle(), keys=b"", capture_font=True,
                        language_profile=profile)
                    self.assertNotIn(b"BAD DDB", output)
                    self.assertEqual(
                        [glyph[1][0] for glyph in font.glyphs],
                        list(range(16, 128)) + list(range(144, 256)) + [65],
                    )
                    self.assertEqual(font.active_bitmap, BITMAP)
                    self.assertTrue(font.restored)

    def test_command_echo_and_delete_keep_native_cursor_and_40_columns(self):
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                result = native(
                    (b"",), (73, 0, 22), profile=profile,
                    keys=b"gz\x7fo\r", capture_screen=True,
                )
                screen, font = result[-2:]
                self.assertEqual([g[1][0] for g in font.glyphs], [62, 32, 71, 90, 79])
                self.assertIn("> GO", "\n".join(screen.rows))
                self.assertEqual(screen.bounds, (0, 0, 39, 31))
                self.assertTrue(font.restored)

    def test_all_eight_row_bits_are_displayed_including_legacy_six_width(self):
        bitmap = bytearray(2048)
        rows = bytes((0x81, 0x42, 0x24, 0x18, 0x18, 0x24, 0x42, 0x81))
        bitmap[65*8:66*8] = rows
        for width in (6, 8):
            with self.subTest(width=width):
                result = native(
                    (b"A",), graphics=bundle(bytes(bitmap), width),
                    capture_graphics=True,
                )
                pixels, font = result[-2:]
                self.assertEqual(font.glyphs[0][1], rows)
                for row, bits in enumerate(rows):
                    actual = pixels[(255-row)*320:(255-row)*320+8]
                    self.assertEqual(actual, bytes(bool(bits & (128 >> x)) for x in range(8)))

    def test_tokens_preserve_accent_and_forced_space_codes(self):
        result = native((b"\x80",), token=b"\x10A\x7f")
        self.assertEqual([g[1][0] for g in result[-1].glyphs], [16, 65, 127])
        data = text_ddb((b"\x80\x7f",), token=b"\x10A\x7f")
        self.assertEqual(
            DdbContentReader(BankedFileReader.from_bytes(data)).read_message(0),
            b"\x10A\x7f\x7f",
        )

    def test_raw_upper_glyphs_without_compression_use_their_own_font_rows(self):
        result = native((bytes(range(128, 256)),))
        self.assertEqual([g[1][0] for g in result[-1].glyphs], list(range(128, 256)))

    def test_clear_key_wait_and_newline_are_controls_not_glyphs(self):
        result = native((b"A\x0bB\x0cC\rD",), keys=b" ")
        glyphs = result[-1].glyphs
        self.assertEqual([g[1][0] for g in glyphs], [65, 66, 67, 68])
        self.assertEqual([g[2:4] for g in glyphs], [(0, 0), (0, 0), (1, 0), (0, 1)])

    def test_character_set_is_retained_per_window(self):
        result = native(
            (b"\x0eA", b"A"),
            (77, 0, 78, 1, 77, 1, 78, 0, 77, 1, 22),
        )
        self.assertEqual([g[1][0] for g in result[-1].glyphs], [193, 65, 193])

    def test_picture_specific_font_does_not_replace_game_text_font(self):
        graphics = build_bundle(
            (Entry(5, 0, CommandStreamBuilder().text(65, 80, 175).finish(), font_id=7),),
            (Font(3, 8, BITMAP), Font(7, 8, bytes((255,)) * 2048)), 3,
        )
        result = native((b"A",), (77, 0, 84, 5, 28, 0, 77, 0, 22),
                        graphics=graphics, capture_graphics=True)
        self.assertEqual([g[1] for g in result[-1].glyphs], [b"A"*8, b"A"*8])
        self.assertEqual(result[-1].active_bitmap, BITMAP)
        self.assertEqual(result[-2][175*320+80:175*320+88], bytes((1,)) * 8)

    def test_split_font_reads_across_a_sideways_bank_edge(self):
        result = native((b"A",), graphics_split_at=1031)
        self.assertEqual(result[-1].active_bitmap, BITMAP)
        self.assertEqual(result[1], {4, 5, 7})

    def test_invalid_font_bundle_fails_even_without_picture_condacts(self):
        good = bundle()
        for offset, value in (
            (0, 0), (4, 1), (5, 1), (6, 4), (7, 1), (22, 9),
            (45, 9), (46, 7), (47, 1), (48, 2), (49, 2),
            (50, 1), (51, 0), (54, 1), (55, 7),
        ):
            with self.subTest(offset=offset):
                bad = bytearray(good)
                bad[offset] = value
                result = native((b"A",), graphics=bytes(bad))
                self.assertIn(b"BAD DDB DATA", result[0])
                self.assertFalse(result[-1].glyphs)
        result = native((b"A",), graphics=good[:-2])
        self.assertIn(b"BAD DDB DATA", result[0])

    def test_error_exit_restores_the_system_font(self):
        result = native((b"",), (120, 0, 0, 22))
        self.assertIn(b"UNSUPPORTED CONDACT 78", result[0])
        self.assertTrue(result[-1].restored)

    def test_wrapping_colours_and_clearing_use_native_eight_pixel_cells(self):
        result = native(
            (b"A"*41,), (66, 2, 65, 3, 77, 0, 22),
            capture_screen=True,
        )
        font = result[-1]
        self.assertEqual([g[2:4] for g in font.glyphs][-2:], [(39, 0), (0, 1)])
        self.assertTrue(all(g[4:] == (2, 3) for g in font.glyphs))
        self.assertEqual(result[-2].cursor, (1, 1))


if __name__ == "__main__":
    unittest.main()
