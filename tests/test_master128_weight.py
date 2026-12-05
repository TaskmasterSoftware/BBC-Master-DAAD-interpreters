"""Execute WEIGHT on the native 6502 and the original English V2 Z80."""

import unittest

from tests.spectrum_original import run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry


def weight_fixture(positions, attributes, *, destination=100, indirect=False,
                   version=3, baseline=None):
    setup = (37, 2, 51, 37, 0, 51, 52, 0, 51, 50, 211,
             51, 70, destination, 51, 100, 199)
    if positions:
        setup += (56, len(positions) - 1)
    action = ((94 | (128 if indirect else 0), 70 if indirect else destination)
              if baseline is None else (51, destination, baseline))
    return object_ddb([
        [entry(*setup, 75, 1, 114, 51, 120, 77, 22)],
        [entry(*action, 114, 51, 121, 88)],
    ], positions, attributes=attributes if positions else None,
        extra=((0, 0),) * len(positions), version=version)


class WeightTests(unittest.TestCase):
    def check_total(self, positions, attributes, expected):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                baseline = weight_fixture(
                    positions, attributes, baseline=expected, version=version,
                )
                _, _, _, _, baseline_flags, baseline_objects = run_interpreter(
                    baseline, keys=b"", capture_flags=True, capture_objects=True,
                    language_profile=profile,
                )
                for indirect in (False, True):
                    with self.subTest(version=version, profile=profile, indirect=indirect,
                                      positions=positions, attributes=attributes):
                        data = weight_fixture(
                            positions, attributes, version=version, indirect=indirect,
                        )
                        output, _, _, _, flags, objects = run_interpreter(
                            data, keys=b"", capture_flags=True, capture_objects=True,
                            language_profile=profile, decimal_flag=True,
                        )
                        self.assertEqual(flags[100], expected)
                        self.assertEqual(flags[120:122], bytes((77, 88)))
                        self.assertEqual(flags, baseline_flags)
                        self.assertEqual(objects, baseline_objects)
                        self.assertEqual(objects[:len(positions)], bytes(positions))
                        self.assertEqual(flags[1], positions.count(254))
                        for error in (b"UNSUPPORTED", b"BAD DDB", b"GAME ERROR", b"An orb"):
                            self.assertNotIn(error, output)
                        if version == 2 and profile == "english":
                            original = run_original(data)
                            self.assertEqual(original.flags[100], expected)
                            self.assertEqual(original.flags[120:122], flags[120:122])
                            self.assertEqual(original.flags[51:60], flags[51:60])
                            self.assertEqual(original.objects, objects[:len(positions)])
                            self.assertEqual(original.output, b"")

    def test_empty_inventory_and_zero_object_database(self):
        self.check_total((), (), 0)
        self.check_total((252, 2, 0), (63, 63, 63), 0)

    def test_carried_and_worn_roots_ignore_room_and_not_created_objects(self):
        self.check_total((254, 253, 2, 252), (7, 11, 31, 50), 18)
        self.check_total((253,), (0xBF,), 63)
        self.check_total((254, 0), (5, 63), 5)  # Object 0 is not a container.

    def test_nested_contents_zero_weight_containers_and_sibling_roots(self):
        for positions, attributes, expected in (
            ((254, 0, 1), (65, 66, 3), 6),
            ((253, 0), (65, 63), 64),
            ((254, 0), (64, 63), 0),
            ((254, 0, 1), (65, 64, 63), 1),
            ((254, 253, 0, 0, 1), (65, 66, 3, 4, 5), 15),
            ((2, 0, 253), (65, 63, 7), 7),
            ((1, 0, 254), (65, 65, 5), 5),  # Unowned cycle is irrelevant.
        ):
            self.check_total(positions, attributes, expected)

    def test_per_object_and_aggregate_saturation(self):
        self.check_total((254,) * 5, (63, 63, 63, 63, 3), 255)
        self.check_total((254,) * 5, (63, 63, 63, 63, 4), 255)
        self.check_total((253, 254, 1, 1, 1, 1), (5, 127, 63, 63, 63, 63), 255)

    def test_depth_cutoff_and_independent_depth_for_each_root(self):
        for count, leaf, expected in ((9, 63, 71), (10, 63, 72),
                                      (10, 65, 9), (11, 63, 9)):
            self.check_total((254, *range(count-1)), (65,) * (count-1) + (leaf,), expected)
        self.check_total(
            (254, *range(9), 253, *range(10, 19)),
            (65,) * 9 + (63,) + (65,) * 9 + (63,), 144,
        )

    def test_last_object_and_all_255_objects_without_index_wrap(self):
        self.check_total((252,) * 254 + (253,), (0,) * 254 + (63,), 63)
        self.check_total((254,) * 255, (0,) * 255, 0)
        self.check_total((254,) * 255, (1,) * 255, 255)

    def test_destinations_and_indirect_aliases(self):
        for destination in (0, 1, 33, 34, 51, 52, 54, 55, 56, 57, 58, 59, 70, 254, 255):
            for profile in ("english", "spanish"):
                for indirect in (False, True):
                    with self.subTest(destination=destination, profile=profile, indirect=indirect):
                        data = weight_fixture(
                            (254, 253), (7, 10), destination=destination,
                            indirect=indirect, version=2,
                        )
                        _, _, _, _, flags = run_interpreter(
                            data, keys=b"", capture_flags=True, language_profile=profile,
                        )
                        self.assertEqual(flags[destination], 17)
                        self.assertEqual(flags[120:122], bytes((77, 88)))
                        original = run_original(data)
                        self.assertEqual(original.flags[destination], flags[destination])
                        # Check every other public flag against an identical
                        # baseline assignment, including aliased snapshot fields.
                        baseline = weight_fixture(
                            (254, 253), (7, 10), destination=destination,
                            version=2, baseline=17,
                        )
                        _, _, _, _, expected = run_interpreter(
                            baseline, keys=b"", capture_flags=True, language_profile=profile,
                        )
                        self.assertEqual(flags, expected)

    def test_logical_word_destinations_update_entry_matching(self):
        for destination in (33, 34):
            for version in (1, 2, 3):
                data = object_ddb([[
                    entry(94, destination),
                    entry(51, 100, 1, 22, **{"verb" if destination == 33 else "noun": 17}),
                    entry(51, 101, 1, 22),
                ]], (254, 253), attributes=(7, 10), version=version)
                for profile in ("english", "spanish"):
                    _, _, _, _, flags = run_interpreter(
                        data, keys=b"", capture_flags=True, language_profile=profile,
                    )
                    self.assertEqual(flags[100:102], bytes((1, 0)))
                    if version == 2:
                        self.assertEqual(run_original(data).flags[100:102], flags[100:102])

    def test_here_destination_is_rejected_before_any_partial_assignment(self):
        for profile in ("english", "spanish"):
            for indirect in (False, True):
                data = weight_fixture(
                    (254,), (17,), destination=38, indirect=indirect, version=2,
                )
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"", capture_flags=True, capture_objects=True,
                    language_profile=profile, decimal_flag=True,
                )
                self.assertIn(b"GAME ERROR 1", output)
                self.assertEqual(flags[38], 2)
                self.assertEqual(flags[100], 199)
                self.assertEqual(flags[120:122], bytes(2))
                self.assertEqual(objects[:1], bytes((254,)))
                with self.assertRaisesRegex(AssertionError, "game error 1"):
                    run_original(data)

    def test_nested_process_and_doall_keep_their_continuations(self):
        for version in (1, 2, 3):
            data = object_ddb([
                [entry(37, 2, 51, 52, 0, 75, 1, 51, 120, 77, 22)],
                [entry(85, 2, 75, 2, 49, 10, 1, 22)],
                [entry(94, 100, 114)],
            ], (2, 2, 254, 253), attributes=(1, 2, 4, 5), version=version)
            for profile in ("english", "spanish"):
                _, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"", capture_flags=True, capture_objects=True,
                    language_profile=profile,
                )
                self.assertEqual((flags[10], flags[100], flags[120]), (2, 9, 77))
                self.assertEqual(objects[:4], bytes((2, 2, 254, 253)))
                if version == 2:
                    original = run_original(data)
                    self.assertEqual(original.flags[100], flags[100])
                    self.assertEqual(original.flags[10], flags[10])
                    self.assertEqual(original.flags[51:60], flags[51:60])

    def test_repeated_totals_follow_live_container_and_inventory_changes(self):
        for version in (1, 2, 3):
            data = object_ddb([[entry(
                37, 2, 94, 100, 46, 0, 1, 94, 101, 46, 3, 254, 94, 102,
                46, 4, 254, 94, 103, 46, 0, 253, 94, 104, 30, 94, 105, 22,
            )]], (254, 0, 253, 1, 3), attributes=(65, 3, 5, 66, 7), version=version)
            for profile in ("english", "spanish"):
                _, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"", capture_flags=True, capture_objects=True,
                    language_profile=profile,
                )
                self.assertEqual(flags[100:106], bytes((9, 5, 14, 14, 18, 0)))
                self.assertEqual(flags[1], 0)
                if version == 2:
                    original = run_original(data)
                    self.assertEqual(original.flags[100:106], flags[100:106])
                    self.assertEqual(original.objects, objects[:5])

    def test_attribute_reads_cross_extent_and_sideways_bank_boundary(self):
        data = weight_fixture((254, 0, 254), (65, 7, 3), version=2)
        split = int.from_bytes(data[28:30], "little") - 0x8400 + 1
        for profile in ("english", "spanish"):
            _, _, _, _, flags = run_interpreter(
                data, keys=b"", capture_flags=True, language_profile=profile,
                split_at=split, first_bank_offset=0x4000 - split,
            )
            self.assertEqual(flags[100], 11)
            self.assertEqual(run_original(data).flags[100], flags[100])

    def test_missing_attributes_return_zero(self):
        self.check_total((254, 253), None, 0)

    def test_truncated_child_aborts_without_storing_the_partial_total(self):
        data = bytearray(object_ddb([[
            entry(51, 100, 199, 94, 100, 51, 120, 77, 22),
        ]], (254, 253, 1), attributes=(17, 65, 7)))
        data[28:30] = (0x8400 + len(data)).to_bytes(2, "little")
        data.extend((17, 65))  # First root works; second root's child is missing.
        data[32:34] = (0x8400 + len(data)).to_bytes(2, "little")
        for profile in ("english", "spanish"):
            output, _, _, _, flags = run_interpreter(
                bytes(data), keys=b"", capture_flags=True, decimal_flag=True,
                language_profile=profile,
            )
            self.assertIn(b"BAD DDB DATA", output)
            self.assertEqual(flags[100], 199)
            self.assertEqual(flags[120], 0)
