"""Flag-to-flag arithmetic, including the original V2 byte semantics."""

import unittest

from tests.spectrum_original import original_listing
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import (
    entry, process_ddb, process_ddb_with_locations,
)


class ArithmeticTests(unittest.TestCase):
    def test_arithmetic_saturates_in_both_profiles_and_all_versions(self):
        actions = (
            51, 90, 250, 51, 91, 12, 71, 90, 91,  # saturation to 255
            72, 90, 91,                           # subtract source from destination
            71, 91, 91, 72, 90, 90,              # add same flag / zero
            51, 92, 91, 71 | 128, 92, 93,        # indirect source flag ID
            72 | 128, 92, 94,
            22,
        )
        for profile in ("english", "spanish"):
            for version in (1, 2, 3):
                with self.subTest(profile=profile, version=version):
                    result = run_interpreter(
                        process_ddb([[entry(*actions)]], version=version),
                        language_profile=profile, capture_flags=True)
                    self.assertNotIn(b"UNSUPPORTED", result[0])
                    self.assertNotIn(b"BAD DDB", result[0])
                    self.assertEqual(result[4][90:96], bytes((0, 10, 91, 10, 0, 0)))
                    self.assertEqual(result[4][38], 0)

    def test_operand_direction_indirection_and_boundaries_match_both_originals(self):
        cases = (
            (71, 250, 12, 255), (71, 20, 12, 32),
            (72, 250, 12, 0), (72, 5, 250, 245),
        )
        for profile in ("english", "spanish"):
            for opcode, source, destination, expected in cases:
                actions = (51, 90, source, 51, 91, destination,
                           opcode, 90, 91, 22)
                data = process_ddb([[entry(*actions)]], version=2)
                original = original_listing(data, profile=profile)
                result = run_interpreter(data, language_profile=profile,
                                         capture_flags=True)
                self.assertEqual(original.flags[91], expected)
                self.assertEqual(result[4][91], expected)
            # First-operand indirection selects the source flag number.
            data = process_ddb([[entry(51, 90, 250, 51, 91, 12,
                                       51, 92, 90, 71 | 128, 92, 91, 22)]],
                               version=2)
            original = original_listing(data, profile=profile)
            result = run_interpreter(data, language_profile=profile,
                                     capture_flags=True)
            self.assertEqual(original.flags[91], result[4][91])
            self.assertEqual(result[4][91], 255)

    def test_all_flags_can_be_destinations(self):
        for opcode, value in ((71, 255), (72, 0)):
            actions = []
            for destination in range(255):
                if destination == 38:  # HERE is constrained to a real room.
                    continue
                actions.extend((51, destination, value, 51, 255, 2,
                                opcode, 255, destination))
            # Use flag 254 as source for the final destination, 255.
            actions.extend((51, 255, value, 51, 254, 2,
                            opcode, 254, 255, 22))
            result = run_interpreter(
                process_ddb([[entry(*actions)]]), capture_flags=True)
            expected_flags = bytearray((255 if opcode == 71 else 0,))*256
            expected_flags[38] = 0
            expected_flags[254] = 2
            expected_flags[255] = 255 if opcode == 71 else 0
            expected = bytes(expected_flags)
            self.assertEqual(result[4], expected)

    def test_here_arithmetic_accepts_valid_rooms_and_rejects_invalid_ones(self):
        valid = process_ddb_with_locations(
            [[entry(51, 90, 1, 71, 90, 38, 22)]], (b"Room 0", b"Room 1", b"Room 2"),
            version=2)
        for profile in ("english", "spanish"):
            native = run_interpreter(valid, language_profile=profile, capture_flags=True)
            original = original_listing(valid, profile=profile)
            self.assertEqual(native[4][38], 1)
            self.assertEqual(native[4][38], original.flags[38])
            invalid = process_ddb_with_locations(
                [[entry(51, 90, 255, 71, 90, 38, 22)]],
                (b"Room 0", b"Room 1", b"Room 2"), version=2)
            with self.assertRaisesRegex(AssertionError, "original DAAD game error 1"):
                original_listing(invalid, profile=profile)
            output = run_interpreter(invalid, language_profile=profile)[0]
            self.assertIn(b"GAME ERROR 1", output)

    def test_saturation_matches_original_add_sub_plus_minus(self):
        data = process_ddb([[entry(
            51, 90, 250, 51, 91, 12, 71, 90, 91,
            51, 92, 5, 72, 90, 92, 22)]], version=2)
        for profile in ("english", "spanish"):
            original = original_listing(data, profile=profile)
            native = run_interpreter(data, language_profile=profile, capture_flags=True)
            self.assertEqual(original.flags[91:93], bytes((255, 0)))
            self.assertEqual(native[4][91:93], original.flags[91:93])
            for opcode, value, expected in ((49, 12, 255), (50, 250, 0)):
                plusminus = process_ddb([[entry(51, 90, 250, opcode, 90,
                                                value, 22)]], version=2)
                self.assertEqual(original_listing(plusminus, profile=profile).flags[90],
                                 expected)
                self.assertEqual(run_interpreter(
                    plusminus, language_profile=profile, capture_flags=True)[4][90],
                    expected)

    def test_both_are_actions_and_set_isdone(self):
        for opcode in (71, 72):
            data = process_ddb([[
                entry(opcode, 90, 91, 114, 51, 92, 77, 22),
            ]])
            result = run_interpreter(data, capture_flags=True)
            self.assertEqual(result[4][92], 77)


if __name__ == "__main__":
    unittest.main()
