"""PARSE/NEWTEXT/INPUT against both original V2 parsers and real editors."""
import unittest

from tests.spectrum_original import run_original
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb, with_vocabulary
from tests.test_master128_system_messages import messages


WORDS = [
    (b"GET", 70, 0), (b"PAINT", 71, 0), (b"LOOK", 72, 0),
    (b"PARK", 81, 2), (b"BENCH", 81, 2), (b"BRUSH", 82, 2),
    (b"NORTH", 2, 2), (b"RED", 9, 3), (b"BLUE", 10, 3),
    (b"WITH", 4, 4), (b"AND", 2, 5), (b"IT", 7, 6),
]
FIELDS = (33, 34, 35, 36, 43, 44, 45, 46, 47)


def fixture(entries, version=2):
    return messages(
        with_vocabulary(process_ddb([entries], version=version), WORDS),
        {i: b"" for i in range(34)},
    )


def native(data, keys=b"", profile="english", **kwargs):
    result = run_interpreter(
        data, keys=keys, language_profile=profile, capture_flags=True,
        decimal_flag=True, **kwargs,
    )
    for error in (b"BAD DDB", b"UNSUPPORTED", b"GAME ERROR"):
        assert error not in result[0], result[0]
    return result


class ParseInputTests(unittest.TestCase):
    def test_empty_timeout_also_exposes_the_edit_buffer_for_recall(self):
        data = fixture([
            entry(51, 49, 0, 83, 1, 1, 73, 0, 51, 100, 1, 22),
            entry(51, 100, 2, 22),
        ])
        for profile in ("english", "spanish"):
            original = run_original(
                data, profile=profile, real_parse_editor=True,
                timed_key_events=(None,),
            )
            flags = native(data, profile=profile)[4]
            self.assertEqual(original.flags[49], 0xC1)
            self.assertEqual(flags[49], original.flags[49])
            self.assertEqual(flags[100], 1)

    def test_punctuation_separates_main_and_secondary_clauses(self):
        for separator in (b",", b".", b";", b":", b"!", b"?", b"-", b"/", b"'"):
            for quoted in (False, True):
                data = fixture([
                    entry(73, 0, 22),
                    entry(*((73, 1, 22) if quoted else (73, 0, 22))),
                    *([entry(73, 1, 22)] if quoted else []),
                    entry(22),
                ])
                phrase = b"GET PARK" + separator + b"LOOK BRUSH"
                line = b'PAINT "' + phrase + b'"' if quoted else phrase
                for profile in ("english", "spanish"):
                    with self.subTest(separator=separator, quoted=quoted, profile=profile):
                        original = run_original(data, (line,), profile=profile)
                        flags = native(data, line + b"\r", profile)[4]
                        for field in FIELDS:
                            self.assertEqual(flags[field], original.flags[field])
                        self.assertEqual(flags[33:35], bytes((72, 82)))

    def test_any_nonzero_parse_operand_selects_secondary_text(self):
        for operand in (1, 2, 255):
            data = fixture([
                entry(73, 0, 22), entry(51, 90, operand, 73 | 128, 90, 22),
                entry(22),
            ])
            for profile in ("english", "spanish"):
                original = run_original(data, (b'PAINT "GET PARK"',), profile=profile)
                flags = native(data, b'PAINT "GET PARK"\r', profile)[4]
                for field in FIELDS:
                    self.assertEqual(flags[field], original.flags[field])

    def test_original_v2_grammar_fields_in_both_languages(self):
        # Seed references explicitly: the original process harness bypasses
        # startup, and must not make its zero-filled RAM look like a parser rule.
        data = fixture([
            entry(51, 46, 82, 51, 47, 10, 73, 0, 51, 100, 1, 22),
            entry(51, 100, 2, 22),
        ])
        for line in (
            b"GET RED PARK", b"GET PARK RED", b"GET IT",
            b"GET PARK IT", b"GET WALLY", b"WALLY", b"PARK",
            b"RED PARK", b"PARK GET", b"NORTH",
            b"PAINT PARK BENCH WITH BRUSH", b"GET PARK WITH PARK",
            b"GET PARK BRUSH BENCH",
        ):
            for profile in ("english", "spanish"):
                with self.subTest(line=line, profile=profile):
                    original = run_original(data, (line,), profile=profile)
                    flags = native(data, line + b"\r", profile)[4]
                    for field in (*FIELDS, 100):
                        self.assertEqual(flags[field], original.flags[field], field)

    def test_conjunction_inherits_verb_but_preserves_first_object_reference(self):
        for version in (1, 2, 3):
            data = fixture([
                entry(73, 0, 22), entry(73, 0, 22), entry(73, 0, 22),
                entry(51, 100, 1, 22),
            ], version)
            line = b"GET RED PARK AND BRUSH AND LOOK IT"
            for profile in ("english", "spanish"):
                with self.subTest(version=version, profile=profile):
                    flags = native(data, line + b"\r", profile)[4]
                    self.assertEqual(flags[33:35], bytes((72, 81)))
                    self.assertEqual(flags[46], 81)
                    if version == 2:
                        original = run_original(data, (line,), profile=profile)
                        for field in FIELDS:
                            self.assertEqual(flags[field], original.flags[field])

    def test_fresh_input_and_newtext_do_not_inherit_the_previous_verb(self):
        for cancel in (False, True):
            data = fixture([
                entry(73, 0, 22),
                entry(*((92,) if cancel else ()), 73, 0, 22),
                entry(22),
            ])
            lines = (b"GET PARK AND LOOK" if cancel else b"GET PARK", b"BRUSH")
            for profile in ("english", "spanish"):
                original = run_original(data, lines, profile=profile)
                flags = native(data, b"\r".join(lines) + b"\r", profile)[4]
                for field in FIELDS:
                    self.assertEqual(flags[field], original.flags[field])
                self.assertEqual(flags[33:35], bytes((255, 82)))

    def test_input_operands_match_original_and_preserve_other_control_bits(self):
        for stream in (0, 1, 7, 8, 255):
            for options in (0, 1, 2, 4, 7, 255):
                data = fixture([
                    entry(51, 49, 0xC7, 51, 90, stream,
                          96 | 128, 90, options, 22),
                ])
                for profile in ("english", "spanish"):
                    with self.subTest(stream=stream, options=options, profile=profile):
                        original = run_original(data, profile=profile)
                        flags = native(data, profile=profile)[4]
                        self.assertEqual(flags[41], original.flags[41])
                        self.assertEqual(flags[49], original.flags[49])

    def test_input_redirects_echo_and_restores_the_print_window(self):
        for stream, selected in ((0, 2), (1, 1), (8, 2), (255, 7)):
            for profile in ("english", "spanish"):
                data = fixture([
                    entry(78, 2, 82, 4, 2, 107, 4, 12,
                          78, 1, 82, 10, 3, 107, 4, 12,
                          78, 7, 82, 16, 4, 107, 4, 12,
                          78, 2, 96, stream, 0, 73, 0, 22),
                    entry(22),
                ])
                original = run_original(
                    data, confirmations=(b"GET",), real_parse_editor=True,
                    capture_windows=True, profile=profile,
                )
                self.assertEqual({w for _, w in original.editor_glyphs}, {selected})
                result = native(data, b"GET\r", profile,
                                capture_screen=True, capture_video=True)
                flags, screen, video = result[4:]
                self.assertEqual(flags[63], 2)
                self.assertEqual(screen.bounds, (2, 4, 13, 7))
                x, y = {1: (3, 10), 2: (4, 5), 7: (4, 16)}[selected]
                self.assertEqual(screen.rows[y][x:x+3], "GET")

    def test_clear_and_reprint_options_apply_after_completed_input(self):
        for profile in ("english", "spanish"):
            for options in range(4):
                data = fixture([
                    entry(78, 1, 82, 10, 3, 107, 4, 12, 78, 0,
                          96, 1, options, 73, 0, 22),
                    entry(22),
                ])
                original = run_original(
                    data, confirmations=(b"GET",), real_parse_editor=True,
                    profile=profile,
                )
                result = native(data, b"GET\r", profile, capture_screen=True)
                output, flags, screen = result[0], result[4], result[5]
                self.assertEqual(flags[49], options << 3)
                self.assertEqual(b"GET\r" in original.output, bool(options & 2))
                self.assertEqual(output.count(b"GET"), 1 + bool(options & 2))
                row = screen.rows[10] if len(screen.rows) > 10 else ""
                self.assertEqual("GET" in row, not bool(options & 1))
                self.assertEqual(flags[63], 0)

    def test_inter_character_timeout_and_recall_match_real_v2_editor(self):
        for recall in (0, 4):
            data = fixture([
                entry(51, 42, 2, 96, 1, recall, 83, 1, 0,
                      51, 33, 99, 51, 34, 98, 51, 46, 82, 51, 47, 10,
                      73, 0, 125, 49, 100, 125, 33, 101, 125, 34, 102,
                      73, 0, 51, 103, 1, 22),
                entry(51, 103, 2, 22),
            ])
            for profile in ("english", "spanish"):
                with self.subTest(recall=recall, profile=profile):
                    original = run_original(
                        data, real_parse_editor=True, profile=profile,
                        timed_key_events=tuple(b"GET") + (None,) + tuple(b" PARK\r"),
                    )
                    flags = native(
                        data, b"GET PARK\r", profile,
                        key_poll_delays=(0, 0, 0, 100),
                    )[4]
                    for field in (*FIELDS, 49, 100, 101, 102, 103):
                        self.assertEqual(flags[field], original.flags[field], field)
                    self.assertEqual(flags[100], 0xC0 | (recall << 3))
                    self.assertEqual(flags[101:103], bytes((99, 98)))
                    self.assertEqual(flags[33], 70 if recall else 255)

    def test_v3_parser_bits_are_sentence_local_and_preserve_unrelated_bits(self):
        for version in (1, 2, 3):
            data = fixture([
                entry(51, 53, 0xCF, 73, 0, 22),
                entry(125, 53, 100, 73, 0, 22), entry(22),
            ], version)
            for profile in ("english", "spanish"):
                flags = native(
                    data, b"GET WITH WALLY PARK AND LOOK\r", profile,
                )[4]
                self.assertEqual(flags[100], 0xFF if version == 3 else 0xCF)
                self.assertEqual(flags[53], 0xCF)


if __name__ == "__main__":
    unittest.main()
