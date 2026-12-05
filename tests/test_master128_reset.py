"""Banked RESET execution and explicitly scoped original English V2 evidence."""
import unittest

from tests.spectrum_original import run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb, with_vocabulary
from tests.test_master128_ram_snapshot import OLD_FLAGS, set_flags


class ResetTests(unittest.TestCase):
    def native(self, data, profile, **kwargs):
        output, _, _, _, flags, objects = run_interpreter(
            data, language_profile=profile, capture_flags=True,
            capture_objects=True, decimal_flag=True, **kwargs,
        )
        for error in (b"BAD DDB", b"UNSUPPORTED", b"GAME ERROR"):
            self.assertNotIn(error, output)
        return output, flags, objects

    def test_all_positions_nested_containers_and_repeated_count_recomputation(self):
        positions = bytes((0, 1, 2, 252, 253, 254, 8, 6, 254))
        moves = [byte for obj in range(len(positions)) for byte in (46, obj, 252)]
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                with self.subTest(version=version, profile=profile):
                    data = object_ddb([[entry(
                        *moves, 51, 1, 99, 127, 125, 1, 90,
                        51, 1, 77, 127, 125, 1, 91, 51, 92, 123,
                    )]], positions, version=version,
                        attributes=(0, 0, 0, 0, 0, 1, 0x41, 1, 0x42))
                    _, flags, objects = self.native(data, profile)
                    self.assertEqual(objects[:len(positions)], positions)
                    self.assertEqual(flags[1], 2)
                    self.assertEqual(flags[90:93], bytes((2, 2, 123)))

    def test_zero_and_255_objects_and_isdone_continue_in_nested_process(self):
        for positions in (b"", bytes([254] * 255), bytes(range(255))):
            for version in (1, 2, 3):
                for profile in ("english", "spanish"):
                    with self.subTest(count=len(positions), version=version, profile=profile):
                        moves = [b for obj in range(len(positions)) for b in (46, obj, 252)]
                        data = object_ddb([
                            [entry(*moves, 51, 1, 99, 75, 1, 51, 92, 77)],
                            [entry(127, 114, 51, 90, 1),
                             entry(115, 51, 91, 1)],
                        ], positions, version=version)
                        _, flags, objects = self.native(data, profile)
                        self.assertEqual(objects[:len(positions)], positions)
                        self.assertEqual(flags[1], positions.count(254))
                        self.assertEqual(flags[90:93], bytes((1, 0, 77)))

    def test_preserves_all_other_flags_and_stale_reference_metadata(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                with self.subTest(version=version, profile=profile):
                    # Deliberately arbitrary reference fields: RESET must not
                    # select the last object or refresh a stale snapshot.
                    data = object_ddb([[entry(
                        46, 0, 252, 46, 1, 0, *set_flags(OLD_FLAGS), 127,
                    )]], (254, 253, 1), version=version,
                        attributes=(0xC3, 0x82, 1),
                        extra=((0x12, 0x34), (0, 0), (0, 0)))
                    _, flags, objects = self.native(data, profile)
                    expected = bytearray(OLD_FLAGS)
                    expected[1] = 1
                    self.assertEqual(flags, expected)
                    self.assertEqual(objects[:3], bytes((254, 253, 1)))

    def test_original_v2_restoration_reference_and_continuation(self):
        positions = bytes((0, 1, 2, 252, 253, 254, 8, 6, 254))
        for selected in (0, 4, 255):
            data = object_ddb([
                [entry(37, 2, 46, 0, 254, 46, 5, 252, 56, selected,
                       51, 50, 44, 51, 53, 86, 51, 254, 88,
                       51, 1, 0, 75, 1, 51, 92, 77)],
                [entry(127, 114, 51, 90, 1), entry(115, 51, 91, 1)],
            ], positions, version=2, attributes=(1,) * len(positions),
                extra=((0x12, 0x34),) * len(positions))
            original = run_original(data)
            self.assertEqual(original.objects, positions)
            self.assertEqual(original.flags[90:93], bytes((1, 0, 77)))
            for profile in ("english", "spanish"):
                _, flags, objects = self.native(data, profile)
                # The harness does not apply native startup defaults.
                for flag in (1, 38, 50, 51, 53, 54, 55, 56, 57, 58, 59, 90, 91, 92, 254):
                    self.assertEqual(flags[flag], original.flags[flag])
                self.assertEqual(objects[:len(positions)], original.objects)

    def test_records_original_count_accumulation_and_zero_object_early_exit(self):
        # These are observations, NOT the desired native behaviour. Native
        # explicitly recomputes Flag 1 and continues even with zero objects.
        data = object_ddb([[entry(51, 1, 77, 127, 125, 1, 90, 127)]],
                          (254, 253), version=2)
        original = run_original(data)
        self.assertEqual((original.flags[90], original.flags[1]), (78, 79))
        empty = process_ddb([
            [entry(75, 1, 51, 92, 1)],
            [entry(127, 51, 90, 1), entry(51, 91, 1)],
        ], version=2)
        self.assertEqual(run_original(empty).flags[90:93], bytes(3))
        for profile in ("english", "spanish"):
            _, flags, _ = self.native(data, profile)
            self.assertEqual((flags[90], flags[1]), (1, 1))
            _, flags, _ = self.native(empty, profile)
            self.assertEqual(flags[90:93], b"\1\1\1")

    def test_active_doall_keeps_cursor_and_rechecks_restored_positions(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                data = object_ddb([
                    [entry(46, 1, 0, 46, 2, 1, 75, 1, 51, 82, 77)],
                    [entry(85, 0, 75, 2, 49, 81, 1, 22)],
                    [entry(127, 114, 49, 80, 1)],
                ], (0, 1, 0), version=version, attributes=(1, 1, 1))
                _, flags, objects = self.native(data, profile)
                self.assertEqual(flags[80:83], bytes((2, 2, 77)))
                self.assertEqual(objects[:3], bytes((0, 1, 0)))
                if version == 2:
                    original = run_original(data)
                    self.assertEqual(original.flags[80:83], flags[80:83])
                    self.assertEqual(original.objects, objects[:3])

    def test_snapshot_survives_reset_and_reset_does_not_create_one(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for saved in (False, True):
                    data = object_ddb([[
                        entry(46, 0, 253, 51, 89, 17, *([62] if saved else []),
                              127, 125, 1, 94, 51, 89, 99, 63, 89, 51, 90, 1),
                        entry(51, 91, 1),
                    ]], (254, 0), version=version)
                    _, flags, objects = self.native(data, profile)
                    self.assertEqual(flags[89:92], bytes((17 if saved else 99, saved, 1)))
                    self.assertEqual(flags[94], 1)
                    self.assertEqual(objects[:2], bytes((253 if saved else 254, 0)))
                    if version == 2:
                        original = run_original(data)
                        self.assertEqual(original.flags[89:92], flags[89:92])
                        self.assertEqual(original.objects, objects[:2])

    def test_reset_does_not_discard_queued_clauses(self):
        data = with_vocabulary(object_ddb([[
            entry(73, 0, 22), entry(127, 73, 0, 22, verb=7),
            entry(51, 90, 1, verb=8),
        ]], (0,), version=2), [(b"GO", 7, 0), (b"STOP", 8, 0), (b"THEN", 2, 5)])
        for profile in ("english", "spanish"):
            _, flags, _ = self.native(data, profile, keys=b"GO THEN STOP\r")
            self.assertEqual(flags[90], 1)
        original = run_original(data, lines=(b"GO THEN STOP",))
        self.assertEqual(original.flags[90], 1)
        self.assertEqual(original.lines_read, 1)

    def test_initial_table_crosses_extent_bank_and_cache_boundaries(self):
        positions = bytes((0, 1, 2, 252, 253, 254)[i % 6] for i in range(255))
        moves = [b for obj in range(255) for b in (46, obj, 252)]
        for version in (1, 2, 3):
            data = object_ddb([[entry(*moves, 51, 1, 0, 127, 51, 90, 77)]],
                              positions, version=version)
            start = int.from_bytes(data[24:26], "little") - 0x8400
            for offset in (1, 31, 128, 254):
                split = start + offset
                for profile in ("english", "spanish"):
                    _, flags, objects = self.native(
                        data, profile, split_at=split, first_bank_offset=0x4000-split,
                    )
                    self.assertEqual(objects[:255], positions)
                    self.assertEqual(flags[1], positions.count(254))
                    self.assertEqual(flags[90], 77)
            if version == 2:
                original = run_original(data)
                self.assertEqual(original.objects, positions)
                self.assertEqual(original.flags[1], positions.count(254))


if __name__ == "__main__":
    unittest.main()
