"""Structural checks for the maintained native CondAct checklist.

These check completeness and presentation, not whether a human-audited
implementation status is semantically correct.
"""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
CHECKLIST = ROOT / "docs" / "daad-condact-status.md"
OPCODE_NAMES = """
AT NOTAT ATGT ATLT PRESENT ABSENT WORN NOTWORN
CARRIED NOTCARR CHANCE ZERO NOTZERO EQ GT LT
ADJECT1 ADVERB SFX DESC QUIT END DONE OK
ANYKEY SAVE LOAD DPRINT DISPLAY CLS DROPALL AUTOG
AUTOD AUTOW AUTOR PAUSE SYNONYM GOTO MESSAGE REMOVE
GET DROP WEAR DESTROY CREATE SWAP PLACE SET
CLEAR PLUS MINUS LET NEWLINE PRINT SYSMESS ISAT
SETCO SPACE HASAT HASNAT LISTOBJ EXTERN RAMSAVE RAMLOAD
BEEP PAPER INK BORDER PREP NOUN2 ADJECT2 ADD
SUB PARSE LISTAT PROCESS SAME MES WINDOW NOTEQ
NOTSAME MODE WINAT TIME PICTURE DOALL MOUSE GFX
ISNOTAT WEIGH PUTIN TAKEOUT NEWTEXT ABILITY WEIGHT RANDOM
INPUT SAVEAT BACKAT PRINTAT WHATO CALL PUTO NOTDONE
AUTOP AUTOT MOVE WINSIZE REDO CENTRE EXIT INKEY
BIGGER SMALLER ISDONE ISNDONE SKIP RESTART TAB COPYOF
XMES COPYOO INDIR COPYFO SETAT COPYFF COPYBF RESET
""".split()


class CondactStatusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.markdown = CHECKLIST.read_text()
        self.rows = re.findall(
            r"^\| (\d+) \| ([A-Z0-9_]+) \| ([^|]+) \| ([^|]+) \| (.+) \|$",
            self.markdown,
            flags=re.MULTILINE,
        )

    def test_every_native_opcode_is_listed_once_in_numeric_order(self) -> None:
        self.assertEqual([int(row[0]) for row in self.rows], list(range(128)))
        self.assertEqual([row[1] for row in self.rows], OPCODE_NAMES)

    def test_each_opcode_has_a_status_version_scope_and_notes(self) -> None:
        statuses = {
            "Fully implemented",
            "Partially implemented",
            "Unimplemented",
        }
        for opcode, name, version, status, notes in self.rows:
            with self.subTest(opcode=opcode, name=name):
                self.assertIn(status, statuses)
                self.assertTrue(notes.strip())
                if int(opcode) in (120, 122, 124):
                    self.assertEqual(version, "V3; older internal slot")
                else:
                    self.assertEqual(version, "Core")

    def test_inkey_status_documents_the_supported_key_result(self) -> None:
        row = next(row for row in self.rows if row[0] == "111")
        self.assertEqual(row[1], "INKEY")
        self.assertEqual(row[3], "Fully implemented")
        self.assertIn("one centisecond", row[4])
        self.assertIn("Flag 60", row[4])
        self.assertIn("Flag 61", row[4])

    def test_local_reference_links_exist(self) -> None:
        links = re.findall(r"\]\(([^)]+)\)", self.markdown)
        for link in links:
            if "://" in link or link.startswith("#"):
                continue
            with self.subTest(link=link):
                self.assertTrue((CHECKLIST.parent / link.split("#", 1)[0]).is_file())

    def test_runtime_readme_links_to_the_checklist(self) -> None:
        readme = (ROOT / "src/master128/README.md").read_text()
        self.assertIn("../../docs/daad-condact-status.md", readme)


if __name__ == "__main__":
    unittest.main()
