"""Process-driven execution checks, independent of MYADVENT's process layout."""

import unittest

from tests.test_master128_interpreter import (
    ROOT,
    myadvent_with_object_actions,
    run_interpreter,
)
from tests.spectrum_original import run_original
from tools.daad_ddb import BankedFileReader, parse_ddb_header


def process_ddb(processes: list[list[tuple[int, int, bytes]]], version: int = 3) -> bytes:
    """Build a Spectrum DDB whose process count and CondActs are test-defined."""
    data = bytearray(60)
    base = 0x8400

    def pointer(offset: int) -> bytes:
        return (base + offset).to_bytes(2, "little")

    data[:8] = bytes((version, 0x10, 0, 0, 0, 1, 0, len(processes)))
    data[22:24] = pointer(len(data))
    data.extend(bytes(char ^ 255 for char in b"GO   ") + bytes((7, 0, 0)))
    message_offset = len(data)
    data.extend(bytes(char ^ 255 for char in b"MARK.") + b"\xf5")
    data[16:18] = pointer(len(data))
    data.extend(pointer(message_offset))
    data.extend(bytes(max(0, 200 - len(data))))
    entries: list[list[tuple[int, int, int]]] = []
    for process in processes:
        records = []
        for verb, noun, stream in process:
            records.append((verb, noun, len(data)))
            data.extend(stream + b"\xff")
        entries.append(records)
    process_offsets = []
    for records in entries:
        process_offsets.append(len(data))
        for verb, noun, stream in records:
            data.extend(bytes((verb, noun)) + pointer(stream))
        data.append(0)
    data[10:12] = pointer(len(data))
    for offset in process_offsets:
        data.extend(pointer(offset))
    # Empty but valid configurable prompts/ANYKEY for process-only fixtures.
    empty_message = len(data)
    data.append(0xF5)
    data[6] = 17
    data[18:20] = pointer(len(data))
    data.extend(pointer(empty_message) * 17)
    end_offset = 30 if version == 1 else 32
    data[end_offset : end_offset + 2] = pointer(len(data))
    return bytes(data)


def entry(*stream: int, verb: int = 255, noun: int = 255) -> tuple[int, int, bytes]:
    return verb, noun, bytes(stream)


def with_vocabulary(
    data: bytes, words: list[tuple[bytes, int, int]]
) -> bytes:
    """Replace a fixture's vocabulary without relocating its other tables."""
    data = bytearray(data)
    data[22:24] = (0x8400 + len(data)).to_bytes(2, "little")
    for word, value, word_type in words:
        data.extend(char ^ 255 for char in word[:5].ljust(5, b" "))
        data.extend((value, word_type))
    data.append(0)
    end_offset = 30 if data[0] == 1 else 32
    data[end_offset:end_offset + 2] = (0x8400 + len(data)).to_bytes(2, "little")
    return bytes(data)


def process_ddb_with_objects(
    processes: list[list[tuple[int, int, bytes]]],
    positions: bytes,
    version: int = 3,
) -> bytes:
    """Add initial object positions and three rooms to a process-only fixture."""
    data = bytearray(process_ddb(processes, version=version))
    data[3] = len(positions)
    data[4] = 3
    data[24:26] = (0x8400 + len(data)).to_bytes(2, "little")
    data.extend(positions)
    end_offset = 30 if version == 1 else 32
    data[end_offset:end_offset + 2] = (0x8400 + len(data)).to_bytes(2, "little")
    return bytes(data)


def process_ddb_with_locations(
    processes: list[list[tuple[int, int, bytes]]],
    descriptions: tuple[bytes, ...],
    version: int = 3,
) -> bytes:
    """Add a location table with ordinary XOR-encoded text records."""
    data = bytearray(process_ddb(processes, version=version))
    base = 0x8400
    data[4] = len(descriptions)
    data[14:16] = (base + len(data)).to_bytes(2, "little")
    lookup = len(data)
    data.extend(bytes(2 * len(descriptions)))
    pointers = []
    for description in descriptions:
        pointers.append(len(data))
        data.extend(bytes(char ^ 0xFF for char in description))
        data.append(0xF5)
    for index, offset in enumerate(pointers):
        data[lookup + index * 2:lookup + index * 2 + 2] = (
            base + offset
        ).to_bytes(2, "little")
    end_offset = 30 if version == 1 else 32
    data[end_offset:end_offset + 2] = (base + len(data)).to_bytes(2, "little")
    return bytes(data)


class Master128ProcessLoopTests(unittest.TestCase):
    def test_presence_conditions_respect_room_and_special_object_states(self) -> None:
        for version in (1, 2, 3):
            for room in (0, 1, 2):
                for position in (0, 1, 2, 252, 253, 254):
                    with self.subTest(version=version, room=room, position=position):
                        _, *_, flags, objects = run_interpreter(
                            process_ddb_with_objects([[
                                entry(37, room),
                                entry(4, 0, 51, 10, 1),
                                entry(5, 0, 51, 11, 1),
                                entry(22),
                            ]], bytes((position,)), version=version),
                            keys=b"",
                            capture_flags=True,
                            capture_objects=True,
                        )
                        present = position in (room, 253, 254)
                        self.assertEqual(flags[10], int(present))
                        self.assertEqual(flags[11], int(not present))
                        self.assertEqual(flags[38], room)
                        self.assertEqual(objects[0], position)

    def test_presence_conditions_follow_the_player_between_rooms(self) -> None:
        _, *_, flags = run_interpreter(
            process_ddb_with_objects([[
                entry(37, 0),
                entry(4, 0, 51, 10, 1),
                entry(5, 0, 51, 11, 1),
                entry(37, 1),
                entry(4, 0, 51, 12, 1),
                entry(5, 0, 51, 13, 1),
                entry(37, 2),
                entry(4, 0, 51, 14, 1),
                entry(5, 0, 51, 15, 1),
                entry(22),
            ]], b"\x01"),
            keys=b"",
            capture_flags=True,
        )
        self.assertEqual(flags[10:16], bytes((0, 1, 1, 0, 0, 1)))

    def test_presence_conditions_reject_invalid_object_numbers(self) -> None:
        for object_number in (1, 255):
            with self.subTest(object_number=object_number):
                _, *_, flags = run_interpreter(
                    process_ddb_with_objects([[
                        entry(4, object_number, 51, 10, 1),
                        entry(5, object_number, 51, 11, 1),
                        entry(22),
                    ]], b"\x00"),
                    keys=b"",
                    capture_flags=True,
                )
                self.assertEqual(flags[10:12], bytes((0, 0)))

    def test_presence_conditions_support_first_argument_indirection(self) -> None:
        _, *_, flags = run_interpreter(
            process_ddb_with_objects([[
                entry(51, 20, 0, 37, 1),
                entry(4 | 128, 20, 51, 10, 1),
                entry(5 | 128, 20, 51, 11, 1),
                entry(51, 20, 1),
                entry(4 | 128, 20, 51, 12, 1),
                entry(5 | 128, 20, 51, 13, 1),
                entry(22),
            ]], b"\x01\x02"),
            keys=b"",
            capture_flags=True,
        )
        self.assertEqual(flags[10:14], bytes((1, 0, 0, 1)))

    def test_default_carry_limits_are_initialized_for_all_versions(self) -> None:
        for version in (1, 2, 3):
            with self.subTest(version=version):
                _, *_, flags = run_interpreter(
                    process_ddb([[entry(22)]], version=version),
                    keys=b"",
                    capture_flags=True,
                )
                self.assertEqual(flags[37], 4)
                self.assertEqual(flags[52], 10)

    def test_database_initialization_can_override_default_carry_limits(self) -> None:
        for count, weight in ((2, 6), (0, 0)):
            with self.subTest(count=count, weight=weight):
                _, *_, flags = run_interpreter(
                    process_ddb([[entry(51, 37, count, 51, 52, weight, 22)]]),
                    keys=b"",
                    capture_flags=True,
                )
                self.assertEqual(flags[37], count)
                self.assertEqual(flags[52], weight)

    def test_restart_keeps_database_carry_limits(self) -> None:
        _, *_, flags = run_interpreter(
            process_ddb([[
                entry(11, 10, 51, 37, 2, 51, 52, 6, 51, 10, 1, 117),
                entry(22),
            ]]),
            keys=b"",
            capture_flags=True,
        )
        self.assertEqual(flags[37], 2)
        self.assertEqual(flags[52], 6)

    def test_exit_restart_reinitializes_default_carry_limits(self) -> None:
        _, *_, flags = run_interpreter(
            process_ddb([[
                entry(73, 0, 22),
                entry(51, 37, 2, 51, 52, 6, 110, 1, verb=7),
            ]]),
            keys=b"GO\rNOPE\r",
            capture_flags=True,
        )
        self.assertEqual(flags[37], 4)
        self.assertEqual(flags[52], 10)

    def test_adjective_and_adverb_use_manual_flag_numbers(self) -> None:
        for adjective, adverb, expect_match in ((4, 6, True), (6, 4, False)):
            with self.subTest(adjective=adjective, adverb=adverb):
                _, *_, flags = run_interpreter(
                    process_ddb([[
                        entry(51, 35, adjective, 51, 36, adverb),
                        entry(16, 4, 17, 6, 51, 10, 1, 22),
                    ]]),
                    keys=b"",
                    capture_flags=True,
                )
                self.assertEqual(flags[10], int(expect_match))

    def test_automatic_object_matching_uses_adjective_not_adverb(self) -> None:
        for adjective, adverb, expect_worn in ((4, 6, True), (6, 4, False)):
            with self.subTest(adjective=adjective, adverb=adverb):
                data = bytearray(myadvent_with_object_actions(
                    get_actions=bytes((51, 35, adjective, 51, 36, adverb, 33, 22)),
                    object_wearable=True,
                ))
                header = parse_ddb_header(BankedFileReader.from_bytes(data))
                names = header.file_offsets["object_names"]
                self.assertIsNotNone(names)
                data[names + 1] = 4
                output, *_, objects = run_interpreter(
                    bytes(data),
                    keys=b"\0GET TORCH\r\x1b",
                    capture_objects=True,
                )
                self.assertEqual(objects[0], 253 if expect_worn else 254)
                if expect_worn:
                    self.assertIn(b"I'm now wearing the pocket torch. (lit)", output)
                else:
                    self.assertNotIn(b"I'm now wearing", output)

    def test_single_process_done_returns_without_reading_input(self) -> None:
        output, *_ = run_interpreter(process_ddb([[entry(38, 0, 22)]]), keys=b"")
        self.assertIn(b"MARK.", output)
        self.assertNotIn(b"> ", output)

    def test_mes_does_not_add_messages_final_newline(self) -> None:
        output, *_ = run_interpreter(process_ddb([[entry(77, 0, 22)]]), keys=b"")
        self.assertTrue(output.endswith(b"MARK."))

    def test_desc_prints_literal_location_without_an_automatic_newline(self) -> None:
        descriptions = (b"South\rhall.", b"The northern gallery.")
        cases = (
            (entry(19, 1, 114, 77, 0, 22), b"The northern gallery.MARK."),
            (entry(37, 0, 19, 0, 114, 77, 0, 22), b"South\n\rhall.MARK."),
        )
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for action, expected in cases:
                    with self.subTest(version=version, profile=profile, action=action):
                        data = process_ddb_with_locations(
                            [[action]], descriptions, version=version,
                        )
                        output, *_ = run_interpreter(
                            data,
                            keys=b"",
                            language_profile=profile,
                        )
                        self.assertTrue(output.endswith(expected), output[-100:])
                        if version == 2 and profile == "english":
                            spectrum_expected = expected.replace(b"\n\r", b"\r")
                            self.assertEqual(run_original(data).output, spectrum_expected)

    def test_desc_rejects_255_as_an_invalid_location_number(self) -> None:
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                with self.subTest(version=version, profile=profile):
                    data = process_ddb_with_locations(
                        [[entry(19, 255, 22)]], (b"Only room.",), version=version,
                    )
                    output, *_ = run_interpreter(
                        data, keys=b"", language_profile=profile,
                    )
                    self.assertIn(b"BAD DDB DATA", output)

    def test_falling_off_process_zero_returns_without_a_host_loop(self) -> None:
        output, *_ = run_interpreter(process_ddb([[entry(38, 0)]]), keys=b"")
        self.assertEqual(output.count(b"MARK."), 1)
        self.assertNotIn(b"> ", output)

    def test_empty_process_zero_returns_without_input(self) -> None:
        output, *_ = run_interpreter(process_ddb([[]]), keys=b"")
        self.assertNotIn(b"> ", output)
        self.assertNotIn(b"BAD DDB", output)

    def test_redo_restarts_current_table(self) -> None:
        output, *_, flags = run_interpreter(
            process_ddb([[
                entry(15, 10, 2, 49, 10, 1, 108),
                entry(38, 0, 22),
            ]]),
            keys=b"",
            capture_flags=True,
        )
        self.assertEqual(flags[10], 2)
        self.assertEqual(output.count(b"MARK."), 1)

    def test_nested_redo_preserves_callers_continuation_and_next_entry(self) -> None:
        output, *_, flags = run_interpreter(
            process_ddb([
                [entry(75, 1, 51, 10, 9), entry(38, 0, 22)],
                [entry(15, 11, 2, 49, 11, 1, 108), entry(22)],
            ]),
            keys=b"",
            capture_flags=True,
        )
        self.assertEqual(flags[10:12], bytes((9, 2)))
        self.assertEqual(output.count(b"MARK."), 1)

    def test_parse_success_advances_to_next_entry(self) -> None:
        output, *_, flags = run_interpreter(
            process_ddb([[
                entry(73, 0, 51, 10, 99, 22),
                entry(51, 10, 7, 38, 0, 22, verb=7),
            ]]),
            keys=b"GO\r",
            capture_flags=True,
        )
        self.assertIn(b"> GO", output)
        self.assertEqual(flags[10], 7)

    def test_parse_failure_continues_to_next_condact(self) -> None:
        output, *_, flags = run_interpreter(
            process_ddb([[
                entry(73, 0, 51, 10, 99, 22),
                entry(51, 10, 7, 22),
            ]]),
            keys=b"NOPE\r",
            capture_flags=True,
        )
        self.assertIn(b"> NOPE", output)
        self.assertEqual(flags[10], 99)
        self.assertEqual(flags[33], 255)

    def test_parse_populates_all_word_fields_from_vocabulary_for_each_version(self) -> None:
        words = [
            (b"GET", 71, 0), (b"ALL", 29, 2), (b"SMALL", 4, 3),
            (b"SALVO", 77, 4), (b"BRIDLE", 109, 2), (b"OLD", 6, 3),
            (b"SOFTLY", 8, 1),
        ]
        for version in (1, 2, 3):
            for command in (
                b"GET SMALL ALL SOFTLY SALVO OLD BRIDLE",
                b"  get   all small salvo bridle old softly  ",
            ):
                with self.subTest(version=version, command=command):
                    data = with_vocabulary(process_ddb([[
                        entry(73, 0, 22),
                        # Entry matching uses cached verb/noun, not only flags.
                        entry(16, 4, 17, 8, 51, 10, 1, 22, verb=71, noun=29),
                    ]], version=version), words)
                    output, *_, flags = run_interpreter(
                        data, keys=command + b"\r", capture_flags=True,
                    )
                    self.assertNotIn(b"BAD DDB", output)
                    before_noun = command.startswith(b"GET SMALL")
                    self.assertEqual(flags[10], int(before_noun))
                    self.assertEqual(flags[33:37], bytes((71, 29, 4 if before_noun else 255, 8)))
                    self.assertEqual(flags[43:46], bytes((77, 109, 6 if before_noun else 4)))
                    if version == 2:
                        original = run_original(data, (command.upper(),))
                        for field in (33, 34, 35, 36, 43, 44, 45):
                            self.assertEqual(flags[field], original.flags[field])

    def test_parse_keeps_first_fields_when_additional_words_repeat_types(self) -> None:
        data = with_vocabulary(process_ddb([[
            entry(73, 0, 22), entry(51, 10, 1, 22),
        ]]), [
            (b"GET", 70, 0), (b"DROP", 71, 0),
            (b"ALL", 20, 2), (b"BRIDLE", 106, 2), (b"SADDLE", 105, 2),
            (b"BIG", 3, 3), (b"OLD", 4, 3), (b"NEW", 5, 3),
            (b"EXCEPT", 13, 4), (b"FROM", 3, 4),
            (b"QUICK", 2, 1), (b"SLOW", 3, 1),
        ])
        _, *_, flags = run_interpreter(
            data,
            keys=b"GET BIG ALL QUICK EXCEPT OLD BRIDLE DROP NEW SADDLE FROM SLOW\r",
            capture_flags=True,
        )
        self.assertEqual(flags[10], 1)
        self.assertEqual(flags[33:37], bytes((70, 20, 3, 2)))
        self.assertEqual(flags[43:46], bytes((13, 106, 4)))

    def test_parse_english_adjective_after_noun_uses_second_slot(self) -> None:
        data = with_vocabulary(process_ddb([[
            entry(73, 0, 22), entry(22),
        ]]), [
            (b"GET", 70, 0), (b"ALL", 20, 2), (b"BRIDLE", 106, 2),
            (b"OLD", 4, 3), (b"EXCEPT", 13, 4),
        ])
        _, *_, flags = run_interpreter(
            data, keys=b"GET ALL EXCEPT OLD BRIDLE\r", capture_flags=True,
        )
        self.assertEqual(flags[35], 255)
        self.assertEqual(flags[43:46], bytes((13, 106, 4)))

    def test_parse_ignores_unknown_words_around_a_recognized_noun(self) -> None:
        data = with_vocabulary(process_ddb([[
            entry(73, 0, 22), entry(51, 10, 1, 22),
        ]]), [(b"GET", 70, 0), (b"ALL", 20, 2), (b"BRIDLE", 106, 2)])
        _, *_, flags = run_interpreter(
            data, keys=b"PLEASE KINDLY GET THE ALL EXCEPT BRIDLE NOW\r",
            capture_flags=True,
        )
        self.assertEqual(flags[10], 1)
        self.assertEqual(flags[33:35], bytes((70, 20)))
        # Unknown EXCEPT must not synthesize a preposition or an English ID.
        self.assertEqual(flags[43:46], bytes((255, 106, 255)))

    def test_parse_does_not_merge_words_across_a_vocabulary_conjunction(self) -> None:
        data = with_vocabulary(process_ddb([[
            entry(73, 0, 22), entry(22),
        ]]), [
            (b"GET", 70, 0), (b"ALL", 20, 2), (b"THEN", 2, 5),
            (b"DROP", 71, 0), (b"BRIDLE", 106, 2),
        ])
        _, *_, flags = run_interpreter(
            data, keys=b"GET ALL THEN DROP BRIDLE\r", capture_flags=True,
        )
        self.assertEqual(flags[33:35], bytes((70, 20)))
        self.assertEqual(flags[43:46], b"\xff\xff\xff")

    def test_parse_runs_each_direction_clause_through_the_process_loop(self) -> None:
        data = with_vocabulary(process_ddb([[
            entry(73, 0, 22),
            entry(51, 10, 1, verb=7, noun=1),
            entry(73, 0, 22),
            entry(51, 11, 1, verb=7, noun=2),
            entry(73, 0, 22),
            entry(51, 12, 1, verb=7, noun=3),
            entry(22),
        ]]), [
            (b"GO", 7, 0), (b"EAST", 1, 2), (b"THEN", 2, 5),
            (b"NORTH", 2, 2), (b"SOUTH", 3, 2),
        ])
        _, *_, flags = run_interpreter(
            data, keys=b"GO EAST THEN GO NORTH THEN GO SOUTH\r",
            capture_flags=True,
        )
        self.assertEqual(flags[10:13], b"\x01\x01\x01")
        self.assertEqual(flags[33:35], bytes((7, 3)))

    def test_newtext_discards_queued_clause_before_next_parse(self) -> None:
        data = with_vocabulary(process_ddb([[
            entry(73, 0, 22),
            entry(92, 73, 0, verb=7, noun=1),
            entry(51, 10, 1, verb=7, noun=2),
            entry(51, 11, 1, verb=7, noun=3),
            entry(22),
        ]]), [
            (b"GO", 7, 0), (b"EAST", 1, 2), (b"THEN", 2, 5),
            (b"WEST", 3, 2), (b"NORTH", 2, 2),
        ])
        _, *_, flags = run_interpreter(
            data, keys=b"GO EAST THEN GO WEST\rGO NORTH\r",
            capture_flags=True,
        )
        self.assertEqual(flags[10:12], b"\x01\x00")

    def test_restart_discards_queued_clause_before_restarting_process_zero(self) -> None:
        data = with_vocabulary(process_ddb([[
            entry(73, 0, 22),
            entry(117, verb=7, noun=1),
            entry(51, 10, 1, verb=7, noun=2),
            entry(51, 11, 1, verb=7, noun=3),
            entry(22),
        ]]), [
            (b"GO", 7, 0), (b"EAST", 1, 2), (b"THEN", 2, 5),
            (b"WEST", 3, 2), (b"NORTH", 2, 2),
        ])
        _, *_, flags = run_interpreter(
            data, keys=b"GO EAST THEN GO WEST\rGO NORTH\r",
            capture_flags=True,
        )
        self.assertEqual(flags[10:12], b"\x01\x00")

    def test_parse_accepts_full_buffer_but_rejects_overflow_and_drains_the_line(self) -> None:
        for length, expected in ((127, 1), (128, 0), (300, 0)):
            with self.subTest(length=length):
                _, *_, flags = run_interpreter(
                    process_ddb([[
                        entry(75, 1, 125, 10, 11, 75, 1, 22),
                    ], [
                        entry(73, 0, 22),
                        entry(49, 10, 1, 22, verb=7),
                    ]]),
                    keys=b"GO" + b" " * (length - 2) + b"\rGO\r",
                    capture_flags=True,
                )
                self.assertEqual(flags[10:12], bytes((expected + 1, expected)))

    def test_condition_failure_skips_only_current_entry(self) -> None:
        _, *_, flags = run_interpreter(
            process_ddb([[
                entry(13, 10, 1, 51, 11, 99),
                entry(51, 11, 7, 22),
            ]]),
            keys=b"",
            capture_flags=True,
        )
        self.assertEqual(flags[11], 7)

    def test_process_count_and_command_process_number_are_not_fixed(self) -> None:
        output, *_ = run_interpreter(
            process_ddb([
                [entry(75, 3, 22)], [], [],
                [entry(73, 0, 108), entry(38, 0, 22, verb=7)],
            ]),
            keys=b"GO\r",
        )
        self.assertIn(b"MARK.", output)

    def test_done_and_notdone_results_return_to_caller(self) -> None:
        for result, condition in ((22, 114), (103, 115)):
            with self.subTest(result=result):
                output, *_ = run_interpreter(
                    process_ddb([
                        [entry(75, 1, condition, 38, 0, 22)],
                        [entry(result)],
                    ]),
                    keys=b"",
                )
                self.assertIn(b"MARK.", output)

    def test_action_followed_by_table_end_sets_done_result(self) -> None:
        output, *_ = run_interpreter(
            process_ddb([
                [entry(75, 1, 114, 38, 0, 22)],
                [entry(51, 10, 3)],
            ]),
            keys=b"",
        )
        self.assertIn(b"MARK.", output)

    def test_isdone_observes_an_action_before_any_process_return(self) -> None:
        output, *_ = run_interpreter(
            process_ddb([[entry(51, 10, 1, 114, 38, 0, 22)]]),
            keys=b"",
        )
        self.assertIn(b"MARK.", output)

    def test_child_notdone_result_replaces_earlier_parent_actions(self) -> None:
        for child in ([], [entry(13, 10, 1)], [entry(103)]):
            with self.subTest(child=child):
                output, *_ = run_interpreter(
                    process_ddb([
                        [entry(75, 1, 115, 38, 0, 22)],
                        [entry(51, 10, 1, 75, 2)],
                        child,
                    ]),
                    keys=b"",
                )
                self.assertIn(b"MARK.", output)

    def test_notdone_clears_actions_executed_in_the_child(self) -> None:
        output, *_ = run_interpreter(
            process_ddb([
                [entry(75, 1, 115, 38, 0, 22)],
                [entry(51, 10, 1, 103)],
            ]),
            keys=b"",
        )
        self.assertIn(b"MARK.", output)

    def test_an_action_after_notdone_sets_live_done_status(self) -> None:
        output, *_ = run_interpreter(
            process_ddb([
                [entry(75, 1, 51, 10, 1, 114, 38, 0, 22)],
                [entry(103)],
            ]),
            keys=b"",
        )
        self.assertIn(b"MARK.", output)

    def test_parse_completion_status_after_an_earlier_action(self) -> None:
        for version in (1, 2, 3):
            for command in (b"GO\r", b"NOPE\r"):
                with self.subTest(version=version, command=command):
                    output, *_ = run_interpreter(
                        process_ddb([
                            [entry(75, 1, 115, 38, 0, 22)],
                            [entry(51, 10, 1, 73, 0), entry(13, 10, 1, verb=7)],
                        ], version=version),
                        keys=command,
                    )
                    if version == 3 and command == b"GO\r":
                        self.assertNotIn(b"MARK.", output)
                    else:
                        self.assertIn(b"MARK.", output)

    def test_skip_alone_does_not_mark_a_table_done(self) -> None:
        output, *_ = run_interpreter(
            process_ddb([
                [entry(75, 1, 115, 38, 0, 22)],
                [entry(116, 0)],
            ]),
            keys=b"",
        )
        self.assertIn(b"MARK.", output)

    def test_failed_condition_preserves_earlier_done_status(self) -> None:
        output, *_ = run_interpreter(
            process_ddb([[
                entry(51, 10, 1, 13, 10, 2),
                entry(114, 38, 0, 22),
            ]]),
            keys=b"",
        )
        self.assertIn(b"MARK.", output)

    def test_redo_preserves_live_done_status(self) -> None:
        _, *_, flags = run_interpreter(
            process_ddb([
                [entry(75, 1, 22)],
                [
                    entry(13, 10, 1, 114, 51, 11, 1),
                    entry(13, 10, 0, 51, 10, 1, 108),
                ],
            ]),
            keys=b"",
            capture_flags=True,
        )
        self.assertEqual(flags[11], 1)

    def test_failed_move_still_counts_as_an_action(self) -> None:
        output, *_ = run_interpreter(
            process_ddb([
                [entry(75, 1, 22)],
                [entry(106, 38), entry(114, 38, 0, 22)],
            ]),
            keys=b"",
        )
        self.assertIn(b"MARK.", output)

    def test_restart_discards_nested_calls_without_resetting_game_flags(self) -> None:
        output, *_, flags = run_interpreter(
            process_ddb([
                [entry(11, 10, 75, 1), entry(38, 0, 22)],
                [entry(51, 10, 1, 117)],
            ]),
            keys=b"",
            capture_flags=True,
        )
        self.assertEqual(flags[10], 1)
        self.assertEqual(output.count(b"MARK."), 1)

    def test_restart_marks_the_new_root_as_done(self) -> None:
        output, *_ = run_interpreter(
            process_ddb([
                [
                    entry(13, 10, 1, 114, 38, 0, 22),
                    entry(11, 10, 75, 1),
                ],
                [entry(51, 10, 1, 117)],
            ]),
            keys=b"",
        )
        self.assertEqual(output.count(b"MARK."), 1)

    def test_exit_zero_unwinds_nested_processes(self) -> None:
        output, *_ = run_interpreter(
            process_ddb([
                [entry(75, 1, 38, 0)],
                [entry(110, 0, 38, 0)],
            ]),
            keys=b"",
        )
        self.assertNotIn(b"MARK.", output)

    def test_set_and_let_have_distinct_meanings(self) -> None:
        _, *_, flags = run_interpreter(
            process_ddb([[entry(47, 10, 51, 11, 7, 22)]]),
            keys=b"",
            capture_flags=True,
        )
        self.assertEqual(flags[10:12], bytes((255, 7)))

    def test_database_can_have_no_messages(self) -> None:
        data = bytearray(process_ddb([[entry(22)]]))
        data[5] = 0
        data[16:18] = b"\0\0"
        output, *_ = run_interpreter(bytes(data), keys=b"")
        self.assertNotIn(b"UNSUPPORTED DDB", output)

    def test_unknown_versions_still_fail_explicitly(self) -> None:
        data = bytearray(process_ddb([[entry(22)]]))
        for version in (0, 4):
            with self.subTest(version=version):
                data[0] = version
                output, *_ = run_interpreter(bytes(data), keys=b"")
                self.assertIn(b"UNSUPPORTED DDB", output)

    def test_spectrum_versions_one_two_and_three_share_execution(self) -> None:
        for version in (1, 2, 3):
            with self.subTest(version=version):
                output, *_ = run_interpreter(
                    process_ddb([[entry(38, 0, 22)]], version=version), keys=b""
                )
                self.assertIn(b"MARK.", output)
                self.assertNotIn(b"UNSUPPORTED DDB", output)

    def test_uploaded_v2_objtest_uses_its_own_loop_and_object_actions(self) -> None:
        data = (ROOT / "attached_assets/objtest_1796211680197.ddb").read_bytes()
        output, *_, objects = run_interpreter(
            data, keys=b"\0REMOVE COAT\rWEAR COAT\rDROP TORCH\rGET TORCH\r\x1b",
            capture_objects=True,
        )
        self.assertIn(b"I've removed the old Coat", output)
        self.assertIn(b"I'm now wearing the old Coat", output)
        self.assertIn(b"I've dropped the pocket torch. (lit)", output)
        self.assertIn(b"I now have the pocket torch. (lit)", output)
        self.assertEqual(objects[:3], bytes((254, 253, 1)))
        self.assertNotIn(b"UNSUPPORTED", output)

    def test_uploaded_v2_dawnpat_reaches_its_own_parse_loop(self) -> None:
        data = (ROOT / "attached_assets/DAWNPAT_1796239200584.DDB").read_bytes()
        output, *_ = run_interpreter(data, keys=b"\0LOOK\r\x1b")
        self.assertIn(b"DAWN PATROL", output)
        self.assertIn(b"> LOOK", output)
        # The complete game's LOOK command examines rather than redescribes.
        self.assertEqual(output.count(b"I am in the castle courtyard."), 1)
        self.assertIn(b"You see nothing special.", output)
        self.assertEqual(output.count(b"> "), 2)
        self.assertNotIn(b"UNSUPPORTED", output)

    def test_conversion_nouns_are_promoted_only_without_an_explicit_verb(self) -> None:
        for version in (1, 2, 3):
            data = bytearray(process_ddb([[
                entry(73, 0, 22),
                entry(51, 10, 1, 22),
            ]], version=version))
            data[22:24] = (0x8400 + len(data)).to_bytes(2, "little")
            for word, value, word_type in (
                (b"NORTH", 2, 2), (b"EDGE ", 19, 2), (b"THING", 20, 2),
                (b"QUICK", 9, 1), (b"GO   ", 42, 0),
            ):
                data.extend(bytes(char ^ 255 for char in word))
                data.extend((value, word_type))
            data.append(0)
            end_offset = 30 if version == 1 else 32
            data[end_offset:end_offset + 2] = (0x8400 + len(data)).to_bytes(2, "little")
            for command, success, verb, noun in (
                (b"NORTH", 1, 2, 2),
                (b"EDGE", 1, 19, 19),
                (b"THING", 1, 255, 20),
                (b"QUICK", 0, 255, 255),
                (b"GO NORTH", 1, 42, 2),
                (b"GO EDGE", 1, 42, 19),
                (b"PLEASE NORTH", 1, 2, 2),
            ):
                with self.subTest(version=version, command=command):
                    _, *_, flags = run_interpreter(
                        bytes(data), keys=command + b"\r", capture_flags=True,
                    )
                    self.assertEqual(flags[10], success)
                    self.assertEqual(flags[33:35], bytes((verb, noun)))

    def test_uploaded_dawnpat_recognizes_conversion_nouns_and_moves(self) -> None:
        data = (ROOT / "attached_assets/DAWNPAT_1796239200584.DDB").read_bytes()
        for command in (b"E", b"EAST", b"GO EAST"):
            with self.subTest(command=command):
                output, *_, flags = run_interpreter(
                    data, keys=b"\0" + command + b"\r\x1b", capture_flags=True,
                )
                self.assertNotIn(b"I was not able to understand", output)
                self.assertNotIn(b"UNSUPPORTED", output)
                self.assertIn(b"I stand in the castle stables", output)
                self.assertEqual(flags[38], 3)

    def test_uploaded_dawnpat_recognizes_north_without_a_north_exit(self) -> None:
        data = (ROOT / "attached_assets/DAWNPAT_1796239200584.DDB").read_bytes()
        for command in (b"N", b"NORTH", b"GO NORTH"):
            with self.subTest(command=command):
                output, *_, flags = run_interpreter(
                    data, keys=b"\0" + command + b"\r\x1b", capture_flags=True,
                )
                self.assertNotIn(b"I was not able to understand", output)
                self.assertNotIn(b"UNSUPPORTED", output)
                self.assertIn(b"I can't go in that direction.", output)
                self.assertEqual(flags[38], 1)

    def test_uploaded_dawnpat_movement_round_trip(self) -> None:
        data = (ROOT / "attached_assets/DAWNPAT_1796239200584.DDB").read_bytes()
        output, *_, flags = run_interpreter(
            data, keys=b"\0E\rW\r\x1b", capture_flags=True,
        )
        self.assertIn(b"I stand in the castle stables", output)
        self.assertEqual(output.count(b"I am in the castle courtyard."), 2)
        self.assertNotIn(b"UNSUPPORTED", output)
        self.assertEqual(flags[38], 1)


if __name__ == "__main__":
    unittest.main()
