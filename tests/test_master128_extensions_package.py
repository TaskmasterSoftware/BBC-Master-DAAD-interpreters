"""CPU-verify the English/Spanish native-extension hardware handoff."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from tests.test_master128_extensions import ExtensionTests
from tests.test_master128_interpreter import PROFILE_IMAGE_PATHS, run_interpreter
from tools.bdg import validate_bytes
from tools.master128_extensions_test import (
    FONT_PATH, PROFILES, README, build_default_database, build_graphics,
    build_override_database, package,
)


class Master128ExtensionsPackageTests(unittest.TestCase):
    def test_archive_contains_current_profiles_paired_assets_and_dfs_metadata(self):
        with TemporaryDirectory() as directory:
            target = package(Path(directory) / "native-extensions.zip")
            with ZipFile(target) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(archive.read("README.txt"), README.encode("ascii"))
                for profile in PROFILES:
                    with self.subTest(profile=profile):
                        self.assertEqual(
                            archive.read(f"{profile}/DAADRUN"),
                            PROFILE_IMAGE_PATHS[profile].read_bytes(),
                        )
                        self.assertEqual(
                            archive.read(f"{profile}/EXTDB"),
                            build_default_database(profile),
                        )
                        self.assertEqual(
                            archive.read(f"{profile}/HOOKDB"),
                            build_override_database(profile),
                        )
                        graphics = archive.read(f"{profile}/EXTGR")
                        self.assertEqual(graphics, build_graphics())
                        self.assertEqual(archive.read(f"{profile}/HOOKGR"), graphics)
                        self.assertEqual(validate_bytes(graphics).fonts[0].bitmap,
                                         FONT_PATH.read_bytes())
                        for name in ("DAADRUN", "EXTDB", "EXTGR", "HOOKDB", "HOOKGR"):
                            address = "00000E00" if name == "DAADRUN" else "00000000"
                            self.assertEqual(
                                archive.read(f"{profile}/{name}.inf"),
                                f"$.{name} {address} {address}\n".encode("ascii"),
                            )
                        self.assertIn(f"{profile}/LOADER.bas", archive.namelist())

    def test_packaged_databases_run_hooks_and_post_callback_waits_on_cpu(self):
        with TemporaryDirectory() as directory:
            target = package(Path(directory) / "native-extensions.zip")
            with ZipFile(target) as archive:
                for profile in PROFILES:
                    for key_sequence, timeout_expected in ((b"  ", False), (b" ", True)):
                        with self.subTest(profile=profile, timeout=timeout_expected):
                            calls = []
                            result = run_interpreter(
                                archive.read(f"{profile}/EXTDB"),
                                graphics=archive.read(f"{profile}/EXTGR"),
                                language_profile=profile,
                                keys=key_sequence,
                                clock_step=100,
                                capture_flags=True,
                                capture_clock_reads=True,
                                native_sound_blocks=calls,
                                native_memory={0xFFE7: b"\x60"},
                            )
                            output, _, _, _, flags, clock_reads = result
                            self.assertEqual(calls, [(8, bytes((
                                1, 1, 0, 0, 0, 1, 1, 1, 126, 0, 0, 255, 126, 90,
                            ))), (7, bytes((0x12, 0, 1, 0, 53, 0, 10, 0)))])
                            self.assertEqual(flags[200:205], bytes((17, 0xFE, 0xFC, 0xFE, 0xFC)))
                            self.assertIn(b"PASS: EXTERN received", output)
                            self.assertIn(b"PASS: EXTERN read both", output)
                            self.assertIn(b"BANKED CALL inline bytes", output)
                            self.assertIn(b"Keyboard/clock OK", output)
                            self.assertGreater(clock_reads, 0)
                            self.assertNotIn(b"BAD DDB", output)
                            self.assertNotIn(b"UNSUPPORTED", output)
                            self.assertNotIn(b"FAIL:", output)

                    calls = []
                    result = run_interpreter(
                        archive.read(f"{profile}/HOOKDB"),
                        graphics=archive.read(f"{profile}/HOOKGR"),
                        language_profile=profile,
                        keys=b"  ",
                        clock_step=100,
                        capture_flags=True,
                        native_sound_blocks=calls,
                        native_memory={0xFFE7: b"\x60"},
                    )
                    self.assertEqual(calls, [])
                    self.assertEqual(result[-1][210:213], bytes((100, 7, 2)))
                    self.assertIn(b"PASS: the overriding SFX hook", result[0])
                    self.assertIn(b"Keyboard/clock OK", result[0])
                    self.assertNotIn(b"BAD DDB", result[0])

    def test_existing_machine_code_fixtures_remain_the_reference(self):
        # Reuse the focused, real-interpreter execution fixtures alongside the
        # packaged-flow checks; these cover bank switching, inline EOF and MOS
        # sound block boundaries more exhaustively than the hardware database.
        fixtures = ExtensionTests()
        fixtures.test_inline_data_consumption_and_helpers()
        fixtures.test_call_logical_ddb_and_resident_addresses()
        fixtures.test_default_sfx_sound_and_envelope_flags_blocks()
        fixtures.test_default_sfx_rejects_unknown_services_and_overrunning_blocks()


if __name__ == "__main__":
    unittest.main()
