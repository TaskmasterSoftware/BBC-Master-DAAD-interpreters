"""BBC B+ 128 runtime memory profile and sideways-RAM asset budget."""

from __future__ import annotations

from dataclasses import dataclass

from .master128_memory import (
    BANK_SIZE,
    Master128AssetMap,
    MemoryMapError,
    plan_assets,
    usable_banks,
)

CODE_BANK_BASE = 0x8000
CODE_BANK_SIZE = BANK_SIZE
ENTRY_BASE = 0x0E00
WORKSPACE_BASE = 0x0E20
WORKSPACE_END = 0x2100
LOWCODE_BASE = 0x2100
LOWCODE_END = 0x23FE
FONT_BASE = 0x2400
FONT_SIZE = 0x0800
SCREEN_BASE = 0x3000
SCREEN_END = 0x8000
BANK_ARGUMENTS = (0x23FE, 0x23FF)
NATIVE_RAM_BANKS = (0, 1, 12, 13)
EXPANSION_RAM_BANKS = (4, 5, 6, 7)
VALID_RAM_BANKS = (0, 1, 4, 5, 6, 7, 12, 13)


@dataclass(frozen=True)
class BPlus128AssetLayout:
    """One interpreter bank and extents in the remaining sideways RAM."""

    resident_bank: int
    asset_banks: tuple[int, ...]
    assets: Master128AssetMap

    @property
    def asset_capacity(self) -> int:
        return len(self.asset_banks) * BANK_SIZE


def plan_bplus128_assets(
    ddb_size: int,
    graphics_size: int,
    free_banks: tuple[int, ...] | list[int],
    *,
    xmessages_size: int = 0,
) -> BPlus128AssetLayout:
    """Reserve the first free SWR bank for code and plan assets in the rest."""
    banks = tuple(free_banks)
    if len(banks) < 2:
        raise MemoryMapError("B+ 128 requires a code bank and at least one asset bank")
    if any(
        isinstance(bank, bool) or not isinstance(bank, int) or bank not in VALID_RAM_BANKS
        for bank in banks
    ) or tuple(sorted(set(banks))) != banks:
        raise MemoryMapError(
            "B+ 128 free banks must be unique ascending IDs in 0, 1, 4..7, 12, 13"
        )
    resident_bank = banks[0]
    asset_banks = banks[1:]
    assets = plan_assets(
        ddb_size,
        graphics_size,
        asset_banks,
        graphics_after_ddb=True,
        xmessages_size=xmessages_size,
        allowed_banks=VALID_RAM_BANKS,
    )
    return BPlus128AssetLayout(resident_bank, asset_banks, assets)


__all__ = [
    "BANK_ARGUMENTS",
    "CODE_BANK_BASE",
    "CODE_BANK_SIZE",
    "ENTRY_BASE",
    "EXPANSION_RAM_BANKS",
    "FONT_BASE",
    "FONT_SIZE",
    "LOWCODE_BASE",
    "LOWCODE_END",
    "NATIVE_RAM_BANKS",
    "SCREEN_BASE",
    "SCREEN_END",
    "VALID_RAM_BANKS",
    "WORKSPACE_BASE",
    "WORKSPACE_END",
    "BPlus128AssetLayout",
    "MemoryMapError",
    "plan_bplus128_assets",
    "usable_banks",
]
