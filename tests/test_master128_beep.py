"""Native BBC tone calls and process timing; not an audible MOS-ROM test."""

import unittest

from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb
from tools.master128_beep_test import build_beep_ddb


class BeepTests(unittest.TestCase):
    def play(self, actions, *, version=3, profile="english", clock=0, step=1):
        calls = []
        result = run_interpreter(
            process_ddb([[entry(*actions)]], version=version),
            language_profile=profile, clock_ticks=clock, clock_step=step,
            capture_flags=True, capture_clock_reads=True, sound_calls=calls,
        )
        self.assertNotIn(b"UNSUPPORTED", result[0])
        self.assertNotIn(b"BAD DDB", result[0])
        return calls, result

    def test_middle_c_and_a_have_the_correct_physical_pitch(self):
        calls, _ = self.play((64, 25, 120, 64, 50, 138, 22))
        self.assertEqual([(s.pitch, s.duration) for s in calls], [(53, 10), (89, 20)])

    def test_every_pitch_clamps_instead_of_wrapping(self):
        actions = tuple(v for tone in range(256) for v in (64, 1, tone)) + (22,)
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                calls, _ = self.play(actions, profile=profile, step=10)
                self.assertEqual([s.pitch for s in calls],
                                 [max(0, min(255, 2*tone-187)) for tone in range(256)])

    def test_duration_rounding_and_clock_wait_cover_the_entire_byte_range(self):
        actions = tuple(v for duration in range(1, 256)
                        for v in (64, duration, 120)) + (22,)
        calls, result = self.play(actions, step=5)
        self.assertEqual([s.duration for s in calls],
                         [(2*d+4)//5 for d in range(1, 256)])
        # Two centisecond waits keep long BEEPs above 255 cs, without wrap.
        for duration, (previous, following) in enumerate(zip(calls, calls[1:]), 1):
            required = 2 * duration
            self.assertGreaterEqual(following.clock - previous.clock, required)
        self.assertGreater(result[-1], 0)

    def test_literal_and_indirect_duration_on_both_profiles_and_all_versions(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                with self.subTest(version=version, profile=profile):
                    calls, result = self.play(
                        (51, 90, 25, 64 | 128, 90, 138, 51, 91, 77, 22),
                        version=version, profile=profile,
                    )
                    self.assertEqual([(s.pitch, s.duration) for s in calls], [(89, 10)])
                    self.assertEqual(result[4][90:92], bytes((25, 77)))

    def test_zero_duration_is_silent_and_does_not_request_a_key(self):
        for version in (1, 2, 3):
            calls, result = self.play((64, 0, 120, 51, 91, 77, 22), version=version)
            self.assertEqual(calls, [])
            self.assertEqual(result[4][91], 77)
            self.assertEqual(result[-1], 0)

    def test_wait_is_synchronous_and_survives_low_clock_wraparound(self):
        calls, result = self.play(
            (64, 255, 120, 38, 0, 22), clock=65530, step=1,
        )
        self.assertEqual(calls[0].duration, 102)
        self.assertGreaterEqual(result[-1], 512)
        self.assertIn(b"MARK.", result[0])
        self.assertNotIn(b"MARK.", calls[0].output)

    def test_pending_text_is_printed_before_the_sound(self):
        calls, _ = self.play((77, 0, 64, 1, 120, 22))
        self.assertIn(b"MARK.", calls[0].output)

    def test_beep_sets_isdone_and_preserves_unrelated_flags(self):
        for duration in (0, 1):
            calls, result = self.play(
                (51, 60, 123, 64, duration, 120, 114, 51, 91, 77, 22),
            )
            self.assertEqual(result[4][60], 123)
            self.assertEqual(result[4][91], 77)

    def test_pause_and_beep_can_share_clock_scratch_without_affecting_each_other(self):
        calls, result = self.play((35, 10, 64, 25, 120, 35, 10, 22))
        self.assertEqual(len(calls), 1)
        self.assertGreaterEqual(result[-1], 74)

    def test_packaged_hardware_database_plays_the_documented_sequence(self):
        for profile in ("english", "spanish"):
            calls = []
            output = run_interpreter(
                build_beep_ddb(), language_profile=profile, keys=b"xx",
                clock_step=5, sound_calls=calls,
            )[0]
            self.assertIn(b"Finished.", output)
            self.assertNotIn(b"UNSUPPORTED", output)
            self.assertEqual(
                [(s.pitch, s.duration) for s in calls],
                [(53, 20), (69, 20), (81, 20), (101, 20),
                 (89, 10), (89, 1), (0, 5), (255, 5)],
            )


if __name__ == "__main__":
    unittest.main()
