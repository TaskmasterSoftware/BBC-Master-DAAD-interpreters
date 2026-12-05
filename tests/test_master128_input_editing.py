"""BBC DELETE must edit the parsed line, not only the visible MOS screen."""
import unittest

from tests.test_master128_interpreter import ROOT, run_interpreter
from tests.test_master128_process_loop import entry, process_ddb, with_vocabulary


def parse_fixture(version=3):
    return process_ddb([[
        entry(73, 0, 51, 21, 1, 22),
        entry(51, 20, 1, 22),
    ]], version=version)


class InputEditingTests(unittest.TestCase):
    def test_corrected_word_is_parsed_in_all_versions_and_profiles(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for delete in (8, 127):
                    with self.subTest(version=version, profile=profile, delete=delete):
                        output, _, _, _, flags, screen = run_interpreter(
                            parse_fixture(version), keys=b"GX" + bytes((delete,)) + b"O\r",
                            language_profile=profile, capture_screen=True, capture_flags=True,
                        )
                        self.assertEqual(flags[20:22], bytes((1, 0)))
                        self.assertEqual(flags[33], 7)
                        self.assertIn(127, output)
                        self.assertIn("> GO", "\n".join(screen.rows))

    def test_delete_at_start_cannot_erase_the_input_marker(self):
        output, _, _, _, flags, screen = run_interpreter(
            parse_fixture(), keys=b"\x7f\x08\x7fGO\r",
            capture_screen=True, capture_flags=True,
        )
        self.assertEqual(flags[20:22], bytes((1, 0)))
        self.assertNotIn(127, output)
        self.assertIn("> GO", "\n".join(screen.rows))

    def test_deleting_the_entire_line_then_retyping_leaves_no_stale_word(self):
        _, _, _, _, flags = run_interpreter(
            parse_fixture(), keys=b"WRONG\x7f\x7f\x7f\x7f\x7f\rGO\r",
            capture_flags=True,
        )
        self.assertEqual(flags[20:22], bytes((1, 0)))

    def test_second_word_correction_preserves_the_verb(self):
        data = with_vocabulary(parse_fixture(), [(b"GO", 7, 0), (b"NORTH", 2, 2)])
        _, _, _, _, flags = run_interpreter(
            data, keys=b"GO NORTX\x7fH\r", capture_flags=True,
        )
        self.assertEqual(flags[33:35], bytes((7, 2)))
        self.assertEqual(flags[20:22], bytes((1, 0)))

    def test_full_buffer_can_be_edited_before_actual_overflow(self):
        _, _, _, _, flags, screen = run_interpreter(
            parse_fixture(), keys=b"GO" + b"X"*125 + b"\x7f"*125 + b"\r",
            capture_screen=True, capture_flags=True,
        )
        self.assertEqual(flags[20:22], bytes((1, 0)))
        self.assertIn("> GO", "\n".join(screen.rows))
        self.assertNotIn("X", "\n".join(screen.rows))

    def test_deletion_after_overflow_cannot_turn_truncated_input_into_a_command(self):
        _, _, _, _, flags = run_interpreter(
            parse_fixture(), keys=b"GO" + b" "*126 + b"\x7f\r",
            capture_flags=True,
        )
        self.assertEqual(flags[20:22], bytes((0, 1)))

    def test_correction_in_queued_clause_does_not_reprompt(self):
        data = with_vocabulary(process_ddb([[
            entry(73, 0, 51, 21, 1, 22),
            entry(73, 0, 51, 21, 2, 22),
            entry(51, 20, 1, 22),
        ]]), [(b"GO", 7, 0), (b"THEN", 2, 5)])
        output, _, _, _, flags = run_interpreter(
            data, keys=b"GO THEN GX\x08O\r", capture_flags=True,
        )
        self.assertEqual(flags[20:22], bytes((1, 0)))
        self.assertEqual(output.count(b"> "), 1)

    def test_corrected_light_torch_succeeds_on_the_first_attempt(self):
        data = (ROOT / "attached_assets/DAWNPAT_1796239200584.DDB").read_bytes()
        output, _, _, _, flags, objects, screen = run_interpreter(
            data,
            keys=b"\0U\rGET TORCH\rD\rW\rN\rLIGX\x7fHT TORCH\rLIGHT TORCH\r\x1b",
            capture_screen=True, capture_flags=True, capture_objects=True,
        )
        self.assertNotIn(b"I was not able to understand", output)
        self.assertIn(b"it bursts into flame.", output)
        self.assertIn(b"The Torch is lit.", output)
        self.assertEqual(objects[:2], bytes((254, 252)))
        self.assertEqual(flags[1], 1)
        self.assertEqual(sum("> LIGHT TORCH" in line for line in screen.rows), 2)
