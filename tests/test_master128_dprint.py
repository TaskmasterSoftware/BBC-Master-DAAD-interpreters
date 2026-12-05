"""DPRINT formats the game's two-byte flag values, not diagnostic hex."""
import unittest

from tests.test_master128_interpreter import ROOT, run_interpreter
from tests.test_master128_process_loop import entry, process_ddb


def number_fixture(value, flag=100, *, version=3, indirect=False):
    data = process_ddb([[
        entry(51, 70, flag, 51, flag, value & 255, 51, flag+1, value >> 8,
              77, 0, 27 | (128 if indirect else 0), 70 if indirect else flag,
              77, 1, 22),
    ]], version=version)
    # Add a second user message so number formatting must preserve adjacency.
    data = bytearray(data)
    text = (0x8400 + len(data)).to_bytes(2, "little")
    data.extend(bytes(c ^ 255 for c in b" turns.") + b"\xf5")
    prefix = (0x8400 + len(data)).to_bytes(2, "little")
    data.extend(bytes(c ^ 255 for c in b"You took ") + b"\xf5")
    data[16:18] = (0x8400 + len(data)).to_bytes(2, "little")
    data.extend(prefix + text)
    data[5] = 2
    end = 30 if version == 1 else 32
    data[end:end+2] = (0x8400 + len(data)).to_bytes(2, "little")
    return bytes(data)


class DprintTests(unittest.TestCase):
    def test_decimal_boundaries_in_all_versions_and_language_profiles(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for value in (0, 1, 9, 10, 99, 100, 255, 256, 999, 1000,
                              9999, 10000, 32768, 65535):
                    with self.subTest(version=version, profile=profile, value=value):
                        output, _, _, _, flags = run_interpreter(
                            number_fixture(value, version=version), keys=b"",
                            language_profile=profile, capture_flags=True,
                            decimal_flag=True,
                        )
                        self.assertTrue(output.endswith(f"You took {value} turns.".encode()))
                        self.assertEqual(flags[100:102], value.to_bytes(2, "little"))
                        self.assertNotIn(b"UNSUPPORTED", output)
                        self.assertNotIn(b"BAD DDB", output)

    def test_direct_and_indirect_pair_indices_include_first_and_last_valid_pair(self):
        for flag in (0, 100, 254):
            for indirect in (False, True):
                with self.subTest(flag=flag, indirect=indirect):
                    output, _, _, _, flags = run_interpreter(
                        number_fixture(54321, flag=flag, indirect=indirect),
                        keys=b"", capture_flags=True,
                    )
                    self.assertTrue(output.endswith(b"You took 54321 turns."))
                    self.assertEqual(flags[flag:flag+2], (54321).to_bytes(2, "little"))

    def test_dprint_sets_isdone_like_other_output_actions(self):
        data = process_ddb([
            [entry(75, 1, 22)],
            [entry(27, 100, 114, 51, 20, 123, 22)],
        ])
        _, _, _, _, flags = run_interpreter(data, keys=b"", capture_flags=True)
        self.assertEqual(flags[20], 123)

    def test_real_dawn_patrol_ending_prints_turn_count(self):
        data = (ROOT / "attached_assets/DAWNPAT_1796239200584.DDB").read_bytes()
        # Blocked northward moves consume turns; N also declines END's
        # play-again prompt once the game's time limit has been reached.
        output, *_ = run_interpreter(data, keys=b"\0" + b"N\r"*40, auto_more=True)
        self.assertIn(b"You took too many moves and have failed!", output)
        self.assertRegex(output, rb"You took [0-9]+ turns\.\n\r")
        self.assertNotIn(b"UNSUPPORTED", output)
