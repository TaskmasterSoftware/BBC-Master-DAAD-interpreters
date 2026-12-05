"""Persistent SAVE/LOAD use MOS files and never alias the RAM snapshot."""

import unittest

from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import (
    entry, process_ddb, process_ddb_with_objects, with_vocabulary,
)


def save_fixture(version: int = 3):
    # The first run creates a durable state and exits the interpreter.
    first = process_ddb_with_objects([[
        entry(51, 90, 77, 46, 0, 253, 25, 22),
    ]], b"\x01", version=version)
    # A fresh run changes the state before LOAD; only the LOAD entry's
    # following CondActs should run when a valid file is present.
    second = process_ddb_with_objects([[
        entry(51, 90, 2, 46, 0, 1, 26, 51, 91, 1, 22),
        entry(51, 92, 1, 22),
    ]], b"\x00", version=version)
    return first, second


class PersistentSaveTests(unittest.TestCase):
    def test_multiple_named_files_survive_fresh_runs_and_overwrite_independently(self):
        for profile in ("english", "spanish"):
            for version in (1, 2, 3):
                with self.subTest(profile=profile, version=version):
                    files = {}
                    for name, value in ((b"first", 10), (b"B123456", 20),
                                        (b"first", 30)):
                        position = {10: 253, 20: 254, 30: 1}[value]
                        data = process_ddb_with_objects([[
                            entry(51, 90, value, 46, 0, position, 25,
                                  51, 91, 1, 22),
                        ]], b"\0", version=version)
                        _, _, _, _, flags = run_interpreter(
                            data, keys=name + b"\r", save_files=files,
                            language_profile=profile, capture_flags=True,
                        )
                        self.assertEqual(flags[91], 1)
                    self.assertEqual(set(files), {b"FIRST", b"B123456"})
                    for name, value in ((b"FIRST", 30), (b"b123456", 20)):
                        data = process_ddb_with_objects([[
                            entry(26, 51, 92, 1, 22),
                        ]], b"\0", version=version)
                        _, _, _, _, flags, objects = run_interpreter(
                            data, keys=name + b"\r", save_files=files,
                            language_profile=profile, capture_flags=True,
                            capture_objects=True,
                        )
                        self.assertEqual(flags[90:93], bytes((value, 0, 1)))
                        self.assertEqual(objects[0], {20: 254, 30: 1}[value])

    def test_blank_reply_always_selects_legacy_default_and_names_can_be_edited(self):
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                files, calls = {}, []
                data = process_ddb([[
                    entry(51, 90, 10, 25, 51, 90, 20, 25,
                          51, 90, 30, 26, 125, 90, 91, 26, 22),
                ]])
                _, _, _, _, flags = run_interpreter(
                    data, keys=b"abx\x7fc\r\rABC\r\r", save_files=files,
                    file_calls=calls, language_profile=profile, capture_flags=True,
                )
                self.assertEqual(set(files), {b"ABC", b"DAADSAV"})
                self.assertEqual(flags[90:92], bytes((20, 0)))
                # The named restore had 10; its copy into flag 91 is itself
                # overwritten by the subsequent legacy-default restore.
                self.assertEqual([name for action, name in calls if action == 0],
                                 [b"ABC", b"DAADSAV"])

    def test_invalid_names_and_escape_never_access_files_or_change_state(self):
        invalid_names = (
            b"TOOLONG8", b"A"*127, b" ", b"A B", b"$.SAVE", b":0.SAVE",
            b"../SAVE", b"A/B", b"A\\B", b"*", b"A?", b'"SAVE"',
            b"A-B", b"A_B", b"A;B", b"\x1b",
        )
        for profile in ("english", "spanish"):
            for opcode in (25, 26):
                for name in invalid_names:
                    with self.subTest(profile=profile, opcode=opcode, name=name):
                        data = process_ddb_with_objects([[
                            entry(51, 90, 2, 46, 0, 1, opcode, 51, 91, 1, 22),
                            entry(51, 92, 1, 22),
                        ]], b"\0")
                        files, calls = {}, []
                        output, _, _, _, flags, objects = run_interpreter(
                            data, keys=name + (b"" if name == b"\x1b" else b"\r"),
                            language_profile=profile, save_files=files,
                            file_calls=calls, capture_flags=True, capture_objects=True,
                        )
                        self.assertEqual(flags[90:93], bytes((2, 0, 1)))
                        self.assertEqual(objects[0], 1)
                        self.assertEqual(files, {})
                        self.assertEqual(calls, [])
                        if name != b"\x1b":
                            self.assertIn(b"INVALID FILENAME" if profile == "english"
                                          else b"NOMBRE NO VALIDO", output)

    def test_filing_system_brks_including_partial_reads_leave_live_state_intact(self):
        for profile in ("english", "spanish"):
            for version in (1, 2, 3):
                first, second = save_fixture(version)
                record = run_interpreter(
                    first, keys=b"\r", language_profile=profile,
                    capture_saved_game=True,
                )[-1]
                for action in (0, 5, 0xFE, 0xFF):
                    with self.subTest(profile=profile, version=version, action=action):
                        data = second if action else process_ddb_with_objects([[
                            entry(51, 90, 2, 46, 0, 1, 25, 51, 91, 1, 22),
                            entry(51, 92, 1, 22),
                        ]], b"\0", version=version)
                        output, _, _, _, flags, objects = run_interpreter(
                            data, keys=b"\r", language_profile=profile,
                            saved_game_file=record, file_error_action=action,
                            partial_load_bytes=257, capture_flags=True,
                            capture_objects=True, decimal_flag=True,
                        )
                        self.assertEqual(flags[90:93], bytes((2, 0, 1)))
                        self.assertEqual(objects[0], 1)
                        self.assertIn(b"FILE ERROR" if profile == "english"
                                      else b"ERROR DE FICHERO", output)
                        self.assertNotIn(b"GAME LOADED", output)

    def test_retry_after_file_error_and_escape_still_works(self):
        for profile in ("english", "spanish"):
            for failed_reply, error in ((b"FIRST\r", 0), (b"\x1b", None)):
                with self.subTest(profile=profile, error=error):
                    files = {}
                    data = process_ddb([[
                        entry(51, 90, 77, 25, 51, 91, 1, 22),
                        entry(25, 51, 92, 1, 22),
                    ]])
                    _, _, _, _, flags = run_interpreter(
                        data, keys=failed_reply + b"SECOND\r",
                        language_profile=profile, save_files=files,
                        file_error_action=error, capture_flags=True,
                    )
                    self.assertEqual(flags[90:93], bytes((77, 0, 1)))
                    self.assertEqual(set(files), {b"SECOND"})

    def test_save_prompt_preserves_queued_main_and_quoted_commands_and_time_flags(self):
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                data = with_vocabulary(process_ddb([[
                    entry(73, 0, 51, 90, 99, 22),
                    entry(51, 48, 1, 51, 49, 255, 25, 73, 1, 22),
                    entry(125, 34, 100, 73, 0, 22),
                    entry(125, 33, 101, 22),
                ]]), [(b"SAY", 70, 0), (b"BOOK", 80, 2),
                      (b"GO", 7, 0), (b"AND", 2, 5)])
                _, _, _, _, flags = run_interpreter(
                    data, keys=b'SAY "BOOK" AND GO\rSLOT1\r',
                    language_profile=profile, capture_flags=True,
                )
                self.assertEqual(flags[90], 0)
                self.assertEqual(flags[100:102], bytes((80, 7)))
                self.assertEqual(flags[48:50], bytes((1, 255)))

    def test_saved_game_survives_a_fresh_interpreter_call(self):
        for profile in ("english", "spanish"):
            for version in (1, 2, 3):
                with self.subTest(profile=profile, version=version):
                    first, second = save_fixture(version)
                    first_result = run_interpreter(
                        first, keys=b"\r", language_profile=profile,
                        capture_saved_game=True,
                    )
                    saved_file = first_result[-1]
                    self.assertIsNotNone(saved_file)
                    self.assertEqual(len(saved_file[0]), 257)

                    output, _, _, _, flags, objects = run_interpreter(
                        second, keys=b"\r", language_profile=profile,
                        saved_game_file=saved_file, capture_flags=True,
                        capture_objects=True,
                    )
                    self.assertEqual(flags[90:93], bytes((77, 1, 0)))
                    self.assertEqual(objects[0], 253)
                    self.assertIn(b"GAME LOADED" if profile == "english"
                                  else b"PARTIDA CARGADA", output)
                    self.assertNotIn(b"INVALID SAVE", output)

    def test_missing_save_is_reported_and_skips_the_rest_of_its_entry(self):
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                data = process_ddb_with_objects([[
                    entry(26, 51, 90, 99, 22),
                    entry(51, 91, 1, 22),
                ]], b"\x00")
                output, _, _, _, flags = run_interpreter(
                    data, keys=b"\r", language_profile=profile, capture_flags=True,
                )
                self.assertEqual(flags[90:92], b"\0\1")
                self.assertIn(b"NO VALID SAVE" if profile == "english"
                              else b"NO HAY PARTIDA VALIDA", output)

    def test_short_and_unverifiable_saves_are_rejected_without_partial_restore(self):
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile, invalid="short"):
                data = process_ddb_with_objects([[
                    entry(51, 90, 2, 46, 0, 1, 26, 51, 91, 1, 22),
                    entry(51, 92, 1, 22),
                ]], b"\x00")
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"\r", language_profile=profile,
                    saved_game_file=b"short", capture_flags=True,
                    capture_objects=True,
                )
                self.assertEqual(flags[90:93], bytes((2, 0, 1)))
                self.assertEqual(objects[0], 1)
                self.assertIn(b"NO VALID SAVE" if profile == "english"
                              else b"NO HAY PARTIDA VALIDA", output)
                self.assertNotIn(b"GAME LOADED", output)

            with self.subTest(profile=profile, invalid="media verification"):
                first, second = save_fixture()
                save_record = run_interpreter(
                    first, keys=b"\r", language_profile=profile,
                    capture_saved_game=True,
                )[-1]
                output, _, _, _, flags, objects = run_interpreter(
                    second, keys=b"\r", language_profile=profile,
                    saved_game_file=save_record, verify_saved_game=False,
                    capture_flags=True, capture_objects=True,
                )
                self.assertEqual(flags[90:93], bytes((2, 0, 1)))
                self.assertEqual(objects[0], 1)
                self.assertIn(b"NO VALID SAVE" if profile == "english"
                              else b"NO HAY PARTIDA VALIDA", output)
                self.assertNotIn(b"GAME LOADED", output)

    def test_zero_and_maximum_object_counts_use_exact_file_lengths(self):
        for profile in ("english", "spanish"):
            for count in (0, 255):
                with self.subTest(profile=profile, count=count):
                    initial = bytes((index * 7) & 0xFF for index in range(count))
                    first = (
                        process_ddb([[entry(25, 22)]])
                        if count == 0
                        else process_ddb_with_objects([[entry(25, 22)]], initial)
                    )
                    record = run_interpreter(
                        first, keys=b"\r", language_profile=profile,
                        capture_saved_game=True,
                    )[-1]
                    self.assertEqual(len(record[0]), 256 + count)

                    second = (
                        process_ddb([[entry(51, 90, 3, 26, 22)]])
                        if count == 0
                        else process_ddb_with_objects(
                            [[entry(51, 90, 3, 26, 22)]], bytes(count)
                        )
                    )
                    _, _, _, _, flags, objects = run_interpreter(
                        second, keys=b"\r", language_profile=profile,
                        saved_game_file=record, capture_flags=True,
                        capture_objects=True,
                    )
                    self.assertEqual(flags[90], 0)
                    self.assertEqual(objects[:count], initial)

    def test_save_from_another_database_version_is_rejected(self):
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                first, _ = save_fixture(version=3)
                record = run_interpreter(
                    first, keys=b"\r", language_profile=profile,
                    capture_saved_game=True,
                )[-1]
                _, version_two = save_fixture(version=2)
                output, _, _, _, flags, objects = run_interpreter(
                    version_two, keys=b"\r", language_profile=profile,
                    saved_game_file=record, capture_flags=True,
                    capture_objects=True,
                )
                self.assertEqual(flags[90], 2)
                self.assertEqual(objects[0], 1)
                self.assertIn(b"NO VALID SAVE" if profile == "english"
                              else b"NO HAY PARTIDA VALIDA", output)

    def test_persistent_save_does_not_replace_the_volatile_ramsave_slot(self):
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                data = process_ddb_with_objects([[
                    entry(51, 90, 10, 62, 51, 90, 20, 25,
                          51, 90, 30, 63, 255, 22),
                ]], b"\x00")
                _, _, _, _, flags = run_interpreter(
                    data, keys=b"\r", language_profile=profile, capture_flags=True,
                )
                self.assertEqual(flags[90], 10)


if __name__ == "__main__":
    unittest.main()
