"""Original V2 extension conventions and real BBC 6502 banked execution."""

from hashlib import sha256
from pathlib import Path
import unittest

from py65.devices.mpu6502 import MPU
from z80 import Z80Machine

from tests.spectrum_original import TEXT_RENDERERS
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb


ROOT = Path(__file__).resolve().parents[1]
C64_IMAGE = ROOT / "attached_assets/rsdi_1796074674331.prg"


def extension_ddb(actions, *, extern=None, sfx=None, call=None, version=2):
    data = bytearray(process_ddb([[entry(*actions)]], version=version))
    for offset, code in ((34, extern), (36, sfx), (None, call)):
        if code is None:
            continue
        address = (0x8400 + len(data)).to_bytes(2, "little")
        if offset is None:
            at = data.index(b"\x65\xEE\xEE", 200)
            data[at + 1:at + 3] = address
        else:
            data[offset:offset + 2] = address
        data.extend(code)
    end = 30 if version == 1 else 32
    data[end:end + 2] = (0x8400 + len(data)).to_bytes(2, "little")
    return bytes(data)


def store_flag(number, value):
    return bytes((0xA9, value, 0xA0, number, 0x91, 0x70))


def original_c64(opcode, first=17, second=93, *, indirect=False, inline=False):
    image = C64_IMAGE.read_bytes()
    # Pin the historical image, not just its BASIC load address.
    if sha256(image).hexdigest() != C64_SHA256:
        raise AssertionError("unrecognized original Commodore image")
    cpu = MPU(pc=0x09C0)
    cpu.memory[0x0801:0x0801 + len(image) - 2] = image[2:]
    mem = cpu.memory
    stream = 0x4000
    target = 0x0300
    call = opcode == 101
    operands = bytes((target & 255, target >> 8)) if call else bytes((first, second))
    mem[stream:stream + 6] = bytes((opcode | (128 if indirect else 0),)) + operands + b"\xAA\xBB\xFF"
    mem[0xFD:0xFF] = stream.to_bytes(2, "little")
    mem[0x367E + first] = 29
    code = bytearray((0x8D, 0x46, 0x37, 0x8C, 0x47, 0x37))  # flags 200/201
    if inline:
        if not call:
            code.extend((0x20, 0xF6, 0x33))
        code.extend((0xA2, 0, 0xA1, 0xFD, 0x8D, 0x48, 0x37,
                     0x20, 0xF6, 0x33))
        if call:
            code.extend((0x20, 0xF6, 0x33))
    code.append(0x60)
    mem[target:target + len(code)] = code
    for vector in (0x0819, 0x081C):
        mem[vector:vector + 3] = (0x4C, 0, 3)
    for count in range(2000):
        cpu.step()
        if cpu.pc == 0x09C0:
            break
    else:
        raise AssertionError(f"original C64 did not finish: {cpu.pc:04x}")
    return bytes(mem[0x3746:0x3749]), int.from_bytes(bytes(mem[0xFD:0xFF]), "little"), mem[0x02AC]


# Filled with the supplied PRG's measured digest, independently of filenames.
C64_SHA256 = "f15dac853c5bef9030ceefecc32e5e8cbe79f898c1ff7d3db2609c7b82ee3e86"


def original_spectrum(profile, opcode, *, inline=False):
    spec = TEXT_RENDERERS[profile]
    image = spec.image.read_bytes()
    assert sha256(image).hexdigest() == spec.sha256
    cpu = Z80Machine()
    cpu.set_memory_block(0x6000, image)
    mem = cpu.memory
    table = 0x6788 if profile == "english" else 0x678C
    cpu.pc = int.from_bytes(mem[table + 2 * opcode:table + 2 * opcode + 2], "little")
    cpu.ix, cpu.sp = spec.flags, 0xF400
    cpu.bc, cpu.a = 0xE000, 17
    mem[0xE000:0xE005] = b"\x11\x5D\xAA\xBB\xFF"
    # Native Z80 callback observes A and BC; optional inline data advances BC.
    code = bytearray(b"\x32\x00\xF0\x0A\x32\x01\xF0")
    if inline:
        code.extend(b"\x03\x0A\x32\x02\xF0\x03")
    code.append(0xC9)
    cpu.set_memory_block(0xE100, code)
    cpu.set_memory_block(0x600A, b"\xC3\x00\xE1")
    cpu.set_memory_block(0x600D, b"\xC3\x00\xE1")
    if opcode == 101:
        cpu.a = 0
        mem[0xE000:0xE002] = b"\x00\xE1"
    for stop in (0x6456, 0x6457):
        cpu.set_breakpoint(stop)
    for _ in range(10):
        cpu.ticks_to_stop = 10000
        cpu.run()
        if cpu.pc in (0x6456, 0x6457):
            return bytes(mem[0xF000:0xF003]), cpu.bc, cpu.pc
    raise AssertionError("original Spectrum extension did not return")


class ExtensionTests(unittest.TestCase):
    def run_native(self, data, **options):
        state = []
        result = run_interpreter(
            data, keys=b"", capture_flags=True, capture_objects=True,
            native_state=state, native_memory={
                0x70: b"ABCDEF", 0xF4: b"\x0C", 0xFE30: b"\x0C",
                **options.pop("native_memory", {}),
            }, **options)
        self.assertEqual(state[0]["zero_page"], b"ABCDEF")
        self.assertEqual(state[0]["rom_shadow"], 12)
        self.assertEqual(state[0]["rom_select"], 12)
        return result, state[0]

    def test_original_v2_hook_parameters_cursor_and_gfx(self):
        for opcode in (18, 61):
            for indirect in (False, True):
                values, cursor, status = original_c64(opcode, indirect=indirect)
                self.assertEqual(values[:2], bytes((29 if indirect else 17, 93)))
                self.assertEqual((cursor, status), (0x4003, 255))
            values, cursor, _ = original_c64(opcode, inline=True)
            self.assertEqual(values, b"\x11\x5D\xAA")
            self.assertEqual(cursor, 0x4005)
        for opcode in (87, 101):
            _, cursor, status = original_c64(opcode)
            self.assertEqual((cursor, status), (0x4003, 255))
        _, cursor, _ = original_c64(101, inline=True)
        self.assertEqual(cursor, 0x4005)
        for profile in TEXT_RENDERERS:
            for opcode in (18, 61):
                values, cursor, stop = original_spectrum(profile, opcode, inline=True)
                self.assertEqual((values, cursor, stop), (b"\x11\x5D\xAA", 0xE003, 0x6456))
            _, cursor, stop = original_spectrum(profile, 87)
            self.assertEqual((cursor, stop), (0xE001, 0x6456))
            _, cursor, stop = original_spectrum(profile, 101)
            self.assertEqual((cursor, stop), (0xE002, 0x6457))

    def test_uninstalled_extern_and_gfx_continue_and_set_done(self):
        for profile in ("english", "spanish"):
            for opcode in (61, 87):
                data = process_ddb([[
                    entry(opcode, 17, 255, 114, 51, 200, 1),
                    entry(22),
                ]], version=2)
                result, state = self.run_native(data, language_profile=profile)
                self.assertEqual(result[-2][200], 1)
                self.assertEqual(state["bank_switches"], ())

    def test_banked_hooks_arguments_flags_objects_and_indirection(self):
        # Capture A and Y through the ABI flag pointer, then use the object pointer.
        routine = bytes((0x48, 0x98, 0xA0, 201, 0x91, 0x70, 0x68,
                         0xA0, 200, 0x91, 0x70, 0xA9, 42, 0xA0, 0,
                         0x91, 0x72, 0xF8, 0x60))  # Return with D set deliberately.
        for profile in ("english", "spanish"):
            for opcode, vector in ((18, "sfx"), (61, "extern")):
                for indirect in (False, True):
                    data = extension_ddb(
                        (51, 80, 29, opcode | (128 if indirect else 0),
                         80 if indirect else 17, 93, 51, 202, 77, 22),
                        **{vector: routine})
                    result, state = self.run_native(data, language_profile=profile)
                    self.assertEqual(result[-2][200:203],
                                     bytes((29 if indirect else 17, 93, 77)))
                    self.assertEqual(result[-1][0], 42)
                    self.assertEqual(state["bank_switches"], (7, 12))

    def test_inline_data_consumption_and_helpers(self):
        routine = bytes((0x20, 6, 14, 0xA0, 200, 0x91, 0x70,
                         0x20, 6, 14, 0xA0, 201, 0x91, 0x70, 0x60))
        for profile in ("english", "spanish"):
            for opcode, vector in ((18, "sfx"), (61, "extern")):
                for split in (151, 204):
                    result, _ = self.run_native(extension_ddb(
                        (opcode, 17, 93, 0xFE, 0xFC, 51, 202, 77, 22),
                        **{vector: routine}), language_profile=profile, split_at=split)
                    self.assertEqual(result[-2][200:203], b"\xFE\xFC\x4D")

    def test_call_logical_ddb_and_resident_addresses(self):
        routine = store_flag(200, 123) + b"\x60"
        for profile in ("english", "spanish"):
            result, state = self.run_native(extension_ddb(
                (101, 0xEE, 0xEE, 51, 201, 77, 22), call=routine),
                language_profile=profile)
            self.assertEqual(result[-2][200:202], b"\x7B\x4D")
            self.assertEqual(state["bank_switches"], (7, 12))
            result, state = self.run_native(process_ddb([[
                entry(101, 0, 7, 51, 201, 77, 22),
            ]], version=2), native_memory={0x700: routine}, language_profile=profile)
            self.assertEqual(result[-2][200:202], b"\x7B\x4D")
            self.assertEqual(state["bank_switches"], ())

    def test_call_inline_pointer_is_already_next_byte(self):
        # PEEK current, NEXT once, then advance once more without reading.
        routine = bytes((0x20, 3, 14, 0xA0, 200, 0x91, 0x70,
                         0x20, 6, 14, 0xA0, 201, 0x91, 0x70,
                         0xE6, 0x74, 0xD0, 2, 0xE6, 0x75, 0x60))
        for profile in ("english", "spanish"):
            result, _ = self.run_native(extension_ddb(
                (101, 0xEE, 0xEE, 0xFE, 0xFC, 51, 202, 77, 22), call=routine),
                language_profile=profile)
            self.assertEqual(result[-2][200:203], b"\xFE\xFC\x4D")

    def test_call_first_byte_indirection(self):
        for profile in ("english", "spanish"):
            data = bytearray(extension_ddb(
                (51, 100, 0, 101, 0xEE, 0xEE, 22),
                call=store_flag(200, 123) + b"\x60"))
            data[202] = data[204]
            data[203:205] = bytes((101 | 128, 100))
            result, _ = self.run_native(bytes(data), language_profile=profile)
            self.assertEqual(result[-2][200], 123)

    def test_extension_word_changes_affect_the_next_entry(self):
        routine = store_flag(33, 7) + store_flag(34, 5) + b"\x60"
        for profile in ("english", "spanish"):
            data = bytearray(process_ddb([[
                entry(61, 0, 0), entry(51, 200, 77, verb=7, noun=5), entry(22),
            ]], version=2))
            data[34:36] = (0x8400 + len(data)).to_bytes(2, "little")
            data.extend(routine)
            data[32:34] = (0x8400 + len(data)).to_bytes(2, "little")
            result, _ = self.run_native(bytes(data), language_profile=profile)
            self.assertEqual(result[-2][200], 77)

    def test_hook_vectors_are_installed_on_load_not_re_read_per_call(self):
        # Use a map split at byte 1 so header and code share the second bank.
        # Erase the DDB's EXTERN vector during its first call: the installed
        # vector must still work for the second call, as in original V2.
        physical_header = 0x8100 + 34 - 1
        routine = bytes((0xA9, 0, 0x8D, physical_header & 255, physical_header >> 8,
                         0x8D, (physical_header + 1) & 255, physical_header >> 8,
                         0xA0, 200, 0xB1, 0x70, 0x18, 0x69, 1, 0x91, 0x70, 0x60))
        for profile in ("english", "spanish"):
            result, state = self.run_native(extension_ddb(
                (61, 0, 0, 61, 0, 0, 22), extern=routine),
                language_profile=profile, split_at=1)
            self.assertEqual(result[-2][200], 2)
            self.assertEqual(state["bank_switches"], (7, 12, 7, 12))

    def test_native_database_writes_invalidate_the_read_cache(self):
        # Explicitly cache the continuation, then change LET's immediate value
        # in the active bank. This absolute address is linked for this test map.
        physical_value = 0x8100 + 205 - 151
        routine = bytes((0x20, 3, 14, 0xA9, 77, 0x8D,
                         physical_value & 255, physical_value >> 8, 0x60))
        for profile in ("english", "spanish"):
            result, _ = self.run_native(extension_ddb(
                (101, 0xEE, 0xEE, 51, 200, 0, 22), call=routine),
                language_profile=profile)
            self.assertEqual(result[-2][200], 77)

    def test_eof_helper_and_bad_return_cursor_restore_bank_and_zp(self):
        # A bad PEEK returns carry; it must not abort while the banked call
        # still owns zero page, the ROM bank and its saved stack frame.
        routine = bytes((0xA9, 255, 0x85, 0x74, 0x85, 0x75, 0x20, 3, 14,
                         0xA9, 0, 0x2A, 0xA0, 200, 0x91, 0x70, 0x60))
        for profile in ("english", "spanish"):
            result, state = self.run_native(extension_ddb(
                (101, 0xEE, 0xEE, 22), call=routine), language_profile=profile)
            self.assertEqual(result[-2][200], 1)
            self.assertIn(b"BAD DDB", result[0])
            self.assertEqual(state["bank_switches"], (7, 12))

    def test_default_sfx_sound_and_envelope_flags_blocks(self):
        sound = b"\x12\x00\xF6\xFF\x35\x00\x0A\x00"
        envelope = bytes((1, 1, 0, 0, 0, 1, 1, 1, 126, 0, 0, 255, 126, 90))
        for profile in ("english", "spanish"):
            for indirect in (False, True):
                actions = [51, 90, 100]
                for number, value in enumerate(sound + envelope, 100):
                    actions.extend((51, number, value))
                actions.extend((18 | (128 if indirect else 0),
                                90 if indirect else 100, 7, 18, 108, 8, 22))
                calls = []
                result, _ = self.run_native(extension_ddb(actions),
                    language_profile=profile, native_sound_blocks=calls)
                self.assertNotIn(b"BAD DDB", result[0])
                self.assertEqual(calls, [(7, sound), (8, envelope)])

    def test_default_sfx_rejects_unknown_services_and_overrunning_blocks(self):
        for first, second in ((0, 0), (0, 6), (0, 9), (249, 7), (243, 8)):
            calls = []
            result, _ = self.run_native(extension_ddb(
                (18, first, second, 51, 200, 77, 22)), native_sound_blocks=calls)
            self.assertIn(b"BAD DDB", result[0])
            self.assertEqual(result[-2][200], 0)
            self.assertEqual(calls, [])

    def test_default_sfx_accepts_the_last_complete_flag_blocks(self):
        for first, second, length in ((248, 7, 8), (242, 8, 14)):
            actions = [value for flag in range(first, 256) for value in (51, flag, 0)]
            actions.extend((18, first, second, 22))
            calls = []
            result, _ = self.run_native(extension_ddb(actions), native_sound_blocks=calls)
            self.assertNotIn(b"BAD DDB", result[0])
            self.assertEqual(calls, [(second, bytes(length))])

    def test_v1_does_not_read_v2_extension_vectors(self):
        # V1's bytes 34..37 are not vectors, even if they are nonzero.
        actions = (61, 0, 0, 18, 100, 7, 51, 200, 77, 22)
        data = bytearray(extension_ddb(actions, version=1))
        data[34:38] = b"\xFF" * 4
        calls = []
        result, state = self.run_native(bytes(data), native_sound_blocks=calls)
        self.assertEqual(result[-2][200], 77)
        self.assertEqual(calls, [(7, bytes(8))])
        self.assertEqual(state["bank_switches"], ())

    def test_invalid_extern_vector_fails_before_changing_bank(self):
        data = bytearray(extension_ddb((61, 0, 0, 22)))
        data[34:36] = b"\xFF\xFF"
        result, state = self.run_native(bytes(data))
        self.assertIn(b"BAD DDB", result[0])
        self.assertEqual(state["bank_switches"], ())


if __name__ == "__main__":
    unittest.main()
