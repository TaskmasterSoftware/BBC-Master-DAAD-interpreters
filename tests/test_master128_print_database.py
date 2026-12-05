"""Verify the PRINT hardware download, output layout and negative controls."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_master128_interpreter import ROOT, run_interpreter
from tools.daad_ddb import BankedFileReader, DdbContentReader
from tools.master128_print_test import (
    CASES, PAGES, PRINT_PROCESSES, TOTAL_FAILURES, build_print_ddb,
)


def print_sites(data):
    table = int.from_bytes(data[10:12], "little") - 0x8400
    result = []
    for process in PRINT_PROCESSES:
        entries = int.from_bytes(data[table + process * 2:table + process * 2 + 2],
                                 "little") - 0x8400
        result.append(int.from_bytes(data[entries + 2:entries + 4], "little") - 0x8400)
    return result


class PrintDatabaseTests(unittest.TestCase):
    def test_complete_tables_short_messages_and_real_print_instructions(self):
        data = build_print_ddb()
        reader = DdbContentReader(BankedFileReader.from_bytes(data))
        self.assertEqual(reader.header.file_size, len(data))
        self.assertEqual(reader.header.object_count, 0)
        self.assertEqual(len(reader.read_objects()), 0)
        self.assertEqual(reader.read_location_description(0), b"PRINT hardware test.")
        self.assertEqual(reader.read_system_message(16), b"Press SPACE to continue.")
        for index in range(reader.header.message_count):
            self.assertLessEqual(len(reader.read_message(index)), 39)
        for case, site in zip(CASES, print_sites(data)):
            self.assertEqual(data[site:site + 3], case.instruction + b"\xff")

    def test_both_pages_match_expected_output_in_both_native_builds(self):
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                output, _, _, _, flags, screen = run_interpreter(
                    build_print_ddb(), keys=b"  ", language_profile=profile,
                    capture_flags=True, capture_screen=True,
                )
                for case in CASES:
                    self.assertIn(case.expected_line + b"\n\r", output)
                self.assertEqual(output.count(b"PAGE STATE CHECKS PASSED"), len(PAGES))
                self.assertIn(b"OVERALL STATE PASS", output)
                self.assertNotIn(b"FAIL", output)
                self.assertNotIn(b"UNSUPPORTED", output)
                self.assertEqual(flags[TOTAL_FAILURES], 0)
                visible = "\n".join(screen.rows)
                self.assertIn("Flag 0 [17] Got [17]", visible)
                self.assertIn("OVERALL STATE PASS", visible)

    def test_missing_print_status_cannot_be_hidden_by_later_passing_cases(self):
        data = bytearray(build_print_ddb())
        data[print_sites(data)[1]] = 12  # NOTZERO: same operand, never sets ISDONE.
        output, _, _, _, flags = run_interpreter(bytes(data), keys=b"  ", capture_flags=True)
        self.assertIn(b"FAIL PRINT did not set ISDONE", output)
        self.assertEqual(output.count(b"PAGE STATE CHECKS PASSED"), 1)
        self.assertIn(b"OVERALL STATE FAIL", output)
        self.assertNotIn(b"OVERALL STATE PASS", output)
        self.assertGreater(flags[TOTAL_FAILURES], 0)

    def test_changed_flag_is_detected_independently_of_print_status(self):
        data = bytearray(build_print_ddb())
        data[print_sites(data)[1]] = 48  # CLEAR sets ISDONE but corrupts the value 1.
        output, _, _, _, flags = run_interpreter(bytes(data), keys=b"  ", capture_flags=True)
        self.assertIn(b"FAIL source flag changed", output)
        self.assertNotIn(b"FAIL PRINT did not set ISDONE", output)
        self.assertIn(b"OVERALL STATE FAIL", output)
        self.assertGreater(flags[TOTAL_FAILURES], 0)

    def test_cli_reproduces_the_download(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "PRNTEST.DDB"
            subprocess.run(
                [sys.executable, str(ROOT / "tools/master128_print_test.py"),
                 "--output", str(output)], check=True, capture_output=True,
            )
            self.assertEqual(output.read_bytes(), build_print_ddb())
