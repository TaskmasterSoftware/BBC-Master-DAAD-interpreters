"""Native byte layout, split selection and clipping for BBC V3 MODE 2."""

import tempfile
import unittest
from pathlib import Path
import subprocess
import sys

from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb
from tests.test_daad_v3_bbc_raster import rgb_png
from tools.daad_v3_raster import validate_bytes
from tools.daad_v3_raster_convert import (
    DEFAULT_PALETTE, DEFAULT_MODE2_PALETTE, ULA_RGB,
    _pack_mode2_row, build_mode2_pack, build_raster_pictures,
)


def scene():
    pixels = tuple(ULA_RGB[(x // 10 + y // 8) % 8]
                   for y in range(96) for x in range(160))
    packed, _ = build_raster_pictures([
        (1, 160, 96, pixels, DEFAULT_MODE2_PALETTE, 2),
        (2, 8, 8, (ULA_RGB[7],) * 64, DEFAULT_PALETTE, 1),
    ])
    return packed


def row_from_shadow(shadow, y, start=0, count=80):
    return bytes(shadow[(y // 8) * 640 + (y % 8) + x * 8]
                 for x in range(start, start + count))


class Mode2Tests(unittest.TestCase):
    def test_all_sixteen_logical_pen_bits_follow_bbc_native_layout(self):
        self.assertEqual(_pack_mode2_row(tuple(range(16))),
                         bytes.fromhex("01 0d 31 3d c1 cd f1 fd"))
        pack, _ = build_mode2_pack(2, 1, (ULA_RGB[7], ULA_RGB[0]))
        self.assertEqual(validate_bytes(pack).picture(0).rows, (b"\x02",))

    def test_mixed_mode_and_shared_mode2_palettes(self):
        pixels = (ULA_RGB[1],) * 4
        packed, _ = build_raster_pictures([
            (1, 2, 2, pixels, DEFAULT_MODE2_PALETTE, 2),
            (2, 4, 1, pixels, DEFAULT_PALETTE, 1),
            (3, 2, 2, pixels, DEFAULT_MODE2_PALETTE, 2),
        ])
        self.assertEqual([p.mode for p in validate_bytes(packed).pictures], [2, 1, 2])
        self.assertEqual(packed[22:24], packed[54:56])

    def test_complete_96_rows_separator_palette_and_cleanup(self):
        packed = scene()
        expected = validate_bytes(packed).picture(1)
        for language in ("english", "spanish"):
            with self.subTest(language=language):
                data = process_ddb([[
                    entry(87, 2, 15, 84, 1, 28, 0, 51, 90, 77, 22),
                ]])
                result = run_interpreter(
                    data, graphics=packed, v3_raster=True,
                    language_profile=language, capture_raster_state=True,
                    capture_shadow=True, capture_flags=True,
                    native_memory={0x204: b"\x34\x12", 0xFE34: b"\x08"},
                )
                output, state, shadow, flags = result[0], result[4], result[5], result[6]
                self.assertNotIn(b"ERROR", output)
                self.assertEqual(flags[90], 77)
                for y in range(96):
                    self.assertEqual(row_from_shadow(shadow, y), expected.rows[y])
                self.assertEqual(shadow[12 * 640:13 * 640], bytes(640))
                self.assertEqual(state["upper_palette"], expected.palette)
                self.assertEqual((state["active"], state["installed"]), (0, 0))
                self.assertEqual(state["acccon"], 8)
                self.assertEqual(state["irq"], b"\x34\x12")

    def test_floating_window_clips_to_right_edge_and_row_95(self):
        packed = scene()
        data = process_ddb([[
            entry(82, 11, 39, 107, 12, 40, 87, 2, 15, 84, 1, 28, 0, 22),
        ]])
        result = run_interpreter(data, graphics=packed, v3_raster=True, capture_shadow=True)
        shadow = result[4]
        self.assertNotIn(b"ERROR", result[0])
        picture = validate_bytes(packed).picture(1)
        for y in range(96):
            row = row_from_shadow(shadow, y)
            expected = bytes(80) if y < 88 else bytes(78) + picture.rows[y - 88][:2]
            self.assertEqual(row, expected)
        self.assertEqual(shadow[12 * 640:], bytes(20 * 640))

    def test_repeated_display_and_nonzero_clear(self):
        for clear in (False, True):
            data = process_ddb([[
                entry(87, 2, 15, 84, 1, 28, 0, 28, 0,
                      28, int(clear), 51, 90, 77, 22),
            ]])
            result = run_interpreter(
                data, graphics=scene(), v3_raster=True,
                capture_shadow=True, capture_flags=True,
            )
            self.assertNotIn(b"ERROR", result[0])
            self.assertEqual(result[5][90], 77)
            self.assertEqual(any(result[4]), not clear)

    def test_wrong_mode_keeps_previous_selection_and_mode1_can_resume(self):
        for resume in (False, True):
            tail = (87, 0, 15, 84, 2, 28, 0) if resume else (28, 0)
            data = process_ddb([[
                entry(87, 2, 15, 84, 1, 84, 2, 51, 90, 1, 22),
                entry(*tail, 51, 91, 77, 22),
            ]])
            result = run_interpreter(
                data, graphics=scene(), v3_raster=True,
                capture_shadow=True, capture_flags=True,
            )
            self.assertNotIn(b"ERROR", result[0])
            self.assertEqual(result[5][90:92], b"\0M")
            expected = validate_bytes(scene()).picture(2 if resume else 1)
            self.assertEqual(row_from_shadow(result[4], 0, count=len(expected.rows[0])),
                             expected.rows[0])
            self.assertEqual(result[5][29] & 64, 0 if resume else 64)

    def test_png_cli_can_emit_mixed_modes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "one.png").write_bytes(rgb_png(4, 1, [0, 1, 2, 3]))
            (root / "two.png").write_bytes(rgb_png(2, 1, [1, 0]))
            subprocess.run([
                sys.executable, "-m", "tools.daad_v3_raster_convert", str(root / "GAMEGR"),
                "--picture", f"1={root / 'one.png'}",
                "--picture", f"2={root / 'two.png'}", "--picture-mode", "2=2",
            ], check=True, capture_output=True)
            self.assertEqual([p.mode for p in validate_bytes((root / "GAMEGR").read_bytes()).pictures],
                             [1, 2])


if __name__ == "__main__":
    unittest.main()
