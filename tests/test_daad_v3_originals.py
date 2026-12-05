"""Narrow CPU probes of supplied V3 originals; never the BBC V2+ runtime.

These start at independently mapped INDIR handlers, with the operand and flag
pointers normally prepared by each original dispatcher. They prove the patch
and cursor convention, not startup, graphics, disk I/O or a complete game run.
"""

from hashlib import sha256
from pathlib import Path
import unittest

from py65.devices.mpu6502 import MPU
from z80 import Z80Machine


ASSETS = Path(__file__).resolve().parents[1] / "attached_assets"
# Filename, digest, load base, opcode-table address, action continuation.
Z80_ORIGINALS = (
    ("DS128KE3_1796410369504.BIN",
     "6e3332b28fb10f6b9ff9e94ff96de4b1942440980fbe235c73b5dfa21a12c043",
     0x6000, 0x6B2B, 0x67B0),
    ("DS128KS3_1796410369503.BIN",
     "ae49d93624b1c77e85688c85a2e1431731a8283c62d6ea5a7e273559000e864c",
     0x6000, 0x6B2F, 0x67B0),
    ("DCPCIEF3_1796410332067.BIN",
     "f806104bc616fdfdaea67c4fd10c6ba26982b94df24b0027707dc1c5328d3053",
     0x0840, 0x1419, 0x109B),
    ("DCPCISF3_1796410332067.BIN",
     "cfb36a64602737bc4755f37057d1c552d7ae5afce6f9fdc4585617f7db44b195",
     0x0840, 0x141D, 0x109B),
)
C64_ORIGINALS = (
    ("dc64ief3_1796410310252.prg",
     "01d68243ef014f2d166fc0b5a433626a5dd2ab11f79bab21b25a4cc6b727a778",
     0x17AD),
    ("dc64isf3_1796410310251.prg",
     "26c0990ab5fb215b6ab5b8bf78a27ddfd04ad64f74a1daf8cf6f81271a425c1b",
     0x17B5),
)
MSX_ORIGINALS = (
    ("msx2daad_3.0.1_EN_SC8_1796411040850.com",
     "f66b612ef771500f2eba5125d69f170f29b422f9b66d80402ad48c708241034b",
     b"MSX2DAAD v3.0.1#EN#8_6"),
    ("msx2daad_3.0.1_ES_SC8_1796411040849.com",
     "5c5bf1c6e68b22fcc7f598dd19c90e33b23ac7c591a8f769eb59389c63c19c79",
     b"MSX2DAAD v3.0.1#ES#8_6"),
)


def pinned_image(filename, digest):
    image = (ASSETS / filename).read_bytes()
    if sha256(image).hexdigest() != digest:
        raise AssertionError(f"Unrecognized reference image: {filename}")
    return image


class OriginalV3IndirTests(unittest.TestCase):
    def test_z80_indir_patches_second_operand_and_preserves_cursor(self):
        for filename, digest, base, table, continuation in Z80_ORIGINALS:
            with self.subTest(image=filename):
                image = pinned_image(filename, digest)
                # Verify that the real dispatcher refers to this exact table.
                self.assertIn(b"\xcb\x27\x5f\x03\x0a\x21"
                              + table.to_bytes(2, "little"), image)
                cpu = Z80Machine()
                cpu.set_memory_block(base, image)
                memory = cpu.memory
                handler = int.from_bytes(
                    memory[table + 122 * 2:table + 122 * 2 + 2], "little"
                )
                # LD A,(HL); PUSH BC; INC BC three times; LD (BC),A; POP BC.
                self.assertEqual(bytes(memory[handler:handler + 8]),
                                 b"\x7e\xc5\x03\x03\x03\x02\xc1\xc3")
                cpu.set_breakpoint(continuation)
                memory[0xDFFF:0xE005] = bytes((122, 70, 51, 90, 0, 255))
                for value in (29, 61, 255):
                    cpu.pc, cpu.bc, cpu.hl, cpu.sp = handler, 0xE000, 0xF100, 0xF400
                    memory[0xF100] = value
                    cpu.ticks_to_stop = 1000
                    cpu.run()
                    self.assertEqual(cpu.pc, continuation)
                    self.assertEqual(cpu.bc, 0xE000)
                    self.assertEqual(cpu.sp, 0xF400)
                    self.assertEqual(bytes(memory[0xDFFF:0xE005]),
                                     bytes((122, 70, 51, 90, value, 255)))

    def test_c64_indir_patches_second_operand_and_preserves_cursor(self):
        for filename, digest, table in C64_ORIGINALS:
            with self.subTest(image=filename):
                image = pinned_image(filename, digest)
                base = int.from_bytes(image[:2], "little")
                self.assertEqual(base, 0x0801)
                cpu = MPU()
                memory = cpu.memory
                memory[base:base + len(image) - 2] = image[2:]
                # C64's RTS-based dispatch table stores handler minus one.
                self.assertIn(b"\xb9" + table.to_bytes(2, "little"), image)
                handler = 1 + int.from_bytes(
                    bytes(memory[table + 244:table + 246]), "little"
                )
                self.assertEqual(bytes(memory[handler:handler + 2]), b"\xaa\xbd")
                flags = int.from_bytes(bytes(memory[handler + 2:handler + 4]),
                                       "little")
                memory[0xFD:0xFF] = (0xE000).to_bytes(2, "little")
                memory[0xDFFF:0xE005] = (122, 70, 51, 90, 0, 255)
                for value in (29, 61, 255):
                    memory[flags + 70] = value
                    cpu.pc, cpu.a = handler, 70
                    stack = cpu.sp
                    for _ in range(20):
                        if cpu.pc == 0x129C:
                            break
                        cpu.step()
                    self.assertEqual(cpu.pc, 0x129C)
                    self.assertEqual(cpu.sp, stack)
                    self.assertEqual(memory[0xFD:0xFF], [0, 0xE0])
                    self.assertEqual(memory[0xDFFF:0xE005],
                                     [122, 70, 51, 90, value, 255])

    def test_msx_images_identify_their_version_and_language(self):
        for filename, digest, banner in MSX_ORIGINALS:
            with self.subTest(image=filename):
                self.assertIn(banner, pinned_image(filename, digest))


if __name__ == "__main__":
    unittest.main()
