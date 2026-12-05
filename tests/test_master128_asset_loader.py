"""Check the short loader and execute its actual inline 6502 launch code.

The CPU tests model MOS calls; they do not execute a BBC BASIC ROM.
"""

from functools import lru_cache
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from py65.devices.mpu6502 import MPU

from tests.test_master128_interpreter import run_interpreter
from tools.bdg import Entry, Font, build_bundle
from tools.master128_native_smoke import build_smoke_ddb


ROOT = Path(__file__).resolve().parents[1]
LOADER = ROOT / "src/master128/master128_asset_loader.bas"
V3_TEXT_LOADER = ROOT / "src/master128/master128_v3_text_loader.bas"
DIAGNOSTICS = ROOT / "src/master128/master128_asset_diagnostics.bas"
LAUNCH = 0x7200
ASSET_MAP = 0x7300


@lru_cache(maxsize=2)
def assemble_launch(loader: Path = LOADER) -> bytes:
    """Translate only assembler spelling, preserving the loader's instructions."""
    instructions = ['.setcpu "6502"', '.segment "CODE"']
    active = False
    for line in loader.read_text().splitlines():
        statement = re.sub(r"^\s*\d+\s+", "", line).strip()
        if statement == "[OPT pass%":
            active = True
            continue
        if not active:
            continue
        if statement == "]":
            break
        if statement.startswith("."):
            statement = statement[1:] + ":"
        statement = re.sub(r"#\((\w+) MOD 256\)", r"#<\1", statement)
        statement = re.sub(r"#\((\w+) DIV 256\)", r"#>\1", statement)
        statement = re.sub(r"\bEQUS\b|\bEQUB\b", ".byte", statement)
        statement = re.sub(r"&([0-9A-Fa-f]+)", r"$\1", statement)
        instructions.append(statement)
    if not active or not instructions[-1].startswith(".byte"):
        raise AssertionError("loader has no complete inline assembler block")
    with tempfile.TemporaryDirectory(dir=ROOT / "generated-artifacts") as directory:
        directory = Path(directory)
        source, config = directory / "launch.s", directory / "launch.cfg"
        obj, image = directory / "launch.o", directory / "launch.bin"
        source.write_text("\n".join(instructions) + "\n")
        config.write_text(
            "MEMORY { LAUNCH: start=$7200, size=$00F0, file=%O; }\n"
            "SEGMENTS { CODE: load=LAUNCH, type=ro; }\n"
        )
        subprocess.run(
            ["ca65", "--cpu", "6502", "-o", str(obj), str(source)],
            check=True, capture_output=True, text=True,
        )
        subprocess.run(
            ["ld65", "-C", str(config), "-o", str(image), str(obj)],
            check=True, capture_output=True, text=True,
        )
        return image.read_bytes()


def run_launch(
    graphics: bool, load_error: bool = False, loader: Path = LOADER
) -> dict:
    memory = [0xA5] * 0x10000
    launch = assemble_launch(loader)
    memory[LAUNCH:LAUNCH + len(launch)] = launch
    # A BASIC CALL whose return address will itself be overwritten by *LOAD.
    memory[0x1000:0x1003] = (0x20, 0x00, 0x72)
    for address in (0xFFF7, 0xFFF4, 0xFFEE):
        memory[address] = 0x60
    memory[0x202:0x204] = (0x34, 0xAB)
    memory[0x7340:0x7343] = (0x00, 0x19, int(graphics))
    mapping = bytes(range(61))
    memory[ASSET_MAP:ASSET_MAP + len(mapping)] = mapping
    cpu = MPU(memory=memory, pc=0x1000)
    cpu.p |= cpu.DECIMAL
    commands, entries, osbytes, output = [], [], [], []
    for _ in range(3000):
        if cpu.pc == 0xFFF7:
            pointer = cpu.x | cpu.y << 8
            command = bytearray()
            while memory[pointer] != 13:
                command.append(memory[pointer])
                pointer += 1
                if len(command) > 80:
                    raise AssertionError("unterminated OSCLI command")
            commands.append(command.decode("ascii"))
            if commands[-1] == "BASIC":
                return {
                    "commands": commands, "entries": entries,
                    "osbytes": osbytes, "output": bytes(output),
                    "memory": memory, "mapping": mapping, "sp": cpu.sp,
                }
            if commands[-1] != "LOAD DAADRUN 0E00":
                raise AssertionError(commands[-1])
            # Destroy BASIC's program, variables and old launch return address.
            memory[0xE00:0x6200] = [0xCC] * (0x6200 - 0xE00)
            if load_error:
                # MOS BRK can arrive with additional stack frames.
                cpu.sp = 0x90
                cpu.pc = memory[0x202] | memory[0x203] << 8
                continue
            memory[0xE00] = 0x60  # Stub interpreter returns with RTS.
            cpu.a, cpu.x, cpu.y = 0x11, 0x22, 0x33
        elif cpu.pc == 0xE00:
            entries.append((cpu.a, cpu.x, cpu.y, bool(cpu.p & cpu.DECIMAL)))
        elif cpu.pc == 0xFFF4:
            osbytes.append(cpu.a)
            if cpu.a == 0x83:
                cpu.x, cpu.y = 0x00, 0x0E
            elif cpu.a != 126:
                raise AssertionError(f"unexpected OSBYTE {cpu.a}")
        elif cpu.pc == 0xFFEE:
            output.append(cpu.a)
        cpu.step()
    raise AssertionError(f"launch failed to re-enter BASIC; PC={cpu.pc:04X}")


class Master128AssetLoaderTests(unittest.TestCase):
    def test_diagnostic_copy_preserves_the_original_inspection_workflow(self) -> None:
        source = DIAGNOSTICS.read_text()
        self.assertIn("DEF PROCinspectDDB", source)
        self.assertIn("Location index (255 skips)", source)
        self.assertIn("Text index (255 skips)", source)
        self.assertGreater(len(source), 20000)

    def test_normal_loader_has_one_game_stem_prompt_and_no_inspection_steps(self) -> None:
        source = LOADER.read_text()
        self.assertEqual(len(re.findall(r"\bINPUT\b", source)), 1)
        self.assertNotIn("PROCinspect", source)
        self.assertNotIn("Proceed with loading", source)
        self.assertLess(len(source), len(DIAGNOSTICS.read_text()) // 2)
        line_numbers = [int(line.split()[0]) for line in source.splitlines()]
        self.assertEqual(line_numbers, sorted(set(line_numbers)))

    def test_loader_derives_and_requires_the_dbb_and_graphics_pair(self) -> None:
        source = LOADER.read_text()
        for required in (
            'INPUT "Game name (1-5 characters)";game$',
            'IF LEN(game$)<1 OR LEN(game$)>5 THEN PROCfail(',
            'ddb$=game$+"DB":graphics$=game$+"GR"',
            "ddbChan%=OPENIN(ddb$)",
            "graphicsChan%=OPENIN(graphics$)",
            'PROCfail("Cannot open graphics file")',
            'PROCfail("Empty graphics file")',
            "?&7342=1",
        ):
            self.assertIn(required, source)
        self.assertNotIn("blank for none", source)
        self.assertNotIn('IF graphicsSize%>0 THEN PROCload', source)

    def test_preserves_bank_protection_capacity_checks_and_verification(self) -> None:
        source = LOADER.read_text()
        for required in (
            "liveMask%=0", "PROCosbyte(&83", "PROCosbyte(&44", "PROCosbyte(&45",
            "PROCosbyte(&FC", "NOT dataMask%", "NOT liveMask%",
            "languageRom%-4", "bankCount%*16384",
            'PROCfail("Combined assets exceed 65535 bytes")',
            "PROCtransfer(&80,bank%,target%,chunk%,buffer%)",
            "PROCtransfer(0,bank%,target%,chunk%,verify%)",
            'PROCfail("RAM read-back mismatch")',
        ):
            self.assertIn(required, source)
        self.assertLess(source.index('OPENIN("DAADRUN")'), source.index("PROCload(ddbChan%"))

    def test_map_and_launch_reside_above_the_resident_allocation(self) -> None:
        source = LOADER.read_text()
        self.assertIn("HIMEM=&7200", source)
        self.assertIn("CALL &7200", source)
        self.assertIn("PROCword(&7301,ddbSize%)", source)
        self.assertIn("PROCword(&7303+7*mapCount%,graphicsSize%)", source)
        self.assertLessEqual(len(assemble_launch()), 0xF0)

    def test_v3_text_loader_requires_standalone_font_and_launches_without_graphics(self):
        source = V3_TEXT_LOADER.read_text()
        for required in (
            'ddb$=game$+"DB":font$="FONT"',
            "fontSize%=EXT#fontChan%",
            'IF fontSize%<>2048 THEN PROCfail("FONT must be exactly 2048 bytes")',
            "?(&7800+i%)=BGET#fontChan%",
            "?&7342=0",
            "PROCword(&7301,ddbSize%)",
            "PROCtransfer(&80,bank%,target%,chunk%,buffer%)",
            "PROCtransfer(0,bank%,target%,chunk%,verify%)",
        ):
            self.assertIn(required, source)
        self.assertNotIn("graphics$", source)
        self.assertEqual(len(re.findall(r"\bINPUT\b", source)), 1)
        self.assertEqual(
            [int(line.split()[0]) for line in source.splitlines()],
            sorted({int(line.split()[0]) for line in source.splitlines()}),
        )
        self.assertLessEqual(len(assemble_launch(V3_TEXT_LOADER)), 0xF0)

    def test_v3_text_launch_passes_ddb_only_and_returns_to_basic(self):
        result = run_launch(False, loader=V3_TEXT_LOADER)
        self.assertEqual(result["commands"], ["LOAD DAADRUN 0E00", "BASIC"])
        self.assertEqual(result["entries"], [(0, 0, 0x73, False)])
        self.assertEqual(result["osbytes"], [126, 0x83])

    def test_checks_do_not_raise_errors_with_basic_v_only_syntax(self) -> None:
        source = LOADER.read_text()
        # BASIC IV accepts ON ERROR, not BASIC V's standalone ERROR n, text.
        self.assertNotRegex(source, r"\bERROR\s+\d+\s*,")
        self.assertEqual(source.count("THEN PROCfail("), 17)
        failure = source.split("DEF PROCfail(message$)", 1)[1].split("ENDPROC", 1)[0]
        self.assertIn("PRINT message$", failure)
        self.assertIn("PROCstop", failure)
        cleanup = source.split("DEF PROCstop", 1)[1].split("ENDPROC", 1)[0]
        for statement in (
            "ON ERROR OFF", "IF ddbChan%<>0 THEN CLOSE#ddbChan%",
            "IF graphicsChan%<>0 THEN CLOSE#graphicsChan%",
            "IF runChan%<>0 THEN CLOSE#runChan%",
            'PRINT "Load stopped; sideways RAM may contain partial data."',
        ):
            self.assertIn(statement, cleanup)
        self.assertRegex(cleanup, r"(?m)^\s*\d+\s+END\s*$")

    def test_missing_runtime_reports_the_filename_before_loading_assets(self) -> None:
        source = LOADER.read_text()
        check = 'IF runChan%=0 THEN PROCfail("Cannot open DAADRUN - copy one language build here")'
        self.assertIn(check, source)
        self.assertLess(source.index('OPENIN("DAADRUN")'), source.index(check))
        self.assertLess(source.index(check), source.index("PROCload(ddbChan%"))
        self.assertIn("REPORT:PRINT", source)  # Retain native MOS error reports.

    def test_launches_both_map_formats_after_basic_is_overwritten(self) -> None:
        for graphics in (False, True):
            with self.subTest(graphics=graphics):
                result = run_launch(graphics)
                self.assertEqual(result["commands"], ["LOAD DAADRUN 0E00", "BASIC"])
                self.assertEqual(result["entries"], [(int(graphics), 0, 0x73, False)])
                self.assertEqual(result["output"], b"")
                self.check_clean_return(result)

    def test_load_failure_restores_vectors_stack_and_a_clean_basic_program(self) -> None:
        result = run_launch(True, load_error=True)
        self.assertEqual(result["entries"], [])
        self.assertIn(b"DAADRUN load/run failed.", result["output"])
        self.assertEqual(result["commands"], ["LOAD DAADRUN 0E00", "BASIC"])
        self.check_clean_return(result)

    def test_handoff_runs_the_real_interpreter_with_both_asset_map_formats(self) -> None:
        bundle = build_bundle(
            (Entry(entry_id=0, kind=0, stream=b"\x00"),),
            (Font(font_id=0, cell_width=6, bitmap=bytes(2048)),),
            default_text_font_id=0,
        )
        for graphics in (None, bundle):
            with self.subTest(graphics=graphics is not None):
                output, *_ = run_interpreter(
                    build_smoke_ddb(), graphics=graphics,
                    launch_image=assemble_launch(),
                )
                self.assertIn(b"NATIVE PATH OK.", output)
                self.assertNotIn(b"failed", output)

    def test_handoff_runs_uploaded_dawn_patrol_and_returns_after_escape(self) -> None:
        data = (ROOT / "attached_assets/DAWNPAT_1796239200584.DDB").read_bytes()
        output, *_, flags = run_interpreter(
            data, keys=b"\0E\rW\r\x1b",
            launch_image=assemble_launch(), capture_flags=True,
        )
        self.assertIn(b"I stand in the castle stables", output)
        self.assertEqual(output.count(b"I am in the castle courtyard."), 2)
        self.assertEqual(flags[38], 1)

    def check_clean_return(self, result: dict) -> None:
        memory = result["memory"]
        self.assertEqual(bytes(memory[0x202:0x204]), b"\x34\xab")
        self.assertEqual(bytes(memory[0xE00:0xE02]), b"\x0d\xff")
        self.assertEqual(bytes(memory[0x1900:0x1902]), b"\x0d\xff")
        self.assertEqual(bytes(memory[ASSET_MAP:ASSET_MAP + 61]), result["mapping"])
        self.assertEqual(result["osbytes"], [126, 0x83])
        self.assertEqual(result["sp"], 0xFD)


if __name__ == "__main__":
    unittest.main()
