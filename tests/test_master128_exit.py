"""Standard BBC EXIT cleanup and cold restart, distinct from V2 END replay."""
import unittest

from tests.spectrum_original import run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry
from tests.test_master128_system_messages import messages
from tests.test_master128_text_font import bundle


def fixture(processes, version=2):
    return messages(
        object_ddb(processes, positions=(1, 253), version=version),
        {i: b"" for i in range(34)},
    )


class ExitTests(unittest.TestCase):
    def test_nonzero_exit_reaches_original_v2_cold_start_not_end_replay(self):
        for operand in (1, 2, 127, 255):
            data = fixture([
                [entry(51, 90, operand, 75, 1, 51, 120, 99, 22)],
                [entry(110 | 128, 90, 51, 121, 99, 22)],
            ])
            for profile in ("english", "spanish"):
                original = run_original(
                    data, profile=profile, capture_cold_restart=True,
                )
                self.assertTrue(original.cold_restart)
                self.assertFalse(original.exited)
                self.assertEqual(original.restarts, 0)  # Not END's warm replay.
                self.assertEqual(original.flags[120:122], bytes(2))

    def test_zero_unwinds_nested_processes_and_doall_without_continuation(self):
        data = fixture([
            [entry(85, 1, 75, 1, 51, 120, 99, 22)],
            [entry(75, 2, 51, 121, 99, 22)],
            [entry(51, 90, 0, 110 | 128, 90, 51, 122, 99, 22)],
        ])
        for profile in ("english", "spanish"):
            original = run_original(data, profile=profile)
            result = run_interpreter(
                data, language_profile=profile, capture_flags=True,
                decimal_flag=True,
            )
            self.assertTrue(original.exited)
            self.assertEqual(result[4][120:123], bytes(3))
            self.assertEqual(result[4][120:123], original.flags[120:123])
            self.assertNotIn(b"ERROR", result[0])

    def test_all_nonzero_operands_reset_state_and_all_window_slots(self):
        for version in (1, 2, 3):
            for operand in (1, 2, 255):
                for profile in ("english", "spanish"):
                    with self.subTest(version=version, operand=operand, profile=profile):
                        data = fixture([
                            [entry(73, 0, 78, 3, 22),
                             entry(75, 1, 51, 120, 99, 22, verb=7),
                             entry(22)],
                            [entry(51, 90, 77, 51, 37, 0, 51, 52, 0,
                                   78, 3, 82, 4, 5, 107, 3, 8,
                                   81, 3, 66, 2, 65, 3,
                                   46, 0, 254, 51, 91, operand,
                                   110 | 128, 91, 51, 121, 99, 22)],
                        ], version)
                        result = run_interpreter(
                            data, keys=b"GO\rNOPE\r", language_profile=profile,
                            capture_flags=True, capture_objects=True,
                            capture_screen=True, capture_video=True, decimal_flag=True,
                        )
                        output, flags, objects, screen, video = (
                            result[0], result[4], result[5], result[6], result[7]
                        )
                        self.assertNotIn(b"ERROR", output)
                        self.assertEqual(flags[90:92], bytes(2))
                        self.assertEqual(flags[120:122], bytes(2))
                        self.assertEqual((flags[37], flags[52]), (4, 10))
                        self.assertEqual(objects[:2], bytes((1, 253)))
                        self.assertEqual(flags[1], 0)
                        self.assertEqual(flags[63], 3)
                        self.assertEqual(screen.bounds, (0, 0, 39, 31))
                        self.assertEqual((video.text_ink, video.text_paper), (1, 0))
                        self.assertEqual(video.palette, (0, 7, 3, 4))
                        self.assertEqual(output.count(bytes((22, 129))), 2)

    def test_repeated_nonzero_exit_drops_old_machine_and_virtual_stacks(self):
        data = fixture([
            [entry(73, 0, 22), entry(75, 1, 22, verb=7), entry(22)],
            [entry(75, 2, 22)],
            [entry(110, 1, 51, 120, 99, 22)],
        ])
        for profile in ("english", "spanish"):
            output, _, _, _, flags = run_interpreter(
                data, keys=b"GO\r" * 12 + b"NOPE\r", language_profile=profile,
                capture_flags=True,
            )
            self.assertNotIn(b"ERROR", output)
            self.assertEqual(flags[120], 0)
            self.assertEqual(output.count(bytes((22, 129))), 13)

    def test_exit_returns_with_the_callers_font_restored(self):
        for operand, keys in ((0, b"GO\r"), (1, b"GO\rNOPE\r")):
            data = fixture([
                [entry(73, 0, 22), entry(110, operand, verb=7), entry(22)],
            ])
            for profile in ("english", "spanish"):
                result = run_interpreter(
                    data, keys=keys, language_profile=profile,
                    graphics=bundle(), capture_font=True,
                )
                self.assertTrue(result[-1].restored)
                self.assertNotIn(b"ERROR", result[0])

    def test_nonzero_exit_preserves_the_ram_snapshot_session(self):
        data = fixture([
            [entry(73, 0, 63, 255, 22),
             entry(51, 90, 77, 62, 51, 90, 99, 110, 1, verb=7),
             entry(22)],
        ])
        for profile in ("english", "spanish"):
            result = run_interpreter(
                data, keys=b"GO\rNOPE\r", language_profile=profile,
                capture_flags=True,
            )
            self.assertEqual(result[4][90], 77)
            self.assertNotIn(b"ERROR", result[0])


if __name__ == "__main__":
    unittest.main()
