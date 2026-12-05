"""Synthetic file/hardware boundaries for the pinned original raster loaders."""

from py65.devices.mpu6502 import MPU
from z80 import Z80Machine

from tests.test_daad_v3_originals import pinned_image


Z80_RETURN = 0x5FFF


def z80_return(cpu):
    cpu.pc = int.from_bytes(cpu.memory[cpu.sp:cpu.sp + 2], "little")
    cpu.sp = (cpu.sp + 2) & 0xFFFF


def run_z80(cpu, entry, callbacks=None, *, a=0, bc=0, ix=0):
    callbacks = callbacks or {}
    cpu.pc, cpu.a, cpu.bc, cpu.ix, cpu.sp = entry, a, bc, ix, 0xBFF0
    cpu.memory[cpu.sp:cpu.sp + 2] = Z80_RETURN.to_bytes(2, "little")
    for address in (*callbacks, Z80_RETURN):
        cpu.set_breakpoint(address)
    for _ in range(1000):
        cpu.ticks_to_stop = 100_000
        cpu.run()
        if cpu.pc == Z80_RETURN:
            return
        if cpu.pc in callbacks:
            callbacks[cpu.pc](cpu)
            z80_return(cpu)
    raise AssertionError(f"Original Z80 loader did not return: {cpu.pc:04x}")


def zx0_literal_fixture(data):
    """One literal run plus an EOF offset; no compressor is implemented here."""
    if not data:
        raise ValueError("The fixture needs at least one literal")
    result = bytearray([0])
    control, remaining = 0, 8

    def bit(value):
        nonlocal control, remaining
        if not remaining:
            control, remaining = len(result), 8
            result.append(0)
        remaining -= 1
        result[control] |= value << remaining

    for digit in bin(len(data))[3:]:
        bit(0)
        bit(int(digit))
    bit(1)
    result.extend(data)
    bit(1)  # New offset rather than reuse the previous offset.
    for _ in range(8):
        bit(0)
        bit(1)
    bit(1)  # EOF offset.
    return bytes(result)


def spectrum_picture(config, number, *, present=7, header=b"\x20\x18\x2a\x00\xff",
                     pixels=bytes(6912)):
    filename, digest, base, table, _ = config
    cpu = Z80Machine()
    cpu.set_memory_block(base, pinned_image(filename, digest))
    memory = cpu.memory
    payload = header + zx0_literal_fixture(pixels)
    banks = {n: bytearray(0x4000) for n in (0, 1, 2)}
    banks[2][:len(payload)] = payload
    # Directory grows down from a terminator below the XMessage bank map.
    banks[0][0x37D0:0x37D3] = b"\xff\x00\x00"
    banks[0][0x37CA:0x37D0] = (
        b"\x02" + len(payload).to_bytes(2, "big") + b"\xc0\x00"
        + bytes([present])
    )
    banks[0][0x37C9] = 255
    memory[0xC000:0x10000] = banks[0]
    old_staging = bytes((i * 7 + 3) & 255 for i in range(len(payload)))
    memory[0x8400:0x8400 + len(payload)] = old_staging
    selected_bank = 0
    switches = []

    def output(port, value):
        nonlocal selected_bank
        if port == 0x7FFD:
            bank = value & 7
            banks[selected_bank][:] = memory[0xC000:0x10000]
            memory[0xC000:0x10000] = banks[bank]
            selected_bank = bank
            switches.append(bank)

    cpu.set_output_callback(output)
    run_z80(cpu, 0x612D, a=number)
    banks[selected_bank][:] = memory[0xC000:0x10000]
    return cpu, banks, switches, payload, old_staging


class CpcRasterProbe:
    def __init__(self, config, body=b"", *, full=False, exists=True):
        filename, digest, base, _, _ = config
        self.cpu = Z80Machine()
        self.cpu.set_memory_block(base, pinned_image(filename, digest))
        self.cpu.set_input_callback(lambda port: 1)  # VSYNC ready, no real PPI.
        self.body, self.full, self.exists = body, full, exists
        self.opens, self.palettes, self.direct = [], [], []
        self.refills = 0
        self.callbacks = {
            0xBC77: self.open, 0xBC7A: lambda cpu: None,
            0xBC80: self.read_char, 0xBC83: self.read_direct,
            0xBC32: lambda cpu: self.palettes.append((cpu.a, cpu.b, cpu.c)),
        }

    def open(self, cpu):
        self.opens.append(bytes(cpu.memory[cpu.hl:cpu.hl + cpu.b]))
        cpu.f = (cpu.f | 1) & ~0x40 if self.exists else cpu.f & ~1
        # Stand-in firmware control block, deliberately outside VRAM.
        cpu.hl = 0xB002
        length = 0x4000 if self.full else len(self.body)
        cpu.memory[0xB01A:0xB01C] = length.to_bytes(2, "little")
        cpu.memory[0x40:0x840] = self.body[:2048].ljust(2048, b"\0")
        self.refills = 0

    def read_char(self, cpu):
        # Partial-picture code consumes the first byte normally, then forces
        # firmware refills of the 2 KiB read-ahead buffer. No firmware ROM runs.
        if self.refills:
            block = self.body[self.refills * 2048:(self.refills + 1) * 2048]
            if block:
                cpu.memory[0x40:0x840] = block.ljust(2048, b"\0")
        cpu.a = self.body[0] if self.body else 0
        self.refills += 1

    def read_direct(self, cpu):
        self.direct.append(cpu.hl)
        cpu.memory[cpu.hl:cpu.hl + len(self.body)] = self.body

    def run(self, entry, *, a=0, bc=0, ix=0x3000):
        run_z80(self.cpu, entry, self.callbacks, a=a, bc=bc, ix=ix)


class C64RasterProbe:
    def __init__(self, config, data):
        filename, digest, _ = config
        image = pinned_image(filename, digest)
        self.cpu = MPU()
        self.cpu.memory[0x0801:0x0801 + len(image) - 2] = image[2:]
        self.data, self.position, self.eof = data, 0, False
        self.filename, self.opens, self.screen_states = b"", [], []
        self.before_step = None

    def set_a(self, value):
        cpu = self.cpu
        cpu.a = value
        cpu.p = (cpu.p & ~0x82) | (0x02 if value == 0 else 0) | (value & 0x80)

    def run(self, entry, *, a=0):
        cpu = self.cpu
        cpu.pc, cpu.a, cpu.sp = entry, a, 0xFF
        cpu.stPushWord(0x03FF)
        for _ in range(500_000):
            if cpu.pc == 0x0400:
                return
            if self.before_step:
                self.before_step(cpu)
            pc = cpu.pc
            if pc == 0xFFBD:  # SETNAM
                ptr = cpu.x | cpu.y << 8
                self.filename = bytes(cpu.memory[ptr:ptr + cpu.a])
            elif pc == 0xFFC0:  # OPEN
                self.opens.append(self.filename)
                self.position, self.eof = 0, False
            elif pc == 0xFFCF:  # CHRIN
                self.screen_states.append(cpu.memory[0xD011])
                self.eof = self.position >= len(self.data)
                self.set_a(0 if self.eof else self.data[self.position])
                self.position += 1
            elif pc == 0xFFB7:  # READST
                self.set_a(0x40 if self.eof else 0)
            elif pc not in (0xFFBA, 0xFFC6, 0xFFC3, 0xFFCC):
                cpu.step()
                continue
            cpu.pc = (cpu.stPopWord() + 1) & 0xFFFF
        raise AssertionError(f"Original C64 loader did not return: {cpu.pc:04x}")


def rle_fixture(data, marker=254):
    """Escape every byte as a one-byte run, then the original zero-count EOF."""
    return bytes([marker]) + b"".join(
        bytes((marker, 1, value)) for value in data
    ) + bytes((marker, 0))


def cpc_partial_fixture(lines):
    width = lines * 10
    chunks_per_buffer = 2048 // width
    palette = bytes(range(16))
    chunks = [bytes([n + 1]) * width for n in range(8)]
    data = bytearray(bytes([chunks_per_buffer]) + palette
                     + width.to_bytes(2, "little"))
    for chunk in chunks:
        data.extend(chunk)
        if (len(data) % 2048) + width > 2048:
            data.extend(bytes((-len(data)) % 2048))
    return bytes(data), chunks, palette
