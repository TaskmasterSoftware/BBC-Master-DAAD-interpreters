import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "src" / "master128"))

import check_master128_budget as budget


class Master128BudgetTests(unittest.TestCase):
    def make_map(self, code_address: int = budget.RESIDENT_START,
                 snapshot_size: int = 512, parser_size: int = 256) -> str:
        sizes = {
            "CODE": 0x1000,
            "TABLES": 0x100,
            "FLAGS": 0x100,
            "OBJECTS": 0xFF,
            "PARSER": parser_size,
            "IOBUF": 0x100,
            "PROCESS_STACK": 0x58,
            "PROCESS_CONTINUATIONS": 0x16,
            "RUNTIME_ARGS": 5,
            "RAM_SNAPSHOT": snapshot_size,
        }
        lines = ["Segment list:", "-------------"]
        address = budget.RESIDENT_START
        for name, size in sizes.items():
            if name == "CODE":
                address = code_address
            lines.append(
                f"{name:22s} {address:06X} {address + size - 1:06X} "
                f"{size:06X} 00001"
            )
            if name == "CODE":
                address = budget.RESIDENT_START + size
            elif address != budget.RESIDENT_START:
                address += size
        return "\n".join(lines) + "\n"

    def run_budget_check(self, map_text: str) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as directory:
            map_path = Path(directory) / "renderer.map"
            map_path.write_text(map_text, encoding="utf-8")
            output = io.StringIO()
            with patch.object(sys, "argv", ["check_master128_budget.py", str(map_path)]):
                with contextlib.redirect_stdout(output):
                    try:
                        result = budget.main()
                    except SystemExit as exc:
                        result = exc.code if isinstance(exc.code, int) else 1
                        if exc.code:
                            output.write(str(exc.code))
            return result, output.getvalue()

    def test_reports_renderer_sizes_and_protected_memory_ranges(self) -> None:
        result, output = self.run_budget_check(self.make_map())

        self.assertEqual(result, 0)
        self.assertIn("MODE 129 renderer-enabled image:", output)
        self.assertIn("CODE HEADROOM", output)
        self.assertIn("GROWTH RESERVE", output)
        self.assertIn("&6200-&71FF", output)
        self.assertIn("LOADER RESERVE", output)
        self.assertIn("&7200-&77FF", output)
        self.assertIn("ACTIVE FONT", output)
        self.assertIn("&7800-&7FFF", output)

    def test_rejects_code_placed_in_the_growth_reserve(self) -> None:
        result, output = self.run_budget_check(self.make_map(code_address=0x6200))

        self.assertNotEqual(result, 0)
        self.assertIn("exceeds the resident allocation ending at &61FF", output)

    def test_counts_snapshot_as_workspace_and_limits_it_to_512_bytes(self) -> None:
        result, output = self.run_budget_check(self.make_map(snapshot_size=513))
        self.assertNotEqual(result, 0)
        self.assertIn("RAM_SNAPSHOT uses 513 bytes; its limit is 512", output)

    def test_snapshot_also_counts_against_the_combined_state_budget(self) -> None:
        result, output = self.run_budget_check(self.make_map(parser_size=1100))
        self.assertNotEqual(result, 0)
        self.assertIn("DAAD and parser state use 2123 bytes; limit is 2048", output)


if __name__ == "__main__":
    unittest.main()
