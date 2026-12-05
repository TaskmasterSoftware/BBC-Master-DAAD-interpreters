"""Validate the user-facing AUTOG/AUTOD hardware fixture and its failure paths."""

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_master128_interpreter import ROOT, run_interpreter
from tools.daad_ddb import BankedFileReader, DdbContentReader
from tools.master128_auto_test import (
    ACTION_PROCESSES, CASES, INITIAL_POSITIONS, PAGE_COUNT, TEST_KEYS,
    TOTAL_FAILURES, build_auto_ddb,
)


def action_sites(data):
    table = int.from_bytes(data[10:12], "little") - 0x8400
    result = []
    for process in ACTION_PROCESSES:
        entries = int.from_bytes(data[table + process * 2:table + process * 2 + 2],
                                 "little") - 0x8400
        stream = int.from_bytes(data[entries + 2:entries + 4], "little") - 0x8400
        if data[stream:stream + 2] != b"\x49\x00":
            raise AssertionError("Each action must start with real PARSE 0")
        action = int.from_bytes(data[entries + 6:entries + 8], "little") - 0x8400
        result.append(action)
    return result


class AutoDatabaseTests(unittest.TestCase):
    def test_complete_tables_readable_messages_and_actual_automatic_opcodes(self):
        data = build_auto_ddb()
        reader = DdbContentReader(BankedFileReader.from_bytes(data))
        self.assertEqual(reader.header.file_size, len(data))
        self.assertEqual(reader.header.object_count, 7)
        self.assertEqual(reader.header.process_count, 24)
        self.assertEqual(len(reader.read_objects()), 7)
        self.assertEqual(reader.read_location_description(1), b"Automatic-action test room.")
        self.assertEqual(reader.read_system_message(16), b"Press SPACE to continue.")
        for index in range(reader.header.message_count):
            self.assertLessEqual(len(reader.read_message(index)), 39)
        self.assertEqual([data[site] for site in action_sites(data)],
                         [case.opcode for case in CASES])
        self.assertEqual(len(TEST_KEYS.split(b" "))-1,
                         sum(case.command.count(" ") for case in CASES) + PAGE_COUNT)

    def test_all_ten_cases_and_five_pages_pass_in_both_native_builds(self):
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                output, _, _, _, flags, objects, screen = run_interpreter(
                    build_auto_ddb(), keys=TEST_KEYS, language_profile=profile,
                    capture_flags=True, capture_objects=True, capture_screen=True,
                )
                self.assertEqual(output.count(b"PASS state/ref/control"), len(CASES))
                self.assertEqual(output.count(b"PAGE STATE CHECKS PASSED"), PAGE_COUNT)
                self.assertIn(b"OVERALL STATE PASS", output)
                self.assertNotIn(b"FAIL", output)
                self.assertNotIn(b"UNSUPPORTED", output)
                self.assertEqual(flags[TOTAL_FAILURES], 0)
                self.assertEqual(objects[:7], INITIAL_POSITIONS)
                self.assertEqual(flags[1], 1)
                # Check actual response lines, not the "Expect response" labels.
                self.assertEqual(
                    re.findall(rb"(?:^|[\r\n])(SM\d\d):", output),
                    [f"SM{case.system_message:02}".encode() for case in CASES],
                )
                visible = "\n".join(screen.rows)
                self.assertIn("GET: not-created object", visible)
                self.assertIn("OVERALL STATE PASS", visible)

    def test_removed_automatic_actions_fail_even_when_later_cases_pass(self):
        original = build_auto_ddb()
        for opcode in (31, 32):
            for first_only in (True, False):
                with self.subTest(opcode=opcode, first_only=first_only):
                    data = bytearray(original)
                    sites = [site for site in action_sites(data) if data[site] == opcode]
                    for site in sites[:1] if first_only else sites:
                        data[site] = 57  # SPACE: no operands or object action.
                    output, _, _, _, flags = run_interpreter(
                        bytes(data), keys=TEST_KEYS, capture_flags=True,
                    )
                    self.assertGreater(flags[TOTAL_FAILURES], 0)
                    self.assertIn(b"FAIL", output)
                    self.assertIn(b"OVERALL STATE FAIL", output)
                    self.assertNotIn(b"OVERALL STATE PASS", output)
                    if first_only:
                        # Independent case setup allows every subsequent case
                        # to pass but must never erase the first failure.
                        self.assertEqual(output.count(b"PASS state/ref/control"), 9)
                        self.assertEqual(output.count(b"PAGE STATE CHECKS PASSED"), 4)
                    else:
                        self.assertIn(b"FAIL action continuation", output)

    def test_cli_reproduces_the_download(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "AUTOACT.DDB"
            subprocess.run(
                [sys.executable, str(ROOT / "tools/master128_auto_test.py"),
                 "--output", str(output)], check=True, capture_output=True,
            )
            self.assertEqual(output.read_bytes(), build_auto_ddb())
