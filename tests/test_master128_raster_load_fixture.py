"""Tests of the emulator capture verifier, not claims of machine execution."""

import base64
import copy
import json
from pathlib import Path
import struct
import tempfile
import unittest

from tools.master128_raster_load_fixture import build_fixture, verify_capture


class RasterLoadCaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temp = tempfile.TemporaryDirectory()
        cls.directory = Path(cls.temp.name)
        runner = cls.directory / "runner"
        runner.write_bytes(b"\x60")
        cls.manifest = build_fixture(cls.directory, runner)
        # Literal expected loader output, independent of the Python allocator.
        cls.records = [(0, 4, 0, 16384), (16384, 5, 0, 3616),
                       (20000, 5, 3616, 12768), (32768, 6, 0, 8516)]
        mapping = bytearray(61)
        mapping[0] = 4
        struct.pack_into("<H", mapping, 1, 20000)
        banks = {i: bytearray([0xA5]) * 16384 for i in range(4, 8)}
        payload = ((cls.directory / "CHECKDB").read_bytes()
                   + (cls.directory / "CHECKGR").read_bytes())
        for i, (start, bank, offset, length) in enumerate(cls.records):
            struct.pack_into("<HBHH", mapping, 3 + i * 7, start, bank, offset, length)
            banks[bank][offset:offset + length] = payload[start:start + length]
        struct.pack_into("<H", mapping, 31, len(payload) - 20000)
        cls.capture = {
            "loader_sha256": cls.manifest["loader_sha256"],
            "map_hex": mapping.hex(),
            "banks_base64": {str(i): base64.b64encode(b).decode() for i, b in banks.items()},
            "font_sha256": cls.manifest["files"]["FONT"]["sha256"],
            "runner_sha256": cls.manifest["files"]["DAADRUN"]["sha256"],
            "emulator": {"name": "unit test; not machine evidence"},
            "transcript": "unit test",
        }

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temp.cleanup()

    def test_report_matches_literal_loader_records_and_bank_bytes(self) -> None:
        result = verify_capture(self.directory, self.capture)
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["extents"], [list(r) for r in self.records])
        self.assertEqual(result["bytes_compared"], 65536)
        image = (self.directory / "bundle.ssd").read_bytes()
        self.assertEqual(len(image), 800 * 256)
        self.assertEqual(image[0x105], 32)
        for index, name in enumerate(("CHECKDB", "CHECKGR", "FONT", "DAADRUN"), 1):
            entry = 0x100 + index * 8
            sector = image[entry + 7] | (image[entry + 6] & 3) << 8
            length = int.from_bytes(image[entry + 4:entry + 6], "little")
            self.assertEqual(image[sector * 256:sector * 256 + length],
                             (self.directory / name).read_bytes())

    def test_verifier_rejects_wrong_map_count_size_bank_and_offset(self) -> None:
        for offset in (0, 1, 5, 6, 8, 31):
            with self.subTest(offset=offset):
                capture = copy.deepcopy(self.capture)
                mapping = bytearray.fromhex(capture["map_hex"])
                mapping[offset] ^= 1
                capture["map_hex"] = mapping.hex()
                with self.assertRaises(ValueError):
                    verify_capture(self.directory, capture)

    def test_verifier_rejects_corrupt_payload_or_unused_bank_writes(self) -> None:
        for bank, offset in ((4, 0), (5, 3616), (6, 8515), (6, 8516), (7, 0)):
            with self.subTest(bank=bank, offset=offset):
                capture = copy.deepcopy(self.capture)
                data = bytearray(base64.b64decode(capture["banks_base64"][str(bank)]))
                data[offset] ^= 1
                capture["banks_base64"][str(bank)] = base64.b64encode(data).decode()
                with self.assertRaisesRegex(ValueError, "bank .* bytes differ"):
                    verify_capture(self.directory, capture)

    def test_verifier_rejects_wrong_loader_font_runner_or_missing_map(self) -> None:
        for key in ("loader_sha256", "font_sha256", "runner_sha256", "map_hex"):
            with self.subTest(key=key):
                capture = copy.deepcopy(self.capture)
                capture[key] = ""
                with self.assertRaises(ValueError):
                    verify_capture(self.directory, capture)


if __name__ == "__main__":
    unittest.main()
