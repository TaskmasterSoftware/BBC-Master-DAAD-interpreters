"""WEIGH's bounded, saturated container totals run on both actual CPUs."""

import unittest

from tests.spectrum_original import run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry


def weigh_fixture(positions, attributes, *, obj=0, destination=100, indirect=False, version=3):
    data = object_ddb([
        [entry(51, 52, 255, 56, len(positions)-1, 51, 70, obj, 75, 1,
               114, 51, 120, 77, 22)],
        [entry(89 | (128 if indirect else 0), 70 if indirect else obj, destination,
               114, 51, 121, 88)],
    ], positions, attributes=attributes, extra=((0, 0),) * len(positions), version=version)
    return data


class WeighTests(unittest.TestCase):
    def check_weight(self, positions, attributes, expected, *, obj=0):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for indirect in (False, True):
                    with self.subTest(version=version, profile=profile, indirect=indirect,
                                      positions=positions, attributes=attributes, obj=obj):
                        data = weigh_fixture(
                            positions, attributes, obj=obj, version=version, indirect=indirect,
                        )
                        output, _, _, _, flags, objects = run_interpreter(
                            data, keys=b"", capture_flags=True, capture_objects=True,
                            language_profile=profile, decimal_flag=True,
                        )
                        self.assertEqual(flags[100], expected)
                        self.assertEqual(flags[120:122], bytes((77, 88)))
                        self.assertEqual(objects[:len(positions)], bytes(positions))
                        self.assertEqual(flags[51], len(positions)-1)
                        self.assertNotIn(b"UNSUPPORTED", output)
                        self.assertNotIn(b"BAD DDB", output)
                        if version == 2 and profile == "english":
                            original = run_original(data)
                            self.assertEqual(original.flags[100], flags[100])
                            self.assertEqual(original.flags[120:122], flags[120:122])
                            self.assertEqual(original.objects, objects[:len(positions)])
                            self.assertEqual(original.flags[51:60], flags[51:60])

    def test_base_weights_container_flags_zero_weight_and_nested_siblings(self):
        for positions, attributes, weight in (
            ((254,), (0,), 0),
            ((253,), (0xBF,), 63),
            ((254,), (0x47,), 7),
            ((254, 0), (5, 63), 5),
            ((254, 0), (0x40, 63), 0),
            ((254, 0, 1), (0x41, 0x42, 3), 6),
            ((254, 0, 1), (0x41, 0x40, 63), 1),
            ((254, 0, 0, 1), (0x41, 0x42, 63, 63), 129),
        ):
            self.check_weight(positions, attributes, weight)

    def test_weight_saturates_at_255_rather_than_wrapping(self):
        self.check_weight((254, 0, 0, 0, 0), (127, 63, 63, 63, 3), 255)
        self.check_weight((254, 0, 0, 0, 0), (127, 63, 63, 63, 4), 255)
        self.check_weight((254, 0, 0, 0, 0), (127, 63, 63, 63, 63), 255)

    def test_original_cutoff_distinguishes_a_tenth_level_leaf_from_a_container(self):
        for count in (8, 9, 10, 12):
            positions = (254, *range(count-1))
            self.check_weight(positions, (65,) * count, min(count, 9))
        self.check_weight((254, *range(9)), (*((65,) * 9), 63), 72)
        self.check_weight((254, *range(10)), (*((65,) * 10), 63), 9)

    def test_cycles_are_bounded_and_successive_calls_reset_the_depth(self):
        self.check_weight((0, 2), (65, 1), 9)
        self.check_weight((1, 0, 2), (65, 65, 1), 9)
        data = object_ddb([[
            entry(89, 0, 100, 89, 0, 101, 89, 0, 102, 22),
        ]], (0,), attributes=(65,), version=2)
        _, _, _, _, flags = run_interpreter(data, keys=b"", capture_flags=True)
        self.assertEqual(flags[100:103], bytes((9, 9, 9)))
        self.assertEqual(run_original(data).flags[100:103], flags[100:103])

    def test_last_object_and_destination_indices_and_literal_second_operand(self):
        positions = (2,) * 254 + (254,)
        attributes = (1,) * 254 + (63,)
        self.check_weight(positions, attributes, 63, obj=254)
        for destination in (0, 1, 51, 52, 55, 70, 100, 254, 255):
            for indirect in (False, True):
                data = weigh_fixture((254, 2), (17, 3), destination=destination,
                                     indirect=indirect, version=2)
                _, _, _, _, flags = run_interpreter(data, keys=b"", capture_flags=True)
                original = run_original(data)
                self.assertEqual(flags[destination], 17)
                self.assertEqual(original.flags[destination], flags[destination])
                self.assertEqual(flags[120:122], bytes((77, 88)))
                if destination != 70:
                    self.assertEqual(flags[70], 0)

    def test_weigh_writes_logical_sentence_destinations_coherently(self):
        for destination in (33, 34):
            data = object_ddb([[
                entry(89, 0, destination),
                entry(51, 100, 1, 22, **{"verb" if destination == 33 else "noun": 17}),
                entry(51, 101, 1, 22),
            ]], (254,), attributes=(17,), version=2)
            for profile in ("english", "spanish"):
                _, _, _, _, flags = run_interpreter(
                    data, keys=b"", capture_flags=True, language_profile=profile,
                )
                self.assertEqual(flags[100:102], bytes((1, 0)))
                self.assertEqual(run_original(data).flags[100:102], flags[100:102])

    def test_weigh_rejects_direct_assignment_to_here_without_continuing(self):
        data = weigh_fixture((254,), (17,), destination=38, version=2)
        output, _, _, _, flags = run_interpreter(data, keys=b"", capture_flags=True)
        self.assertIn(b"GAME ERROR 1", output)
        self.assertEqual(flags[38], 0)
        self.assertEqual(flags[120:122], bytes(2))
        with self.assertRaisesRegex(AssertionError, "game error 1"):
            run_original(data)

    def test_invalid_object_fails_explicitly(self):
        data = weigh_fixture((254,), (17,), obj=255)
        output, _, _, _, flags = run_interpreter(data, keys=b"", capture_flags=True)
        self.assertIn(b"BAD DDB DATA", output)
        self.assertEqual(flags[120:122], bytes(2))

    def test_weigh_preserves_the_owning_doall_and_nested_process(self):
        data = object_ddb([
            [entry(37, 2, 75, 1, 51, 120, 77, 22)],
            [entry(85, 2, 75, 2, 49, 10, 1, 22)],
            [entry(89, 0, 100)],
        ], (2, 2, 0), attributes=(65, 4, 2), version=2)
        original = run_original(data)
        for profile in ("english", "spanish"):
            _, _, _, _, flags, objects = run_interpreter(
                data, keys=b"", language_profile=profile,
                capture_flags=True, capture_objects=True,
            )
            self.assertEqual(flags[10], 2)
            self.assertEqual(flags[100], 3)
            self.assertEqual(flags[120], 77)
            self.assertEqual(flags[100], original.flags[100])
            self.assertEqual(flags[10], original.flags[10])
            self.assertEqual(objects[:3], original.objects)

    def test_banked_attributes_can_cross_a_sideways_bank_boundary(self):
        data = weigh_fixture((254, 0), (65, 7), version=2)
        split = int.from_bytes(data[28:30], "little") - 0x8400 + 1
        for profile in ("english", "spanish"):
            _, _, _, _, flags = run_interpreter(
                data, keys=b"", capture_flags=True, language_profile=profile,
                split_at=split, first_bank_offset=0x4000 - split,
            )
            self.assertEqual(flags[100], 8)
            self.assertEqual(run_original(data).flags[100], flags[100])

    def test_absent_attribute_table_has_zero_weight(self):
        data = weigh_fixture((254,), None)
        _, _, _, _, flags = run_interpreter(data, keys=b"", capture_flags=True)
        self.assertEqual(flags[100], 0)
        self.assertEqual(flags[120:122], bytes((77, 88)))

    def test_truncated_child_attribute_aborts_recursion_without_a_partial_store(self):
        data = bytearray(object_ddb([[
            entry(51, 100, 199, 89, 0, 100, 51, 120, 77, 22),
        ]], (254, 0), attributes=(65, 1)))
        data[28:30] = (0x8400 + len(data)).to_bytes(2, "little")
        data.append(65)  # Root exists; its child's attribute would be past EOF.
        data[32:34] = (0x8400 + len(data)).to_bytes(2, "little")
        output, _, _, _, flags = run_interpreter(
            bytes(data), keys=b"", capture_flags=True, decimal_flag=True,
        )
        self.assertIn(b"BAD DDB DATA", output)
        self.assertEqual(flags[100], 199)
        self.assertEqual(flags[120], 0)
