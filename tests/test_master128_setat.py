"""V3 SETAT flag-bit behavior in the assembled Master 128 interpreters."""

import unittest

from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb


def run_setat(version, stream, *, setup=()):
    data = process_ddb(
        [[entry(*setup, *stream)]],
        version=version,
    )
    output, _, _, _, flags = run_interpreter(data, capture_flags=True)
    if b"BAD DDB" in output or b"UNSUPPORTED" in output:
        raise AssertionError(output)
    return flags


class Master128SetAtTests(unittest.TestCase):
    def test_clear_set_and_toggle_bits(self):
        for operation, initial, expected in (
            (0, 0xFF, 0xFE),
            (1, 0x00, 0x01),
            (2, 0x00, 0x01),
            (2, 0x01, 0x00),
            (3, 0x01, 0x00),
            (4, 0xFF, 0xFE),
            (5, 0x00, 0x01),
            (255, 0x01, 0x00),
        ):
            with self.subTest(operation=operation, initial=initial):
                flags = run_setat(
                    3,
                    (51, 59, initial, 124, 0, operation),
                )
                self.assertEqual(flags[59], expected)

    def test_attribute_numbers_count_down_from_flag_59(self):
        for attribute, target, bit in (
            (0, 59, 0),
            (7, 59, 7),
            (8, 58, 0),
            (255, 28, 7),
        ):
            with self.subTest(attribute=attribute):
                flags = run_setat(3, (124, attribute, 1))
                self.assertEqual(flags[target], 1 << bit)

    def test_v3_setat_uses_flags_28_through_59_even_with_altflags(self):
        flags = run_setat(
            3,
            (124, 0, 1),
            setup=(51, 53, 2),
        )
        self.assertEqual(flags[59], 1)
        self.assertEqual(flags[91], 0)

    def test_extension_works_in_all_database_versions_and_both_profiles(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                with self.subTest(version=version, profile=profile):
                    data = process_ddb([[entry(124, 0, 1)]], version=version)
                    output, _, _, _, flags = run_interpreter(
                        data, capture_flags=True, language_profile=profile,
                    )
                    self.assertNotIn(b"UNSUPPORTED", output)
                    self.assertEqual(flags[59], 1)

    def test_first_operand_supports_flag_indirection(self):
        flags = run_setat(
            3,
            (124 | 0x80, 70, 1),
            setup=(51, 70, 8),
        )
        self.assertEqual(flags[58], 1)

    def test_bit_update_keeps_cached_verb_matching_coherent(self):
        data = process_ddb(
            [[entry(51, 33, 0, 124, 208, 1), entry(51, 98, 1, verb=1)]],
            version=3,
        )
        output, _, _, _, flags = run_interpreter(data, capture_flags=True)
        self.assertNotIn(b"BAD DDB", output)
        self.assertEqual(flags[33], 1)
        self.assertEqual(flags[98], 1)

    def test_every_attribute_and_operation_in_both_profiles(self):
        # Store each resulting flag outside the attribute bank before the next
        # operation. One DDB exercises all 256 bits without hundreds of boots.
        stream = []
        for group in range(32):
            target = 59 - group
            stream.extend((48, target))
            for operation in (1, 0, 2):
                for bit in range(8):
                    stream.extend((124, group * 8 + bit, operation))
                destination = {1: 128, 0: 160, 2: 192}[operation] + group
                stream.extend((125, target, destination))
            stream.extend((48, target))
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                with self.subTest(version=version, profile=profile):
                    output, _, _, _, flags = run_interpreter(
                        process_ddb([[entry(*stream)]], version=version),
                        capture_flags=True, language_profile=profile,
                    )
                    self.assertNotIn(b"BAD DDB", output)
                    self.assertNotIn(b"UNSUPPORTED", output)
                    self.assertNotIn(b"GAME ERROR", output)
                    self.assertEqual(flags[128:160], bytes([255]) * 32)
                    self.assertEqual(flags[160:192], bytes(32))
                    self.assertEqual(flags[192:224], bytes([255]) * 32)

    def test_changes_flags_not_stored_object_attributes(self):
        from tests.test_master128_current_object import object_ddb

        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                data = object_ddb(
                    [[entry(56, 0, 124, 0, 1, 125, 59, 100,
                            56, 0, 125, 59, 101)]],
                    (0,), version=2, extra=((0, 0),),
                )
                output, _, _, _, flags, objects = run_interpreter(
                    data, language_profile=profile,
                    capture_flags=True, capture_objects=True,
                )
                self.assertNotIn(b"BAD DDB", output)
                self.assertEqual(flags[100:102], b"\x01\x00")
                self.assertEqual(objects[0], 0)

    def test_sets_done_and_continues_nested_process(self):
        data = process_ddb([
            [entry(75, 1, 114, 51, 100, 1)],
            [entry(124, 0, 1, 114, 51, 101, 1)],
        ], version=2)
        output, _, _, _, flags = run_interpreter(data, capture_flags=True)
        self.assertNotIn(b"BAD DDB", output)
        self.assertEqual(flags[100:102], b"\x01\x01")


if __name__ == "__main__":
    unittest.main()
