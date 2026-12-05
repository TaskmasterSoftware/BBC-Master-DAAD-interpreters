"""Quoted speech: native profiles and same-DDB original Spectrum V2 evidence."""

import unittest

from tests.spectrum_original import run_original
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb, with_vocabulary
from tests.test_master128_system_messages import messages


WORDS = [
    (b"SAY", 70, 0), (b"LOOK", 71, 0), (b"GED", 80, 2),
    (b"BOOK", 81, 2), (b"RED", 11, 3), (b"BLUE", 12, 3),
    (b"TO", 4, 4), (b"SOFTL", 5, 1), (b"AND", 2, 5),
    (b"NORTH", 1, 2),
]
SENTENCE_FLAGS = (33, 34, 35, 36, 43, 44, 45)


def snapshot(destination):
    return tuple(x for i, flag in enumerate(SENTENCE_FLAGS)
                 for x in (125, flag, destination + i))


def speech_ddb(*, version=2, tail=(), before_secondary=()):
    return with_vocabulary(
        messages(process_ddb([[
            entry(73, 0, 51, 90, 1, 22),
            entry(*snapshot(100), *before_secondary, 73, 1,
                  *snapshot(110), 51, 91, 1, 22),
            entry(*snapshot(110), *tail, 22),
        ]], version=version), {i: b"" for i in range(34)}),
        WORDS,
    )


class Master128SecondaryParserTests(unittest.TestCase):
    def native(self, data, lines, profile="spanish"):
        output, _, _, _, flags = run_interpreter(
            data, keys=b"".join(line + b"\r" for line in lines),
            language_profile=profile, capture_flags=True, decimal_flag=True,
        )
        for error in (b"BAD DDB", b"UNSUPPORTED", b"GAME ERROR"):
            self.assertNotIn(error, output)
        return output, flags

    def test_original_v2_quotes_and_failure_continuations(self):
        # These are observed results from the pinned original binary, not
        # expectations inferred from the C reference implementation.
        cases = (
            (b'SAY GED', False, (70, 80, 255, 255, 255, 255, 255)),
            (b'SAY "GED"', True, (255, 80, 255, 255, 255, 255, 255)),
            (b'SAY"LOOK GED"', True, (71, 80, 255, 255, 255, 255, 255)),
            (b'SAY "NORTH"', True, (1, 1, 255, 255, 255, 255, 255)),
            (b'SAY ""', False, (255,) * 7),
            (b'SAY "WALLY"', False, (255,) * 7),
            (b'SAY "RED"', False, (255, 255, 11, 255, 255, 255, 255)),
        )
        for line, success, sentence in cases:
            with self.subTest(line=line):
                data = speech_ddb()
                original = run_original(data, (line,))
                self.assertEqual(original.lines_read, 1)
                self.assertEqual(original.flags[90:92], bytes((0, not success)))
                self.assertEqual(original.flags[110:117], bytes(sentence))
                for profile in ("english", "spanish"):
                    output, flags = self.native(data, (line,), profile)
                    self.assertEqual(flags[90:92], original.flags[90:92])
                    expected = bytearray(original.flags[100:117])
                    if profile == "spanish" and line == b'SAY "RED"':
                        # Spanish adjectives require a preceding noun.
                        expected[12] = 255
                    self.assertEqual(flags[100:117], expected)
                    self.assertEqual(output.count(b"> "), 1)

    def test_all_versions_and_profiles_share_secondary_sentence_fields(self):
        line = b'SAY BOOK "LOOK GED RED TO BOOK BLUE SOFTLY"'
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                with self.subTest(version=version, profile=profile):
                    output, flags = self.native(
                        speech_ddb(version=version), (line,), profile,
                    )
                    self.assertEqual(flags[100:107], bytes((70, 81, 255, 255, 255, 255, 255)))
                    expected = ((71, 80, 255, 5, 4, 81, 11)
                                if profile == "english" else (71, 80, 11, 5, 4, 81, 12))
                    self.assertEqual(flags[110:117], bytes(expected))
                    if version == 2:
                        original = run_original(speech_ddb(), (line,), profile=profile)
                        self.assertEqual(flags[110:117], original.flags[110:117])
                    self.assertEqual(flags[90:92], b"\0\0")
                    self.assertEqual(output.count(b"> "), 1)

    def test_secondary_and_main_queues_remain_independent(self):
        data = speech_ddb(tail=(
            73, 1, 51, 92, 1, 22,
        ))
        # A second PARSE 1 consumes the next quoted LS, not the outer LOOK.
        line = b'SAY "GED AND LOOK BOOK" AND NORTH'
        original = run_original(data, (line,))
        for profile in ("english", "spanish"):
            output, flags = self.native(data, (line,), profile)
            self.assertEqual(flags[90:93], b"\0\0\0")
            self.assertEqual(flags[33:35], bytes((71, 81)))
            self.assertEqual(bytes(flags[f] for f in SENTENCE_FLAGS),
                             bytes(original.flags[f] for f in SENTENCE_FLAGS))
            self.assertEqual(output.count(b"> "), 1)

        data = speech_ddb(tail=(73, 0, 51, 92, 1, 22))
        line = b'SAY "GED AND LOOK BOOK" AND NORTH'
        original = run_original(data, (line,))
        for profile in ("english", "spanish"):
            output, flags = self.native(data, (line,), profile)
            self.assertEqual(flags[90:93], b"\0\0\0")
            self.assertEqual(flags[33:35], bytes((1, 1)))
            self.assertEqual(original.flags[33:35], bytes((1, 1)))
            self.assertEqual(output.count(b"> "), 1)

    def test_a_consumed_quote_is_not_replayed_and_does_not_prompt(self):
        data = speech_ddb(tail=(73, 1, 51, 92, 1))
        line = b'SAY "GED"'
        original = run_original(data, (line,))
        output, flags = self.native(data, (line,))
        self.assertEqual(flags[90:93], b"\0\0\1")
        self.assertEqual(flags[90:117], original.flags[90:117])
        self.assertEqual(output.count(b"> "), 1)

    def test_missing_closing_or_multiple_quotes_fail_main_parse(self):
        for line in (b'SAY "GED', b'SAY "GED" "BOOK"'):
            with self.subTest(line=line):
                data = speech_ddb()
                original = run_original(data, (line,))
                _, flags = self.native(data, (line,))
                self.assertEqual(flags[90], 1)
                self.assertEqual(flags[90], original.flags[90])

    def test_newtext_keeps_quote_and_secondary_restores_original_v2_outer_queue(self):
        data = speech_ddb(before_secondary=(92,),
                          tail=(73, 0, 51, 92, 1, 22))
        line = b'SAY BOOK "GED" AND NORTH'
        lines = (line, b"LOOK BOOK")
        original = run_original(data, lines)
        output, flags = self.native(data, lines)
        self.assertEqual(flags[90:93], b"\0\0\0")
        self.assertEqual(flags[110:112], bytes((255, 80)))
        self.assertEqual(flags[90:117], original.flags[90:117])
        self.assertEqual(flags[33:35], bytes((1, 1)))
        # Original V2's PARSE 1 revives the saved outer queue after NEWTEXT.
        self.assertEqual(original.lines_read, 1)
        self.assertEqual(original.flags[33:35], bytes((1, 1)))
        self.assertEqual(output.count(b"> "), 1)

    def test_quoted_phrase_belongs_to_the_last_main_sentence_only(self):
        data = with_vocabulary(process_ddb([[
            entry(73, 0, 22),
            entry(73, 0, 22),
            entry(73, 1, 51, 90, 1, 22),
            entry(51, 91, 1, 22),
        ]]), WORDS)
        output, flags = self.native(data, (b'SAY "GED" AND LOOK',))
        self.assertEqual(flags[90:92], b"\1\0")
        self.assertEqual(flags[33], 71)
        self.assertEqual(output.count(b"> "), 1)

    def test_full_length_input_and_overflow_cannot_escape_literal_bounds(self):
        for length in (127, 128):
            line = b'SAY "' + b" " * (length - 9) + b'GED"'
            self.assertEqual(len(line), length)
            output, flags = self.native(speech_ddb(), (line,))
            if length == 127:
                self.assertEqual(flags[110:112], bytes((255, 80)))
                self.assertEqual(flags[90:92], b"\0\0")
            else:
                self.assertEqual(flags[90], 1)
            self.assertEqual(output.count(b"> "), 1)

    def test_v3_secondary_sets_done_on_success_and_clears_it_on_failure(self):
        for line in (b'SAY "GED"', b"SAY GED", b'SAY "WALLY"'):
            for profile in ("english", "spanish"):
                with self.subTest(line=line, profile=profile):
                    data = with_vocabulary(process_ddb([[
                        entry(73, 0, 22),
                        entry(51, 99, 1, 73, 1, 114, 51, 90, 1, 22),
                        entry(114, 51, 91, 1, 22),
                        entry(115, 51, 92, 1, 22),
                    ]]), WORDS)
                    _, flags = self.native(data, (line,), profile)
                    self.assertEqual(flags[99], 1)  # LET set done before PARSE.
                    self.assertEqual(flags[90:93],
                                     b"\0\1\0" if line == b'SAY "GED"' else b"\0\0\1")

    def test_secondary_parse_can_be_called_from_a_nested_process(self):
        data = with_vocabulary(process_ddb([
            [
                entry(73, 0, 22),
                entry(75, 1, 125, 34, 90, 22),
            ],
            [
                entry(73, 1, 51, 91, 1, 22),
                entry(51, 92, 1, 22, noun=80),
            ],
        ]), WORDS)
        for profile in ("english", "spanish"):
            output, flags = self.native(data, (b'SAY BOOK "GED"',), profile)
            self.assertEqual(flags[90:93], bytes((80, 0, 1)))
            self.assertEqual(output.count(b"> "), 1)


if __name__ == "__main__":
    unittest.main()
