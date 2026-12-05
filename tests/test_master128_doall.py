from __future__ import annotations

import unittest

from tests.test_master128_interpreter import (
    ROOT,
    myadvent_with_object_actions,
    myadvent_with_two_objects,
    run_interpreter,
)
from tests.test_master128_process_loop import entry, process_ddb_with_objects, with_vocabulary
from tools.daad_ddb import BankedFileReader, DdbContentReader, parse_ddb_header


DAWN = ROOT / "attached_assets/DAWNPAT_1796239200584.DDB"


def doall_ddb(
    processes,
    positions: bytes,
    *,
    names: list[tuple[int, int]] | None = None,
    version: int = 3,
) -> bytes:
    """Add the noun/adjective table needed by DOALL to the process fixture."""
    data = bytearray(
        process_ddb_with_objects(processes, positions, version=version)
    )
    names = names if names is not None else [
        (100 + index % 120, 255) for index in range(len(positions))
    ]
    if len(names) != len(positions):
        raise ValueError("each object needs a noun/adjective pair")
    if names:
        data[26:28] = (0x8400 + len(data)).to_bytes(2, "little")
        data.extend(value for pair in names for value in pair)
    else:
        data[24:26] = b"\x00\x00"
    end_field = 30 if version == 1 else 32
    data[end_field : end_field + 2] = (0x8400 + len(data)).to_bytes(2, "little")
    return bytes(data)


def override_system_message(data: bytes, index: int, text: bytes) -> bytes:
    """Append and select a custom DDB system message."""
    result = bytearray(data)
    old_table = int.from_bytes(result[18:20], "little") - 0x8400
    count = result[6]
    pointers = [
        result[old_table + offset * 2 : old_table + offset * 2 + 2]
        for offset in range(count)
    ]
    message = len(result)
    result.extend(bytes(char ^ 255 for char in text) + b"\xf5")
    pointers[index] = (0x8400 + message).to_bytes(2, "little")
    result[18:20] = (0x8400 + len(result)).to_bytes(2, "little")
    result.extend(b"".join(pointers))
    end_field = 30 if result[0] == 1 else 32
    result[end_field : end_field + 2] = (0x8400 + len(result)).to_bytes(2, "little")
    return bytes(result)


class Master128DoallTests(unittest.TestCase):
    def run_game(self, data: bytes, keys: bytes = b""):
        output, _, _, _, flags, objects = run_interpreter(
            data, keys=keys, capture_flags=True, capture_objects=True, auto_more=True
        )
        self.assertNotIn(b"BAD DDB", output)
        self.assertNotIn(b"UNSUPPORTED CONDACT", output)
        self.assertNotIn(b"UNSUPPORTED DDB", output)
        return output, flags, objects

    def test_visits_objects_in_order_for_all_supported_versions(self) -> None:
        for version in (1, 2, 3):
            with self.subTest(version=version):
                data = doall_ddb(
                    [[entry(85, 0, 125, 50 if version == 1 else 51, 10,
                            49, 10, 1, 22)]],
                    bytes((0, 0, 0)),
                    version=version,
                )
                output, flags, _ = self.run_game(data)
                self.assertNotIn(b"GAME ERROR", output)
                self.assertEqual(flags[10], 3)
                self.assertEqual(flags[50], 2 if version == 1 else 0)

    def test_location_operand_includes_special_object_positions(self) -> None:
        positions = bytes((0, 1, 252, 253, 254))
        for location, expected in ((0, 0), (1, 1), (252, 2), (253, 3), (254, 4), (255, 1)):
            with self.subTest(location=location):
                data = doall_ddb(
                    [[entry(37, 1, 85, location, 49, 10, 1, 22)]], positions
                )
                _, flags, _ = self.run_game(data)
                self.assertEqual((flags[10], flags[50]), (1, 1 if location == 255 else location))
                self.assertEqual(flags[51], expected)

    def test_legacy_v1_rechecks_here_and_indirection_each_iteration(self) -> None:
        for prefix, operand, change in (
            ((), (85, 255), (37, 1)),
            ((51, 20, 0), (85 | 128, 20), (51, 20, 1)),
            ((), (85, 0), (37, 1)),
        ):
            with self.subTest(operand=operand):
                data = doall_ddb(
                    [[entry(*prefix, *operand, *change, 49, 10, 1, 22)]],
                    bytes((0, 1, 0)),
                    version=1,
                )
                _, flags, _ = self.run_game(data)
                self.assertEqual(flags[10], 2)
                self.assertEqual(flags[50], 2 if operand == (85, 0) else 1)

    def test_sets_noun_adjective_and_entry_matching_cache(self) -> None:
        data = doall_ddb(
            [[
                entry(85, 0),
                entry(16, 4, 49, 10, 1, 22, noun=100),
                entry(16, 6, 49, 10, 1, 22, noun=101),
            ]],
            bytes((0, 0)),
            names=[(100, 4), (101, 6)],
        )
        _, flags, _ = self.run_game(data)
        self.assertEqual(flags[10], 2)
        self.assertEqual(flags[34:36], bytes((101, 6)))
        self.assertEqual(flags[51], 1)  # V3 selects the current iteration object.
        self.assertEqual(flags[54:60], bytes(6))

    def test_excludes_the_matching_second_noun_and_adjective(self) -> None:
        data = doall_ddb(
            [[entry(51, 44, 100, 51, 45, 4, 85, 0, 49, 10, 1, 22)]],
            bytes((0, 0, 0)),
            names=[(100, 4), (100, 5), (101, 255)],
        )
        _, flags, _ = self.run_game(data)
        self.assertEqual((flags[10], flags[50]), (2, 0))

    def test_legacy_v1_preserves_an_existing_referred_object_snapshot(self) -> None:
        seed = tuple(value for flag in (51, 54, 55, 56, 57, 58, 59)
                     for value in (51, flag, 77))
        _, flags, _ = self.run_game(doall_ddb(
            [[entry(*seed, 85, 0, 49, 10, 1, 22)]], bytes((0, 0)), version=1,
        ))
        self.assertEqual(flags[10], 2)
        self.assertEqual(flags[50], 1)
        self.assertEqual(bytes(flags[flag] for flag in (51, 54, 55, 56, 57, 58, 59)), b"M" * 7)

    def test_typed_exclusion_uses_vocabulary_and_exact_noun_adjective_pair(self) -> None:
        for version in (1, 2, 3):
            with self.subTest(version=version):
                data = with_vocabulary(doall_ddb(
                    [[
                        entry(73, 0, 22),
                        entry(85, 0, 46 | 128, 50 if version == 1 else 51, 254,
                              49, 10, 1, 22, verb=70, noun=20),
                    ]],
                    bytes((0, 0, 0)),
                    names=[(100, 4), (100, 5), (101, 255)],
                    version=version,
                ), [
                    (b"TAKE", 70, 0), (b"ALL", 20, 2), (b"SMALL", 2, 3),
                    (b"SALVO", 77, 4), (b"RED", 4, 3), (b"BRIDLE", 100, 2),
                ])
                _, flags, objects = self.run_game(
                    data, keys=b"TAKE SMALL ALL SALVO RED BRIDLE\r",
                )
                self.assertEqual((flags[10], flags[50]), (2, 2 if version == 1 else 0))
                self.assertEqual(flags[43:46], bytes((77, 100, 4)))
                self.assertEqual(objects[:3], bytes((0, 254, 254)))

    def test_queued_object_commands_clear_exclusions_between_parse_calls(self) -> None:
        data = with_vocabulary(doall_ddb(
            [[
                entry(73, 0, 22),
                entry(75, 1),
                entry(73, 0, 22),
                entry(75, 2),
                entry(22),
            ], [
                entry(85, 0, 49, 10, 1, 22, verb=70, noun=20),
            ], [
                entry(85, 0, 49, 11, 1, 22, verb=71, noun=20),
            ]],
            bytes((0, 0, 0)),
            names=[(100, 4), (106, 255), (101, 255)],
        ), [
            (b"GET", 70, 0), (b"ALL", 20, 2), (b"THEN", 2, 5),
            (b"EXCEPT", 13, 4), (b"BRIDLE", 106, 2), (b"DROP", 71, 0),
        ])
        _, flags, _ = self.run_game(
            data, keys=b"GET ALL EXCEPT BRIDLE THEN DROP ALL\r",
        )
        # The first DOALL skips the bridle; the second sees all objects because
        # PARSE 0 cleared Noun 2/Adjective 2 before reading the queued clause.
        self.assertEqual((flags[10], flags[11]), (2, 3))
        self.assertEqual(flags[44:46], b"\xff\xff")

    def test_new_parse_clears_every_optional_word_field(self) -> None:
        data = with_vocabulary(doall_ddb(
            [[
                entry(73, 0, 22),
                entry(73, 0, 22),
                entry(16, 255, 17, 255, 85, 0, 46 | 128, 51, 254, 49, 10, 1, 22),
            ]],
            bytes((0, 0)),
            names=[(100, 255), (101, 255)],
        ), [
            (b"GET", 70, 0), (b"ALL", 20, 2), (b"BIG", 3, 3),
            (b"OLD", 4, 3), (b"EXCEPT", 13, 4), (b"BRIDLE", 100, 2),
            (b"QUICK", 2, 1),
        ])
        _, flags, objects = self.run_game(
            data, keys=b"GET BIG ALL QUICK EXCEPT OLD BRIDLE\rGET ALL\r",
        )
        self.assertEqual(flags[10], 2)
        self.assertEqual(objects[:2], bytes((254, 254)))
        self.assertEqual(flags[36], 255)
        self.assertEqual(flags[43:46], b"\xff\xff\xff")
        # DOALL refreshes adjective 1 from each object's own names.
        self.assertEqual(flags[35], 255)

    def test_typed_exclusion_can_leave_no_objects_to_visit(self) -> None:
        data = with_vocabulary(doall_ddb(
            [[
                entry(73, 0, 22),
                entry(85, 0, 49, 10, 1, 22),
            ]],
            b"\x00",
            names=[(100, 255)],
        ), [
            (b"GET", 70, 0), (b"ALL", 20, 2),
            (b"EXCEPT", 13, 4), (b"BRIDLE", 100, 2),
        ])
        _, flags, objects = self.run_game(data, keys=b"GET ALL EXCEPT BRIDLE\r")
        self.assertEqual((flags[10], flags[50]), (0, 0))
        self.assertEqual(flags[53] & 1, 1)
        self.assertEqual(objects[0], 0)

    def test_overlong_get_all_cannot_execute_a_truncated_exclusion(self) -> None:
        data = with_vocabulary(doall_ddb(
            [[entry(73, 0, 22), entry(85, 0, 46 | 128, 51, 254, 22)]],
            bytes((0, 0)),
        ), [(b"GET", 70, 0), (b"ALL", 20, 2), (b"EXCEPT", 13, 4), (b"BRIDLE", 100, 2)])
        _, flags, objects = self.run_game(
            data, keys=b"GET ALL " + b" " * 120 + b"EXCEPT BRIDLE\r",
        )
        self.assertEqual(objects[:2], bytes((0, 0)))
        self.assertEqual(flags[33:37], b"\xff" * 4)
        self.assertEqual(flags[43:46], b"\xff" * 3)

    def test_unnamed_objects_match_the_default_undefined_exclusion(self) -> None:
        data = doall_ddb(
            [[entry(85, 0, 49, 10, 1, 22)]],
            bytes((0, 0)),
            names=[(255, 255), (100, 255)],
        )
        _, flags, _ = self.run_game(data)
        self.assertEqual((flags[10], flags[50]), (1, 0))

    def test_initial_empty_search_returns_notdone_without_running_the_body(self) -> None:
        for positions in (b"", bytes((1, 1))):
            with self.subTest(positions=positions):
                data = doall_ddb(
                    [
                        [entry(75, 1, 115, 51, 10, 1, 22)],
                        [entry(85, 0, 51, 11, 1, 22)],
                    ],
                    positions,
                )
                _, flags, _ = self.run_game(data)
                self.assertEqual((flags[10], flags[11], flags[50]), (1, 0, 0))

    def test_v3_empty_bit_preserves_other_bits_and_older_versions(self) -> None:
        for version in (1, 2, 3):
            for positions, initial in ((b"", 0xAA), (b"\x00", 0xAB)):
                with self.subTest(version=version, positions=positions):
                    data = doall_ddb(
                        [[entry(51, 53, initial, 85, 0, 22)]],
                        positions,
                        version=version,
                    )
                    _, flags, _ = self.run_game(data)
                    expected = initial if version < 3 else (0xAB if not positions else 0xAA)
                    self.assertEqual(flags[53], expected)

    def test_done_notdone_and_table_end_continue_then_return_the_live_status(self) -> None:
        for ending, succeeded in (((22,), True), ((103,), False), ((), True)):
            with self.subTest(ending=ending):
                data = doall_ddb(
                    [
                        [entry(75, 1, 114, 51, 20, 1, 22), entry(115, 51, 21, 1, 22)],
                        [entry(85, 0, 49, 10, 1, *ending)],
                    ],
                    bytes((0, 0)),
                )
                _, flags, _ = self.run_game(data)
                self.assertEqual(flags[10], 2)
                self.assertEqual((flags[20], flags[21]), (1, 0) if succeeded else (0, 1))

    def test_legacy_v1_doall_does_not_mark_a_process_done(self) -> None:
        data = doall_ddb(
            [[entry(75, 1, 115, 51, 10, 1, 22)], [entry(85, 0)]],
            bytes((0, 0)),
            version=1,
        )
        _, flags, _ = self.run_game(data)
        self.assertEqual(flags[10], 1)
        self.assertEqual(flags[50], 1)

    def test_notdone_does_not_clear_status_before_a_continuation(self) -> None:
        data = doall_ddb(
            [
                [entry(75, 1, 115, 51, 11, 1, 22)],
                [entry(51, 20, 1, 85, 0, 114, 49, 10, 1, 103)],
            ],
            bytes((0, 0)),
        )
        _, flags, _ = self.run_game(data)
        self.assertEqual((flags[10], flags[11]), (2, 1))

    def test_subprocess_returns_do_not_advance_the_owners_loop(self) -> None:
        for child_ending in ((22,), (103,), ()):
            with self.subTest(child_ending=child_ending):
                data = doall_ddb(
                    [
                        [entry(75, 1, 51, 12, 1, 22)],
                        [entry(85, 0, 75, 2, 49, 10, 1, 22)],
                        [entry(49, 11, 1, *child_ending)],
                    ],
                    bytes((0, 0)),
                )
                output, flags, _ = self.run_game(data)
                self.assertNotIn(b"GAME ERROR", output)
                self.assertEqual(flags[10:13], bytes((2, 2, 1)))

    def test_nesting_doall_in_the_same_or_another_process_is_game_error_four(self) -> None:
        for processes in (
            [[entry(85, 0, 85, 0)]],
            [[entry(85, 0, 75, 1)], [entry(85, 0)]],
        ):
            with self.subTest(processes=processes):
                output, _, _ = self.run_game(doall_ddb(processes, b"\x00"))
                self.assertIn(b"GAME ERROR 4", output)

    def test_redo_keeps_the_loop_but_restart_cancels_it(self) -> None:
        redo = doall_ddb(
            [[entry(11, 12, 51, 12, 1, 85, 0, 108), entry(49, 10, 1, 22)]],
            bytes((0, 0)),
        )
        output, flags, _ = self.run_game(redo)
        self.assertNotIn(b"GAME ERROR", output)
        self.assertEqual(flags[10], 2)
        restart = doall_ddb(
            [[
                entry(11, 12, 51, 12, 1, 85, 0, 117),
                entry(85, 1, 49, 10, 1, 22),
            ]],
            bytes((0, 1)),
        )
        output, flags, _ = self.run_game(restart)
        self.assertNotIn(b"GAME ERROR", output)
        self.assertEqual((flags[10], flags[50]), (1, 1))

    def test_exit_abandons_the_loop_and_full_restart_clears_it(self) -> None:
        data = doall_ddb([[entry(85, 0, 110, 0, 51, 10, 1)]], b"\x00\x00")
        _, flags, _ = self.run_game(data)
        self.assertEqual((flags[10], flags[50]), (0, 0))
        data = doall_ddb(
            [[entry(73, 0, 22), entry(85, 0, 110, 1, verb=7)]], b"\x00\x00"
        )
        output, _, _ = self.run_game(data, keys=b"GO\rNOPE\r")
        self.assertNotIn(b"GAME ERROR", output)

    def test_moved_objects_are_not_repeated_and_high_object_ids_do_not_wrap(self) -> None:
        for version in (1, 2, 3):
            for positions, expected, last in (
                (b"\x00\x00", 2, 1), (bytes([252] * 254 + [0]), 1, 254),
            ):
                with self.subTest(version=version, count=len(positions)):
                    data = doall_ddb(
                        [[entry(85, 0, 46 | 128, 50 if version == 1 else 51,
                                254, 49, 10, 1, 22)]],
                        positions, version=version,
                    )
                    _, flags, objects = self.run_game(data)
                    self.assertEqual((flags[10], flags[50]),
                                     (expected, last if version == 1 else 0))
                    self.assertEqual(objects[last], 254)

    def test_dawn_patrol_get_all_inventory_and_drop_all(self) -> None:
        output, flags, objects = self.run_game(
            DAWN.read_bytes(), keys=b"\0E\rE\rGET ALL\rI\rDROP ALL\rI\r\x1b"
        )
        for message in (
            b"I now have the saddle.", b"I now have the bridle.",
            b"I've dropped the saddle.", b"I've dropped the bridle.",
        ):
            self.assertIn(message, output)
        self.assertEqual(objects[5:7], bytes((4, 4)))
        self.assertEqual(flags[1], 0)

    def test_dawn_patrol_vocabulary_defines_exclusion_words(self) -> None:
        vocabulary = DdbContentReader(
            BankedFileReader.from_bytes(DAWN.read_bytes())
        ).read_vocabulary()
        actual = {(word.word, word.value, word.word_type) for word in vocabulary}
        self.assertTrue({
            (b"GET", 20, 0), (b"ALL", 20, 2),
            (b"EXCEP", 13, 4), (b"BRIDL", 106, 2),
        } <= actual)

    def test_dawn_patrol_typed_get_all_except_bridle_leaves_it_in_the_room(self) -> None:
        output, flags, objects = self.run_game(
            DAWN.read_bytes(), keys=b"\0E\rE\rGET ALL EXCEPT BRIDLE\rI\r\x1b",
        )
        self.assertIn(b"I now have the saddle.", output)
        self.assertNotIn(b"I now have the bridle.", output)
        self.assertEqual(objects[5:7], bytes((254, 4)))
        self.assertEqual(flags[1], 1)
        inventory = output.split(b"> I")[-1]
        self.assertIn(b"saddle", inventory)
        self.assertNotIn(b"bridle", inventory)

    def test_dawn_patrol_typed_drop_exclusion_and_next_command_clear_it(self) -> None:
        output, flags, objects = self.run_game(
            DAWN.read_bytes(),
            keys=b"\0E\rE\rGET ALL\rDROP ALL EXCEPT BRIDLE\r\x1b",
        )
        self.assertIn(b"I've dropped the saddle.", output)
        self.assertNotIn(b"I've dropped the bridle.", output)
        self.assertEqual(objects[5:7], bytes((4, 254)))
        self.assertEqual(flags[43:46], bytes((13, 106, 255)))
        self.assertEqual(flags[1], 1)
        output, flags, objects = self.run_game(
            DAWN.read_bytes(),
            keys=b"\0E\rE\rGET ALL EXCEPT BRIDLE\rGET ALL\rDROP ALL\r\x1b",
        )
        self.assertIn(b"I now have the bridle.", output)
        self.assertIn(b"I've dropped the bridle.", output)
        self.assertEqual(objects[5:7], bytes((4, 4)))
        self.assertEqual(flags[43:46], b"\xff\xff\xff")
        self.assertEqual(flags[1], 0)

    def test_duplicate_nouns_still_get_both_objects(self) -> None:
        data = bytearray(DAWN.read_bytes())
        header = parse_ddb_header(BankedFileReader.from_bytes(data))
        names = header.file_offsets["object_names"]
        data[names + 12] = data[names + 10]
        _, flags, objects = self.run_game(data, keys=b"\0E\rE\rGET ALL\r\x1b")
        self.assertEqual(objects[5:7], bytes((254, 254)))
        self.assertEqual(flags[1], 2)

    def test_get_capacity_failure_cancels_instead_of_repeating_for_every_object(self) -> None:
        data = bytearray(DAWN.read_bytes())
        header = parse_ddb_header(BankedFileReader.from_bytes(data))
        data[header.file_offsets["object_initially_at"] + 1] = 4
        # The complete game's setup uses ABILITY, not the earlier LET 37 4.
        # Its setup entries share a single physical ABILITY instruction.
        ability = bytes((93, 10, 10))
        self.assertEqual(data.count(ability), 1)
        data = bytearray(data.replace(ability, bytes((93, 1, 10))))
        output, flags, objects = self.run_game(
            data, keys=b"\0E\rE\rGET ALL THEN DROP ALL\r\x1b",
        )
        self.assertEqual(output.count(b"I can't carry any more things."), 1)
        self.assertEqual((objects[1], objects[5], objects[6]), (254, 4, 4))
        self.assertEqual(flags[1], 1)
        self.assertNotIn(b"I've dropped the", output)

    def test_weight_failure_does_not_cancel_the_remaining_objects(self) -> None:
        data = bytearray(DAWN.read_bytes())
        header = parse_ddb_header(BankedFileReader.from_bytes(data))
        weight = header.file_offsets["object_attributes"] + 5
        data[weight] = (data[weight] & 0xC0) | 63
        data = bytearray(
            override_system_message(bytes(data), 43, b"TOO HEAVY: _.")
        )
        output, flags, objects = self.run_game(
            bytes(data), keys=b"\0E\rE\rGET ALL THEN DROP ALL\r\x1b",
        )
        self.assertIn(b"TOO HEAVY:", output)
        self.assertEqual(objects[5:7], bytes((4, 254)))
        self.assertEqual(flags[1], 1)
        self.assertNotIn(b"I've dropped the", output)

    def test_takeout_capacity_failure_also_cancels_the_loop(self) -> None:
        data = myadvent_with_object_actions(
            ddb_data=myadvent_with_two_objects(0, 1, 0, 1),
            get_actions=bytes((48, 1, 51, 37, 0, 85, 0, 91 | 128, 50, 0, 22)),
        )
        output, flags, objects = self.run_game(data, keys=b"\0GET TORCH\r\x1b")
        self.assertEqual(output.count(b"I can't carry any more things."), 1)
        self.assertEqual(objects[:2], bytes((0, 0)))
        self.assertEqual(flags[1], 0)


if __name__ == "__main__":
    unittest.main()
