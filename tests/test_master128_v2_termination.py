"""V2 OK output and END retention, with both pinned language binaries."""
import unittest

from tests.spectrum_original import original_listing, run_original
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_original_end_quit import modal_ddb
from tests.test_master128_process_loop import entry, process_ddb, with_vocabulary
from tests.test_master128_end_quit import dialogue


class V2TerminationTests(unittest.TestCase):
    def test_ok_uses_only_database_newlines_and_returns_from_nested_process(self):
        for message in (b"ACK", b"ACK\r", b""):
            data = modal_ddb([
                [entry(75, 1, 54, 14, 22)],
                [entry(23, 51, 80, 99, 22), entry(51, 81, 99, 22)],
            ], overrides={15: message, 14: b"[AFTER]"})
            for profile in ("english", "spanish"):
                with self.subTest(message=message, profile=profile):
                    original = original_listing(data, profile=profile)
                    self.assertEqual(original.output, message + b"[AFTER]")
                    native = run_interpreter(data, language_profile=profile,
                                             capture_flags=True)
                    self.assertIn(message.replace(b"\r", b"\n\r") + b"[AFTER]",
                                  native[0])
                    self.assertEqual(native[4][80:82], original.flags[80:82])
                    self.assertEqual(native[4][80:82], bytes(2))

    def test_ok_continues_owning_doall_and_sets_action_status(self):
        data = modal_ddb([
            [entry(85, 0, 75, 1, 114, 54, 14, 22), entry(22)],
            [entry(49, 80, 1, 23, 51, 81, 99, 22)],
        ], positions=(0, 0, 0), overrides={15: b"ACK", 14: b"/"})
        for profile in ("english", "spanish"):
            original = original_listing(data, profile=profile)
            native = run_interpreter(data, language_profile=profile, capture_flags=True)
            self.assertEqual(original.output, b"ACK/ACK/ACK/")
            self.assertIn(original.output, native[0])
            self.assertEqual(native[4][80:82], b"\x03\x00")
            self.assertEqual(native[4][80:82], original.flags[80:82])

    def test_end_replay_keeps_ram_snapshot(self):
        data = modal_ddb([[
            entry(11, 90, 51, 90, 77, 62, 51, 90, 99, 21),
            entry(63, 90, 22),
        ]])
        for profile in ("english", "spanish"):
            original = run_original(data, confirmations=(b"Y",), profile=profile)
            native = run_interpreter(data, keys=b"Y\r",
                                     language_profile=profile, capture_flags=True)
            self.assertEqual(original.flags[90], 77)
            self.assertEqual(native[4][90], 77)

    def test_end_replay_keeps_selected_window_colours_and_video(self):
        data = modal_ddb([[
            entry(11, 90, 51, 90, 1, 78, 1, 81, 2, 66, 2, 65, 3, 21),
            entry(22),
        ]])
        for profile in ("english", "spanish"):
            native = run_interpreter(data, keys=b"Y\r",
                                     language_profile=profile, capture_flags=True,
                                     capture_video=True)
            self.assertEqual(native[4][63], 1)
            self.assertEqual(native[4][90], 1)
            self.assertEqual((native[5].text_ink, native[5].text_paper), (2, 3))
            self.assertEqual(native[0].count(bytes((22, 129))), 1)

    def test_v2_exit_remains_a_cold_restart(self):
        data = dialogue(process_ddb([
            [entry(73, 0, 22), entry(51, 90, 99, 75, 1, verb=7), entry(22)],
            [entry(110, 1)],
        ], version=2))
        for profile in ("english", "spanish"):
            native = run_interpreter(data, keys=b"GO\rNOPE\r",
                                     language_profile=profile, capture_flags=True)
            self.assertEqual(native[4][90], 0)
            self.assertEqual(native[0].count(bytes((22, 129))), 2)


if __name__ == "__main__":
    unittest.main()
