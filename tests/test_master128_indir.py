"""BBC V3 INDIR patches the live DDB's next second argument."""

import unittest

from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb


def empty_raster_pack() -> bytes:
    return b"B3R1" + bytes((1, 0)) + bytes(2) + bytes((16, 0, 16, 0)) + bytes(4)


def indir_fixture(
    *, indirect: bool = False, version: int = 3, value: int = 41
) -> bytes:
    return process_ddb([[
        entry(
        51, 70, value,                # LET 70 value
        51, 71, 70,                   # LET 71 70
        122 | (128 if indirect else 0),
        71 if indirect else 70,       # INDIR [@]71 / INDIR 70
        51, 90, 0,                    # LET 90 0; its second byte is patched
        22,                           # DONE
        )
    ]], version=version)


class IndirTests(unittest.TestCase):
    def test_direct_and_indirect_operands_patch_sideways_ddb_and_execute(self):
        for indirect in (False, True):
            for profile in ("english", "spanish"):
                for raster in (False, True):
                    for value in (0, 41, 255):
                        with self.subTest(indirect=indirect, profile=profile,
                                          raster=raster, value=value):
                            writes = []
                            result = run_interpreter(
                                indir_fixture(indirect=indirect, value=value),
                                graphics=empty_raster_pack() if raster else None,
                                keys=b"GO\r\x1b",
                                capture_flags=True,
                                language_profile=profile,
                                v3_text_only=not raster,
                                v3_raster=raster,
                                sideways_writes=writes,
                            )
                            flags = result[4]
                            self.assertEqual(flags[70:72], bytes((value, 70)))
                            self.assertEqual(flags[90], value)
                            expected_write = (
                                (5, 0x80F2, bytes((value,))) if raster
                                else (7, 0x813B, bytes((value,)))
                            )
                            self.assertEqual(writes, [expected_write])

    def test_patch_at_extent_boundary_targets_the_next_sideways_bank(self):
        writes = []
        run_interpreter(
            indir_fixture(),
            capture_flags=True,
            v3_text_only=True,
            split_at=210,
            sideways_writes=writes,
        )
        self.assertEqual(writes, [(7, 0x8100, b")")])

    def test_indir_remains_unsupported_for_v2_databases(self):
        output, _, _, _ = run_interpreter(
            indir_fixture(version=2),
            keys=b"GO\r\x1b",
            v3_text_only=True,
        )
        self.assertIn(b"UNSUPPORTED CONDACT", output)


if __name__ == "__main__":
    unittest.main()
