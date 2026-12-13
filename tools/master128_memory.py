"""Master 128 memory profile and bank-aware DAAD resource placement."""

from __future__ import annotations

from dataclasses import dataclass

BANK_BASE = 0x8000
BANK_SIZE = 0x4000
BANK_COUNT = 4
BANK_MASK = 0x0F
MAX_RESOURCE_SIZE = 0xFFFF


class MemoryMapError(ValueError):
    """Raised when a requested resource layout cannot fit safely."""


@dataclass(frozen=True)
class Master128Profile:
    """Initial MODE 132 profile; addresses are BBC CPU addresses."""

    page: int = 0x0E00
    himem: int = 0x8000
    active_font_base: int = 0x7800
    active_font_size: int = 0x0800

    @property
    def interpreter_workspace_limit(self) -> int:
        """Exclusive upper bound before the reserved active-font slot."""
        return self.active_font_base

    @property
    def interpreter_workspace_capacity(self) -> int:
        """Budget between the observed BASIC PAGE and the font reservation."""
        return self.interpreter_workspace_limit - self.page

    def validate(self) -> None:
        if not 0 <= self.page < self.active_font_base:
            raise MemoryMapError("PAGE must be below the active-font slot")
        if self.active_font_base + self.active_font_size != self.himem:
            raise MemoryMapError("the active-font slot must end at MODE 132 HIMEM")
        if self.active_font_size != 2048:
            raise MemoryMapError("the v1 active-font slot must be 2,048 bytes")


@dataclass(frozen=True)
class ResourceExtent:
    """A file-offset range stored at one sideways-RAM bank offset."""

    file_offset: int
    bank: int
    bank_offset: int
    length: int

    @property
    def bank_address(self) -> int:
        return BANK_BASE + self.bank_offset

    @property
    def file_end(self) -> int:
        return self.file_offset + self.length

    @property
    def bank_end(self) -> int:
        return self.bank_offset + self.length


@dataclass(frozen=True)
class FreeRange:
    """Unused bank bytes; the end offset is exclusive."""

    bank: int
    bank_offset: int
    length: int

    @property
    def bank_address(self) -> int:
        return BANK_BASE + self.bank_offset

    @property
    def bank_end(self) -> int:
        return self.bank_offset + self.length


@dataclass(frozen=True)
class Master128AssetMap:
    """DDB and graphics extents across sideways RAM."""

    banks: tuple[int, ...]
    ddb_size: int
    graphics_size: int
    ddb: tuple[ResourceExtent, ...]
    graphics: tuple[ResourceExtent, ...]
    xmessages_size: int = 0
    xmessages: tuple[ResourceExtent, ...] = ()

    @property
    def capacity(self) -> int:
        return len(self.banks) * BANK_SIZE

    @property
    def free_bytes(self) -> int:
        return self.capacity - self.ddb_size - self.graphics_size - self.xmessages_size

    @property
    def free_ranges(self) -> tuple[FreeRange, ...]:
        """Complement asset extents in each usable bank, in bank/offset order."""
        ranges: list[FreeRange] = []
        for bank in self.banks:
            offset = 0
            occupied = sorted(
                (extent for extent in (*self.ddb, *self.graphics, *self.xmessages)
                 if extent.bank == bank),
                key=lambda extent: extent.bank_offset,
            )
            for extent in occupied:
                if offset < extent.bank_offset:
                    ranges.append(FreeRange(bank, offset, extent.bank_offset - offset))
                offset = extent.bank_end
            if offset < BANK_SIZE:
                ranges.append(FreeRange(bank, offset, BANK_SIZE - offset))
        return tuple(ranges)


def usable_banks(
    ram_mask: int,
    pseudo_data_mask: int = 0,
    language_rom: int | None = None,
    occupied_mask: int = 0,
) -> tuple[int, ...]:
    """Return safe-to-consider RAM slots 4..7, in ascending allocation order.

    ``occupied_mask`` is supplied by the operator for live software not
    represented by the MOS pseudo-data mask. It uses bit 0 for ROM 4 through
    bit 3 for ROM 7.
    """
    masks = {
        "RAM mask": ram_mask,
        "pseudo-data mask": pseudo_data_mask,
        "occupied mask": occupied_mask,
    }
    for name, value in masks.items():
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= BANK_MASK:
            raise MemoryMapError(f"{name} must be an integer mask in 0..15")

    available = ram_mask & ~pseudo_data_mask & ~occupied_mask & BANK_MASK
    if language_rom is not None:
        if isinstance(language_rom, bool) or not isinstance(language_rom, int) or not 0 <= language_rom <= 255:
            raise MemoryMapError("language ROM must be an integer in 0..255")
        if 4 <= language_rom <= 7:
            available &= ~(1 << (language_rom - 4))

    return tuple(bank for bank in range(4, 8) if available & (1 << (bank - 4)))


def _check_size(size: int, name: str) -> None:
    if isinstance(size, bool) or not isinstance(size, int) or not 0 <= size <= MAX_RESOURCE_SIZE:
        raise MemoryMapError(f"{name} size must be an integer in 0..65535")


def _allocate_low(
    size: int, banks: tuple[int, ...], base: int = 0,
) -> tuple[ResourceExtent, ...]:
    extents: list[ResourceExtent] = []
    remaining = size
    file_offset = 0
    for page, bank in enumerate(banks):
        if (page + 1) * BANK_SIZE <= base:
            continue
        bank_offset = max(0, base - page * BANK_SIZE)
        length = min(remaining, BANK_SIZE - bank_offset)
        if length:
            extents.append(ResourceExtent(file_offset, bank, bank_offset, length))
            remaining -= length
            file_offset += length
    if remaining:
        raise MemoryMapError("DDB does not fit in the available sideways RAM")
    return tuple(extents)


def _allocate_high(
    size: int,
    banks: tuple[int, ...],
    low_extents: tuple[ResourceExtent, ...],
) -> tuple[ResourceExtent, ...]:
    low_used = {extent.bank: extent.bank_end for extent in low_extents}
    extents: list[ResourceExtent] = []
    remaining = size
    file_offset = 0
    for bank in reversed(banks):
        available = BANK_SIZE - low_used.get(bank, 0)
        length = min(remaining, available)
        if length:
            bank_offset = BANK_SIZE - length
            if bank_offset < low_used.get(bank, 0):
                raise MemoryMapError("graphics allocation overlaps the DDB")
            extents.append(ResourceExtent(file_offset, bank, bank_offset, length))
            remaining -= length
            file_offset += length
    if remaining:
        raise MemoryMapError("graphics bundle does not fit beside the DDB")
    return tuple(extents)


def plan_assets(
    ddb_size: int,
    graphics_size: int,
    banks: tuple[int, ...] | list[int],
    *,
    graphics_after_ddb: bool = False,
    xmessages_size: int = 0,
    allowed_banks: tuple[int, ...] | frozenset[int] | set[int] | range = range(4, 8),
) -> Master128AssetMap:
    """Plan a layout; opt into the raster BASIC loader's sequential placement.

    The default retains the original top-down graphics allocation for callers
    that use that memory policy. The raster loader appends GR directly to DDB.
    """
    _check_size(ddb_size, "DDB")
    _check_size(graphics_size, "graphics")
    _check_size(xmessages_size, "XMessages")
    if xmessages_size and not graphics_after_ddb:
        raise MemoryMapError("XMessages require sequential DDB/graphics/message placement")
    ordered_banks = tuple(banks)
    allowed = frozenset(
        bank for bank in allowed_banks
        if not isinstance(bank, bool) and isinstance(bank, int)
    )
    if len(set(ordered_banks)) != len(ordered_banks):
        raise MemoryMapError("sideways-RAM banks must not be repeated")
    if any(isinstance(bank, bool) or not isinstance(bank, int) or bank not in allowed for bank in ordered_banks):
        if allowed == frozenset(range(4, 8)):
            raise MemoryMapError("sideways-RAM bank IDs must be in 4..7")
        raise MemoryMapError(f"sideways-RAM bank IDs must be in {sorted(allowed)}")
    if tuple(sorted(ordered_banks)) != ordered_banks:
        raise MemoryMapError("sideways-RAM banks must be supplied in ascending order")
    total = ddb_size + graphics_size + xmessages_size
    if total > len(ordered_banks) * BANK_SIZE:
        raise MemoryMapError("DDB, graphics and XMessages exceed the available sideways-RAM capacity")
    if xmessages_size and total > MAX_RESOURCE_SIZE:
        raise MemoryMapError("combined V3 assets exceed the 65535-byte extent address space")

    ddb = _allocate_low(ddb_size, ordered_banks)
    graphics = (
        _allocate_low(graphics_size, ordered_banks, ddb_size)
        if graphics_after_ddb else _allocate_high(graphics_size, ordered_banks, ddb)
    )
    xmessages = _allocate_low(xmessages_size, ordered_banks, ddb_size + graphics_size)
    return Master128AssetMap(
        ordered_banks, ddb_size, graphics_size, ddb, graphics,
        xmessages_size, xmessages,
    )
