"""V3 text-only builds use a raw FONT without a graphics bundle."""

from pathlib import Path
import unittest

from tests.test_master128_asset_loader import assemble_launch, V3_TEXT_LOADER
from tests.test_master128_interpreter import run_interpreter
from tools.master128_native_smoke import build_smoke_ddb


ROOT = Path(__file__).resolve().parents[1]
FONT = (ROOT / "attached_assets" / "0_AD8x8_1796108909879.CHR").read_bytes()


class V3TextOnlyTests(unittest.TestCase):
    def test_standalone_font_drives_game_text_and_typed_input_for_both_languages(self):
        self.assertEqual(len(FONT), 2048)
        text = b"V3 FONT A" + bytes((14,)) + b"A" + bytes((15,)) + b"A OK."
        data = build_smoke_ddb(text)

        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                result = run_interpreter(
                    data,
                    keys=b"GO\r\x1b",
                    language_profile=profile,
                    v3_text_only=True,
                    capture_screen=True,
                    capture_font=True,
                    native_memory={0x7800: FONT},
                )
                self.assertIn(b"V3 FONT", result[0])
                capture = result[-1]
                self.assertEqual(capture.active_bitmap, FONT)
                rendered = {glyph[0]: glyph[1] for glyph in capture.glyphs}
                self.assertEqual(rendered[ord("G")], FONT[ord("G") * 8:ord("G") * 8 + 8])
                self.assertEqual(rendered[ord("A")], FONT[ord("A") * 8:ord("A") * 8 + 8])
                self.assertEqual(rendered[193], FONT[193 * 8:194 * 8])

    def test_v3_build_omits_vector_backend_and_stubs_picture_display(self):
        source = (
            ROOT / "src/master128/master128_interpreter.s"
        ).read_text()
        v3_handlers = source.split(
            "; No picture directory is present in this baseline.", 1
        )[1].split(
            ".else", 1
        )[0]
        self.assertIn("condact_picture:\n    jmp next_process_entry", v3_handlers)
        self.assertIn("condact_display:\n    jmp execute_condacts", v3_handlers)
        labels = (
            ROOT / "generated-artifacts" /
            "master128_interpreter_v3text_english.lbl"
        ).read_text()
        for vector_only in ("graphics_read_byte", "display_graphics_picture",
                            "plot_graphics_pixel", "graphics_fill_spans"):
            self.assertNotIn(vector_only, labels)

    def test_v3_loader_launches_game_with_font_and_ddb_only_map(self):
        message = b"V3 LOADER OK."
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                result = run_interpreter(
                    build_smoke_ddb(message),
                    keys=b"GO\r\x1b",
                    language_profile=profile,
                    v3_text_only=True,
                    launch_image=assemble_launch(V3_TEXT_LOADER),
                    native_memory={0x7800: FONT},
                    capture_font=True,
                )
                self.assertIn(b"V3 LOADER OK.", result[0])
                self.assertIn(b"> GO", result[0])
                self.assertEqual(result[-1].active_bitmap, FONT)


if __name__ == "__main__":
    unittest.main()
