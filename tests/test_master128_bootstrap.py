from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

from py65.devices.mpu6502 import MPU


ROOT = Path(__file__).resolve().parents[1]
IMAGE_PATH = ROOT / "generated-artifacts" / "master128_bootstrap.bin"
LOAD_BASE = 0x0E00
FONT_BASE = 0x7800
OSWRCH = 0xFFEE
OSRDCH = 0xFFE0
OSBYTE = 0xFFF4


def build_image() -> bytes:
    subprocess.run(
        ["make", "-C", "src/master128", "bootstrap"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return IMAGE_PATH.read_bytes()


def run_bootstrap(page: int = LOAD_BASE, himem: int = 0x8000) -> tuple[bytes, int, int]:
    image = build_image()
    memory = [0] * 0x10000
    memory[LOAD_BASE : LOAD_BASE + len(image)] = image
    # BBC BASIC's PAGE word is stored high byte first at &18-&19.
    memory[0x18] = page >> 8
    memory[0x19] = page & 0xFF
    memory[OSWRCH] = 0x60  # RTS stub for the MOS character-output call
    memory[OSRDCH] = 0x60  # RTS stub for the MOS key-read call
    memory[OSBYTE] = 0x60  # RTS stub; the harness supplies OSBYTE &84's result

    caller = 0x2000
    memory[caller : caller + 6] = [
        0x20,
        LOAD_BASE & 0xFF,
        LOAD_BASE >> 8,
        0x4C,
        (caller + 3) & 0xFF,
        (caller + 3) >> 8,
    ]  # JSR bootstrap; loop at the return site.
    cpu = MPU(memory=memory, pc=caller)
    output: list[int] = []
    osbyte_calls = 0
    osrdch_calls = 0
    for _ in range(100_000):
        if cpu.pc == OSWRCH:
            output.append(cpu.a)
        elif cpu.pc == OSRDCH:
            osrdch_calls += 1
        elif cpu.pc == OSBYTE:
            osbyte_calls += 1
            if cpu.a == 0x84:
                cpu.x = himem & 0xFF
                cpu.y = himem >> 8

        opcode = memory[cpu.pc]
        jump_target = memory[cpu.pc + 1] | (memory[cpu.pc + 2] << 8)
        if opcode == 0x4C and jump_target == cpu.pc:
            break
        cpu.step()
    else:
        raise AssertionError("bootstrap did not return to its caller")

    return bytes(output), osbyte_calls, osrdch_calls, cpu.sp


def hex4(value: int) -> bytes:
    return f"&{value:04X}".encode("ascii")


class Master128BootstrapTests(unittest.TestCase):
    def test_build_and_boot_report_confirmed_master_memory_profile(self) -> None:
        output, osbyte_calls, osrdch_calls, stack_pointer = run_bootstrap()
        image_size = IMAGE_PATH.stat().st_size
        remaining = FONT_BASE - LOAD_BASE - image_size

        self.assertEqual(output[:2], bytes((22, 132)))
        self.assertEqual(osbyte_calls, 1)
        self.assertEqual(osrdch_calls, 1)
        self.assertEqual(stack_pointer, 0xFF)
        self.assertIn(b"BBC MASTER 128", output)
        self.assertIn(b"BBC MASTER 128\r\nDAAD MACHINE-CODE BOOT V3\r\n", output)
        self.assertIn(b"MODE 132 shadow screen\r\nPAGE: ", output)
        self.assertIn(b"PAGE: " + hex4(LOAD_BASE), output)
        self.assertIn(b"HIMEM: " + hex4(0x8000), output)
        self.assertIn(b"PAGE: " + hex4(LOAD_BASE) + b"\r\n", output)
        self.assertIn(b"HIMEM: " + hex4(0x8000) + b"\r\n", output)
        self.assertIn(b"Font slot: &7800-&7FFF", output)
        self.assertIn(b"Resident span: " + hex4(FONT_BASE - LOAD_BASE), output)
        self.assertIn(b"Bootstrap image: " + hex4(image_size), output)
        self.assertIn(b"Remaining pre-workspace: " + hex4(remaining), output)
        self.assertIn(b"Workspace still to be budgeted", output)
        self.assertIn(b"Press a key to return to BASIC.", output)

    def test_stops_when_page_does_not_match_the_linked_load_address(self) -> None:
        output, _, osrdch_calls, _ = run_bootstrap(page=LOAD_BASE + 1)
        self.assertIn(b"Expected PAGE=&0E00; stop.", output)
        self.assertIn(b"PAGE: " + hex4(LOAD_BASE + 1), output)
        self.assertIn(b"Press a key to return to BASIC.", output)
        self.assertNotIn(b"Resident span:", output)
        self.assertEqual(osrdch_calls, 1)

    def test_stops_when_himem_is_below_font_reservation(self) -> None:
        output, _, osrdch_calls, _ = run_bootstrap(himem=0x7000)
        self.assertIn(b"HIMEM below font reservation.", output)
        self.assertIn(b"HIMEM: " + hex4(0x7000), output)
        self.assertIn(b"Press a key to return to BASIC.", output)
        self.assertNotIn(b"Resident span:", output)
        self.assertEqual(osrdch_calls, 1)


if __name__ == "__main__":
    unittest.main()
