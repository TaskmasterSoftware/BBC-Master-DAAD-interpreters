"""Pinned V3 startup/font probes; ROM and firmware calls are simulated.

These check the interpreter's resident-data contract, not complete tape/disk
booting. Online build scripts corroborate packaging but are not the pinned
interpreter release.
"""

import unittest

from py65.devices.mpu6502 import MPU
from z80 import Z80Machine

from tests.test_daad_v3_originals import (
    C64_ORIGINALS, Z80_ORIGINALS, pinned_image,
)
from tests.v3_raster_probe import z80_return


def word(memory, address, value):
    memory[address:address + 2] = value.to_bytes(2, "little")


def run_z80_until(cpu, stop, callbacks):
    for address in (stop, *callbacks):
        cpu.set_breakpoint(address)
    for _ in range(100):
        cpu.ticks_to_stop = 100_000
        cpu.run()
        if cpu.pc == stop:
            return
        if cpu.pc in callbacks:
            callbacks[cpu.pc](cpu)
    raise AssertionError(f"Startup did not reach {stop:04x}: {cpu.pc:04x}")


def run_c64_until(cpu, stop, callbacks):
    for _ in range(100_000):
        if cpu.pc == stop:
            return
        if cpu.pc in callbacks:
            callbacks[cpu.pc](cpu)
            cpu.pc = (cpu.stPopWord() + 1) & 0xFFFF
        else:
            cpu.step()
    raise AssertionError(f"C64 did not reach {stop:04x}: {cpu.pc:04x}")


class OriginalV3StartupFontTests(unittest.TestCase):
    def test_spectrum_startup_uses_resident_support_trailer(self):
        support = pinned_image(
            "DAAD_1796117751589.SDG",
            "583011711758e41e527b5479e0e824da2d7edb6d90f910add0b9f252d2b22b61",
        )
        self.assertEqual(len(support), 2089)
        for config in Z80_ORIGINALS[:2]:
            filename, digest, base, _, _ = config
            with self.subTest(image=filename):
                image = pinned_image(filename, digest)
                cpu = Z80Machine()
                cpu.set_memory_block(base, image)
                memory = cpu.memory
                memory[0xF7D7:0x10000] = support
                cpu.pc = int.from_bytes(image[1:3], "little")
                cpu.sp, cpu.iy = 0xBFF0, 0x5C3A
                # ROM BASIC cleanup, raster hardware initialization and
                # interrupt setup. None is a font-file reader.
                callbacks = {
                    address: z80_return
                    for address in (0x16B0, 0x19E5, 0x6233, 0x7C51)
                }
                metadata = bytes(memory[0xFFE4:0xFFE7])
                run_z80_until(cpu, 0x606F, callbacks)
                self.assertEqual(
                    bytes(memory[0x602B:0x602E]),
                    bytes((metadata[0], metadata[2], metadata[1])),
                )
                self.assertEqual(memory[0x600D], 0xC3)
                # Startup did not manufacture a font or replace its pointer.
                self.assertEqual(int.from_bytes(memory[0xFFF7:0xFFF9], "little"),
                                 0xF7E4)
                self.assertEqual(bytes(memory[0xF7E4:0xFFE4]),
                                 support[13:2061])

    def test_spectrum_glyph_address_comes_from_support_font_pointer(self):
        for config in Z80_ORIGINALS[:2]:
            filename, digest, base, _, _ = config
            image = pinned_image(filename, digest)
            # Locate LD DE,(FFF7); POP AF; LD L,A; LD H,0; three ADD HL,HL.
            signature = bytes.fromhex("ed5bf7fff16f260029292919")
            entry = base + image.index(signature)
            for code in (32, 65, 164, 255):
                with self.subTest(image=filename, character=code):
                    cpu = Z80Machine()
                    cpu.set_memory_block(base, image)
                    word(cpu.memory, 0xFFF7, 0xD000)
                    cpu.pc, cpu.sp = entry, 0xBFF0
                    word(cpu.memory, cpu.sp, code << 8)  # POP AF
                    run_z80_until(cpu, entry + len(signature), {})
                    self.assertEqual(cpu.hl, 0xD000 + code * 8)

    def test_cpc_preserves_resident_font_across_firmware_reinitialization(self):
        for config in Z80_ORIGINALS[2:]:
            filename, digest, base, _, _ = config
            image = pinned_image(filename, digest)
            # Locate the relocation calculation and its language-specific DDB.
            relocation = image.index(bytes.fromhex("2100a6b7ed42eb2a"))
            ddb_end_word = int.from_bytes(
                image[relocation + 8:relocation + 10], "little"
            )
            entry = int.from_bytes(image[1:3], "little")
            # Stop before entry into the process/reset loop.
            final = image.rfind(bytes.fromhex("ddcbfd96"))
            loop = int.from_bytes(image[final + 10:final + 12], "little")
            cpu = Z80Machine()
            cpu.set_memory_block(base, image)
            memory = cpu.memory
            word(memory, 0x0843, 0x830)
            word(memory, ddb_end_word, 0x9DD0)  # Already relocated.
            custom = bytes((i * 37 + 11) & 255 for i in range(2048))
            memory[0x9E00:0xA600] = custom
            font_events = []

            def firmware(machine):
                if machine.pc == 0xBBAB:
                    font_events.append((machine.de, machine.hl))
                    # TXT SET M TABLE initializes the table; original code
                    # must restore the saved custom glyphs afterwards.
                    memory[0x9E00:0xA600] = bytes([0xEE]) * 2048
                if machine.pc == 0xBD16:
                    # MC START PROGRAM transfers to HL, not a normal return.
                    machine.pc = machine.hl
                else:
                    z80_return(machine)

            firmware_addresses = (
                0xBCCB, 0xBCD4, 0xBCCE, 0xBD16, 0xBBFF, 0xBD0D,
                0xBBC9, 0xBBD2, 0xBB27, 0xBB2D, 0xBB33, 0xBCD7,
                0xBB4E, 0xBBAB,
            )
            callbacks = dict.fromkeys(firmware_addresses, firmware)
            # Stop immediately before startup's final conditional jump.
            stop = base + final
            cpu.pc, cpu.sp = entry, 0xBFF0
            word(memory, cpu.sp, 0)
            with self.subTest(image=filename):
                run_z80_until(cpu, stop, callbacks)
                # Enter reset far enough to install and restore the font.
                cpu.clear_breakpoint(stop)
                cpu.pc = loop
                # The reset loop's palette routine needs a resident record.
                word(memory, 0x9DF9, 0x9DE8)
                # Find CALL immediately after LD HL,(9DF9) independently.
                reset = bytes(memory[loop:loop + 100])
                palette_call = reset.index(bytes.fromhex("2af99d")) + 3
                palette_entry = int.from_bytes(
                    reset[palette_call + 1:palette_call + 3], "little"
                )
                callbacks[palette_entry] = z80_return
                # Call 20BA follows the restored font; stop there.
                reset_restore = reset.index(bytes.fromhex("11009e214000010008edb0"))
                stop_after_restore = loop + reset_restore + 11
                run_z80_until(cpu, stop_after_restore, callbacks)
                self.assertEqual(font_events, [(0, 0x9E00)])
                self.assertEqual(bytes(memory[0x9E00:0xA600]), custom)

    def test_c64_startup_and_glyphs_use_preloaded_font_support(self):
        for config in C64_ORIGINALS:
            filename, digest, _ = config
            image = pinned_image(filename, digest)
            cpu = MPU()
            memory = cpu.memory
            memory[0x0801:0x0801 + len(image) - 2] = image[2:]
            word(memory, 0xCBF7, 0xC3DC)
            font = bytes((i * 13 + 7) & 255 for i in range(2048))
            memory[0xC3DC:0xCBDC] = font
            cpu.pc = memory[0x0810] | memory[0x0811] << 8
            firmware_calls = []

            def firmware(machine):
                firmware_calls.append(machine.pc)

            callbacks = dict.fromkeys((0xFF8A, 0xFF84, 0xFF90), firmware)
            with self.subTest(image=filename):
                run_c64_until(cpu, 0x08A4, callbacks)
                self.assertEqual(firmware_calls, [0xFF8A, 0xFF84, 0xFF90])
                self.assertEqual(memory[0xC3DC:0xCBDC], list(font))
                # Glyph routine reads its base from CBF7/CBF8, not ROM.
                entry_offset = image.index(bytes.fromhex(
                    "a200868e0a268e0a268e0a268e858d18adf7cb"
                ))
                entry = 0x07FF + entry_offset
                for code in (32, 65, 164, 255):
                    cpu.pc, cpu.a = entry, code
                    run_c64_until(cpu, entry + 30, {})
                    self.assertEqual(memory[0x8D] | memory[0x8E] << 8,
                                     0xC3DC + code * 8)


if __name__ == "__main__":
    unittest.main()
