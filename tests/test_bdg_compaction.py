"""Lossless compaction, original T1 art, and Master loader capacity checks."""

import contextlib
from dataclasses import replace
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from tools import bdg
from tools.bdg_render import render_picture
from tools.cpc_to_bdg import convert, read_cpc
from tools.package_maroland_font_check import game_graphics, package

ROOT = Path(__file__).resolve().parents[1]
FONT = ROOT / "attached_assets/0_AD8x8_1796108909879.CHR"
DDB = ROOT / "attached_assets/maroland1_1796229359877"
T1 = ROOT / "attached_assets/T1G_1796293897843.BIN"


def expanded(bundle, entry_id):
    """Compare commands and effective glyph source, ignoring helper CALLs."""
    entries = {e.entry_id: e for e in bundle.entries}

    def visit(entry_id):
        entry = entries[entry_id]
        font = (bundle.default_text_font_id
                if entry.font_id == bdg.INHERIT_FONT else entry.font_id)
        for command in bdg._decode_stream(entry_id, entry.stream):
            if command.opcode == 11:
                assert command.args[1:] == (0, 0)
                yield from visit(command.args[0])
            else:
                yield command.opcode, command.args, font
    return tuple(visit(entry_id))


class BdgCompactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = convert(read_cpc(T1.read_bytes()), FONT.read_bytes())
        cls.compacted = bdg.compact_bundle(cls.original)

    def test_combined_capacity_boundaries_and_each_bank_boundary(self):
        for banks in range(1, 5):
            capacity = min(65535, banks * 16384)
            for difference in (-1, 0, 1):
                report = bdg.size_report(
                    5000, capacity + difference - 5000, available_banks=banks,
                )
                self.assertEqual(report.capacity, capacity)
                if difference > 0:
                    with self.assertRaisesRegex(bdg.BdgError, "over 1 bytes"):
                        report.require_fit()
                else:
                    report.require_fit()
        for value in (0, 5, -1):
            with self.assertRaises(bdg.BdgError):
                bdg.size_report(5000, available_banks=value)
        for value in (-1, 65536):
            with self.assertRaises(bdg.BdgError):
                bdg.size_report(5000, value)
        self.assertEqual(bdg.size_report(16384).required_banks, 1)
        self.assertEqual(bdg.size_report(16385).required_banks, 2)
        self.assertEqual(bdg.size_report(65535).required_banks, 4)

    def test_bdg_file_limit_is_not_relaxed(self):
        overhead = bdg.HEADER.size + bdg.ENTRY.size + bdg.FONT.size + 2048
        stream = bdg.encode_set_ink(1) * ((65535 - overhead - 1) // 2) + b"\0"
        data = bdg.build_bundle((bdg.Entry(0, 0, stream),), (bdg.Font(0, 8, bytes(2048)),), 0)
        self.assertEqual(len(data), 65535)
        with self.assertRaisesRegex(bdg.BdgError, "exceeds"):
            bdg.validate_bytes(data + b"\0")
        with self.assertRaisesRegex(bdg.BdgError, "exceeds"):
            bdg.build_bundle((bdg.Entry(0, 0, stream + b"\0"),), (bdg.Font(0, 8, bytes(2048)),), 0)

    def test_all_t1_commands_fonts_metadata_and_pixels_are_preserved(self):
        before = bdg.validate_bytes(self.original)
        after = bdg.validate_bytes(self.compacted)
        self.assertEqual(after.fonts, before.fonts)
        self.assertNotEqual(after.fonts[0].bitmap, after.fonts[1].bitmap)
        self.assertEqual(after.default_text_font_id, before.default_text_font_id)
        pictures = [e for e in after.entries if e.kind == 0]
        self.assertEqual(len(pictures), 20)
        for old, new in zip(before.entries, pictures):
            with self.subTest(picture=old.entry_id):
                self.assertEqual(replace(new, stream=old.stream), old)
                self.assertEqual(expanded(after, new.entry_id), expanded(before, old.entry_id))
                self.assertEqual(render_picture(after, new.entry_id), render_picture(before, old.entry_id))
        self.assertEqual(len(self.original) + DDB.stat().st_size, 58752)
        self.assertLess(len(self.compacted) + DDB.stat().st_size, 65535)
        self.assertEqual(bdg.compact_bundle(self.original), self.compacted)

    def test_helpers_keep_distinct_picture_fonts_and_existing_transforms(self):
        sequence = (bdg.encode_text(65, 2, 2) + bdg.encode_move_abs(4, 5)
                    + bdg.encode_shade_rel(0, 0, 128) + bdg.encode_set_ink(2))
        fonts = (bdg.Font(0, 8, bytes(2048)), bdg.Font(1, 8, b"\xff" * 2048))
        entries = [bdg.Entry(i, 0, sequence * 8 + b"\0", font_id=i) for i in range(2)]
        # Leave existing transformed calls/subroutines byte-exact.
        entries.append(bdg.Entry(
            2, 0, bdg.encode_move_abs(4, 5)
            + bdg.encode_call_subroutine(200, 3, 2) + b"\0",
        ))
        entries.append(bdg.Entry(
            200, 1, bdg.encode_line_rel(8, 8) + b"\0",
            palette=(0, 0, 0, 0), initial_ink=0, line=0, column=0, height=0, width=0,
        ))
        original = bdg.build_bundle(entries, fonts, 0)
        result = bdg.validate_bytes(bdg.compact_bundle(original))
        self.assertEqual(result.fonts, fonts)
        for i in (0, 1):
            self.assertEqual(expanded(result, i), expanded(bdg.validate_bytes(original), i))
        for entry in entries[2:]:
            self.assertEqual(next(e for e in result.entries if e.entry_id == entry.entry_id), entry)

    def test_uncompactable_data_and_exhausted_ids_are_safe_no_ops(self):
        fonts = (bdg.Font(0, 8, bytes(2048)),)
        simple = bdg.build_bundle((bdg.Entry(0, 0, b"\0"),), fonts, 0)
        self.assertEqual(bdg.compact_bundle(simple), simple)
        repeated = bdg.encode_move_abs(1, 2) * 32 + b"\0"
        full = bdg.build_bundle(tuple(bdg.Entry(i, 0, repeated) for i in range(256)), fonts, 0)
        self.assertEqual(bdg.compact_bundle(full), full)

    def test_extra_calls_must_not_exceed_the_display_command_budget(self):
        sub = bdg.Entry(
            200, 1, bdg.encode_set_ink(1) * 1000 + b"\0",
            palette=(0, 0, 0, 0), initial_ink=0, height=0, width=0,
        )
        picture = bdg.Entry(
            0, 0, bdg.encode_call_subroutine(200) * 65
            + bdg.encode_move_abs(1, 2) * 470 + b"\0",
        )
        data = bdg.build_bundle((picture, sub), (bdg.Font(0, 8, bytes(2048)),), 0)
        self.assertEqual(bdg.compact_bundle(data), data)

    def test_bdg_cli_reports_and_does_not_write_when_it_cannot_fit(self):
        with tempfile.TemporaryDirectory() as directory:
            source, target = Path(directory) / "in.bdg", Path(directory) / "out.bdg"
            source.write_bytes(self.original)
            target.write_bytes(b"keep earlier output")
            for command in ("size", "compact"):
                args = [command, str(source)]
                if command == "compact":
                    args += [str(target), "--force"]
                args += ["--database", str(DDB), "--banks", "3"]
                with contextlib.redirect_stdout(StringIO()), contextlib.redirect_stderr(StringIO()):
                    self.assertEqual(bdg._run_cli(args), 2)
                self.assertEqual(target.read_bytes(), b"keep earlier output")
            with contextlib.redirect_stdout(StringIO()):
                self.assertEqual(bdg._run_cli([
                    "compact", str(source), str(target), "--force", "--database", str(DDB),
                ]), 0)
            self.assertEqual(target.read_bytes(), self.compacted)

    def test_converter_cli_checks_size_before_writing_either_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output, viewer = Path(directory) / "out.bdg", Path(directory) / "view.ddb"
            base = [sys.executable, "-m", "tools.cpc_to_bdg", str(T1), str(output),
                    "--font", str(FONT), "--size-report"]
            failed = subprocess.run(base + ["--database", str(DDB), "--banks", "3"], capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("58752", failed.stdout)
            self.assertFalse(output.exists())
            passed = subprocess.run(base + ["--database", str(DDB), "--compact"], capture_output=True, text=True)
            self.assertEqual(passed.returncode, 0, passed.stderr)
            self.assertEqual(output.read_bytes(), self.compacted)
            output.unlink()
            failed = subprocess.run(base + ["--viewer", str(viewer), "--banks", "1"],
                                    capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse(output.exists())
            self.assertFalse(viewer.exists())
            passed = subprocess.run(base + ["--viewer", str(viewer), "--compact"],
                                    capture_output=True, text=True)
            self.assertEqual(passed.returncode, 0, passed.stderr)
            # Helper IDs must not become slides.
            self.assertEqual(viewer.read_bytes()[5], 20)

    def test_packager_preserves_selected_font_and_rejects_oversize(self):
        self.assertEqual(game_graphics(text_font=FONT.read_bytes(), compact=True), self.compacted)
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "runtime.zip"
            from tests.test_master128_interpreter import build_image
            runtime = build_image("spanish")
            with ZipFile(archive, "w") as supplied:
                supplied.writestr("spanish/DAADRUN", runtime)
            target = Path(directory) / "package.zip"
            with self.assertRaisesRegex(bdg.BdgError, "do not fit"):
                package(archive, target, text_font=FONT, available_banks=3)
            self.assertFalse(target.exists())
            manifest = package(archive, target, text_font=FONT, compact=True)
            self.assertEqual(manifest["combined_asset_bytes"], len(self.compacted) + DDB.stat().st_size)
            self.assertEqual(len(manifest["picture_ids"]), 20)
            self.assertIn("separate selected", manifest["font_policy"])

    def test_compacted_t1_scene_matches_native_pixels_in_both_languages(self):
        from tests.test_master128_interpreter import run_interpreter
        from tools.cpc_to_bdg import build_viewer_ddb
        bundle = bdg.validate_bytes(self.compacted)
        picture = next(e for e in bundle.entries if e.entry_id == 21)
        self.assertTrue(any(c.opcode == 11 for c in bdg._decode_stream(21, picture.stream)))
        # Include only this scene and its helpers to fit the CPU harness extents.
        targets = {c.args[0] for c in bdg._decode_stream(21, picture.stream) if c.opcode == 11}
        graphics = bdg.build_bundle(
            (picture,) + tuple(e for e in bundle.entries if e.entry_id in targets),
            bundle.fonts, bundle.default_text_font_id,
        )
        expected = render_picture(bdg.validate_bytes(self.original), 21).pixels
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                output, _, _, _, pixels, font = run_interpreter(
                    build_viewer_ddb((21,), "Compacted T1"), graphics=graphics,
                    keys=b" ", capture_graphics=True, capture_font=True,
                    language_profile=profile, max_instructions=200_000_000,
                )
                self.assertNotIn(b"BAD DDB", output)
                actual = b"".join(pixels[y * 320:(y + 1) * 320] for y in range(255, -1, -1))
                # Capturing the MOS font also rasterizes the slideshow caption
                # below row 15; compare the complete T1 art window above it.
                self.assertEqual(actual[:120 * 320], expected[:120 * 320])
                self.assertEqual(font.active_bitmap, FONT.read_bytes())
                self.assertTrue(font.restored)


if __name__ == "__main__":
    unittest.main()
