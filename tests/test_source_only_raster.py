"""Portable raster checks requiring no game, font, ROM or reference files."""

import unittest

from tools.daad_v3_raster import validate_bytes
from tools.daad_v3_raster_convert import (
    DEFAULT_MODE2_PALETTE, DEFAULT_PALETTE, ULA_RGB,
    _pack_mode2_row, build_raster_pictures,
)


class SourceOnlyRasterTests(unittest.TestCase):
    def test_mixed_mode_pack_round_trip(self):
        packed, _ = build_raster_pictures([
            (1, 4, 2, (ULA_RGB[7],) * 8, DEFAULT_PALETTE, 1),
            (2, 2, 2, (ULA_RGB[1],) * 4, DEFAULT_MODE2_PALETTE, 2),
        ])
        result = validate_bytes(packed)
        for number, mode, width, palette in (
            (1, 1, 4, DEFAULT_PALETTE), (2, 2, 2, DEFAULT_MODE2_PALETTE),
        ):
            picture = result.picture(number)
            self.assertEqual((picture.mode, picture.width, picture.height),
                             (mode, width, 2))
            self.assertEqual(tuple(picture.palette), palette)
            self.assertEqual(len(picture.rows), 2)
            self.assertEqual(tuple(map(len, picture.rows)), (1, 1))

    def test_all_sixteen_mode2_pen_bit_patterns(self):
        self.assertEqual(_pack_mode2_row(tuple(range(16))),
                         bytes.fromhex("01 0d 31 3d c1 cd f1 fd"))


if __name__ == "__main__":
    unittest.main()
