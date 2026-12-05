"""Exercise the exact hardware diagnostic and its archive contents."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from tests.test_master128_interpreter import PROFILE_IMAGE_PATHS, run_interpreter
from tools.bdg import validate_bytes
from tools.daad_ddb import BankedFileReader, parse_ddb_header
from tools.master128_graphics_time_test import (
    PROFILES, build_database, build_graphics, package,
)


class GraphicsTimePackageTests(unittest.TestCase):
    def test_complete_hardware_route_in_both_profiles(self):
        graphics = build_graphics()
        validate_bytes(graphics)
        for profile in PROFILES:
            with self.subTest(profile=profile):
                data = build_database(profile)
                header = parse_ddb_header(BankedFileReader.from_bytes(data))
                self.assertEqual(header.process_count, 3)
                result = run_interpreter(
                    data, graphics=graphics, language_profile=profile,
                    keys=b" " * 7, key_poll_delays=(0, 0, 0, 0, 0, 30, 0),
                    clock_step=100, capture_flags=True, capture_inputs=True,
                    capture_screen=True, capture_font=True,
                )
                output, _, _, _, flags, screen, inputs, font = result
                for error in (b"BAD DDB", b"UNSUPPORTED", b"GAME ERROR"):
                    self.assertNotIn(error, output)
                self.assertEqual((flags[90], flags[91]), (0, 0))
                self.assertEqual([i.flags[100] for i in inputs], [1, 2, 3, 4, 5, 8, 9])
                self.assertEqual([i.flags[49] for i in inputs][-2:], [135, 128])
                self.assertEqual(output.count(b"[More]"), 2)
                self.assertIn(b"130", output)
                self.assertIn(b"132", output)
                self.assertIn(b"9 FINISHED", output)
                self.assertEqual(screen.bounds, (0, 14, 39, 31))
                self.assertTrue(font.restored)

    def test_archive_uses_current_binaries_and_paired_dfs_names(self):
        with TemporaryDirectory() as temp:
            target = package(Path(temp) / "diagnostic.zip")
            with ZipFile(target) as archive:
                self.assertIsNone(archive.testzip())
                self.assertIn(b"game name GTIME", archive.read("README.txt"))
                for profile in PROFILES:
                    self.assertEqual(
                        archive.read(f"{profile}/DAADRUN"),
                        PROFILE_IMAGE_PATHS[profile].read_bytes())
                    self.assertEqual(archive.read(f"{profile}/GTIMEDB"),
                                     build_database(profile))
                    self.assertEqual(archive.read(f"{profile}/GTIMEGR"),
                                     build_graphics())
                    self.assertEqual(
                        archive.read(f"{profile}/DAADRUN.inf"),
                        b"$.DAADRUN 00000E00 00000E00\n")
                    self.assertIn("LOADER.bas", "\n".join(archive.namelist()))


if __name__ == "__main__":
    unittest.main()
