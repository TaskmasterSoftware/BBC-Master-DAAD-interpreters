"""MODE, database More prompts and interruption-safe shared text decoding."""

import unittest

from tests.spectrum_original import original_listing
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry
from tests.test_master128_system_messages import messages, replace_texts
from tests.test_master128_text_font import bundle, text_ddb


class OutputModeTests(unittest.TestCase):
    def run_text(self, texts, actions, *, profile="english", version=3, keys=b"",
                 token=None, more=b"MORE"):
        data = messages(text_ddb(texts, (*actions, 22), version, token), {32: more})
        result = run_interpreter(
            data, graphics=bundle(), language_profile=profile, keys=keys,
            capture_inputs=True, capture_font=True, capture_screen=True)
        self.assertNotIn(b"BAD DDB", result[0])
        self.assertNotIn(b"UNSUPPORTED", result[0])
        return data, result, [g[1][0] for g in result[-1].glyphs]

    def test_mode_and_embedded_charset_controls_match_both_originals(self):
        text = b"A\x0eB\x0fC"
        for profile in ("english", "spanish"):
            for mode in range(4):
                actions = (81, mode, 77, 0)
                data, _, glyphs = self.run_text((text,), actions, profile=profile, version=2)
                original = original_listing(data, profile=profile)
                self.assertEqual(glyphs, [g[0] for g in original.glyphs])
                self.assertEqual(glyphs, [193 if mode & 1 else 65, 194, 67])

    def test_window_modes_charset_and_page_counters_are_independent(self):
        # Two lines in window 0, one in window 1. Resume window 0's counter;
        # window 1 remains uppercase and has paging suppressed.
        actions = (107, 4, 20, 81, 0, 77, 0,
                   78, 1, 107, 4, 20, 81, 3, 77, 1,
                   78, 0, 77, 1, 78, 1, 77, 1)
        for profile in ("english", "spanish"):
            _, result, glyphs = self.run_text(
                (b"A\rB\r", b"C\r"), actions, profile=profile, keys=b"x")
            self.assertEqual(len(result[-2]), 1)
            self.assertEqual(bytes(glyphs), b"AB\xc3CMORE\xc3")
            self.assertEqual(result[0].count(b"\x16\x81"), 1)

    def test_real_original_and_native_paging_use_sm32_and_height_minus_one(self):
        for profile in ("english", "spanish"):
            for mode in range(4):
                data, result, glyphs = self.run_text(
                    (b"A\r"*6,), (107, 4, 20, 81, mode, 77, 0),
                    version=2, profile=profile, keys=b"xx" if mode < 2 else b"")
                original = original_listing(data, profile=profile, paging=True)
                self.assertEqual(original.page_waits, 2 if mode < 2 else 0)
                self.assertEqual(len(result[-2]), original.page_waits)
                self.assertEqual(bytes(glyphs).count(b"MORE"), original.page_waits)

    def test_anykey_preserves_page_count_like_both_original_v2_builds(self):
        texts = (b"A\r" * 21, b"B\r" * 2)
        common = (107, 24, 40, 81, 0, 77, 0)
        for profile in ("english", "spanish"):
            for include_anykey in (False, True):
                actions = common + ((24,) if include_anykey else ()) + (77, 1, 22)
                data = messages(
                    text_ddb(texts, actions, version=2),
                    {16: b"ANYKEY", 32: b"MORE"},
                )
                original = original_listing(data, profile=profile, paging=True)
                native = run_interpreter(
                    data, graphics=bundle(), keys=b"xx",
                    language_profile=profile, capture_font=True,
                )
                expected_more = 1
                self.assertEqual(original.output.count(b"MORE"), expected_more)
                self.assertEqual(native[0].count(b"MORE"), expected_more)
                if include_anykey:
                    self.assertIn(b"ANYKEY", original.output)
                    self.assertIn(b"ANYKEY", native[0])

    def test_indirect_mode_both_languages_all_versions(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                _, result, glyphs = self.run_text(
                    (b"A\r"*5,), (107, 3, 10, 51, 90, 3, 81 | 128, 90, 77, 0),
                    version=version, profile=profile)
                self.assertEqual(glyphs, [193]*5)
                self.assertEqual(result[-2], ())

    def test_mode_does_not_split_a_pending_word(self):
        for profile in ("english", "spanish"):
            data, result, glyphs = self.run_text(
                (b"ab", b"cd"), (107, 10, 10, 99, 0, 7, 77, 0, 81, 1, 77, 1),
                profile=profile, version=2)
            original = original_listing(data, profile=profile)
            self.assertEqual([(g[1][0], g[2], g[3]) for g in result[-1].glyphs],
                             list(original.glyphs))

    def test_long_words_spaces_and_explicit_newlines_count_actual_lines(self):
        for text in (b"A"*60, b"A "*30, b"A\r"*6):
            _, result, _ = self.run_text(
                (text,), (107, 4, 10, 77, 0), keys=b"xx")
            self.assertEqual(len(result[-2]), 2)

    def test_prompt_tokens_are_clipped_erased_and_do_not_recurse(self):
        _, result, glyphs = self.run_text(
            (b"A\r"*4,), (107, 3, 5, 77, 0), keys=b"xy",
            token=b"MORE THAN A WHOLE WINDOW", more=b"\x80\rMORE")
        self.assertEqual(bytes(glyphs), b"AAMOREAAMORE")
        self.assertEqual(result[-3].cursor, (0, 2))
        self.assertEqual([i.key for i in result[-2]], [120, 121])
        self.assertEqual(result[0].count(b"\x7f"), 8)

    def test_page_inside_decimal_conversion_restores_the_remaining_digits(self):
        # A one-column window pages between the digits, with no space for SM32.
        _, result, glyphs = self.run_text(
            (b"",), (107, 2, 1, 51, 90, 255, 53, 90), keys=b"xyz")
        self.assertEqual(bytes(glyphs), b"255")
        self.assertEqual(len(result[-2]), 3)

    def test_mode_does_not_translate_typed_input(self):
        data = messages(text_ddb((b"",), (81, 3, 73, 0, 22)), {32: b"MORE"})
        for profile in ("english", "spanish"):
            result = run_interpreter(
                data, graphics=bundle(), keys=b"go\r", language_profile=profile,
                capture_font=True)
            self.assertIn(b"GO", bytes(g[1][0] for g in result[-1].glyphs))

    def test_clear_and_resize_reset_page_count(self):
        for clear in ((29,), (77, 1), (107, 4, 10)):
            _, result, _ = self.run_text(
                (b"A\r"*2, b"\x0b"), (107, 4, 10, 77, 0, *clear, 77, 0))
            self.assertEqual(result[-2], ())

    def test_page_inside_tokenized_object_insertion_preserves_reference_and_tail(self):
        for profile in ("english", "spanish"):
            data = object_ddb([[entry(107, 3, 10, 56, 0, 54, 0, 22)]],
                              (0,), version=2)
            data = replace_texts(data, 12, 1, {0: b"A very long shining orb."})
            data = messages(data, {0: b"BEFORE _ AFTER", 32: b"MORE"})
            result = run_interpreter(
                data, graphics=bundle(), language_profile=profile, keys=b"x"*20,
                capture_flags=True, capture_font=True)
            glyphs = bytes(g[1][0] for g in result[-1].glyphs).replace(b"MORE", b"")
            expected = (b"BEFORE very long shining orb AFTER" if profile == "english"
                        else b"BEFORE A very long shining orb AFTER")
            # Ordinary word separators at a right edge can be suppressed.
            self.assertEqual(glyphs.replace(b" ", b""), expected.replace(b" ", b""))
            self.assertEqual(result[4][51], 0)
            self.assertNotIn(b"BAD DDB", result[0])

    def test_hardware_database_runs_to_completion_in_both_profiles(self):
        from tools.master128_output_test import build_output_ddb
        for profile in ("english", "spanish"):
            result = run_interpreter(
                build_output_ddb(profile), graphics=bundle(),
                language_profile=profile, keys=b" "*30, capture_flags=True,
                clock_step=1)
            self.assertNotIn(b"BAD DDB", result[0])
            self.assertNotIn(b"UNSUPPORTED", result[0])
            self.assertIn(b"255 0 0", result[0])
            self.assertIn(b"SM:MES:MESSAGE.", result[0])
            self.assertIn(b"Finished.", result[0])


if __name__ == "__main__":
    unittest.main()
