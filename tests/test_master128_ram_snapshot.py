"""RAMSAVE/RAMLOAD execute as 6502 code, with original Spectrum V2 comparisons."""
import unittest

from tests.spectrum_original import run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_end_quit import dialogue
from tests.test_master128_interpreter import ROOT, run_interpreter
from tests.test_master128_process_loop import (
    entry, process_ddb, process_ddb_with_objects, with_vocabulary,
)
from tests.test_master128_text_colours import graphics_bundle
from tools.bdg import Entry


def set_flags(values):
    # HERE is writable, but stores are room-validated; GOTO assigns the
    # intended valid location without changing that validation.
    return [byte for index, value in enumerate(values)
            for byte in ((37, value) if index == 38 else (51, index, value))]


OLD_FLAGS = bytes(1 if index == 38 else (index * 37 + 13) & 255 for index in range(256))
NEW_FLAGS = bytes(2 if index == 38 else (index * 19 + 97) & 255 for index in range(256))


def snapshot_fixture(limit, version=3, indirect=False):
    load = [63, limit]
    if indirect:
        load = [51, 250, limit, 63 | 128, 250]
    return object_ddb([[entry(
        *set_flags(OLD_FLAGS), 62,
        46, 0, 254, 46, 1, 252, 46, 2, 253,
        *set_flags(NEW_FLAGS), *load, 51, 230, 77, 22,
    )]], (0, 253, 254), version=version)


class RamSnapshotTests(unittest.TestCase):
    def test_inclusive_flag_limits_indirection_and_all_object_locations(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for limit in (0, 1, 32, 33, 34, 127, 254, 255):
                    for indirect in (False, True):
                        with self.subTest(version=version, profile=profile,
                                          limit=limit, indirect=indirect):
                            data = snapshot_fixture(limit, version, indirect)
                            expected = bytearray(NEW_FLAGS)
                            if indirect:
                                expected[250] = limit
                            expected[:limit+1] = OLD_FLAGS[:limit+1]
                            expected[230] = 77  # The following CondAct executes.
                            _, _, _, _, flags, objects = run_interpreter(
                                data, language_profile=profile, capture_flags=True,
                                capture_objects=True, decimal_flag=True,
                            )
                            self.assertEqual(flags, expected)
                            self.assertEqual(objects[:3], bytes((0, 253, 254)))
                            if version == 2 and profile == "english":
                                original = run_original(data)
                                self.assertEqual(original.flags, flags)
                                self.assertEqual(original.objects, objects[:3])

    def test_zero_and_maximum_object_counts(self):
        for count in (0, 1, 255):
            for profile in ("english", "spanish"):
                positions = bytes((0, 1, 2, 252, 253, 254)[i % 6]
                                  for i in range(count))
                moves = [byte for obj in range(count) for byte in (46, obj, 252)]
                processes = [[
                    entry(51, 90, 17, 62, *moves, 51, 90, 99,
                          63, 255, 51, 91, 77, 22),
                ]]
                data = (process_ddb_with_objects(processes, positions)
                        if count else process_ddb(processes))
                output, _, _, _, flags, objects = run_interpreter(
                    data, language_profile=profile, capture_flags=True,
                    capture_objects=True,
                )
                self.assertEqual(flags[90:92], bytes((17, 77)))
                self.assertEqual(objects[:count], positions)
                self.assertNotIn(b"BAD", output)

    def test_each_save_replaces_the_single_snapshot_and_load_is_repeatable(self):
        data = object_ddb([[
            entry(51, 90, 10, 62, 51, 90, 20, 46, 0, 253, 62,
                  51, 90, 30, 46, 0, 252, 63, 255, 125, 90, 91,
                  51, 90, 40, 46, 0, 254, 63, 90, 51, 92, 77, 22),
        ]], (0,), version=2)
        for profile in ("english", "spanish"):
            _, _, _, _, flags, objects = run_interpreter(
                data, language_profile=profile, capture_flags=True, capture_objects=True,
            )
            self.assertEqual(flags[90:93], bytes((20, 20, 77)))
            self.assertEqual(objects[0], 253)
        original = run_original(data)
        self.assertEqual(original.flags[90:93], bytes((20, 20, 77)))
        self.assertEqual(original.objects, b"\xfd")

    def test_unavailable_load_skips_entry_without_changing_state_or_isdone(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for done in (False, True):
                    prefix = [51, 89, 1] if done else []
                    data = object_ddb([
                        [entry(75, 1, 51, 94, 99, 22)],
                        [entry(*prefix, 63, 255, 51, 90, 77, 22),
                         entry(114, 51, 91, 1, 22),
                         entry(115, 51, 92, 1, 22)],
                    ], (254, 253, 0), version=version)
                    output, _, _, _, flags, objects = run_interpreter(
                        data, language_profile=profile,
                        capture_flags=True, capture_objects=True,
                    )
                    self.assertEqual(flags[89:95], bytes((done, 0, done, not done, 0, 99)))
                    self.assertEqual(objects[:3], bytes((254, 253, 0)))
                    self.assertNotIn(b"UNSUPPORTED", output)
                    self.assertNotIn(b"BAD", output)
                    if version == 2 and profile == "english":
                        original = run_original(data)
                        self.assertEqual(original.flags[89:95], flags[89:95])
                        self.assertEqual(original.objects, objects[:3])

    def test_available_save_and_load_set_isdone_without_ending_the_entry(self):
        for opcodes in ([62], [62, 63, 255]):
            data = process_ddb([
                [entry(75, 1, 22)],
                [entry(*opcodes, 114, 51, 90, 1, 22),
                 entry(115, 51, 91, 1, 22)],
            ], version=2)
            _, _, _, _, flags = run_interpreter(data, capture_flags=True)
            self.assertEqual(flags[90:92], b"\1\0")
            self.assertEqual(run_original(data).flags[90:92], flags[90:92])

    def test_snapshot_survives_restart_without_rewinding_the_process_stack(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                data = object_ddb([[
                    entry(13, 90, 20, 63, 255, 51, 91, 77, 22),
                    entry(51, 90, 10, 62, 51, 90, 20, 117),
                ]], (254, 253, 0), version=version)
                _, _, _, _, flags = run_interpreter(
                    data, language_profile=profile, capture_flags=True,
                )
                self.assertEqual(flags[90:92], bytes((10, 77)))
                if version == 2 and profile == "english":
                    self.assertEqual(run_original(data).flags[90:92], flags[90:92])

    def test_v3_warm_end_replay_retains_snapshot_without_reinitializing_video(self):
        data = dialogue(with_vocabulary(object_ddb([[
            entry(73, 0, 22),
            entry(51, 90, 10, 62, 21, verb=7),
            entry(63, 255, 51, 91, 77, 22, verb=8),
            entry(51, 92, 88, 22),
        ]], (0,)), [(b"GO", 7, 0), (b"LOAD", 8, 0)]))
        for profile in ("english", "spanish"):
            output, _, _, _, flags = run_interpreter(
                data, keys=b"GO\rY\rLOAD\r", language_profile=profile, capture_flags=True,
            )
            self.assertEqual(flags[90:93], bytes((10, 77, 0)))
            self.assertEqual(output.count(b"AGAIN?"), 1)
            self.assertEqual(output.count(bytes((22, 129))), 1)

    def test_load_synchronizes_restored_verb_and_noun_for_entry_matching(self):
        words = [(b"GO", 7, 0), (b"LOAD", 8, 0), (b"ORB", 100, 2), (b"BOX", 101, 2)]
        for limit, selected in ((32, 2), (33, 1), (34, 0), (255, 0)):
            data = with_vocabulary(process_ddb([[
                entry(73, 0, 22),
                entry(62, 73, 0, 22, verb=7, noun=100),
                entry(63, limit),
                entry(51, 80, 1, 22, verb=7, noun=100),
                entry(51, 81, 1, 22, verb=7, noun=101),
                entry(51, 82, 1, 22, verb=8, noun=101),
                entry(51, 83, 1, 22),
            ]], version=2), words)
            _, _, _, _, flags = run_interpreter(
                data, keys=b"GO ORB\rLOAD BOX\r", capture_flags=True,
            )
            self.assertEqual(flags[80:84], bytes(int(i == selected) for i in range(4)))
            original = run_original(data, lines=(b"GO ORB", b"LOAD BOX"))
            self.assertEqual(original.flags[80:84], flags[80:84])

    def test_only_unavailable_load_discards_queued_input(self):
        for available in (False, True):
            middle = ([entry(73, 0, 22), entry(62, 73, 0, 22),
                       entry(63, 255, 22)] if available else
                      [entry(73, 0, 22), entry(63, 255, 22), entry(22)])
            data = with_vocabulary(process_ddb([
                [entry(75, 1, 75, 2, 22)], middle,
                [entry(73, 0, 22), entry(51, 90, 1, 22, verb=8),
                 entry(51, 91, 1, 22, verb=7)],
            ], version=2), [(b"GO", 7, 0), (b"LOAD", 9, 0),
                           (b"STOP", 8, 0), (b"THEN", 2, 5)])
            lines = (b"GO", b"LOAD THEN STOP") if available else (b"GO THEN STOP", b"GO")
            _, _, _, _, flags = run_interpreter(
                data, keys=b"\r".join(lines)+b"\r", capture_flags=True,
            )
            self.assertEqual(flags[90:92], bytes((available, not available)))
            original = run_original(data, lines=lines)
            self.assertEqual(original.flags[90:92], flags[90:92])
            self.assertEqual(original.lines_read, 2)

    def test_load_keeps_nested_callers_and_active_doall(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                data = object_ddb([
                    [entry(62, 75, 1, 51, 82, 99, 22)],
                    [entry(85, 0, 75, 2, 49, 81, 1, 22), entry(22)],
                    [entry(63, 49, 49, 80, 1, 22)],
                ], (0, 0), version=version)
                _, _, _, _, flags = run_interpreter(
                    data, language_profile=profile, capture_flags=True,
                )
                self.assertEqual(flags[80:83], bytes((2, 2, 99)))
                if version == 2 and profile == "english":
                    self.assertEqual(run_original(data).flags[80:83], flags[80:83])

    def test_ramload_does_not_restore_video_or_copy_graphics_into_snapshot(self):
        data = process_ddb([[
            entry(84, 5, 28, 0, 65, 2, 66, 3, 62,
                  65, 1, 66, 0, 63, 255, 22),
        ]])
        graphics = graphics_bundle(Entry(5, 0, b"\0", palette=(0, 1, 2, 7)))
        for profile in ("english", "spanish"):
            output, _, _, _, video = run_interpreter(
                data, graphics=graphics, language_profile=profile, capture_video=True,
            )
            self.assertEqual((video.text_ink, video.text_paper), (0, 1))
            self.assertEqual(video.palette, (0, 1, 2, 7))
            self.assertEqual(output.count(bytes((22, 129))), 1)
            self.assertNotIn(b"BAD", output)

    def test_dawn_patrol_ram_commands_restore_room_and_torch(self):
        data = (ROOT / "attached_assets/DAWNPAT_1796239200584.DDB").read_bytes()
        initial = int.from_bytes(data[24:26], "little") - 0x8400
        positions = data[initial:initial+data[3]]
        output, _, _, _, flags, objects = run_interpreter(
            data, keys=b"\0RAMSAVE\rU\rGET TORCH\rRAMLOAD\r\x1b",
            capture_flags=True, capture_objects=True,
        )
        self.assertIn(b"I now have", output)
        self.assertEqual(flags[38], 1)
        self.assertEqual(objects[:data[3]], positions)
        self.assertNotIn(b"UNSUPPORTED", output)
        self.assertNotIn(b"BAD DDB", output)
