"""Validate the optional full-emulator probe's pass/fail checker."""

import unittest

from tools.check_beebem_split_capture import check_capture


def capture(red: int = 0, yellow: int = 0, blue: int = 10, upper: int = 0) -> str:
    return (
        "PROBE START 4000000\n"
        + f"PIXELS 6000000 red={red} yellow={yellow} blue={blue} upper_bad={upper}\n" * 201
        + "PROBE RETURN 14800000\n"
    )


def production_capture() -> str:
    return (
        "PROBE START 4000000\nPHASE SCROLL 4300000\n"
        + "".join(
            f"PIXELS {4400000 + n * 39936} red=0 yellow=0 blue=100 upper_bad=0 lower_bad=0\n"
            for n in range(300)
        )
        + "PHASE IDLE 7000000\nPHASE CLEANUP 18000000\nPROBE RETURN 19000000\n"
    )


class BeebEmSplitCaptureTests(unittest.TestCase):
    def test_clean_capture_passes(self):
        self.assertEqual(check_capture(capture()), 201)

    def test_contamination_or_missing_text_fails(self):
        for args in ({"red": 1}, {"yellow": 1}, {"upper": 1}, {"blue": 0}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                check_capture(capture(**args))

    def test_missing_return_fails(self):
        with self.assertRaises(ValueError):
            check_capture(capture().replace("PROBE RETURN 14800000", ""))

    def test_incomplete_capture_fails(self):
        with self.assertRaises(ValueError):
            check_capture("PROBE START 4000000\nPROBE RETURN 14800000\n")

    def test_production_checks_scrolling_and_idle_frames(self):
        self.assertEqual(check_capture(production_capture(), production=True), 300)

    def test_production_needs_both_phases_and_complete_colour_counts(self):
        for text in (
            production_capture().replace("PHASE IDLE 7000000", ""),
            production_capture().replace("PHASE IDLE 7000000", "PHASE IDLE 4400001"),
            production_capture().replace("PHASE IDLE 7000000", "PHASE IDLE 17999999"),
            production_capture().replace(" lower_bad=0", ""),
            production_capture().replace(" lower_bad=0", " lower_bad=5", 1),
            production_capture().replace("upper_bad=0", "upper_bad=1", 1),
            production_capture().replace("PIXELS 4439936", "PIXELS 4400000"),
        ):
            with self.subTest(text=text[:100]), self.assertRaises(ValueError):
                check_capture(text, production=True)

    def test_production_excludes_setup_and_cleanup_frames_only(self):
        text = production_capture() + (
            "PIXELS 18000001 red=100 yellow=100 blue=0 upper_bad=100 lower_bad=100\n"
        )
        text = text.replace("PHASE SCROLL", (
            "PIXELS 4300001 red=100 yellow=100 blue=0 upper_bad=100 lower_bad=100\nPHASE SCROLL"
        ))
        self.assertEqual(check_capture(text, production=True), 300)
