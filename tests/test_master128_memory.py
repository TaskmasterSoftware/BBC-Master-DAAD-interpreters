import unittest

from tools.master128_memory import (
    BANK_SIZE,
    Master128Profile,
    MemoryMapError,
    plan_assets,
    usable_banks,
)


class Master128ProfileTests(unittest.TestCase):
    def test_mode_132_profile_reserves_font_at_top_of_main_ram(self) -> None:
        profile = Master128Profile()
        profile.validate()
        self.assertEqual(profile.page, 0x0E00)
        self.assertEqual(profile.himem, 0x8000)
        self.assertEqual(profile.active_font_base, 0x7800)
        self.assertEqual(profile.interpreter_workspace_capacity, 0x6A00)

    def test_usable_banks_apply_detected_and_operator_masks(self) -> None:
        self.assertEqual(usable_banks(0x0F, 0x02, 12, 0x04), (4, 7))

    def test_language_rom_is_excluded_when_it_is_in_a_candidate_slot(self) -> None:
        self.assertEqual(usable_banks(0x0F, language_rom=6), (4, 5, 7))

    def test_low_ddb_and_high_graphics_share_a_bank_without_overlap(self) -> None:
        layout = plan_assets(12_000, 4_000, (4,))
        self.assertEqual(
            [(part.bank, part.bank_offset, part.length) for part in layout.ddb],
            [(4, 0, 12_000)],
        )
        self.assertEqual(
            [(part.bank, part.bank_offset, part.length) for part in layout.graphics],
            [(4, 12_384, 4_000)],
        )
        self.assertLessEqual(layout.ddb[0].bank_end, layout.graphics[0].bank_offset)

    def test_split_assets_keep_file_offsets_and_bank_bounds(self) -> None:
        layout = plan_assets(20_000, 10_000, (4, 5, 6))
        self.assertEqual(
            [(part.file_offset, part.bank, part.bank_offset, part.length) for part in layout.ddb],
            [(0, 4, 0, BANK_SIZE), (BANK_SIZE, 5, 0, 3_616)],
        )
        self.assertEqual(
            [(part.file_offset, part.bank, part.bank_offset, part.length) for part in layout.graphics],
            [(0, 6, BANK_SIZE - 10_000, 10_000)],
        )
        self.assertEqual(layout.free_bytes, 19_152)
        for part in (*layout.ddb, *layout.graphics):
            self.assertLessEqual(part.bank_end, BANK_SIZE)

    def test_graphics_can_continue_below_a_partially_used_high_bank(self) -> None:
        layout = plan_assets(20_000, 20_000, (4, 5, 6))
        self.assertEqual(
            [(part.file_offset, part.bank, part.bank_offset, part.length) for part in layout.graphics],
            [(0, 6, 0, BANK_SIZE), (BANK_SIZE, 5, BANK_SIZE - 3_616, 3_616)],
        )

    def test_capacity_overflow_is_rejected(self) -> None:
        with self.assertRaisesRegex(MemoryMapError, "exceed"):
            plan_assets(40_000, 30_000, (4, 5, 6, 7))

    def test_raster_loader_appends_graphics_after_ddb_and_skips_excluded_bank(self) -> None:
        layout = plan_assets(20_000, 21_284, (4, 6, 7), graphics_after_ddb=True)
        self.assertEqual(
            [(p.file_offset, p.bank, p.bank_offset, p.length) for p in layout.graphics],
            [(0, 6, 3616, 12768), (12768, 7, 0, 8516)],
        )
        self.assertEqual(
            [(p.bank, p.bank_offset, p.length) for p in layout.free_ranges],
            [(7, 8516, 7868)],
        )

    def test_raster_loader_exact_boundary_and_empty_asset_placements(self) -> None:
        for ddb, graphics, expected in (
            (16384, 1, [(0, 5, 0, 1)]),
            (0, 16385, [(0, 4, 0, 16384), (16384, 5, 0, 1)]),
            (32768, 0, []),
            (0, 0, []),
        ):
            with self.subTest(ddb=ddb, graphics=graphics):
                layout = plan_assets(ddb, graphics, (4, 5), graphics_after_ddb=True)
                self.assertEqual(
                    [(p.file_offset, p.bank, p.bank_offset, p.length) for p in layout.graphics],
                    expected,
                )

    def test_free_ranges_partition_banks_with_asset_extents(self) -> None:
        sizes = (0, 1, BANK_SIZE - 1, BANK_SIZE, BANK_SIZE + 1, 20_000, 65_535)
        for mask in range(16):
            banks = usable_banks(mask)
            for ddb_size in sizes:
                for graphics_size in sizes:
                    if ddb_size + graphics_size > len(banks) * BANK_SIZE:
                        continue
                    with self.subTest(banks=banks, ddb=ddb_size, graphics=graphics_size):
                        layout = plan_assets(ddb_size, graphics_size, banks)
                        gaps = layout.free_ranges
                        self.assertEqual(sum(gap.length for gap in gaps), layout.free_bytes)
                        self.assertEqual(
                            [(gap.bank, gap.bank_offset) for gap in gaps],
                            sorted((gap.bank, gap.bank_offset) for gap in gaps),
                        )
                        for gap in gaps:
                            self.assertGreater(gap.length, 0)
                            self.assertEqual(gap.bank_address, 0x8000 + gap.bank_offset)
                        for bank in banks:
                            parts = sorted(
                                (part for part in (*layout.ddb, *layout.graphics, *gaps)
                                 if part.bank == bank),
                                key=lambda part: part.bank_offset,
                            )
                            offset = 0
                            for part in parts:
                                self.assertEqual(part.bank_offset, offset)
                                offset = part.bank_end
                            self.assertEqual(offset, BANK_SIZE)

    def test_invalid_masks_and_bank_order_are_rejected(self) -> None:
        with self.assertRaises(MemoryMapError):
            usable_banks(16)
        with self.assertRaisesRegex(MemoryMapError, "ascending"):
            plan_assets(1, 1, (5, 4))


if __name__ == "__main__":
    unittest.main()
