"""V2 flag-writing CondActs compared with both original language builds."""

import unittest

from tests.spectrum_original import original_listing
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import (
    entry, process_ddb, process_ddb_with_locations,
)


class FlagWriteCondactTests(unittest.TestCase):
    def assert_v2_match(self, data, expected, *, flag=90):
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                original = original_listing(data, profile=profile)
                native = run_interpreter(
                    data, language_profile=profile, capture_flags=True,
                )
                self.assertEqual(original.flags[flag], expected)
                self.assertEqual(native[4][flag], expected)

    def test_set_clear_plus_minus_and_let_match_v2_values_and_isdone(self):
        cases = (
            (47, (33,), 33, 255),
            (48, (33,), 33, 0),
            (49, (90, 5), 90, 25),
            (50, (90, 5), 90, 15),
            (51, (33, 17), 33, 17),
        )
        for version in (1, 2, 3):
            for opcode, operands, destination, expected in cases:
                with self.subTest(version=version, opcode=opcode):
                    setup = (51, 90, 20) if opcode in (49, 50) else ()
                    data = process_ddb([[
                        entry(*setup, opcode, *operands, 114, 51, 80, 77, 22),
                    ]], version=version)
                    for profile in ("english", "spanish"):
                        if version == 2:
                            original = original_listing(data, profile=profile)
                            self.assertEqual(original.flags[destination], expected)
                            self.assertEqual(original.flags[80], 77)
                        flags = run_interpreter(
                            data, language_profile=profile, capture_flags=True,
                        )[4]
                        self.assertEqual(flags[destination], expected)
                        self.assertEqual(flags[80], 77)

    def test_first_operand_indirection_works_for_all_five_condacts(self):
        cases = (
            (47, (47 | 128, 20), 255),
            (48, (48 | 128, 20), 0),
            (49, (49 | 128, 20, 10), 255),
            (50, (50 | 128, 20, 10), 0),
            (51, (51 | 128, 20, 17), 17),
        )
        for version in (1, 2, 3):
            for opcode, action, expected in cases:
                with self.subTest(version=version, opcode=opcode):
                    initial = 250 if opcode == 49 else 5
                    data = process_ddb([[
                        entry(51, 20, 33, 51, 33, initial, *action,
                              114, 51, 80, 77, 22),
                    ]], version=version)
                    for profile in ("english", "spanish"):
                        if version == 2:
                            self.assertEqual(
                                original_listing(data, profile=profile).flags[33],
                                expected,
                            )
                        flags = run_interpreter(
                            data, language_profile=profile, capture_flags=True,
                        )[4]
                        self.assertEqual(flags[33], expected)
                        self.assertEqual(flags[80], 77)

    def test_writes_keep_logical_sentence_words_in_sync(self):
        cases = (
            # CLEAR and LET can turn the noun into a later process-table match.
            (entry(51, 34, 17, 48, 34),
             entry(51, 80, 1, verb=255, noun=0)),
            (entry(51, 34, 17, 51, 34, 0),
             entry(51, 80, 1, verb=255, noun=0)),
            # Arithmetic changes a cached word as well as the public flag.
            (entry(51, 33, 0, 49, 33, 17),
             entry(51, 80, 1, verb=17)),
            (entry(51, 33, 34, 50, 33, 17),
             entry(51, 80, 1, verb=17)),
            # SET replaces the current noun with the null-word value 255.
            (entry(51, 34, 17, 47, 34),
             entry(51, 80, 1, verb=255, noun=17)),
        )
        for first, next_entry in cases:
            data = process_ddb([[
                first, next_entry, entry(51, 81, 1),
            ]], version=2)
            for profile in ("english", "spanish"):
                with self.subTest(profile=profile, first=first):
                    original = original_listing(data, profile=profile)
                    native = run_interpreter(
                        data, language_profile=profile, capture_flags=True,
                    )[4]
                    self.assertEqual(native[80:82], original.flags[80:82])

    def test_set_clear_and_valid_let_here_match_v2(self):
        cases = (
            (47, (38,), 255),
            (48, (38,), 0),
            (51, (38, 1), 1),
            (49, (38, 1), 1),
            (50, (51, 38, 2, 50, 38, 1), 1),
        )
        locations = (b"Room 0", b"Room 1", b"Room 2")
        for opcode, operands, expected in cases:
            actions = operands if opcode == 50 else (opcode, *operands)
            data = process_ddb_with_locations(
                [[entry(*actions, 22)]], locations, version=2,
            )
            self.assert_v2_match(data, expected, flag=38)

    def test_let_and_arithmetic_reject_invalid_here_but_set_does_not(self):
        locations = (b"Room 0", b"Room 1", b"Room 2")
        invalid = (
            (51, (38, 255)),
            (49, (38, 5)),
            (50, (51, 38, 10, 50, 38, 3)),
        )
        for opcode, stream in invalid:
            if opcode == 50:
                actions = stream
            else:
                actions = (opcode, *stream)
            data = process_ddb_with_locations(
                [[entry(*actions, 22)]], locations, version=2,
            )
            for profile in ("english", "spanish"):
                with self.subTest(opcode=opcode, profile=profile):
                    with self.assertRaisesRegex(
                        AssertionError, "original DAAD game error 1",
                    ):
                        original_listing(data, profile=profile)
                    output = run_interpreter(
                        data, language_profile=profile,
                    )[0]
                    self.assertIn(b"GAME ERROR 1", output)


if __name__ == "__main__":
    unittest.main()
