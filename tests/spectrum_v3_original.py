"""Process-level probes of pinned Spectrum V3 originals.

No opcode handler is stubbed. Screen output, modal input and the main line
editor are service boundaries; this is not a full-machine or editor test.
"""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from z80 import Z80Machine


@dataclass(frozen=True)
class V3Reference:
    filename: str
    digest: str
    table: int
    flags: int
    line_buffer: int
    parser_pointer: int
    parse_editor: int
    modal_editor: int
    text: int
    flush: int
    draw: int
    window: int
    default_window: int


REFERENCES = {
    "english": V3Reference(
        "DS128KE3_1796410369504.BIN",
        "6e3332b28fb10f6b9ff9e94ff96de4b1942440980fbe235c73b5dfa21a12c043",
        0x6B2B, 0x7D5B, 0x7F5B, 0x7C94, 0x7439, 0x7463,
        0x77EF, 0x7937, 0x7985, 0x7D42, 0x7CA1,
    ),
    "spanish": V3Reference(
        "DS128KS3_1796410369503.BIN",
        "ae49d93624b1c77e85688c85a2e1431731a8283c62d6ea5a7e273559000e864c",
        0x6B2F, 0x7E2E, 0x802E, 0x7D65, 0x74A5, 0x74CF,
        0x78C0, 0x7A08, 0x7A56, 0x7E15, 0x7D72,
    ),
}


@dataclass(frozen=True)
class V3Result:
    output: bytes
    flags: bytes
    objects: bytes
    game_error: int | None
    restarts: int
    exited: bool
    lines_read: int


def run_v3_original(data, *, profile="english", lines=(), confirmations=(),
                    xmessages=None):
    ref = REFERENCES[profile]
    image = (Path(__file__).resolve().parents[1] /
             "attached_assets" / ref.filename).read_bytes()
    if sha256(image).hexdigest() != ref.digest:
        raise ValueError("unrecognized Spectrum V3 reference")
    if (data[0] != 3 or data[1] != 0x10
            or (xmessages is None and data[8:10] != bytes(2))
            or not 60 <= len(data) < 0x6C00):
        raise ValueError("probe requires an uncompressed Spectrum V3 DDB")
    # Pin independently observed startup and dispatcher addresses.
    assert image[0x126:0x129] == b"\xcd\x99\x64"
    assert image[0x4F8:0x4FB] == b"\x21" + ref.table.to_bytes(2, "little")
    assert image[ref.text - 0x6000:ref.text - 0x6000 + 6] == (
        b"\xdd\xe5\xdd\x21" + ref.flags.to_bytes(2, "little"))
    cpu = Z80Machine()
    cpu.set_memory_block(0x6000, image)
    cpu.set_memory_block(0x8400, data)
    memory = cpu.memory
    memory[ref.flags:ref.flags + 512] = bytes(512)
    memory[ref.flags + 29] = 128
    memory[ref.flags - 6] = ord("_")
    start = int.from_bytes(data[24:26], "little") - 0x8400
    objects = ref.flags + 256
    memory[objects:objects + data[3]] = data[start:start + data[3]]
    memory[objects + data[3]] = 255
    memory[ref.line_buffer] = 13
    memory[ref.parser_pointer:ref.parser_pointer + 2] = (
        ref.line_buffer.to_bytes(2, "little"))
    memory[ref.window:ref.window + 16] = (
        memory[ref.default_window:ref.default_window + 16])
    # XMES switches C000-FFFF, so its native stack must stay in fixed RAM.
    cpu.ix, cpu.iy, cpu.pc = ref.flags, 0x5C3A, 0x6499
    cpu.sp = 0xB800 if xmessages is not None else 0xF400
    memory[cpu.sp:cpu.sp + 2] = b"\x00\x5b"
    services = (ref.text, ref.text - 2, ref.flush, ref.draw,
                ref.parse_editor, ref.modal_editor, 0x0E9E)
    glyph_entry = ref.text + 0x2E
    if xmessages is not None:
        if len(xmessages) > 65536 or len(data) > 0x3000:
            raise ValueError("XMES fixture exceeds its fixed/banked memory")
        assert image[glyph_entry - 0x6000:glyph_entry - 0x6000 + 4] == b"\xd5\xc5\xfe\x0d"
        services = tuple(a for a in services if a != ref.text) + (glyph_entry,)
        banks = {bank: bytearray(16384) for bank in (0, 1, 3, 4, 6)}
        for block, bank in enumerate((1, 3, 4, 6)):
            part = xmessages[block * 16384:(block + 1) * 16384]
            banks[bank][:len(part)] = part
            memory[0xF7D2 - block] = bank
        banks[0][:] = memory[0xC000:]
        selected_bank = 0

        def page(port, value):
            nonlocal selected_bank
            if port == 0x7FFD:
                banks[selected_bank][:] = memory[0xC000:]
                selected_bank = value & 7
                memory[0xC000:] = banks[selected_bank]

        cpu.set_output_callback(page)
        if data[8:10] != bytes(2):
            memory[ref.flags - 3] |= 4
    # END branches are observations only, never replaced.
    observations = (0x65E2, 0x65ED)
    for address in (*services, *observations, 0x5B00, 0x6032):
        cpu.set_breakpoint(address)
    output = bytearray()
    lines_read = replies_read = restarts = 0
    exited = False

    def ret():
        cpu.pc = int.from_bytes(memory[cpu.sp:cpu.sp + 2], "little")
        cpu.sp += 2

    for _ in range(1000):
        cpu.ticks_to_stop = 100_000
        event = cpu.run()
        if not event & cpu._BREAKPOINT_HIT:
            continue
        address = cpu.pc
        if address in (0x5B00, 0x6032):
            return V3Result(
                bytes(output), bytes(memory[ref.flags:ref.flags + 256]),
                bytes(memory[objects:objects + data[3]]),
                cpu.d if address == 0x6032 else None,
                restarts, exited, lines_read,
            )
        if address in observations:
            restarts += address == 0x65E2
            exited |= address == 0x65ED
            cpu.clear_breakpoint(address)
            cpu.ticks_to_stop = 1
            cpu.run()
            cpu.set_breakpoint(address)
            continue
        if address in (ref.parse_editor, ref.modal_editor):
            modal = address == ref.modal_editor
            frames = confirmations if modal else lines
            index = replies_read if modal else lines_read
            if index >= len(frames):
                raise AssertionError(f"V3 requested extra {'confirmation' if modal else 'input'}")
            line = frames[index]
            if len(line) > 120 or b"\r" in line:
                raise ValueError("input must be one bounded line")
            if modal:
                replies_read += 1
                line = line.upper()
            else:
                lines_read += 1
            cpu.set_memory_block(ref.line_buffer, line + b"\r")
            cpu.hl = ref.line_buffer
            memory[ref.flags + 49] &= 127
            cpu.f |= 1
        elif address == ref.text:
            output.append(cpu.a)
        elif address == glyph_entry:
            output.append(cpu.a)
            # Actual token expansion has pushed IX and HL, but not yet DE/BC.
            cpu.hl = int.from_bytes(memory[cpu.sp:cpu.sp + 2], "little")
            cpu.ix = int.from_bytes(memory[cpu.sp + 2:cpu.sp + 4], "little")
            cpu.sp += 4
        elif address == ref.text - 2:
            output.append(13)
        elif address == 0x0E9E:
            cpu.hl = 0x4000 | ((cpu.a & 24) << 8) | ((cpu.a & 7) << 5)
        ret()
    raise AssertionError(f"V3 probe exceeded bounded execution at ${cpu.pc:04x}")
