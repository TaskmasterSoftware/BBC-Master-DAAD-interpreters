"""Execute original raster loaders with synthetic assets and stubbed hardware."""

import unittest

from tests.test_daad_v3_originals import (
    C64_ORIGINALS, Z80_ORIGINALS, pinned_image,
)
from tests.v3_raster_probe import (
    C64RasterProbe, CpcRasterProbe, cpc_partial_fixture,
    rle_fixture, run_z80, spectrum_picture,
)


class OriginalV3RasterTests(unittest.TestCase):
    def test_spectrum_directory_loads_and_restores_banked_compressed_data(self):
        pixels = bytes((n * 13 + 5) & 255 for n in range(6912))
        for config in Z80_ORIGINALS[:2]:
            with self.subTest(image=config[0]):
                cpu, banks, switches, payload, old = spectrum_picture(
                    config, 7, pixels=pixels,
                )
                self.assertEqual(cpu.f & 1, 0)
                self.assertEqual(switches, [2, 1, 2, 0])
                self.assertEqual(bytes(banks[1][0x200:0x1D00]), pixels)
                self.assertEqual(bytes(banks[2][:len(payload)]), payload)
                self.assertEqual(bytes(cpu.memory[0x8400:0x8400 + len(old)]), old)
                self.assertEqual(bytes(cpu.memory[0x63D4:0x63D9]),
                                 b"\x20\x18\x2a\x00\xff")

    def test_spectrum_missing_and_255_pictures_do_not_page_or_decompress(self):
        for config in Z80_ORIGINALS[:2]:
            for number in (0, 6, 8, 255):
                with self.subTest(image=config[0], number=number):
                    cpu, _, switches, _, _ = spectrum_picture(config, number)
                    self.assertEqual(cpu.f & 1, 1)
                    self.assertEqual(switches, [])

    def test_spectrum_float_clipping_and_fixed_picture_position(self):
        pixels = bytearray(6912)
        for scan in range(8):
            pixels[scan * 256:scan * 256 + 2] = bytes((160 + scan, 176 + scan))
        pixels[6144:6146] = b"\x47\x12"
        for config in Z80_ORIGINALS[:2]:
            for fixed in (False, True):
                with self.subTest(image=config[0], fixed=fixed):
                    # Fixed coordinates use 6-pixel text columns / 8-pixel rows
                    # in the runtime record; float Y is marked out of range.
                    header = b"\x02\x01\x03\x04\x02" if fixed else b"\x02\x01\x00\x00\xff"
                    cpu, _, _, _, _ = spectrum_picture(
                        config, 7, header=header, pixels=bytes(pixels),
                    )
                    table = config[3]
                    handler = int.from_bytes(
                        cpu.memory[table + 248:table + 250], "little"
                    )
                    code = bytes(cpu.memory[handler:handler + 20])
                    load = code.index(0x21)
                    flags = int.from_bytes(code[load + 1:load + 3], "little")
                    memory = cpu.memory
                    memory[flags + 29] = 0
                    memory[flags - 17:flags - 12] = b"\x01\x01\x00\x01\x00"
                    memory[flags - 4] = 0
                    memory[0x4000:0x5B00] = bytes([238]) * 6912

                    def screen_row(machine):
                        row = machine.a
                        machine.hl = 0x4000 + ((row & 24) << 8) + ((row & 7) << 5)

                    run_z80(cpu, 0x6153, {0x0E9E: screen_row}, ix=flags)
                    start = 0x4043 if fixed else 0x4020
                    for scan in range(8):
                        position = start + scan * 256
                        self.assertEqual(memory[position], 160 + scan)
                        self.assertEqual(memory[position + 1], 176 + scan if fixed else 238)
                    attribute = 0x5843 if fixed else 0x5820
                    self.assertEqual(memory[attribute], 0x47)
                    self.assertEqual(memory[attribute + 1], 0x12 if fixed else 238)

    def test_cpc_picture_names_and_existence_condition(self):
        for config in Z80_ORIGINALS[2:]:
            for number in (0, 7, 42, 123, 254):
                for exists in (True, False):
                    with self.subTest(image=config[0], number=number, exists=exists):
                        probe = CpcRasterProbe(config, exists=exists)
                        probe.run(0x095E, a=number)
                        self.assertEqual(probe.opens, [f"{number:03}.CPC".encode()])
                        self.assertEqual(probe.cpu.f & 1, int(exists))

    def test_cpc_fullscreen_direct_load_and_embedded_palette(self):
        body = bytes([0xA5]) * 0x3FF0 + bytes(range(16))
        for config in Z80_ORIGINALS[2:]:
            with self.subTest(image=config[0]):
                probe = CpcRasterProbe(config, body, full=True)
                # Cache address is the operand of LD (nn),A at 0967.
                memory = probe.cpu.memory
                cache = int.from_bytes(memory[0x0968:0x096A], "little")
                memory[cache] = 7
                memory[0x0D33] = 1
                probe.run(0x0990)
                self.assertEqual(probe.direct, [0xC000])
                self.assertEqual(bytes(memory[0xC000:0x10000]), body)
                self.assertEqual(probe.palettes[-16:],
                                 [(n, n, n) for n in range(16)])

    def test_cpc_partial_pictures_copy_eight_screen_memory_lanes(self):
        for config in Z80_ORIGINALS[2:]:
            for lines in (8, 96):
                with self.subTest(image=config[0], lines=lines):
                    body, chunks, palette = cpc_partial_fixture(lines)
                    probe = CpcRasterProbe(config, body)
                    memory = probe.cpu.memory
                    cache = int.from_bytes(memory[0x0968:0x096A], "little")
                    memory[cache], memory[0x0D33] = 7, 1
                    probe.run(0x0990)
                    self.assertEqual(probe.direct, [])
                    for n, chunk in enumerate(chunks):
                        start = 0xC000 + n * 2048
                        self.assertEqual(bytes(memory[start:start + len(chunk)]), chunk)
                    self.assertEqual(probe.palettes[-16:],
                                     [(n, n, n) for n in palette])

    def test_cpc_split_picture_hides_palette_then_restores_picture_colors(self):
        for config in Z80_ORIGINALS[2:]:
            with self.subTest(image=config[0]):
                body, _, _ = cpc_partial_fixture(96)
                probe = CpcRasterProbe(config, body)
                memory = probe.cpu.memory
                cache = int.from_bytes(memory[0x0968:0x096A], "little")
                memory[cache], memory[0x0D33] = 7, 0
                probe.run(0x0990)
                self.assertEqual(probe.palettes[:16],
                                 [(n, 0, 0) for n in range(16)])
                self.assertEqual(probe.palettes[-16:],
                                 [(n, n, n) for n in range(16)])

    def test_cpc_gfx_15_selects_top_mode_and_ignores_other_functions(self):
        for config in Z80_ORIGINALS[2:]:
            for value, function, mode in (
                (0, 15, 1), (1, 15, 0), (2, 15, 2),
                (3, 15, 1), (255, 15, 1), (1, 14, 1),
            ):
                with self.subTest(image=config[0], value=value, function=function):
                    probe = CpcRasterProbe(config)
                    probe.cpu.memory[0x4000:0x4002] = bytes((value, function))
                    probe.cpu.memory[0x0D33] = 1
                    probe.run(0x0978, a=value, bc=0x4000)
                    self.assertEqual(probe.cpu.memory[0x0D33], mode)

    def test_c64_picture_names_and_magic_validation(self):
        for config in C64_ORIGINALS:
            for number in (0, 7, 42, 123, 254):
                for data, carry in ((b"64", 0), (b"65", 1), (b"", 1)):
                    with self.subTest(image=config[0], number=number, data=data):
                        probe = C64RasterProbe(config, data)
                        probe.run(0x0946, a=number)
                        self.assertEqual(probe.opens, [f"{number:03}64".encode()])
                        self.assertEqual(probe.cpu.p & 1, carry)

    def test_c64_hires_and_multicolor_decode_separate_rle_planes(self):
        for config in C64_ORIGINALS:
            for multicolor in (False, True):
                with self.subTest(image=config[0], multicolor=multicolor):
                    bitmap, screen, color = bytes([0x55]) * 320, bytes([0x21]) * 40, bytes([3]) * 40
                    header = b"64" + (b"\0\1" if multicolor else b"\1")
                    data = header + rle_fixture(bitmap) + rle_fixture(screen)
                    if multicolor:
                        data += rle_fixture(color) + b"\x06"
                    probe = C64RasterProbe(config, data)
                    memory = probe.cpu.memory
                    memory[0x02FF] = 7
                    probe.run(0x0979)
                    self.assertEqual(bytes(memory[0xE000:0xE140]), bitmap)
                    self.assertEqual(bytes(memory[0xCC00:0xCC28]), screen)
                    if multicolor:
                        self.assertEqual(bytes(memory[0xD800:0xD828]), color)
                        self.assertEqual(memory[0xD021], 6)
                    self.assertEqual(probe.position, len(data))

    def test_c64_rle_literals_escaped_markers_counts_and_page_crossing(self):
        data = bytes((254, 17, 254, 3, 34, 51, 254, 1, 254,
                      254, 255, 68, 254, 0))
        expected = bytes((17, 34, 34, 34, 51, 254)) + bytes([68]) * 255
        for config in C64_ORIGINALS:
            with self.subTest(image=config[0]):
                probe = C64RasterProbe(config, data)
                memory = probe.cpu.memory
                memory[2:4] = [0xF8, 0x40]
                memory[0x40F8:0x40F8 + len(expected) + 1] = [170] * (len(expected) + 1)
                probe.run(0x0B3A)
                self.assertEqual(bytes(memory[0x40F8:0x40F8 + len(expected)]), expected)
                self.assertEqual(memory[0x40F8 + len(expected)], 170)
                self.assertEqual(probe.position, len(data))

    def test_c64_split_control_and_disk_blanking(self):
        for config in C64_ORIGINALS:
            for value, service, enabled in (
                (0, 15, False), (1, 15, True), (2, 15, True),
                (255, 15, True), (1, 14, False),
            ):
                with self.subTest(image=config[0], value=value, service=service):
                    probe = C64RasterProbe(config, b"64")
                    memory = probe.cpu.memory
                    memory[0xFD:0xFF] = [0, 0x40]
                    memory[0x4000:0x4002] = [value, service]
                    probe.run(0x0AD9, a=value)
                    self.assertEqual(bool(memory[0x02AA] & 0x40), enabled)
                    if enabled:
                        memory[0xD011] = 0x10
                        probe.run(0x0946, a=7)
                        # PICTURE only opens/checks. DISPLAY blanks before reads.
                        probe.data = b"64\1" + rle_fixture(bytes(320)) + rle_fixture(bytes(40))
                        memory[0x02FF] = 7
                        probe.screen_states.clear()
                        probe.run(0x0979)
                        self.assertTrue(probe.screen_states)
                        self.assertTrue(all(not state & 0x10 for state in probe.screen_states))
                        self.assertTrue(memory[0xD011] & 0x10)


if __name__ == "__main__":
    unittest.main()
