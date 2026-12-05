"""Real 6502 window actions, MOS boundaries, and selected original V2 checks."""
import unittest

from tests.spectrum_original import run_original
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb, with_vocabulary
from tests.test_master128_text_colours import graphics_bundle
from tests.test_master128_current_object import object_ddb
from tools.bdg import CommandStreamBuilder, Entry


def fixture(*ops, version=3):
    return process_ddb([[entry(*ops, 51, 120, 77, 22)]], version=version)


def hardware_fixture():
    return process_ddb([[
        entry(77, 0, 78, 1, 82, 4, 4, 107, 4, 12, 66, 2, 77, 0, 97,
              78, 2, 82, 4, 24, 107, 4, 12, 66, 3, 77, 0,
              78, 1, 99, 2, 4, 98, 77, 0, 73, 0),
        entry(78, 0, 22),
    ]], version=2)


def native(*ops, version=3, profile="english", data=None, **options):
    result = run_interpreter(
        data or fixture(*ops, version=version), language_profile=profile,
        keys=options.pop("keys", b""), capture_flags=True,
        capture_screen=True, capture_video=True, decimal_flag=True, **options,
    )
    assert b"ERROR" not in result[0], result[0]
    assert result[4][120] == 77, result[0]
    return result[4], result[5], result[-1]


def original(*ops):
    result = run_original(fixture(*ops, version=2), capture_windows=True)
    assert result.flags[120] == 77
    record = result.window_state[-16:]
    return {
        "index": result.window_state[-17],
        "origin": (record[12], record[11]),
        "size": (record[9], record[10] + 1),
        "cursor": (record[13] - record[12], record[14] - record[11]),
        "saved": tuple(record[2:4]),
    }


class WindowTests(unittest.TestCase):
    def test_defaults_and_all_eight_slots_both_profiles_all_versions(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                stream = []
                for window in range(8):
                    stream.extend((78, window, 66, window + 4, 65, window + 5,
                                   82, window, window + 1, 107, 5, 7,
                                   99, 2, 3, 77, 0))
                for window in range(8):
                    with self.subTest(version=version, profile=profile, window=window):
                        flags, screen, video = native(
                            *stream, 78, window, version=version, profile=profile)
                        self.assertEqual(flags[63], window)
                        self.assertEqual(screen.bounds, (window + 1, window, window + 7, window + 4))
                        self.assertEqual(screen.cursor, (5, 3))  # Whole MARK. moved to the next row.
                        self.assertEqual((video.text_ink, video.text_paper),
                                         (window % 4, (window + 1) % 4))
        _, screen, video = native()
        self.assertEqual(screen.bounds, (0, 0, 39, 31))
        self.assertEqual(screen.cursor, (0, 0))
        self.assertEqual((video.text_ink, video.text_paper), (1, 0))

    def test_flag63_is_a_report_not_an_input_selector(self):
        flags, screen, _ = native(78, 2, 82, 3, 4, 107, 5, 6, 51, 63, 255,
                                  99, 1, 2, 77, 0)
        self.assertEqual(flags[63], 255)
        self.assertEqual(screen.bounds, (4, 3, 9, 7))
        self.assertEqual(screen.rows[4][6:], "")
        self.assertEqual(screen.rows[5][4:], "MARK.")
        flags, _, _ = native(51, 63, 255, 78, 3)
        self.assertEqual(flags[63], 3)

    def test_native_rectangle_edges_zero_and_oversize_are_safe(self):
        cases = [
            ((82, 31, 39), (39, 31, 39, 31)),
            ((82, 30, 38, 107, 255, 255), (38, 30, 39, 31)),
            ((107, 0, 0), (0, 0, 0, 0)),
            ((107, 255, 255), (0, 0, 39, 31)),
            ((82, 255, 255), (0, 0, 39, 31)),
            ((82, 255, 39), (39, 0, 39, 31)),
            ((82, 31, 255), (0, 31, 39, 31)),
            ((107, 4, 5, 82, 31, 39, 82, 0, 0), (0, 0, 0, 0)),
        ]
        for ops, bounds in cases:
            for profile in ("english", "spanish"):
                with self.subTest(ops=ops, profile=profile):
                    _, screen, _ = native(*ops, profile=profile)
                    self.assertEqual(screen.bounds, bounds)
                    self.assertEqual(screen.cursor, (0, 0))
        flags, screen, _ = native(78, 255)
        self.assertEqual(flags[63], 7)
        self.assertEqual(screen.bounds, (0, 0, 39, 31))

    def test_printat_relative_invalid_coordinate_resets_both(self):
        for row, col, expected in ((0, 0, (0, 0)), (3, 8, (8, 3)),
                                   (4, 2, (0, 0)), (1, 9, (0, 0)),
                                   (255, 255, (0, 0))):
            with self.subTest(row=row, col=col):
                ops = (82, 3, 5, 107, 4, 9, 99, row, col)
                _, screen, _ = native(*ops, version=2)
                self.assertEqual(screen.cursor, expected)
                self.assertEqual(original(*ops)["cursor"], expected)

    def test_tab_sets_current_line_column_with_window_bounds(self):
        cases = (
            ((99, 2, 3, 118, 7), (7, 2)),
            ((99, 2, 3, 118, 8), (8, 2)),
            ((99, 2, 3, 118, 9), (0, 0)),
            ((99, 2, 3, 118, 255), (0, 0)),
        )
        for ops, expected in cases:
            for version in (1, 2, 3):
                for profile in ("english", "spanish"):
                    with self.subTest(ops=ops, version=version, profile=profile):
                        _, screen, _ = native(
                            78, 2, 82, 4, 8, 107, 5, 9, *ops,
                            version=version, profile=profile)
                        self.assertEqual(screen.bounds, (8, 4, 16, 8))
                        self.assertEqual(screen.cursor, expected)

        for ops, expected in cases:
            self.assertEqual(original(107, 5, 9, *ops)["cursor"], expected)

    def test_tab_uses_selected_window_and_supports_indirection(self):
        ops = (78, 3, 82, 4, 8, 107, 5, 9, 99, 2, 3,
               51, 70, 8, 118 | 128, 70)
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                with self.subTest(version=version, profile=profile):
                    flags, screen, _ = native(*ops, version=version, profile=profile)
                    self.assertEqual(flags[63], 3)
                    self.assertEqual(screen.bounds, (8, 4, 16, 8))
                    self.assertEqual(screen.cursor, (8, 2))

    def test_first_parameter_only_is_indirected(self):
        for opcode, value, second, bounds, cursor in (
            (78, 3, None, (0, 0, 39, 31), (0, 0)),
            (82, 3, 5, (5, 3, 39, 31), (0, 0)),
            (107, 3, 5, (0, 0, 4, 2), (0, 0)),
            (99, 3, 5, (0, 0, 39, 31), (5, 3)),
        ):
            ops = (51, 70, value, 51, 5, 255, opcode | 128, 70)
            if second is not None:
                ops += (second,)
            for version in (1, 2, 3):
                for profile in ("english", "spanish"):
                    flags, screen, _ = native(*ops, version=version, profile=profile)
                    self.assertEqual(screen.bounds, bounds)
                    self.assertEqual(screen.cursor, cursor)
                    if opcode == 78:
                        self.assertEqual(flags[63], 3)

    def test_geometry_resets_cursor_and_centre_moves_window_not_text(self):
        for width in (8, 9, 40):
            ops = (82, 3, 0, 107, 4, width, 99, 2, 3, 109)
            _, screen, _ = native(*ops, version=2)
            left = 20 - width // 2
            self.assertEqual(screen.bounds, (left, 3, left + width - 1, 6))
            self.assertEqual(screen.cursor, (0, 0))
            ref = original(*ops)
            self.assertEqual(ref["origin"], (21 - width // 2, 3))
            self.assertEqual(ref["cursor"], (0, 0))
        for geometry in ((82, 4, 5), (107, 4, 5)):
            _, screen, _ = native(99, 2, 3, *geometry)
            self.assertEqual(screen.cursor, (0, 0))

    def test_saveat_is_per_window_separate_from_switch_cursors(self):
        ops = (99, 2, 3, 97, 99, 7, 8, 78, 1,
               99, 4, 5, 97, 99, 9, 10, 78, 0)
        for tail, expected in (((), (8, 7)), ((98,), (3, 2)),
                                ((98, 99, 6, 7, 98), (3, 2)),
                                ((78, 1), (10, 9)),
                                ((78, 1, 98), (5, 4))):
            _, screen, _ = native(*ops, *tail, version=2)
            self.assertEqual(screen.cursor, expected)
            self.assertEqual(original(*ops, *tail)["cursor"], expected)

    def test_backat_before_save_and_after_geometry_uses_absolute_checkpoint(self):
        cases = [
            ((99, 2, 3, 98), (0, 0)),
            ((82, 3, 5, 107, 4, 9, 99, 1, 2, 98), (0, 0)),
            ((99, 2, 3, 97, 107, 4, 9, 98), (3, 2)),
            ((99, 10, 11, 97, 107, 2, 3, 98), (0, 0)),
            ((99, 4, 7, 97, 82, 3, 5, 98), (2, 1)),
            ((99, 4, 7, 97, 82, 8, 10, 98), (0, 0)),
        ]
        for ops, expected in cases:
            for version in (1, 2, 3):
                for profile in ("english", "spanish"):
                    _, screen, _ = native(*ops, version=version, profile=profile)
                    self.assertEqual(screen.cursor, expected)
            self.assertEqual(original(*ops)["cursor"], expected)

    def test_all_existing_text_routes_and_cls_stay_within_window(self):
        # Outside guard characters survive wrapping, LF scrolling and CLS.
        ops = (77, 0, 78, 1, 81, 2, 82, 4, 8, 107, 3, 10,
               77, 0, 52, 54, 1, 52, 51, 70, 255, 53, 70,
               52, 27, 70, 52, 38, 0, 29, 77, 0)
        flags, screen, _ = native(*ops)
        self.assertEqual(screen.rows[0], "MARK.")
        self.assertEqual(screen.rows[4], "        MARK.")
        for row, text in enumerate(screen.rows):
            if row not in (0, 4):
                self.assertFalse(text.strip(), (row, text))
        self.assertEqual(screen.cursor, (5, 0))
        self.assertEqual(flags[63], 1)

    def test_prompt_and_line_editor_use_the_current_window(self):
        data = with_vocabulary(process_ddb([[
            entry(77, 0, 78, 1, 82, 4, 8, 107, 4, 12, 73, 0),
            entry(51, 120, 77, 22),
        ]]), ((b"GO", 10, 0),))
        _, screen, _ = native(data=data, keys=b"GO\r")
        self.assertEqual(screen.rows[0], "MARK.")
        self.assertIn("GO", "\n".join(screen.rows[4:8]))
        for row in screen.rows[4:]:
            self.assertTrue(row.startswith("        ") or not row)
            self.assertLessEqual(len(row), 20)

    def test_display_installs_picture_window_but_preserves_text_pens(self):
        picture = graphics_bundle(Entry(
            0, 0, CommandStreamBuilder().plot_abs(0, 0).finish(),
            palette=(4, 7, 1, 2), initial_ink=3, initial_paper=1))
        for profile in ("english", "spanish"):
            _, screen, video = native(
                78, 2, 82, 4, 8, 107, 5, 10, 66, 6, 65, 5,
                99, 2, 3, 84, 0, 28, 0, 77, 0,
                profile=profile, graphics=picture)
            self.assertEqual(screen.bounds, (0, 0, 39, 31))
            self.assertEqual(screen.cursor, (5, 0))
            self.assertEqual(screen.rows[0], "MARK.")
            self.assertEqual((video.text_ink, video.text_paper), (2, 1))
            self.assertEqual(video.palette, (4, 7, 1, 2))

    def test_cls_preserves_graphics_pixels_outside_text_rectangle(self):
        data = fixture(65, 2, 29, 78, 1, 82, 4, 8, 107, 3, 10, 65, 1, 29)
        _, _, _, _, screen, pixels = run_interpreter(
            data, keys=b"", capture_screen=True, capture_graphics=True)
        expected = bytearray([2] * (320 * 256))
        for y in range(200, 224):
            expected[y * 320 + 64:y * 320 + 144] = bytes([1] * 80)
        self.assertEqual(pixels, bytes(expected))
        self.assertEqual(screen.cursor, (0, 0))

    def test_object_descriptions_use_selected_text_rectangle(self):
        data = object_ddb([[
            entry(51, 70, 123, 53, 70, 78, 1, 81, 2, 82, 4, 8, 107, 3, 12,
                  60, 51, 120, 77, 22)
        ]], (0,))
        _, screen, _ = native(data=data)
        self.assertEqual(screen.rows[0], "123")
        self.assertIn("orb", "\n".join(screen.rows[4:7]))
        for index, text in enumerate(screen.rows):
            if index in (4, 5, 6):
                self.assertTrue(not text or text.startswith("        "))
                self.assertLessEqual(len(text), 20)
            elif index:
                self.assertFalse(text)

    def test_nested_process_keeps_active_window_and_checkpoint(self):
        data = process_ddb([[
            entry(75, 1, 99, 0, 0, 98, 77, 0, 51, 120, 77, 22)
        ], [
            entry(78, 2, 82, 4, 8, 107, 4, 12, 99, 2, 3, 97, 22)
        ]])
        flags, screen, _ = native(data=data)
        self.assertEqual(flags[63], 2)
        self.assertEqual(screen.cursor, (8, 2))
        self.assertEqual(screen.rows[6], "           MARK.")

    def test_hardware_probe_waits_in_left_panel_then_returns_fullscreen(self):
        result = run_interpreter(hardware_fixture(), keys=b"TEST\r",
                                 capture_screen=True, capture_inputs=True)
        screen, inputs = result[-2:]
        self.assertEqual(screen.rows[0], "MARK.")
        self.assertEqual(screen.rows[4], "    MARK.MARK.          MARK.")
        self.assertEqual(screen.bounds, (0, 0, 39, 31))
        self.assertEqual(len(inputs), 5)

    def test_isdone_and_done_continue_through_window_actions(self):
        data = process_ddb([[entry(78, 1, 115, 51, 130, 99),
                            entry(114, 51, 131, 88, 22)]])
        result = run_interpreter(data, keys=b"", capture_flags=True)
        self.assertEqual(result[4][130:132], bytes((0, 88)))
