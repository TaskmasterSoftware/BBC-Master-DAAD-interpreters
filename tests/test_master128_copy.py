"""The five native copy actions, compared with actual original V2 execution."""

import unittest

from tests.spectrum_original import run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry


def copy_fixture(opcode, first, second, *, positions=(254, 253, 2),
                 attributes=None, setup=(), indirect=False, pointer=240, version=2):
    count = len(positions)
    prefix = (37, 2, 51, 1, positions.count(254), 51, 37, 4, 51, 52, 255,
              51, 33, 255, 51, 34, 255, 51, 44, 255, 51, 45, 255,
              51, 46, 0, 51, 47, 0)
    if count:
        prefix += (56, count-1)
    prefix += setup
    if indirect:
        prefix += (51, pointer, first)
    return object_ddb([
        [entry(*prefix, 75, 1, 114, 51, 120, 77, 22)],
        [entry(opcode | (128 if indirect else 0), pointer if indirect else first,
               second, 114, 51, 121, 88)],
    ], positions, version=version,
        attributes=attributes if attributes is not None else tuple((3+2*i) & 63 for i in range(count)),
        extra=tuple(((i+1) & 255, 128 | (i & 127)) for i in range(count)))


class CopyTests(unittest.TestCase):
    def run_copy(self, data, *, profile="english", error=None):
        output, _, _, _, flags, objects = run_interpreter(
            data, keys=b"", capture_flags=True, capture_objects=True,
            language_profile=profile, decimal_flag=True,
        )
        self.assertNotIn(b"UNSUPPORTED", output)
        self.assertNotIn(b"BAD DDB", output)
        if error is None:
            self.assertNotIn(b"GAME ERROR", output)
            self.assertEqual(flags[120:122], bytes((77, 88)))
        else:
            self.assertIn(f"GAME ERROR {error}".encode(), output)
            self.assertEqual(flags[120:122], bytes(2))
        if data[0] == 2:
            original = run_original(data, capture_error=True)
            self.assertEqual(original.game_error, error)
            self.assertEqual(original.flags, flags)
            self.assertEqual(original.objects, objects[:data[3]])
            self.assertEqual(original.output, b"")
        return flags, objects

    def test_directions_indirection_and_snapshots_in_both_builds_and_all_versions(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for indirect in (False, True):
                    for opcode, first, second, setup, positions, value in (
                        (119, 0, 71, (), (254, 253, 2), 254),
                        (121, 0, 1, (), (254, 254, 2), None),
                        (123, 70, 1, (51, 70, 17), (254, 17, 2), None),
                        (125, 70, 71, (51, 70, 17, 51, 71, 99), (254, 253, 2), 17),
                        (126, 71, 70, (51, 70, 17, 51, 71, 99), (254, 253, 2), 17),
                    ):
                        with self.subTest(version=version, profile=profile,
                                          indirect=indirect, opcode=opcode):
                            data = copy_fixture(opcode, first, second, setup=setup,
                                                version=version, indirect=indirect)
                            flags, objects = self.run_copy(data, profile=profile)
                            self.assertEqual(objects[:3], bytes(positions))
                            self.assertEqual(flags[1], positions.count(254))
                            reference = 1 if opcode in (121, 123) else 2
                            old_position = 253 if reference == 1 else 2
                            weight = 5 if reference == 1 else 7
                            extra = (0, 0) if version == 1 else (128 | reference, reference+1)
                            self.assertEqual(flags[51], reference)
                            self.assertEqual(flags[54:60], bytes((old_position, weight, 0, 0, *extra)))
                            if value is not None:
                                self.assertEqual(flags[71], value)

    def test_flag_copies_preserve_every_byte_and_adjacent_flags(self):
        for opcode, first, second in ((125, 70, 71), (126, 71, 70)):
            for value in range(256):
                with self.subTest(opcode=opcode, value=value):
                    data = copy_fixture(opcode, first, second, setup=(
                        51, 69, 201, 51, 70, value, 51, 71, 199, 51, 72, 202, 51, 73, 203,
                    ))
                    flags, objects = self.run_copy(data)
                    self.assertEqual(flags[69:74], bytes((201, value, value, 202, 203)))
                    self.assertEqual(objects[:3], bytes((254, 253, 2)))

    def test_flag_zero_255_self_copy_and_indirection_aliases(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for source, destination in ((0, 255), (255, 0), (0, 0), (255, 255), (70, 70)):
                    for opcode in (125, 126):
                        for indirect in (False, True):
                            first, second = ((source, destination) if opcode == 125
                                             else (destination, source))
                            data = copy_fixture(
                                opcode, first, second, version=version, indirect=indirect,
                                setup=(51, source, 173),
                            )
                            flags, _ = self.run_copy(data, profile=profile)
                            self.assertEqual(flags[source], 173)
                            self.assertEqual(flags[destination], 173)
                for pointer in (0, 255, 70):
                    for opcode, first, second, setup, destination, expected in (
                        (119, 0, pointer, (), pointer, 254),
                        (125, 70, 71, (), 71, 70 if pointer == 70 else 0),
                        (126, pointer, 71, (51, 71, 17), pointer, 17),
                        (123, 70, 1, (), None, 70 if pointer == 70 else 0),
                    ):
                        data = copy_fixture(
                            opcode, first, second, version=version, indirect=True,
                            pointer=pointer, setup=setup,
                        )
                        flags, objects = self.run_copy(data, profile=profile)
                        if destination is None:
                            self.assertEqual(objects[1], expected)
                        else:
                            self.assertEqual(flags[destination], expected)

    def test_position_copy_counts_all_location_classes_and_pre_move_snapshot(self):
        for opcode in (121, 123):
            for old in (0, 1, 2, 9, 251, 252, 253, 254):
                for new in (0, 1, 2, 9, 251, 252, 253, 254):
                    data = copy_fixture(
                        opcode, 0 if opcode == 121 else 70, 1,
                        positions=(new, old, 2), setup=(51, 70, new),
                    )
                    flags, objects = self.run_copy(data)
                    self.assertEqual(objects[:3], bytes((new, new, 2)))
                    self.assertEqual(flags[1], 2 * int(new == 254))
                    self.assertEqual(flags[51], 1)
                    self.assertEqual(flags[54], old)

    def test_object_self_copy_and_last_object_without_touching_neighbours(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for opcode, first, second, setup, expected in (
                    (119, 254, 255, (), (252, 253)),
                    (121, 254, 253, (), (253, 253)),
                    (121, 254, 254, (), (252, 253)),
                    (123, 255, 254, (51, 255, 254), (252, 254)),
                ):
                    positions = (252,) * 254 + (253,)
                    data = copy_fixture(
                        opcode, first, second, positions=positions,
                        setup=setup, version=version, indirect=True,
                    )
                    flags, objects = self.run_copy(data, profile=profile)
                    self.assertEqual(objects[:253], bytes((252,)) * 253)
                    self.assertEqual(objects[253:255], bytes(expected))
                    if opcode == 119:
                        self.assertEqual(flags[255], 253)

    def test_copyfo_reads_flag_aliases_before_selection_or_count_updates(self):
        for source in (0, 1, 33, 34, 50, 51, 52, 54, 55, 56, 57, 58, 59, 63, 70, 255):
            for indirect in (False, True):
                data = copy_fixture(
                    123, source, 0, setup=(51, source, 17), indirect=indirect,
                )
                flags, objects = self.run_copy(data)
                self.assertEqual(objects[0], 17)
                self.assertEqual(flags[1], 16 if source == 1 else 0)
                self.assertEqual(flags[51], 0)
                self.assertEqual(flags[54], 254)
        flags, objects = self.run_copy(copy_fixture(123, 38, 1))
        self.assertEqual(objects[1], 2)  # HERE is a readable source flag.
        self.assertEqual(flags[38], 2)

    def test_only_the_first_operand_is_indirected(self):
        for opcode, first, second, setup, expected in (
            (119, 0, 71, (51, 71, 72, 51, 72, 199), 254),
            (125, 70, 71, (51, 70, 17, 51, 71, 72, 51, 72, 199), 17),
            (126, 71, 70, (51, 70, 17, 51, 17, 199), 17),
            (121, 0, 5, (51, 5, 6), None),
            (123, 70, 5, (51, 70, 254, 51, 5, 6), None),
        ):
            data = copy_fixture(
                opcode, first, second, setup=setup, indirect=True,
                positions=(254, 2, 252, 252, 252, 253, 2),
            )
            flags, objects = self.run_copy(data)
            if expected is None:
                self.assertEqual(objects[5:7], bytes((254, 2)))
            else:
                self.assertEqual(flags[71], expected)
                if opcode != 126:
                    self.assertEqual(flags[72], 199)

    def test_container_positions_are_not_rejected_as_undefined_rooms(self):
        for opcode, first in ((121, 0), (123, 70)):
            flags, objects = self.run_copy(copy_fixture(
                opcode, first, 1, positions=(4, 254, 2, 252, 2),
                attributes=(3, 5, 7, 0, 65), setup=(51, 70, 4),
            ))
            self.assertEqual(objects[:5], bytes((4, 4, 2, 252, 2)))
            self.assertEqual((flags[1], flags[51], flags[54], flags[55]), (0, 1, 254, 5))
        flags, _ = self.run_copy(copy_fixture(
            119, 0, 100, positions=(254, 0, 2), attributes=(65, 7, 3),
        ))
        self.assertEqual((flags[100], flags[51], flags[55]), (254, 2, 3))

    def test_flag_copies_need_no_objects(self):
        for version in (1, 2, 3):
            for opcode, first, second in ((125, 0, 255), (126, 255, 0)):
                for profile in ("english", "spanish"):
                    flags, _ = self.run_copy(copy_fixture(
                        opcode, first, second, positions=(), version=version,
                        setup=(51, 0, 173),
                    ), profile=profile)
                    self.assertEqual((flags[0], flags[255]), (173, 173))

    def test_flag_destinations_change_only_the_explicit_byte_not_reference_or_window(self):
        for destination in (1, 35, 36, 50, 51, 52, 54, 55, 56, 57, 58, 59, 63, 255):
            for opcode, first, second in (
                (119, 0, destination), (125, 70, destination), (126, destination, 70),
            ):
                data = copy_fixture(opcode, first, second, setup=(51, 70, 254))
                flags, objects = self.run_copy(data)
                self.assertEqual(flags[destination], 254)
                self.assertEqual(objects[:3], bytes((254, 253, 2)))

    def test_logical_word_destinations_change_subsequent_entry_matching(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for destination in (33, 34):
                    for opcode in (119, 125, 126):
                        first, second = ((destination, 70) if opcode == 126 else
                                         (0 if opcode == 119 else 70, destination))
                        data = object_ddb([[
                            entry(51, 70, 17, opcode, first, second),
                            entry(51, 100, 1, 22,
                                  **{"verb" if destination == 33 else "noun": 17}),
                            entry(51, 101, 1, 22),
                        ]], (17,), attributes=(3,), version=version)
                        _, _, _, _, flags = run_interpreter(
                            data, keys=b"", capture_flags=True, language_profile=profile,
                        )
                        self.assertEqual(flags[100:102], bytes((1, 0)))
                        if version == 2:
                            self.assertEqual(run_original(data).flags[100:102], flags[100:102])

    def test_here_destinations_and_copyfo_255_fail_before_reference_changes(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for indirect in (False, True):
                    for opcode, first, second in ((119, 0, 38), (125, 70, 38), (126, 38, 70)):
                        self.run_copy(copy_fixture(
                            opcode, first, second, setup=(51, 70, 17),
                            version=version, indirect=indirect,
                        ), profile=profile, error=1)
                    flags, objects = self.run_copy(copy_fixture(
                        123, 70, 1, setup=(51, 70, 255), version=version, indirect=indirect,
                    ), profile=profile, error=2)
                    self.assertEqual(flags[51], 2)
                    self.assertEqual(objects[:3], bytes((254, 253, 2)))
        for opcode, first, second in ((125, 38, 38), (126, 38, 38)):
            flags, _ = self.run_copy(copy_fixture(opcode, first, second))
            self.assertEqual(flags[38], 2)  # A valid HERE self-copy is legal.

    def test_here_accepts_valid_rooms_but_rejects_the_first_out_of_range_value(self):
        # Covers the shared weight writer too: it formerly rejected ALL writes
        # to Flag 38, an overstrict interpretation exposed by copy comparisons.
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for value in (0, 1, 2, 3, 255):
                    for opcode in (119, 125, 126):
                        first, second = ((38, 70) if opcode == 126 else
                                         (0 if opcode == 119 else 70, 38))
                        flags, _ = self.run_copy(copy_fixture(
                            opcode, first, second, positions=(value, 253, 2),
                            setup=(51, 70, value), version=version,
                        ), profile=profile, error=None if value < 3 else 1)
                        self.assertEqual(flags[38], value if value < 3 else 2)
                for weight in (0, 1, 2, 3, 63):
                    for opcode, operands in ((89, (0, 38)), (94, (38,))):
                        data = object_ddb([[
                            entry(37, 2, opcode, *operands, 51, 120, 77, 22),
                        ]], (254,), attributes=(weight,), version=version)
                        output, _, _, _, flags = run_interpreter(
                            data, keys=b"", capture_flags=True, language_profile=profile,
                        )
                        self.assertEqual(flags[38], weight if weight < 3 else 2)
                        self.assertEqual(flags[120], 77 if weight < 3 else 0)
                        self.assertEqual(b"GAME ERROR 1" in output, weight >= 3)
                        if version == 2:
                            original = run_original(data, capture_error=True)
                            self.assertEqual(original.flags[38], flags[38])
                            self.assertEqual(original.game_error, 1 if weight >= 3 else None)

    def test_copyoo_preserves_even_a_255_position_byte_without_here_resolution(self):
        for profile in ("english", "spanish"):
            flags, objects = self.run_copy(copy_fixture(
                121, 0, 1, positions=(255, 252, 2),
            ), profile=profile)
            self.assertEqual(objects[:3], bytes((255, 255, 2)))
            self.assertEqual(flags[54], 252)

    def test_invalid_object_indices_fail_explicitly_including_empty_database(self):
        for version in (1, 2, 3):
            for count in (0, 1, 255):
                for opcode, first, second in (
                    (119, count, 100), (121, count, 0),
                    (121, 0, count), (123, 70, count),
                ):
                    data = copy_fixture(opcode, first, second, positions=(252,)*count,
                                        setup=(51, 70, 254), version=version)
                    for profile in ("english", "spanish"):
                        output, _, _, _, flags, objects = run_interpreter(
                            data, keys=b"", capture_flags=True, capture_objects=True,
                            language_profile=profile,
                        )
                        self.assertIn(b"BAD DDB DATA", output)
                        self.assertEqual(flags[120:122], bytes(2))
                        self.assertEqual(objects[:count], bytes((252,))*count)
                        self.assertEqual(flags[51], count-1 if count else 0)

    def test_nested_processes_and_doall_keep_their_own_continuations(self):
        for version in (1, 2, 3):
            for opcode, first, second in (
                (119, 0, 100), (121, 2, 3), (123, 70, 3), (125, 70, 100), (126, 100, 70),
            ):
                data = object_ddb([
                    [entry(37, 2, 51, 52, 255, 51, 70, 253, 75, 1, 51, 120, 77, 22)],
                    [entry(85, 2, 75, 2, 49, 10, 1, 22)],
                    [entry(opcode, first, second, 114)],
                ], (2, 2, 253, 252), attributes=(1, 2, 3, 4), version=version)
                for profile in ("english", "spanish"):
                    output, _, _, _, flags, objects = run_interpreter(
                        data, keys=b"", capture_flags=True, capture_objects=True,
                        language_profile=profile,
                    )
                    self.assertNotIn(b"BAD DDB", output)
                    self.assertNotIn(b"UNSUPPORTED", output)
                    self.assertEqual((flags[10], flags[120]), (2, 77))
                    self.assertEqual(objects[:2], bytes((2, 2)))
                    if opcode in (121, 123):
                        self.assertEqual(objects[3], 253)
                    if version == 2:
                        original = run_original(data)
                        self.assertEqual(original.objects, objects[:4])
                        self.assertEqual(original.flags[10], flags[10])
                        self.assertEqual(original.flags[51:60], flags[51:60])

    def test_selected_metadata_crosses_bank_extent_and_uses_pre_move_position(self):
        for opcode, first in ((121, 0), (123, 70)):
            data = copy_fixture(opcode, first, 1, setup=(51, 70, 254))
            split = int.from_bytes(data[30:32], "little") - 0x8400 + 3
            original = run_original(data)
            for profile in ("english", "spanish"):
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"", capture_flags=True, capture_objects=True,
                    split_at=split, first_bank_offset=0x4000-split,
                    language_profile=profile,
                )
                self.assertNotIn(b"BAD DDB", output)
                self.assertEqual(flags, original.flags)
                self.assertEqual(objects[:3], original.objects)
                self.assertEqual(flags[54], 253)

    def test_container_snapshot_includes_contents_before_copying(self):
        for opcode, first in ((121, 2), (123, 70)):
            data = copy_fixture(
                opcode, first, 0, positions=(254, 0, 2),
                attributes=(65, 7, 3), setup=(51, 70, 2),
            )
            original = run_original(data)
            for profile in ("english", "spanish"):
                _, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"", capture_flags=True, capture_objects=True,
                    language_profile=profile,
                )
                self.assertEqual(objects[:3], original.objects)
                self.assertEqual(flags[51], 0)
                self.assertEqual(flags[54], 254)
                self.assertEqual(flags[55], 8)
                self.assertEqual(original.flags[55], 8)
                self.assertEqual(flags[:55] + flags[56:], original.flags[:55] + original.flags[56:])

    def test_truncated_destination_metadata_aborts_before_moving_or_counting(self):
        for opcode, first in ((121, 0), (123, 70)):
            data = bytearray(object_ddb([[
                entry(51, 1, 1, 56, 0, 51, 70, 254, opcode, first, 1, 51, 120, 77, 22),
            ]], (254, 253, 2), attributes=(3, 5, 7)))
            data[30:32] = (0x8400+len(data)).to_bytes(2, "little")
            data.extend((1, 2, 3))  # Object 0's pair is valid, object 1's is short.
            data[32:34] = (0x8400+len(data)).to_bytes(2, "little")
            for profile in ("english", "spanish"):
                output, _, _, _, flags, objects = run_interpreter(
                    bytes(data), keys=b"", capture_flags=True, capture_objects=True,
                    language_profile=profile, decimal_flag=True,
                )
                self.assertIn(b"BAD DDB DATA", output)
                self.assertEqual(flags[1], 1)
                self.assertEqual(flags[120], 0)
                self.assertEqual(objects[:3], bytes((254, 253, 2)))
