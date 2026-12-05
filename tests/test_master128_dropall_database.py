"""Validate the downloadable hardware fixture, including deliberate failures."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.daad_ddb import BankedFileReader, DdbContentReader
from tools.master128_dropall_test import (
    FINAL_POSITIONS, INITIAL_POSITIONS, TOTAL_FAILURES, build_dropall_ddb,
)
from tests.test_master128_interpreter import ROOT, run_interpreter


def root_instructions(data):
    table = int.from_bytes(data[10:12], "little") - 0x8400
    process = int.from_bytes(data[table:table+2], "little") - 0x8400
    cursor = int.from_bytes(data[process+2:process+4], "little") - 0x8400
    operands = {24: 0, 29: 0, 30: 0, 37: 1, 38: 1, 51: 2, 75: 1, 110: 1}
    result = []
    while data[cursor] != 255:
        opcode = data[cursor]
        result.append((cursor, opcode))
        cursor += operands[opcode] + 1
    return result


class DropAllDatabaseTests(unittest.TestCase):
    def test_complete_tables_and_short_readable_messages(self):
        data = build_dropall_ddb()
        reader = DdbContentReader(BankedFileReader.from_bytes(data))
        self.assertEqual(reader.header.object_count, 7)
        self.assertEqual(reader.header.process_count, 5)
        self.assertEqual(reader.header.file_size, len(data))
        self.assertEqual(reader.read_location_description(1), b"DROPALL test room.")
        self.assertEqual(len(reader.read_objects()), 7)
        for index in range(reader.header.message_count):
            self.assertLessEqual(len(reader.read_message(index)), 39)
        self.assertEqual(reader.read_system_message(16), b"Press SPACE to continue.")
        opcodes = [op for _, op in root_instructions(data)]
        self.assertEqual(opcodes.count(30), 2)
        self.assertNotIn(85, opcodes)

    def test_all_three_pages_pass_in_both_native_builds(self):
        for profile in ("english", "spanish"):
            output, _, _, _, flags, objects, screen = run_interpreter(
                build_dropall_ddb(), keys=b"   ", language_profile=profile,
                capture_flags=True, capture_objects=True, capture_screen=True,
            )
            self.assertEqual(output.count(b"ALL CHECKS PASSED"), 3)
            self.assertIn(b"OVERALL PASS", output)
            self.assertNotIn(b"FAIL", output)
            self.assertNotIn(b"UNSUPPORTED", output)
            self.assertEqual(flags[TOTAL_FAILURES], 0)
            self.assertEqual(flags[1], 0)
            self.assertEqual(objects[:7], FINAL_POSITIONS)
            self.assertIn("OVERALL PASS", "\n".join(screen.rows))

    def test_disabling_dropall_really_produces_failure_not_canned_passes(self):
        for disable_both in (False, True):
            data = bytearray(build_dropall_ddb())
            sites = [offset for offset, opcode in root_instructions(data) if opcode == 30]
            for offset in sites if disable_both else sites[:1]:
                data[offset] = 57  # SPACE has no operand and cannot drop objects.
            output, _, _, _, flags, objects = run_interpreter(
                bytes(data), keys=b"   ", capture_flags=True, capture_objects=True,
            )
            self.assertIn(b"FAIL torch: wrong location", output)
            self.assertIn(b"OVERALL FAIL", output)
            self.assertNotIn(b"OVERALL PASS", output)
            self.assertEqual(flags[TOTAL_FAILURES], 8 if disable_both else 4)
            self.assertEqual(objects[:7], INITIAL_POSITIONS if disable_both else FINAL_POSITIONS)

    def test_cli_reproduces_the_database(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "DROPALL.DDB"
            subprocess.run(
                [sys.executable, str(ROOT / "tools/master128_dropall_test.py"),
                 "--output", str(output)], check=True, capture_output=True,
            )
            self.assertEqual(output.read_bytes(), build_dropall_ddb())
