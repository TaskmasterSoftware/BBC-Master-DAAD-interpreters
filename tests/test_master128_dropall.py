"""The silent DROPALL action is distinct from a game's DOALL-based DROP ALL."""
import unittest

from tests.spectrum_original import run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import (
    entry, process_ddb, process_ddb_with_objects, with_vocabulary,
)


class DropAllTests(unittest.TestCase):
    def test_drops_only_carried_and_worn_objects_silently_and_continues(self):
        positions = bytes((254, 253, 0, 1, 2, 252, 5, 5, 254))
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                baseline = run_interpreter(
                    process_ddb([[entry(22)]], version), language_profile=profile,
                )[0]
                for room in (0, 1, 2):
                    with self.subTest(version=version, profile=profile, room=room):
                        data = process_ddb_with_objects([[
                            entry(37, room, 51, 1, 99, 30, 51, 90, 77, 22),
                        ]], positions, version)
                        output, _, _, _, flags, objects = run_interpreter(
                            data, language_profile=profile, capture_flags=True,
                            capture_objects=True, decimal_flag=True,
                        )
                        expected = bytes(room if p in (253, 254) else p for p in positions)
                        self.assertEqual(objects[:len(positions)], expected)
                        self.assertEqual((flags[1], flags[38], flags[90]), (0, room, 77))
                        self.assertEqual(output, baseline)
                        if version == 2 and profile == "english":
                            original = run_original(data)
                            self.assertEqual(original.objects, expected)
                            self.assertEqual(original.flags[90], 77)
                            self.assertEqual(original.flags[1], 0)
                            self.assertEqual(original.output, b"")

    def test_zero_and_maximum_object_counts_and_always_sets_isdone(self):
        for positions in (b"", bytes((252,)), bytes(range(255))):
            for version in (1, 2, 3):
                for profile in ("english", "spanish"):
                    processes = [
                        [entry(51, 1, 99, 75, 1, 51, 92, 77, 22)],
                        [entry(30, 114, 51, 90, 1, 22),
                         entry(115, 51, 91, 1, 22)],
                    ]
                    data = (process_ddb_with_objects(processes, positions, version)
                            if positions else process_ddb(processes, version))
                    _, _, _, _, flags, objects = run_interpreter(
                        data, language_profile=profile,
                        capture_flags=True, capture_objects=True,
                    )
                    self.assertEqual(flags[90:93], bytes((1, 0, 77)))
                    self.assertEqual(flags[1], 0)
                    expected = bytes(0 if p in (253, 254) else p for p in positions)
                    self.assertEqual(objects[:len(positions)], expected)
                    if version == 2 and profile == "english":
                        original = run_original(data)
                        self.assertEqual(original.objects, expected)
                        self.assertEqual(original.flags[90:93], flags[90:93])

    def test_keeps_referred_object_metadata_and_other_flags(self):
        # Worn objects need not have the wearable attribute: DROPALL has no
        # REMOVE checks and must not select each object as a side effect.
        data = object_ddb([[
            entry(51, 52, 10, 56, 2, 51, 50, 44, 51, 53, 87, 51, 1, 99, 30, 22),
        ]], (254, 253, 252), version=2, attributes=(0, 0, 0x45),
            extra=((0, 0), (0, 0), (0x12, 0x34)))
        reference = run_original(data)
        for profile in ("english", "spanish"):
            _, _, _, _, flags, objects = run_interpreter(
                data, language_profile=profile, capture_flags=True, capture_objects=True,
            )
            self.assertEqual(flags[50:60], reference.flags[50:60])
            self.assertEqual(flags[51], 2)
            self.assertEqual(flags[1], 0)
            self.assertEqual(objects[:3], bytes((0, 0, 252)))

    def test_ramload_can_restore_the_bulk_dropped_inventory(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                data = object_ddb([[
                    entry(51, 1, 1, 62, 30, 125, 1, 90,
                          63, 89, 51, 91, 77, 22),
                ]], (254, 253, 252, 0), version=version)
                _, _, _, _, flags, objects = run_interpreter(
                    data, language_profile=profile, capture_flags=True, capture_objects=True,
                )
                self.assertEqual(flags[1], 1)
                self.assertEqual(flags[90:92], bytes((0, 77)))
                self.assertEqual(objects[:4], bytes((254, 253, 252, 0)))
                if version == 2 and profile == "english":
                    reference = run_original(data)
                    self.assertEqual(reference.objects, objects[:4])
                    self.assertEqual(reference.flags[90:92], flags[90:92])

    def test_keeps_nested_processes_and_active_doall(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                data = object_ddb([
                    [entry(75, 1, 51, 82, 77, 22)],
                    [entry(85, 0, 75, 2, 49, 81, 1, 22), entry(22)],
                    [entry(30, 49, 80, 1, 22)],
                ], (0, 254, 253), version=version)
                _, _, _, _, flags, objects = run_interpreter(
                    data, language_profile=profile, capture_flags=True, capture_objects=True,
                )
                # The newly dropped objects are eligible later in the same loop.
                self.assertEqual(flags[80:83], bytes((3, 3, 77)))
                self.assertEqual(objects[:3], b"\0\0\0")
                if version == 2 and profile == "english":
                    reference = run_original(data)
                    self.assertEqual(reference.flags[80:83], flags[80:83])

    def test_does_not_discard_queued_clauses(self):
        data = with_vocabulary(process_ddb([[
            entry(73, 0, 22),
            entry(30, 73, 0, 22, verb=7),
            entry(51, 90, 1, 22, verb=8),
            entry(51, 91, 1, 22),
        ]], version=2), [(b"GO", 7, 0), (b"STOP", 8, 0), (b"THEN", 2, 5)])
        for profile in ("english", "spanish"):
            _, _, _, _, flags = run_interpreter(
                data, keys=b"GO THEN STOP\r", language_profile=profile, capture_flags=True,
            )
            self.assertEqual(flags[90:92], b"\1\0")
        original = run_original(data, lines=(b"GO THEN STOP",))
        self.assertEqual(original.flags[90:92], b"\1\0")
        self.assertEqual(original.lines_read, 1)
