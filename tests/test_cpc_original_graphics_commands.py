"""Observe original CPC TEXT/BLOCK code, replacing firmware services only."""
from hashlib import sha256
from pathlib import Path
import unittest

from z80 import Z80Machine


IMAGE = Path(__file__).resolve().parents[1] / "attached_assets/dcpcie_1796074674330.z80"
IMAGE_HASH = "7447b56073a6e65242214c505496742346a35de0e81777ed91ea44a2f115ee41"


def original_command(command):
    raw = IMAGE.read_bytes()
    if sha256(raw).hexdigest() != IMAGE_HASH:
        raise ValueError("unrecognized original CPC interpreter")
    cpu = Z80Machine()
    cpu.set_memory_block(0x0840, raw[128:])
    cpu.ix, cpu.sp = 0x4000, 0xF000
    cpu.set_memory_block(cpu.ix, command)
    cursor = (114, 166)  # doubled physical coordinates, as in the original
    events = []
    cpu.pc = 0x18F4 if command[0] & 14 == 2 else 0x1A41
    for address in (0x188A, 0xBBC6, 0xBBC0, 0xBBFC, 0xBBE1, 0xBC2C, 0xBC47):
        cpu.set_breakpoint(address)

    def ret():
        cpu.pc = int.from_bytes(cpu.memory[cpu.sp:cpu.sp + 2], "little")
        cpu.sp += 2

    for _ in range(100):
        cpu.ticks_to_stop = 10_000
        event = cpu.run()
        if not event & cpu._BREAKPOINT_HIT:
            continue
        if cpu.pc == 0x188A:
            return events, cursor, cpu.e
        if cpu.pc == 0xBBC6:
            cpu.de, cpu.hl = cursor
        elif cpu.pc == 0xBBC0:
            cursor = (cpu.de, cpu.hl)
        elif cpu.pc == 0xBBFC:
            events.append(("TEXT", cpu.a, *cursor))
            cpu.de, cpu.hl, cpu.bc = 0xDEAD, 0xBEEF, 0x1234
        elif cpu.pc == 0xBBE1:
            cpu.a = 3
        elif cpu.pc == 0xBC2C:
            cpu.a = (0, 0xF0, 0x0F, 0xFF)[cpu.a]
        elif cpu.pc == 0xBC47:
            events.append(("BLOCK", cpu.hl, cpu.d, cpu.e, cpu.c))
        ret()
    raise AssertionError("original command did not reach drawstring continuation")


class OriginalCpcCommandTests(unittest.TestCase):
    def test_text_uses_arbitrary_pixel_anchor_and_restores_graphics_cursor(self):
        events, cursor, length = original_command(bytes.fromhex("b2 2d 61 ff"))
        self.assertEqual(events, [("TEXT", 255, 602, 194)])  # physical (301,97)
        self.assertEqual(cursor, (114, 166))
        self.assertEqual(length, 4)

    def test_block_passes_stored_screen_address_and_extent_directly_to_firmware(self):
        events, cursor, length = original_command(bytes.fromhex("0e 01 d8 05 02"))
        self.assertEqual(events, [("BLOCK", 0xD801, 2, 5, 0xFF)])
        self.assertEqual(cursor, (114, 166))
        self.assertEqual(length, 5)


if __name__ == "__main__":
    unittest.main()
