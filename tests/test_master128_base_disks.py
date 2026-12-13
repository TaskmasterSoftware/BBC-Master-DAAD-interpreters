"""The generated Master base disks carry a working DFS !BOOT startup."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from tools.build_master128_base_disks import (
    BOOT_FILE, LOADER_PROFILES, PROFILES, SECTORS, build_templates,
)


SECTOR_SIZE = 256


def catalogue_files(image: bytes) -> dict[str, bytes]:
    count = image[0x105] // 8
    files = {}
    for index in range(count):
        entry = 8 + index * 8
        name = image[entry:entry + 7].decode("ascii").rstrip()
        info = SECTOR_SIZE + entry
        length = int.from_bytes(image[info + 4:info + 6], "little")
        high = image[info + 6]
        length |= ((high >> 4) & 3) << 16
        sector = image[info + 7] | ((high & 3) << 8)
        start = sector * SECTOR_SIZE
        files[name] = image[start:start + length]
    return files


class Master128BaseDiskTests(unittest.TestCase):
    def test_builds_two_80_track_exec_boot_disks(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            targets = build_templates(Path(temporary))
            self.assertEqual([path.name for path in targets],
                             ["BBC-Master-V2PLUS.ssd", "BBC-Master-V3.ssd"])
            for profile, target in zip(PROFILES, targets):
                image = target.read_bytes()
                self.assertEqual(len(image), SECTORS * SECTOR_SIZE)
                self.assertEqual(((image[0x106] >> 4) & 3), 3)
                self.assertEqual(((image[0x106] & 3) << 8) | image[0x107], SECTORS)
                files = catalogue_files(image)
                self.assertEqual(set(files), {"!BOOT", "LOADER"})
                self.assertEqual(files["!BOOT"], BOOT_FILE)
                self.assertIn(b"PAGE=&0E00", files["!BOOT"])
                self.assertIn(b'CHAIN "LOADER"', files["!BOOT"])
                self.assertTrue(files["LOADER"].startswith(b"\r"))
                self.assertTrue(files["LOADER"].endswith(b"\r\xff"))

            v3_files = catalogue_files(targets[1].read_bytes())
            self.assertIn(b"FN", v3_files["LOADER"])
            self.assertIn(b"discoverGames", v3_files["LOADER"])
            self.assertEqual(
                v3_files["LOADER"],
                (Path(temporary) / "loaders/v3raster/LOADER").read_bytes(),
            )
            for profile in LOADER_PROFILES:
                sidecar = Path(temporary) / "loaders" / profile / "LOADER"
                tokenized = sidecar.read_bytes()
                self.assertTrue(tokenized.startswith(b"\r"))
                self.assertTrue(tokenized.endswith(b"\r\xff"))

    def test_readme_explains_raster_loader_replacement_and_profile_assets(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            build_templates(Path(temporary))
            readme = (Path(temporary) / "README.txt").read_text()
            self.assertIn("Hold SHIFT and press BREAK", readme)
            self.assertIn("loaders/v3raster/LOADER", readme)
            self.assertIn("matching <stem>DB and <stem>GR", readme)
            self.assertIn("2048-byte FONT", readme)
            self.assertIn('CHAIN "LOADER"', readme)
            self.assertIn("V3 image contains the V3 raster loader", readme)
            self.assertIn("loaders/v3text/LOADER", readme)


if __name__ == "__main__":
    unittest.main()
