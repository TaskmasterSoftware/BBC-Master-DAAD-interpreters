"""Check the hardware RAM fixture, including deliberately broken operations."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_master128_interpreter import ROOT, run_interpreter
from tools.daad_ddb import BankedFileReader, DdbContentReader
from tools.master128_ram_test import (
    DFS_BASENAME, FLAGS_A, FLAGS_B, PAGE_TITLES, POSITIONS_A, POSITIONS_B,
    TOTAL_FAILURES, build_ram_ddb,
)


def instructions(data, process_index):
    """Walk operand boundaries, never mistake a flag's value for an opcode."""
    def word(offset):
        return int.from_bytes(data[offset:offset + 2], "little") - 0x8400

    table = word(10)
    entry = word(table + 2 * process_index)
    operands = {11: 1, 13: 2, 22: 0, 24: 0, 29: 0, 37: 1, 38: 1,
                46: 2, 49: 2, 51: 2, 56: 1, 57: 0, 62: 0, 63: 1,
                75: 1, 79: 2, 110: 1}
    while data[entry]:
        cursor = word(entry + 2)
        while data[cursor] != 255:
            opcode = data[cursor]
            yield cursor, opcode
            cursor += 1 + operands[opcode]
        entry += 4


def sites(data, opcode):
    return [offset for process in range(data[7])
            for offset, op in instructions(data, process) if op == opcode]


def action_wrapper(data, opcode):
    action = next(process for process in range(data[7])
                  if any(op == opcode for _, op in instructions(data, process)))
    return next(process for process in range(1, data[7])
                if any(op == 75 and data[p + 1] == action
                       for p, op in instructions(data, process)))


class RamDatabaseTests(unittest.TestCase):
    def run_fixture(self, data, profile="english"):
        return run_interpreter(
            bytes(data), keys=b" " * len(PAGE_TITLES), language_profile=profile,
            capture_flags=True, capture_objects=True, capture_screen=True,
            capture_inputs=True,
        )

    def test_complete_readable_tables_and_real_opcodes(self):
        data = build_ram_ddb()
        reader = DdbContentReader(BankedFileReader.from_bytes(data))
        self.assertEqual(reader.header.file_size, len(data))
        self.assertEqual(reader.header.object_count, 7)
        self.assertEqual(reader.read_location_description(1), b"RAM test room.")
        self.assertEqual(reader.read_connections(1), ())
        self.assertEqual(len(reader.read_objects()), 7)
        for index in range(reader.header.message_count):
            self.assertLessEqual(len(reader.read_message(index)), 39)
        self.assertEqual(reader.read_system_message(16), b"Press SPACE to continue.")
        self.assertEqual(len(DFS_BASENAME), 7)
        self.assertEqual(len(sites(data, 62)), 1)  # Called twice.
        self.assertEqual([data[p + 1] for p in sites(data, 63)], [255, 254])
        self.assertEqual(len(sites(data, 24)), len(PAGE_TITLES))

    def test_nine_pages_pause_with_live_state_in_both_builds(self):
        expected = [
            (POSITIONS_A, FLAGS_A), (POSITIONS_B, FLAGS_B), (POSITIONS_A, FLAGS_A),
            (POSITIONS_B, FLAGS_B), (POSITIONS_A, {**FLAGS_A, 255: FLAGS_B[255]}),
            (POSITIONS_B, FLAGS_B), (POSITIONS_A, FLAGS_A),
            (POSITIONS_B, FLAGS_B), (POSITIONS_B, FLAGS_B),
        ]
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                output, _, _, _, flags, objects, screen, inputs = self.run_fixture(
                    build_ram_ddb(), profile)
                self.assertEqual(output.count(b"ALL CHECKS PASSED"), 9)
                self.assertIn(b"OVERALL PASS", output)
                self.assertNotIn(b"FAIL", output)
                self.assertNotIn(b"UNSUPPORTED", output)
                self.assertEqual(flags[TOTAL_FAILURES], 0)
                self.assertEqual(objects[:7], POSITIONS_B)
                self.assertEqual(len(inputs), 9)
                frames = [frame for frame in screen.cleared_frames
                          if any(PAGE_TITLES[0] in row for row in frame)]
                # Each page fits the 40-column, 32-row display, without More.
                all_frames = screen.cleared_frames + (screen.rows,)
                for title in PAGE_TITLES:
                    matches = [frame for frame in all_frames if title in frame]
                    self.assertEqual(len(matches), 1, title)
                    self.assertLessEqual(len(matches[0]), 32)
                    self.assertIn("ALL CHECKS PASSED", matches[0])
                self.assertEqual(len(frames), 1)
                for capture, (positions, values) in zip(inputs, expected):
                    self.assertEqual(capture.objects[:7], positions)
                    for flag, value in values.items():
                        self.assertEqual(capture.flags[flag], value)

    def assert_failure(self, data, label):
        output, _, _, _, flags, _, _, _ = self.run_fixture(data)
        self.assertIn(label, output)
        self.assertIn(b"OVERALL FAIL", output)
        self.assertNotIn(b"OVERALL PASS", output)
        self.assertNotEqual(flags[TOTAL_FAILURES], 0)
        return output

    def test_disabling_save_or_load_is_detected(self):
        for opcode in (62, 63):
            with self.subTest(opcode=opcode):
                data = bytearray(build_ram_ddb())
                for offset in sites(data, opcode):
                    if opcode == 62:
                        data[offset] = 57  # SPACE, no snapshot.
                    else:
                        # Same-width PROCESS to the harmless page summary:
                        # output changes, but flags/objects are not restored.
                        data[offset:offset + 2] = bytes((75, data[7] - 2))
                self.assert_failure(data, b"FAIL sack:")

    def test_inclusive_boundary_and_preserved_flag_255_are_checked(self):
        for limit, label in ((253, b"FAIL Flag 254 = 14"),
                             (255, b"FAIL Flag 255 = 25")):
            data = bytearray(build_ram_ddb())
            partial = next(p for p in sites(data, 63) if data[p + 1] == 254)
            data[partial + 1] = limit
            output = self.assert_failure(data, label)
            # Later full loads pass, but must not erase this failure.
            self.assertIn(b"9 MUTATE A, RAMLOAD 255 AGAIN: B", output)

    def test_full_restore_really_includes_flag_255(self):
        data = bytearray(build_ram_ddb())
        full = next(p for p in sites(data, 63) if data[p + 1] == 255)
        data[full + 1] = 254
        self.assert_failure(data, b"FAIL Flag 255 = 15")

    def test_missing_overwrite_and_repeated_load_are_detected(self):
        for last_call, label in ((False, b"FAIL Flag 90 = 20"),
                                 (True, b"FAIL sack: room 1")):
            data = bytearray(build_ram_ddb())
            calls = [(p, data[p + 1]) for p, op in instructions(data, 0) if op == 75]
            target = action_wrapper(data, 63 if last_call else 62)
            matching = [p for p, process in calls if process == target]
            offset = matching[-1] if last_call else matching[1]
            # Redirect this one call to a harmless page-summary process.
            data[offset + 1] = data[7] - 2
            self.assert_failure(data, label)

    def test_early_failure_survives_both_saves_and_all_later_loads(self):
        data = bytearray(build_ram_ddb())
        # Only the first setup has a wrong carried count. Saving/loading A will
        # retain that wrong value; later overwrite and B pages really pass.
        first_count = next(p for p, op in instructions(data, 0)
                           if op == 51 and data[p + 1] == 1)
        data[first_count + 2] = 99
        output = self.assert_failure(data, b"FAIL Flag 1 = 2")
        self.assertTrue(output.rfind(b"ALL CHECKS PASSED") >
                        output.rfind(b"FAIL Flag 1 = 2"))

    def test_cli_reproduces_and_reader_validates_database(self):
        self.assertEqual(
            (ROOT / "tests/fixtures/RAMTEST.DDB").read_bytes(), build_ram_ddb())
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / f"{DFS_BASENAME}.DDB"
            subprocess.run([sys.executable, str(ROOT / "tools/master128_ram_test.py"),
                            "--output", str(output)], check=True, capture_output=True)
            self.assertEqual(output.read_bytes(), build_ram_ddb())
            result = subprocess.run(
                [sys.executable, "-m", "tools.daad_ddb", str(output),
                 "--objects", "--location", "1", "--system-message", "16"],
                check=True, capture_output=True,
            )
            self.assertIn(b"DDB v3", result.stdout)
