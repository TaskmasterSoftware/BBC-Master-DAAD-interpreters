"""Build and package checks for the standalone raster-split diagnostic."""

from pathlib import Path
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

from py65.devices.mpu6502 import MPU

from tools.master128_v3_split_test import IMAGE, LABELS, SOURCE, package
from tools.master128_production_split_probe import read_labels


ROOT = Path(__file__).resolve().parents[1]
RASTER_IMAGE = ROOT / "generated-artifacts/master128_interpreter_v3raster_english.bin"
RASTER_LABELS = ROOT / "generated-artifacts/master128_interpreter_v3raster_english.lbl"


class TrackingMemory(bytearray):
    def __init__(self) -> None:
        super().__init__(65536)
        self.ula_palette_writes: list[int] = []
        self.ula_writes: list[tuple[int, int]] = []
        self.acr_writes: list[int] = []
        self.io_writes: list[tuple[int, int]] = []
        self.write_cycles: list[tuple[int, int, int]] = []

    def __setitem__(self, key, value) -> None:
        stored = value
        if key in (0xFE4E, 0xFE6E):
            enabled = super().__getitem__(key) & 0x7F
            enabled = enabled | (value & 0x7F) if value & 0x80 else enabled & ~value
            stored = 0x80 | enabled
        super().__setitem__(key, stored)
        if key == 0xFE21:
            self.ula_palette_writes.append(value)
        if key in (0xFE20, 0xFE21):
            self.ula_writes.append((key, value))
        if key in (0xFE4B, 0xFE6B):
            self.acr_writes.append(value)
        if isinstance(key, int) and 0xFE00 <= key <= 0xFEFF:
            self.io_writes.append((key, value))


def run_production_split_irq(
    image: bytes,
    irq_address: int,
    interrupt_flag: int,
    active: int,
    timer_pending: int,
    upper_palette: bytes,
    mode1_palette: bytes,
    *,
    labels: dict[str, int] | None = None,
    saved_acr: int = 0xE0,
    saved_ier: int = 0,
    mode_control: int = 0,
) -> tuple[TrackingMemory, dict[str, int]]:
    """Run one production IRQ branch against the assembled V3 raster runtime."""
    labels = labels or read_labels(RASTER_LABELS)
    memory = TrackingMemory()
    memory[0x0E00:0x0E00 + len(image)] = image
    memory[0xFE4D] = interrupt_flag & ~0x40
    memory[0xFE6D] = interrupt_flag & 0x40
    memory[0xFE4E] = 0x80 | (interrupt_flag & 0x3F) | saved_ier
    memory[0xFE6E] = 0xC0
    memory[0xFE64] = 0
    memory[0x0248] = mode_control
    memory[labels["raster_split_active"]] = active
    memory[labels["raster_split_timer_pending"]] = timer_pending
    memory[labels["raster_split_palette"]:labels["raster_split_palette"] + 16] = upper_palette
    memory[labels["graphics_palette"]:labels["graphics_palette"] + 4] = mode1_palette
    memory[labels["raster_split_saved_acr"]] = saved_acr
    memory[labels["raster_split_saved_ier"]] = saved_ier
    memory[labels["raster_split_saved_user_ier"]] = saved_ier
    memory[labels["raster_split_old_irq"]:labels["raster_split_old_irq"] + 2] = b"\x00\x50"
    memory[0x5000] = 0x40  # Chained handler's RTI.
    cpu = MPU(memory=memory)
    cpu.pc = irq_address
    cpu.sp = 0xF8
    memory[0x01F9] = 0xC1
    memory[0x01FA] = 0x20
    memory[0x01FB] = 0x60
    memory[0xFC] = 0x56
    cpu.x, cpu.y = 0x12, 0x34
    memory.chained = False
    for _ in range(500):
        if cpu.pc == 0x6020:
            memory.return_registers = (cpu.a, cpu.x, cpu.y, cpu.p)
            return memory, labels
        if cpu.pc == 0x5000:
            memory.chained = True
        before = len(memory.io_writes)
        cpu.step()
        memory.write_cycles.extend(
            (address, value, cpu.processorCycles)
            for address, value in memory.io_writes[before:]
        )
    raise AssertionError(f"Production split IRQ did not return: PC=&{cpu.pc:04X}")


def run_cpu_smoke(
    image: bytes, wait_loop: int, wait_done: int
) -> tuple[bytes, TrackingMemory, int]:
    """Run startup and cleanup with MOS stubs; no raster interrupts are modeled."""
    memory = TrackingMemory()
    memory[0x0E00:0x0E00 + len(image)] = image
    memory[0xFFEE] = 0x60  # OSWRCH RTS stub.
    memory[0xFFE0] = 0x60  # OSRDCH RTS stub.
    memory[0x5000] = 0x40  # Original IRQ1V RTI stub.
    memory[0x0204:0x0206] = (0x5000).to_bytes(2, "little")
    memory[0xFE4E] = 0x10
    memory[0xFE34] = 0x02  # Preserve the Master VDU's normal shadow mapping.
    memory[0xFE4B] = 0x40  # MOS normally runs T1 in free-running mode.

    cpu = MPU(memory=memory)
    cpu.pc = 0x0E00
    cpu.sp = 0xFB
    # Simulate BASIC's JSR into the program, returning at &6000.
    cpu.memory[0x01FC] = 0xFF
    cpu.memory[0x01FD] = 0x5F
    output = bytearray()
    installed_irq = 0

    def return_from_stub() -> None:
        cpu.sp = (cpu.sp + 1) & 0xFF
        low = cpu.memory[0x0100 + cpu.sp]
        cpu.sp = (cpu.sp + 1) & 0xFF
        high = cpu.memory[0x0100 + cpu.sp]
        cpu.pc = ((high << 8) | low) + 1

    for _ in range(2_000_000):
        if cpu.pc == 0xFFEE:
            output.append(cpu.a)
            return_from_stub()
        elif cpu.pc == wait_loop:
            installed_irq = (
                cpu.memory[0x0204] | (cpu.memory[0x0205] << 8)
            )
            cpu.memory[wait_done] = 1
            cpu.step()
        elif cpu.pc == 0xFFE0:
            raise AssertionError("diagnostic unexpectedly waits for keyboard input")
        elif cpu.pc == 0x6000:
            return bytes(output), memory, installed_irq
        else:
            cpu.step()
    raise AssertionError(f"Diagnostic did not return: PC=&{cpu.pc:04X}")


def run_split_irq(image: bytes, irq_address: int, interrupt_flag: int) -> TrackingMemory:
    """Run one split IRQ branch with a synthetic RTI frame."""
    memory = TrackingMemory()
    memory[0x0E00:0x0E00 + len(image)] = image
    memory[0xFE4D] = interrupt_flag
    memory[0xFE4E] = 0
    memory[0xFE44] = 0
    cpu = MPU(memory=memory)
    cpu.pc = irq_address
    cpu.sp = 0xF8
    # RTI pops status, then the return address. Stop at the sentinel return.
    memory[0x01F9] = 0x00
    memory[0x01FA] = 0x20
    memory[0x01FB] = 0x60
    memory[0xFC] = 0
    memory[0x0204:0x0206] = (0x5000).to_bytes(2, "little")
    for _ in range(100):
        if cpu.pc == 0x6020:
            return memory
        before = len(memory.io_writes)
        cpu.step()
        memory.write_cycles.extend(
            (address, value, cpu.processorCycles)
            for address, value in memory.io_writes[before:]
        )
    raise AssertionError(f"Split IRQ did not return: PC=&{cpu.pc:04X}")


class Master128V3SplitDiagnosticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        subprocess.run(
            ["make", "-C", str(ROOT / "src/master128"), "v3raster-profiles", "split-diag"],
            cwd=ROOT, check=True, capture_output=True, text=True,
        )

    def test_production_irq_switches_upper_palette_and_restores_mode1_aliases(self) -> None:
        subprocess.run(
            ["make", "-C", str(ROOT / "src/master128"), "v3raster-english"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        image = RASTER_IMAGE.read_bytes()
        labels = {
            fields[-1][1:]: int(fields[1], 16)
            for line in RASTER_LABELS.read_text().splitlines()
            if len(fields := line.split()) >= 3
        }
        upper = bytes((0, 7, 3, 4, 1, 2, 5, 6) * 2)
        mode1 = bytes((0, 7, 3, 4))

        vsync, _ = run_production_split_irq(
            image,
            labels["raster_split_irq"],
            interrupt_flag=0x02,
            active=1,
            timer_pending=0,
            upper_palette=upper,
            mode1_palette=mode1,
        )
        expected_upper = [
            (logical << 4) | (physical ^ 7)
            for logical, physical in enumerate(upper)
        ]
        self.assertEqual(vsync[0xFE20], 0x14)
        self.assertEqual(vsync.ula_palette_writes, expected_upper)
        self.assertEqual(vsync[labels["raster_split_timer_pending"]], 2)
        self.assertEqual(vsync[0xFE66] | (vsync[0xFE67] << 8), 2048)
        self.assertTrue(vsync.chained)  # MOS must receive its vertical-sync event.
        self.assertEqual(vsync[0xFE4D], 2)

        timer, _ = run_production_split_irq(
            image,
            labels["raster_split_irq"],
            interrupt_flag=0x40,
            active=1,
            timer_pending=1,
            upper_palette=upper,
            mode1_palette=mode1,
        )
        mode1_aliases = (0, 1, 4, 5, 2, 3, 6, 7, 8, 9, 12, 13, 10, 11, 14, 15)
        expected_lower = [
            (logical << 4) | (mode1[((logical & 8) >> 2) | ((logical & 2) >> 1)] ^ 7)
            for logical in mode1_aliases
        ]
        self.assertEqual(timer[0xFE20], 0x18)
        self.assertEqual(timer.ula_palette_writes, expected_lower)
        self.assertEqual(timer[labels["raster_split_timer_pending"]], 0)
        self.assertEqual(timer.ula_writes[-1], (0xFE20, 0x18))
        self.assertEqual(vsync.acr_writes, [0xE0])
        self.assertEqual(timer.return_registers, (0x56, 0x12, 0x34, 0xF1))
        self.assertEqual(vsync.return_registers, (0x56, 0x12, 0x34, 0xF1))

    def test_production_timing_budgets_hold_in_both_language_builds(self) -> None:
        # Instruction cycles exclude 1 MHz VIA stretching. Guard the derivation
        # as well as the assembled latch value; rendered tests cover the bus.
        # V3 parser fixes relocated the unchanged English IRQ by 57 bytes.
        # Tracing the accepted package and this build shows a lost VSYNC
        # page-cross penalty (738 -> 737) and a gained timer-branch penalty
        # (225 -> 226). No delay constant or raster logic was retuned.
        for language in ("english", "spanish"):
            path = RASTER_IMAGE.with_name(f"master128_interpreter_v3raster_{language}.bin")
            labels = read_labels(path.with_suffix(".lbl"))
            vsync_cycles, timer_cycles = ((737, 226) if language == "english"
                                          else (738, 225))
            for flag, target, expected in ((2, 0xFE65, vsync_cycles),
                                           (0x40, 0xFE20, timer_cycles)):
                with self.subTest(language=language, flag=flag):
                    memory, _ = run_production_split_irq(
                        path.read_bytes(), labels["raster_split_irq"], flag, 1, 0 if flag == 2 else 1,
                        bytes(range(16)), bytes((0, 7, 3, 4)), labels=labels,
                    )
                    self.assertEqual(
                        [cycle for address, _, cycle in memory.write_cycles if address == target],
                        [expected],
                    )
                    if flag == 2:
                        self.assertEqual(memory[0xFE64] | (memory[0xFE65] << 8), 5616)
                    self.assertFalse(any(
                        address in (0xFE44, 0xFE45, 0xFE46, 0xFE47, 0xFE4B)
                        for address, _ in memory.io_writes))

    def test_mos_cursor_and_flash_copy_remains_in_the_active_split_mode(self):
        labels = read_labels(RASTER_LABELS)
        for phase in (0, 1):
            upper, _ = run_production_split_irq(
                RASTER_IMAGE.read_bytes(), labels["raster_split_irq"], 2, 1, 0,
                bytes(16), bytes(4), mode_control=0xD8 | phase,
            )
            self.assertEqual(upper[0x248], 0xD4 | phase)
            self.assertEqual(upper[0xFE20], upper[0x248])
            lower, _ = run_production_split_irq(
                RASTER_IMAGE.read_bytes(), labels["raster_split_irq"], 64, 1, 1,
                bytes(16), bytes(4), mode_control=0xD4 | phase,
            )
            self.assertEqual(lower[0x248], 0xD8 | phase)
            self.assertEqual(lower[0xFE20], lower[0x248])

    def test_guard_defers_clock_irq_without_reprogramming_its_timer(self):
        labels = read_labels(RASTER_LABELS)
        memory, _ = run_production_split_irq(
            RASTER_IMAGE.read_bytes(), labels["raster_split_irq"], 64, 1, 2,
            bytes(16), bytes(4), saved_ier=0x40,
        )
        self.assertEqual(memory[labels["raster_split_timer_pending"]], 1)
        self.assertIn((0xFE4E, 0x40), memory.io_writes)
        self.assertFalse(any(address in (0xFE20, 0xFE21, 0xFE44, 0xFE45,
                                         0xFE46, 0xFE47, 0xFE4B)
                             for address, _ in memory.io_writes))

    def test_same_vsync_cannot_reanchor_an_already_armed_split(self):
        labels = read_labels(RASTER_LABELS)
        for pending in (1, 2):
            memory, _ = run_production_split_irq(
                RASTER_IMAGE.read_bytes(), labels["raster_split_irq"], 2, 1, pending,
                bytes(16), bytes(4),
            )
            self.assertTrue(memory.chained)
            self.assertEqual(memory.ula_writes, [])
            self.assertFalse(any(address in range(0xFE64, 0xFE68)
                                 for address, _, _ in memory.write_cycles))

    def test_inactive_or_unowned_interrupts_chain_without_changing_display(self) -> None:
        labels = read_labels(RASTER_LABELS)
        for flag, active, pending in ((2, 0, 0), (0x40, 0, 0), (0x10, 1, 0)):
            with self.subTest(flag=flag):
                memory, _ = run_production_split_irq(
                    RASTER_IMAGE.read_bytes(), labels["raster_split_irq"], flag, active, pending,
                    bytes(16), bytes(4),
                )
                self.assertTrue(memory.chained)
                self.assertEqual(memory.ula_writes, [])
                self.assertEqual(memory.acr_writes, [])
                self.assertEqual(memory.return_registers[:3], (0x56, 0x12, 0x34))

    def test_owned_timer_chains_other_sources_and_preserves_prior_timer_enable(self) -> None:
        labels = read_labels(RASTER_LABELS)
        for saved_ier in (0, 0x40):
            memory, _ = run_production_split_irq(
                RASTER_IMAGE.read_bytes(), labels["raster_split_irq"], 0x50, 1, 1,
                bytes(16), bytes(4), saved_ier=saved_ier,
            )
            self.assertTrue(memory.chained)
            self.assertEqual((0xFE6E, 0x40) in memory.io_writes, not bool(saved_ier))
            self.assertIn((0xFE4E, 0x80 | saved_ier), memory.io_writes)

    def test_install_and_restore_preserve_acr_and_irq_vector(self) -> None:
        labels = read_labels(RASTER_LABELS)
        for acr in (0x20, 0x60, 0xFF):
            memory = TrackingMemory()
            image = RASTER_IMAGE.read_bytes()
            memory[0x0E00:0x0E00 + len(image)] = image
            memory[0x0204:0x0206] = b"\x34\x12"
            memory[0xFE4E] = 0x90
            memory[0xFE4B] = 0x40
            memory[0xFE6B] = acr
            memory[0xFE6E] = 0xA4
            memory[0xFE66:0xFE68] = b"\x34\x12"

            def call(name: str) -> None:
                cpu = MPU(memory=memory, pc=labels[name])
                cpu.sp = 0xFB
                memory[0x01FC:0x01FE] = b"\xFF\x5F"
                for _ in range(500):
                    if cpu.pc == 0x6000:
                        return
                    cpu.step()
                self.fail(f"{name} did not return")

            call("raster_install_split_irq")
            self.assertEqual(memory[0xFE4B], 0x40)
            self.assertEqual(memory[labels["raster_split_saved_acr"]], acr)
            memory[0xFE6B] = acr & 0xBF
            call("raster_restore_split_irq")
            self.assertEqual(memory[0xFE4B], 0x40)
            self.assertEqual(memory[0xFE6B], acr)
            self.assertEqual(memory[0xFE6E], 0xA4)
            self.assertEqual(memory[0xFE64:0xFE66], b"\x34\x12")
            self.assertEqual(memory[0x0204:0x0206], b"\x34\x12")
            self.assertEqual(memory[0xFE4E], 0x90)
            self.assertEqual(memory[labels["raster_split_active"]], 0)
            self.assertEqual(memory[labels["raster_split_timer_pending"]], 0)

    def test_package_contains_low_memory_program_and_run_instructions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output, size, page_end = package(
                Path(directory) / "split-diagnostic.zip"
            )
            with ZipFile(output) as archive:
                self.assertEqual(
                    set(archive.namelist()),
                    {"SPLITDI", "SPLITDI.inf", "README.txt"},
                )
                image = archive.read("SPLITDI")
                sidecar = archive.read("SPLITDI.inf")
                readme = archive.read("README.txt").decode("ascii")
            self.assertEqual(len(image), size)
            self.assertLess(size, 0x1000)
            self.assertEqual(sidecar, b"$.SPLITDI 00000E00 00000E00\n")
            self.assertIn("*LOAD SPLITDI 0E00", readme)
            self.assertIn(f"PAGE=&{page_end:04X}", readme)
            self.assertIn("System VIA T1", readme)
            self.assertIn("physical testing is unavailable", readme)
            self.assertIn("7872 VIA ticks", readme)

    def test_source_keeps_timer_as_an_unverified_calibration_estimate(self) -> None:
        source = SOURCE.read_text()
        self.assertIn("SPLIT_DELAY = 7872", source)
        self.assertIn("MODE 2 pen 15 -> red", source)
        self.assertIn("MODE 1, no cursor", source)
        self.assertIn("Restore pen 15's MODE 1 alias to blue", source)
        self.assertIn("jmp (old_irq1v)", source)

    def test_vsync_installs_mode2_red_pen_and_t1_restores_mode1_blue(self) -> None:
        package()
        symbols = {
            fields[-1][1:]: int(fields[1], 16)
            for line in LABELS.read_text().splitlines()
            if len(fields := line.split()) >= 3
        }
        image = IMAGE.read_bytes()
        vsync_memory = run_split_irq(
            image, symbols["split_irq"], interrupt_flag=0x02
        )
        self.assertEqual(vsync_memory[0xFE20], 0x14)
        self.assertEqual(vsync_memory[0xFE21], 0xF6)
        # Inspect the assembled timer load, not just a source comment.
        delay = vsync_memory[0xFE44] | (vsync_memory[0xFE45] << 8)
        self.assertEqual(delay, 8448 - 8 * 64 - 64)
        self.assertEqual(
            [cycle for address, _, cycle in vsync_memory.write_cycles if address == 0xFE45],
            [51],
        )

        timer_memory = run_split_irq(
            image, symbols["split_irq"], interrupt_flag=0x40
        )
        self.assertEqual(timer_memory[0xFE20], 0x18)
        self.assertEqual(timer_memory[0xFE21], 0xF3)
        self.assertEqual(
            timer_memory.ula_writes, [(0xFE21, 0xF3), (0xFE20, 0x18)]
        )
        self.assertEqual(
            [cycle for address, _, cycle in timer_memory.write_cycles if address == 0xFE20],
            [41],
        )

    def test_cpu_smoke_fills_band_installs_and_restores_irq_vector(self) -> None:
        package()
        symbols = {
            fields[-1][1:]: int(fields[1], 16)
            for line in LABELS.read_text().splitlines()
            if len(fields := line.split()) >= 3
        }
        output, memory, installed_irq = run_cpu_smoke(
            IMAGE.read_bytes(), symbols["wait_loop"], symbols["wait_done"]
        )
        self.assertNotEqual(installed_irq, 0x5000)
        self.assertEqual(memory[0x0204:0x0206], (0x5000).to_bytes(2, "little"))
        self.assertEqual(memory[0xFE34], 0x02)
        self.assertEqual(memory[0xFE4B], 0x40)
        self.assertEqual(memory.acr_writes, [0x40, 0x00, 0x40])
        self.assertIn(b"MODE 2 ABOVE MODE 1", output)
        self.assertEqual(output.count(b"SCROLL LINE"), 30)
        self.assertIn(bytes((28, 0, 31, 39, 12)), output)
        self.assertIn(b"Auto returns to BASIC", output)
        expected_rows = (
            0xFF, 0xFF, 0x00, 0xFF, 0x00, 0x00,
            0xFF, 0xFF, 0x00, 0xFF, 0x00, 0xFF,
        )
        for row, fill in enumerate(expected_rows):
            start = 0x3000 + row * 640
            expected = bytes(
                0 if row == 11 and offset % 8 >= 6 else fill
                for offset in range(640)
            )
            self.assertEqual(memory[start:start + 640], expected)


if __name__ == "__main__":
    unittest.main()
