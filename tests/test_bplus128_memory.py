from __future__ import annotations

from pathlib import Path
import unittest

from tools.bplus128_memory import (
    BANK_ARGUMENTS,
    CODE_BANK_BASE,
    CODE_BANK_SIZE,
    EXPANSION_RAM_BANKS,
    FONT_BASE,
    FONT_SIZE,
    LOWCODE_BASE,
    LOWCODE_END,
    NATIVE_RAM_BANKS,
    SCREEN_BASE,
    SCREEN_END,
    VALID_RAM_BANKS,
    WORKSPACE_BASE,
    WORKSPACE_END,
    MemoryMapError,
    plan_bplus128_assets,
    usable_banks,
)
from tools.master128_memory import plan_assets
from tools.build_bplus128_smoke_disks import (
    bplus_ddb,
    prepend_raster_picture_action,
)
from tools.build_master128_xmes_package import build_demo


class BPlus128MemoryProfileTests(unittest.TestCase):
    def test_platform_regions_do_not_overlap(self) -> None:
        self.assertEqual(CODE_BANK_BASE, 0x8000)
        self.assertEqual(CODE_BANK_SIZE, 0x4000)
        self.assertLess(WORKSPACE_BASE, WORKSPACE_END)
        self.assertEqual(WORKSPACE_END, LOWCODE_BASE)
        self.assertLess(LOWCODE_BASE, LOWCODE_END)
        self.assertEqual(LOWCODE_END, FONT_BASE - 2)
        self.assertEqual(FONT_BASE + FONT_SIZE, 0x2C00)
        self.assertLess(FONT_BASE + FONT_SIZE, SCREEN_BASE)
        self.assertEqual(SCREEN_END - SCREEN_BASE, 0x5000)
        self.assertEqual(BANK_ARGUMENTS, (0x23FE, 0x23FF))

    def test_usable_banks_respects_ram_and_occupied_roms(self) -> None:
        self.assertEqual(usable_banks(0b1111, occupied_mask=0b0010), (4, 6, 7))
        self.assertEqual(usable_banks(0b1111, language_rom=6), (4, 5, 7))

    def test_four_free_banks_reserve_one_and_offer_48k_for_assets(self) -> None:
        layout = plan_bplus128_assets(12000, 25000, (4, 5, 6, 7), xmessages_size=7000)
        self.assertEqual(layout.resident_bank, 4)
        self.assertEqual(layout.asset_banks, (5, 6, 7))
        self.assertEqual(layout.asset_capacity, 3 * 16384)
        self.assertEqual(layout.assets.free_bytes, layout.asset_capacity - 44000)

    def test_native_three_bank_beebem_layout_offers_32k_for_assets(self) -> None:
        layout = plan_bplus128_assets(12000, 15000, (0, 1, 12), xmessages_size=3000)
        self.assertEqual(layout.resident_bank, 0)
        self.assertEqual(layout.asset_banks, (1, 12))
        self.assertEqual(layout.asset_capacity, 2 * 16384)
        self.assertEqual(layout.assets.free_bytes, layout.asset_capacity - 30000)
        self.assertEqual(
            [(part.file_offset, part.bank, part.bank_offset, part.length) for part in layout.assets.ddb],
            [(0, 1, 0, 12000)],
        )
        self.assertEqual(
            [(part.file_offset, part.bank, part.bank_offset, part.length) for part in layout.assets.graphics],
            [(0, 1, 12000, 4384), (4384, 12, 0, 10616)],
        )
        self.assertEqual(
            [(part.file_offset, part.bank, part.bank_offset, part.length) for part in layout.assets.xmessages],
            [(0, 12, 10616, 3000)],
        )
        self.assertEqual(
            [(gap.bank, gap.bank_offset, gap.length) for gap in layout.assets.free_ranges],
            [(12, 13616, 2768)],
        )
        with self.assertRaisesRegex(MemoryMapError, "available sideways.RAM capacity"):
            plan_bplus128_assets(20000, 13000, (0, 1, 12))

    def test_native_four_bank_layout_offers_48k_for_assets(self) -> None:
        self.assertEqual(NATIVE_RAM_BANKS, (0, 1, 12, 13))
        self.assertEqual(EXPANSION_RAM_BANKS, (4, 5, 6, 7))
        self.assertEqual(VALID_RAM_BANKS, (0, 1, 4, 5, 6, 7, 12, 13))
        layout = plan_bplus128_assets(12000, 25000, (0, 1, 12, 13), xmessages_size=7000)
        self.assertEqual(layout.resident_bank, 0)
        self.assertEqual(layout.asset_banks, (1, 12, 13))
        self.assertEqual(layout.asset_capacity, 3 * 16384)
        self.assertEqual(layout.assets.free_bytes, layout.asset_capacity - 44000)
        self.assertEqual(
            [(part.file_offset, part.bank, part.bank_offset, part.length) for part in layout.assets.ddb],
            [(0, 1, 0, 12000)],
        )
        self.assertEqual(
            [(part.file_offset, part.bank, part.bank_offset, part.length) for part in layout.assets.graphics],
            [(0, 1, 12000, 4384), (4384, 12, 0, 16384), (20768, 13, 0, 4232)],
        )
        self.assertEqual(
            [(part.file_offset, part.bank, part.bank_offset, part.length) for part in layout.assets.xmessages],
            [(0, 13, 4232, 7000)],
        )

    def test_invalid_bplus_bank_ids_and_order_are_rejected(self) -> None:
        for invalid in (
            (0, 2),
            (0, 3),
            (1, 8),
            (12, 14),
            (12, 15),
            (-1, 0),
            (0, 16),
            (False, 1),
            (0, True),
            (0, 0, 1),
            (12, 1, 0),
            (1, 0, 12),
        ):
            with self.subTest(banks=invalid):
                with self.assertRaises(MemoryMapError):
                    plan_bplus128_assets(100, 0, invalid)

    def test_master128_plan_assets_still_rejects_native_bplus_slots(self) -> None:
        for banks in ((0, 1, 12), (0, 1, 12, 13), (12, 13)):
            with self.subTest(banks=banks):
                with self.assertRaisesRegex(MemoryMapError, r"4\.\.7"):
                    plan_assets(100, 0, banks)

    def test_one_asset_bank_fails_when_combined_assets_exceed_16k(self) -> None:
        with self.assertRaisesRegex(MemoryMapError, "available sideways.RAM capacity"):
            plan_bplus128_assets(12000, 5000, (4, 5))

    def test_a_single_free_bank_cannot_hold_code_and_assets(self) -> None:
        with self.assertRaisesRegex(MemoryMapError, "code bank and at least one asset bank"):
            plan_bplus128_assets(100, 0, (4,))

    def test_raster_smoke_insertion_keeps_process_pointers_valid(self) -> None:
        original = bplus_ddb(build_demo()[0])
        updated = prepend_raster_picture_action(original)
        old_table = int.from_bytes(original[10:12], "little") - 0x8400
        new_table = int.from_bytes(updated[10:12], "little") - 0x8400
        old_entry = int.from_bytes(original[old_table:old_table + 2], "little") - 0x8400
        new_entry = int.from_bytes(updated[new_table:new_table + 2], "little") - 0x8400
        action = int.from_bytes(updated[new_entry + 2:new_entry + 4], "little") - 0x8400
        self.assertEqual(len(updated), len(original) + 4)
        self.assertEqual(new_table, old_table + 4)
        self.assertEqual(new_entry, old_entry + 4)
        self.assertEqual(updated[action:action + 4], bytes((84, 0, 28, 0)))
        self.assertEqual(
            int.from_bytes(updated[32:34], "little"),
            int.from_bytes(original[32:34], "little") + 4,
        )

    def test_bplus_loader_uses_real_mos200_safe_transfer_and_probe(self) -> None:
        root = Path(__file__).resolve().parents[1]
        source = (root / "src/master128/bplus128_asset_loader.bas").read_text(encoding="ascii")
        self.assertNotIn("?&FE30=", source)
        self.assertNotIn("PROCosbyte(&44", source)
        self.assertNotIn("PROCosbyte(&45", source)
        self.assertIn("PROCosbyte(&83,0,0):IF X%+256*Y%>&2100", source)
        self.assertIn("PROCprobeBank(", source)
        self.assertIn("PROCprobeBank(0):PROCprobeBank(1):PROCprobeBank(12):PROCprobeBank(13)", source)
        self.assertIn("DEF PROCmakeHelpers", source)
        self.assertIn("P%=&2E00", source)
        self.assertIn("CLOSE#ddbChan%", source)
        self.assertIn("CLOSE#runChan%", source)
        self.assertIn('EQUS "TAPE":EQUB 13', source)
        self.assertIn('EQUS "DISC":EQUB 13', source)
        self.assertIn("LDA #&83:JSR &FFF4:STY &2D52", source)
        self.assertIn("LDA &2D42:CMP #&30:BCS skippage", source)

        interpreter = (root / "src/master128/master128_interpreter.s").read_text(encoding="utf-8")
        self.assertIn(
            "bplus_start:\n"
            "    pha\n"
            "    lda BPLUS_RESIDENT_BANK\n"
            "    sta BPLUS_ACTIVE_BANK\n"
            "    sta $F4\n"
            "    sta $FE30",
            interpreter,
        )
        self.assertIn(
            "@inside_extent:\n"
            "    lda extent_bank\n"
            ".if DAAD_BPLUS128\n"
            "    cmp #16\n"
            "    jcs @bad\n"
            ".else\n"
            "    cmp #4\n"
            "    jcc @bad\n"
            "    cmp #8\n"
            "    jcs @bad\n"
            ".endif",
            interpreter,
        )

        font_inc = (root / "src/master128/master128_text_font.inc").read_text(encoding="utf-8")
        self.assertIn(
            "restore_game_text_font:\n"
            "    jsr flush_text_word\n"
            "    lda text_font_active\n"
            "    beq @done\n"
            ".if DAAD_BPLUS128\n"
            "    lda #20\n"
            ".else\n"
            "    lda #25\n"
            ".endif",
            font_inc,
        )


if __name__ == "__main__":
    unittest.main()
