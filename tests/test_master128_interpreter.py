from __future__ import annotations

import re
import subprocess
import unittest
from dataclasses import dataclass
from pathlib import Path

from py65.devices.mpu6502 import MPU
from tests.mos_text_screen import ScreenCapture, TextScreen as Mode4Screen
from tests.master128_shadow_memory import ShadowMemory

from tools.bdg import ENTRY, CommandStreamBuilder, Entry, Font, build_bundle, encode_fill_rel, encode_shade_rel
from tools.daad_ddb import BankedFileReader, DdbContentReader, parse_ddb_header
from tools.master128_native_smoke import build_smoke_ddb


ROOT = Path(__file__).resolve().parents[1]
IMAGE_PATH = ROOT / "generated-artifacts" / "master128_interpreter_skeleton.bin"
MAP_PATH = ROOT / "generated-artifacts" / "master128_interpreter_skeleton.map"
PROFILE_IMAGE_PATHS = {
    "english": ROOT / "generated-artifacts" / "master128_interpreter_english.bin",
    "spanish": ROOT / "generated-artifacts" / "master128_interpreter_spanish.bin",
}
V3_TEXT_IMAGE_PATHS = {
    "english": ROOT / "generated-artifacts" / "master128_interpreter_v3text_english.bin",
    "spanish": ROOT / "generated-artifacts" / "master128_interpreter_v3text_spanish.bin",
}
V3_RASTER_IMAGE_PATHS = {
    "english": ROOT / "generated-artifacts" / "master128_interpreter_v3raster_english.bin",
    "spanish": ROOT / "generated-artifacts" / "master128_interpreter_v3raster_spanish.bin",
}
MYADVENT_DDB = ROOT / "attached_assets" / "MYADVENT_1796137845799.DDB"
LOAD_BASE = 0x0E00
OSWRCH = 0xFFEE
OSNEWL = 0xFFE7
OSRDCH = 0xFFE0
OSBYTE = 0xFFF4
OSWORD = 0xFFF1
OSFILE = 0xFFDD
CALLER = 0x6000
MAP_BASE = 0x6100


@dataclass(frozen=True)
class InputCapture:
    key: int
    output_offset: int
    flags: bytes
    objects: bytes


@dataclass(frozen=True)
class VideoCapture:
    palette: tuple[int, ...]
    text_ink: int
    text_paper: int
    text_writes: tuple[tuple[int, int, int], ...]
    palette_frames: tuple[tuple[tuple[int, ...], bytes], ...]

@dataclass(frozen=True)
class FontCapture:
    # (MOS character, raw rows, absolute column, absolute row, ink, paper).
    glyphs: tuple[tuple[int, bytes, int, int, int, int], ...]
    active_bitmap: bytes
    restored: bool


@dataclass(frozen=True)
class SoundCapture:
    channel: int
    amplitude: int
    pitch: int
    duration: int
    clock: int
    output: bytes


def build_image(language_profile: str | None = None) -> bytes:
    if language_profile not in (None, *PROFILE_IMAGE_PATHS):
        raise ValueError("language_profile must be 'english', 'spanish', or None")
    target = "interpreter" if language_profile is None else language_profile
    subprocess.run(
        ["make", "-C", "src/master128", target],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    image_path = (
        IMAGE_PATH
        if language_profile is None
        else PROFILE_IMAGE_PATHS[language_profile]
    )
    return image_path.read_bytes()


def build_v3_text_image(language_profile: str) -> bytes:
    if language_profile not in V3_TEXT_IMAGE_PATHS:
        raise ValueError("V3 text-only builds require an English or Spanish profile")
    subprocess.run(
        ["make", "-C", "src/master128", f"v3text-{language_profile}"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return V3_TEXT_IMAGE_PATHS[language_profile].read_bytes()


def build_v3_raster_image(language_profile: str) -> bytes:
    if language_profile not in V3_RASTER_IMAGE_PATHS:
        raise ValueError("V3 raster builds require an English or Spanish profile")
    subprocess.run(
        ["make", "-C", "src/master128", f"v3raster-{language_profile}"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return V3_RASTER_IMAGE_PATHS[language_profile].read_bytes()


def make_extent_map(
    data: bytes,
    split_at: int = 151,
    first_bank_offset: int = 0x20,
    second_bank_offset: int = 0x100,
) -> tuple[bytes, dict[int, bytearray]]:
    """Place a file in two banks at unrelated offsets."""
    first = data[:split_at]
    second = data[split_at:]
    bank_memory = {5: bytearray(0x4000), 7: bytearray(0x4000)}
    bank_memory[5][first_bank_offset : first_bank_offset + len(first)] = first
    bank_memory[7][second_bank_offset : second_bank_offset + len(second)] = second

    mapping = bytearray(59)
    mapping[0] = 2
    mapping[1:3] = len(data).to_bytes(2, "little")
    mapping[3:10] = (
        (0).to_bytes(2, "little")
        + bytes((5,))
        + first_bank_offset.to_bytes(2, "little")
        + len(first).to_bytes(2, "little")
    )
    mapping[10:17] = (
        split_at.to_bytes(2, "little")
        + bytes((7,))
        + second_bank_offset.to_bytes(2, "little")
        + len(second).to_bytes(2, "little")
    )
    return bytes(mapping), bank_memory


def make_graphics_extent_map(
    ddb: bytes,
    graphics: bytes,
    split_at: int | None = None,
) -> tuple[bytes, dict[int, bytearray]]:
    """Place the DDB and graphics in banked extents, optionally split at a bank edge."""
    if len(ddb) > 0x3FE0 or len(graphics) > 0x3F00:
        raise ValueError("test assets exceed the selected sideways-RAM extents")
    if split_at is not None and not 0 < split_at < len(graphics):
        raise ValueError("graphics split must be inside the file")
    banks = {4: bytearray(0x4000), 5: bytearray(0x4000), 7: bytearray(0x4000)}
    ddb_offset = 0x20
    graphics_offset = 0x100
    banks[5][ddb_offset : ddb_offset + len(ddb)] = ddb
    extent_count = 3 if split_at is not None else 2
    mapping = bytearray(3 + extent_count * 7 + 2)
    mapping[0] = extent_count
    mapping[1:3] = len(ddb).to_bytes(2, "little")
    mapping[3:10] = (
        (0).to_bytes(2, "little")
        + bytes((5,))
        + ddb_offset.to_bytes(2, "little")
        + len(ddb).to_bytes(2, "little")
    )
    if split_at is None:
        banks[7][graphics_offset : graphics_offset + len(graphics)] = graphics
        mapping[10:17] = (
            len(ddb).to_bytes(2, "little")
            + bytes((7,))
            + graphics_offset.to_bytes(2, "little")
            + len(graphics).to_bytes(2, "little")
        )
    else:
        first_bank_offset = 0x4000 - split_at
        second_bank_offset = 0x100
        banks[7][first_bank_offset:] = graphics[:split_at]
        banks[4][
            second_bank_offset : second_bank_offset + len(graphics) - split_at
        ] = graphics[split_at:]
        mapping[10:17] = (
            len(ddb).to_bytes(2, "little")
            + bytes((7,))
            + first_bank_offset.to_bytes(2, "little")
            + split_at.to_bytes(2, "little")
        )
        mapping[17:24] = (
            (len(ddb) + split_at).to_bytes(2, "little")
            + bytes((4,))
            + second_bank_offset.to_bytes(2, "little")
            + (len(graphics) - split_at).to_bytes(2, "little")
        )
    size_offset = 3 + extent_count * 7
    mapping[size_offset : size_offset + 2] = len(graphics).to_bytes(2, "little")
    return bytes(mapping), banks


def run_interpreter(
    ddb: bytes,
    graphics: bytes | None = None,
    keys: bytes = b"GO\r\x1b",
    decimal_flag: bool = False,
    split_at: int = 151,
    first_bank_offset: int = 0x20,
    capture_flags: bool = False,
    capture_objects: bool = False,
    capture_screen: bool = False,
    capture_graphics: bool = False,
    graphics_split_at: int | None = None,
    launch_image: bytes | None = None,
    language_profile: str | None = None,
    capture_video: bool = False,
    clock_ticks: int = 1,
    clock_step: int = 0,
    capture_clock_reads: bool = False,
    key_poll_delays: tuple[int, ...] = (),
    capture_inputs: bool = False,
    max_instructions: int = 20_000_000,
    saved_game_file: bytes | tuple[bytes, bytes] | None = None,
    capture_saved_game: bool = False,
    verify_saved_game: bool = True,
    save_files: dict[bytes, tuple[bytes, bytes]] | None = None,
    file_calls: list[tuple[int, bytes]] | None = None,
    file_error_action: int | None = None,
    partial_load_bytes: int = 0,
    capture_font: bool = False,
    sound_calls: list[SoundCapture] | None = None,
    auto_more: bool = False,
    native_memory: dict[int, bytes] | None = None,
    native_state: list[dict] | None = None,
    native_sound_blocks: list[tuple[int, bytes]] | None = None,
    sideways_writes: list[tuple[int, int, bytes]] | None = None,
    v3_text_only: bool = False,
    v3_raster: bool = False,
    graphics_seed: bytes | None = None,
    xmessages: bytes | None = None,
    capture_shadow: bool = False,
    capture_raster_state: bool = False,
) -> tuple:
    if v3_raster:
        if v3_text_only:
            raise ValueError("choose either the V3 text-only or raster profile")
        if language_profile is None:
            language_profile = "english"
        image = build_v3_raster_image(language_profile)
        image_path = V3_RASTER_IMAGE_PATHS[language_profile]
    elif v3_text_only:
        if language_profile is None:
            language_profile = "english"
        image = build_v3_text_image(language_profile)
        image_path = V3_TEXT_IMAGE_PATHS[language_profile]
    else:
        image = build_image(language_profile)
        image_path = (
            IMAGE_PATH if language_profile is None
            else PROFILE_IMAGE_PATHS[language_profile]
        )
    labels = image_path.with_suffix(".lbl").read_text()
    paging_address = int(next(line.split()[1] for line in labels.splitlines()
                              if line.split()[-1] == ".paging_active"), 16)
    asset_flags = int(graphics is not None) | (2 if xmessages is not None else 0)
    if xmessages is not None:
        if not (v3_text_only or v3_raster):
            raise ValueError("external messages belong to the separate V3 builds")
        from tools.master128_memory import plan_assets
        layout = plan_assets(
            len(ddb), len(graphics or b""), (4, 5, 6, 7),
            graphics_after_ddb=True, xmessages_size=len(xmessages),
        )
        banks = {bank: bytearray(0x4000) for bank in layout.banks}
        records = []
        base = 0
        for data, extents in (
            (ddb, layout.ddb), (graphics or b"", layout.graphics),
            (xmessages, layout.xmessages),
        ):
            for extent in extents:
                banks[extent.bank][extent.bank_offset:extent.bank_end] = (
                    data[extent.file_offset:extent.file_offset + extent.length])
                records.append(
                    (base + extent.file_offset).to_bytes(2, "little")
                    + bytes((extent.bank,))
                    + extent.bank_offset.to_bytes(2, "little")
                    + extent.length.to_bytes(2, "little"))
            base += len(data)
        mapping = bytes((len(records),)) + len(ddb).to_bytes(2, "little") + b"".join(records)
        if graphics is not None:
            mapping += len(graphics).to_bytes(2, "little")
        mapping += len(xmessages).to_bytes(2, "little")
    elif graphics is None:
        mapping, banks = make_extent_map(
            ddb, split_at=split_at, first_bank_offset=first_bank_offset
        )
    else:
        mapping, banks = make_graphics_extent_map(ddb, graphics, graphics_split_at)
    memory = ShadowMemory() if v3_raster else [0] * 0x10000
    memory[LOAD_BASE : LOAD_BASE + len(image)] = image
    memory[MAP_BASE : MAP_BASE + len(mapping)] = mapping
    memory[OSWRCH] = 0x60
    memory[OSNEWL] = 0x60
    memory[0x202:0x204] = (0x34, 0xAB)  # Nonzero caller-owned MOS BRKV.
    memory[OSRDCH] = 0x60
    memory[OSBYTE] = 0x60
    memory[OSWORD] = 0x60
    memory[OSFILE] = 0x60
    if native_memory:
        for address, data in native_memory.items():
            memory[address:address + len(data)] = data
    memory[CALLER : CALLER + 6] = [
        0x20,
        LOAD_BASE & 0xFF,
        LOAD_BASE >> 8,
        0x4C,
        (CALLER + 3) & 0xFF,
        (CALLER + 3) >> 8,
    ]
    if launch_image is not None:
        memory[0x7200:0x7200 + len(launch_image)] = launch_image
        memory[0x7300:0x7300 + len(mapping)] = mapping
        memory[0x7340:0x7343] = (0x00, 0x19, asset_flags)
        memory[0x202:0x204] = (0x34, 0xAB)
        memory[0xFFF7] = memory[0xFFF4] = 0x60
        memory[CALLER + 1:CALLER + 3] = (0x00, 0x72)

    cpu = MPU(memory=memory, pc=CALLER)
    cpu.a = asset_flags
    cpu.x = MAP_BASE & 0xFF
    cpu.y = MAP_BASE >> 8
    if decimal_flag:
        cpu.p |= 0x08
    caller_status = cpu.p
    caller_stack_pointer = cpu.sp
    output: list[int] = []
    screen = Mode4Screen()
    graphics_pixels = bytearray(320 * 256)
    if graphics_seed is not None:
        if len(graphics_seed) != len(graphics_pixels):
            raise ValueError("graphics_seed must contain exactly one MODE 1 screen")
        graphics_pixels[:] = graphics_seed
    if v3_raster:
        def shadow_pixel(address, packed):
            offset = address - 0x3000
            row, within_row = divmod(offset, 640)
            column, scanline = divmod(within_row, 8)
            position = (255 - (row * 8 + scanline)) * 320 + column * 4
            for pixel in range(4):
                graphics_pixels[position + pixel] = (
                    ((packed >> (7 - pixel)) & 1) * 2
                    + ((packed >> (3 - pixel)) & 1))
        memory.on_write = shadow_pixel
    graphics_cursor_x = 0
    graphics_cursor_y = 0
    graphics_colour = 0
    graphics_gcol_mode = 0
    graphics_clip = (0, 0, 1279, 1023)
    vdu_parameters: list[int] = []
    vdu_parameter_count = 0
    vdu_command = 0
    palette = list(range(4))
    text_ink, text_paper = 3, 0
    text_writes: list[tuple[int, int, int]] = []
    palette_frames: list[tuple[tuple[int, ...], bytes]] = []
    font_definitions: dict[int, bytes] = {}
    font_glyphs: list[tuple[int, bytes, int, int, int, int]] = []
    font_restored = False

    def write_pixel(x: int, y: int) -> None:
        if not (0 <= x < 320 and 0 <= y < 256):
            return
        left, bottom, right, top = graphics_clip
        plot_x, plot_y = x * 4, y * 4
        if not (left <= plot_x <= right and bottom <= plot_y <= top):
            return
        index = y * 320 + x
        if graphics_gcol_mode == 3:
            graphics_pixels[index] ^= graphics_colour & 1
        else:
            graphics_pixels[index] = graphics_colour & 3

    def process_vdu(command: int, parameters: list[int]) -> None:
        nonlocal graphics_colour, graphics_gcol_mode, graphics_clip
        nonlocal graphics_cursor_x, graphics_cursor_y
        nonlocal text_ink, text_paper
        if command == 17:
            value = parameters[0]
            if value & 128:
                text_paper = value & 3
            else:
                text_ink = value & 3
        elif command == 23:
            character, *rows = parameters
            if character < 32:
                raise AssertionError(f"unexpected VDU 23 function {character}")
            font_definitions[character] = bytes(rows)
        elif command == 19:
            pen, physical = parameters[:2]
            palette[pen] = physical
            if capture_video and pen == 3:
                palette_frames.append((tuple(palette), bytes(graphics_pixels)))
        elif command == 22:
            graphics_pixels[:] = bytes(len(graphics_pixels))
            text_ink, text_paper = 3, 0
            screen.window(0, 31, 39, 0)
        elif command == 28:
            screen.window(*parameters)
        elif command == 31:
            screen.position(*parameters)
        elif command == 18:
            graphics_gcol_mode, graphics_colour = parameters
        elif command == 24:
            graphics_clip = tuple(
                parameters[index] | (parameters[index + 1] << 8)
                for index in (0, 2, 4, 6)
            )
        elif command == 25:
            mode = parameters[0]
            px = (parameters[1] | (parameters[2] << 8)) // 4
            py = (parameters[3] | (parameters[4] << 8)) // 4
            if mode == 4:
                graphics_cursor_x, graphics_cursor_y = px, py
            elif mode == 0:
                # MOS PLOT 0 is a relative MOVE, not a pixel plot.
                graphics_cursor_x += px
                graphics_cursor_y += py
            elif mode == 69:
                write_pixel(px, py)
                graphics_cursor_x, graphics_cursor_y = px, py
            elif mode == 5:
                x0, y0 = graphics_cursor_x, graphics_cursor_y
                dx = abs(px - x0)
                sx = 1 if x0 < px else -1
                dy = -abs(py - y0)
                sy = 1 if y0 < py else -1
                error = dx + dy
                while True:
                    write_pixel(x0, y0)
                    if (x0, y0) == (px, py):
                        break
                    doubled = 2 * error
                    if doubled >= dy:
                        error += dy
                        x0 += sx
                    if doubled <= dx:
                        error += dx
                        y0 += sy
                graphics_cursor_x, graphics_cursor_y = px, py
    touched_banks: set[int] = set()
    osword_calls = 0
    clock_value = clock_ticks
    clock_reads = 0
    read_requests: list[tuple[int, int, int]] = []
    save_metadata: bytes | None = None
    if isinstance(saved_game_file, tuple):
        saved_game_data, save_metadata = saved_game_file
    else:
        saved_game_data = saved_game_file
    files = {} if save_files is None else save_files
    if saved_game_data is not None:
        files[b"DAADSAV"] = (saved_game_data, save_metadata or bytes(8))
    original_brkv = bytes(memory[0x202:0x204])
    file_call_count = 0
    key_stream = iter(keys)
    inputs = []
    if capture_inputs:
        map_path = image_path.with_suffix(".map")
        map_text = map_path.read_text()
        input_flags_start = int(re.search(
            r"^FLAGS\s+([0-9A-F]{6})", map_text, re.MULTILINE
        ).group(1), 16)
        input_objects_start = int(re.search(
            r"^OBJECTS\s+([0-9A-F]{6})", map_text, re.MULTILINE
        ).group(1), 16)
    key_index = 0
    key_delay = key_poll_delays[0] if key_poll_delays else 0

    def read_key():
        nonlocal key_index, key_delay
        key = next(key_stream)
        if capture_inputs:
            inputs.append(InputCapture(
                key, len(output),
                bytes(memory[input_flags_start:input_flags_start + 256]),
                bytes(memory[input_objects_start:input_objects_start + 255]),
            ))
        key_index += 1
        key_delay = (
            key_poll_delays[key_index] if key_index < len(key_poll_delays) else 0
        )
        return key

    selected_rom = memory[0xFE30]
    rom_images = {}
    bank_switches = []
    for _ in range(max_instructions):
        # Execute real banked extension code, not a stubbed native-call hook.
        # OSWORD &42 below still performs bounded mapped data reads.
        if memory[0xFE30] != selected_rom:
            if selected_rom in banks:
                banks[selected_rom][:] = bytes(memory[0x8000:0xC000])
            else:
                rom_images[selected_rom] = memory[0x8000:0xC000]
            selected_rom = memory[0xFE30]
            memory[0x8000:0xC000] = banks.get(
                selected_rom, rom_images.get(selected_rom, [0] * 0x4000))
            bank_switches.append(selected_rom)
        if cpu.pc == CALLER + 3:
            break
        if launch_image is not None and cpu.pc == 0xFFF7:
            pointer = cpu.x | cpu.y << 8
            end = pointer
            while memory[end] != 13 and end - pointer < 80:
                end += 1
            command = bytes(memory[pointer:end])
            if command == b"LOAD DAADRUN 0E00":
                memory[0xE00:0x6200] = [0xCC] * (0x6200 - 0xE00)
                memory[LOAD_BASE:LOAD_BASE + len(image)] = image
            elif command == b"BASIC":
                assert memory[0x202:0x204] == [0x34, 0xAB]
                assert memory[0xE00:0xE02] == [13, 255]
                assert memory[0x1900:0x1902] == [13, 255]
                break
            else:
                raise AssertionError(f"unexpected launch command: {command!r}")
        elif cpu.pc == OSBYTE and cpu.a == 134:
            cpu.x, cpu.y = screen.column - screen.left, screen.row - screen.top
        elif cpu.pc == OSBYTE and cpu.a == 25:
            if cpu.x != 0:
                raise AssertionError("font restore must reset the complete character set")
            font_definitions.clear()
            font_restored = True
        elif launch_image is not None and cpu.pc == OSBYTE and cpu.a in (0x83, 126):
            if cpu.a == 0x83:
                cpu.x, cpu.y = 0x00, 0x0E
        elif cpu.pc == OSWRCH:
            output.append(cpu.a)
            value = cpu.a
            if vdu_parameter_count:
                vdu_parameters.append(value)
                if len(vdu_parameters) == vdu_parameter_count:
                    process_vdu(vdu_command, vdu_parameters)
                    vdu_parameter_count = 0
                    vdu_parameters.clear()
            elif value in (17, 18, 19, 22, 23, 24, 25, 28, 31):
                vdu_command = value
                vdu_parameters = []
                vdu_parameter_count = {17: 1, 18: 2, 19: 5, 22: 1, 23: 9, 24: 8, 25: 5, 28: 4, 31: 2}[value]
            else:
                if capture_font and value in font_definitions:
                    bitmap = font_definitions[value]
                    font_glyphs.append((value, bitmap, screen.column, screen.row,
                                        text_ink, text_paper))
                    for row, bits in enumerate(bitmap):
                        for column in range(8):
                            px = screen.column * 8 + column
                            py = 255 - screen.row * 8 - row
                            graphics_pixels[py * 320 + px] = (
                                text_ink if bits & (128 >> column) else text_paper
                            )
                screen.write(value)
                if value == 12:
                    for y in range((31 - screen.bottom) * 8, (32 - screen.top) * 8):
                        start = y * 320 + screen.left * 8
                        count = (screen.right - screen.left + 1) * 8
                        graphics_pixels[start:start + count] = bytes((text_paper,)) * count
                elif capture_video and 32 <= value < 127:
                    text_writes.append((value, text_ink, text_paper))
        elif cpu.pc == OSNEWL:
            output.extend((10, 13))
            screen.newline()
        elif cpu.pc == OSRDCH:
            try:
                clock_value = (
                    clock_value + key_delay * max(clock_step, 1)
                ) & ((1 << 40) - 1)
                # Opt-in route driver acknowledges the real pager without
                # consuming command input. Paging tests leave this disabled.
                cpu.a = 32 if auto_more and memory[paging_address] else read_key()
            except StopIteration:
                raise AssertionError("native runtime requested more input than expected")
        elif cpu.pc == OSBYTE:
            if cpu.a == 126:
                cpu.x = 0
            elif cpu.a != 129 or cpu.x != 1 or cpu.y != 0:
                raise AssertionError("native runtime issued an unexpected OSBYTE call")
            else:
                try:
                    if key_delay:
                        key_delay -= 1
                        raise StopIteration
                    cpu.x = 32 if auto_more and memory[paging_address] else read_key()
                    cpu.y = 1 if cpu.x == 27 else 0
                except StopIteration:
                    # OSBYTE &81 waits for the requested centisecond before
                    # returning X=Y=&FF when no key is available.
                    clock_value = (clock_value + max(clock_step, 1)) & ((1 << 40) - 1)
                    cpu.x = cpu.y = 0xFF
        elif cpu.pc == OSFILE:
            control = cpu.x | (cpu.y << 8)
            name_pointer = memory[control] | (memory[control + 1] << 8)
            filename = []
            while memory[name_pointer] != 13 and len(filename) < 32:
                filename.append(memory[name_pointer])
                name_pointer += 1
            filename = bytes(filename)
            if not re.fullmatch(rb"[A-Z0-9]{1,7}", filename):
                raise AssertionError(f"unsafe save filename: {filename!r}")
            file_call_count += 1
            if file_calls is not None:
                file_calls.append((cpu.a, filename))
            record = files.get(filename)
            saved_game_data, save_metadata = record if record else (None, None)
            if cpu.a == file_error_action:
                if cpu.a == 0xFF and saved_game_data is not None:
                    destination = memory[control + 2] | (memory[control + 3] << 8)
                    memory[destination:destination + partial_load_bytes] = (
                        saved_game_data[:partial_load_bytes]
                    )
                file_error_action = None  # A subsequent retry may succeed.
                # Execute a real CPU BRK and a minimal MOS dispatch to BRKV.
                # This exercises stack unwinding, not just a mocked carry bit.
                memory[0x700:0x702] = (0x00, 0x00)
                memory[0x710:0x713] = (0x6C, 0x02, 0x02)
                memory[0xFFFE:0x10000] = (0x10, 0x07)
                cpu.pc = 0x700
                cpu.step()
                continue
            if cpu.a == 0:
                start = memory[control + 10] | (memory[control + 11] << 8)
                end = memory[control + 14] | (memory[control + 15] << 8)
                if not 256 <= end - start <= 511:
                    raise AssertionError("OSFILE SAVE used an unexpected data length")
                saved_game_data = bytes(memory[start:end])
                save_metadata = bytes(memory[control + 2:control + 10])
                files[filename] = (saved_game_data, save_metadata)
                cpu.a = 1
            elif cpu.a == 5:
                if saved_game_data is None:
                    cpu.a = 0
                else:
                    length = len(saved_game_data)
                    memory[control + 10] = length & 0xFF
                    memory[control + 11] = (length >> 8) & 0xFF
                    memory[control + 12] = (length >> 16) & 0xFF
                    memory[control + 13] = (length >> 24) & 0xFF
                    memory[control + 2:control + 10] = (
                        save_metadata if save_metadata is not None else bytes(8)
                    )
                    cpu.a = 1
            elif cpu.a == 0xFE:
                cpu.a = int(verify_saved_game)
            elif cpu.a == 0xFF:
                if saved_game_data is None:
                    raise AssertionError("OSFILE tried to load a missing save")
                destination = memory[control + 2] | (memory[control + 3] << 8)
                memory[destination:destination + len(saved_game_data)] = saved_game_data
                cpu.a = 1
            else:
                raise AssertionError(f"unexpected OSFILE action: {cpu.a}")
        elif cpu.pc == OSWORD:
            osword_calls += 1
            control = cpu.x | (cpu.y << 8)
            function = cpu.a
            if function == 0:
                destination = memory[control] | (memory[control + 1] << 8)
                maximum, minimum, upper = memory[control + 2:control + 5]
                line = bytearray()
                cpu.p &= ~1
                while True:
                    try:
                        key = read_key()
                    except StopIteration:
                        raise AssertionError("filename prompt requested more input than expected")
                    if key == 27:
                        cpu.p |= 1
                        break
                    if key == 13:
                        break
                    if key in (8, 127):
                        if line:
                            line.pop()
                    elif minimum <= key <= upper and len(line) < maximum:
                        line.append(key)
                memory[destination:destination + len(line) + 1] = (*line, 13)
                cpu.y = len(line)
                output.extend(line + b"\r")
            elif function == 1:
                memory[control:control + 5] = clock_value.to_bytes(5, "little")
                clock_value = (clock_value + clock_step) & ((1 << 40) - 1)
                clock_reads += 1
            elif function == 7:
                raw = bytes(memory[control:control + 8])
                channel, amplitude, pitch, duration = (
                    int.from_bytes(raw[i:i + 2], "little", signed=(i == 2))
                    for i in (0, 2, 4, 6)
                )
                if native_sound_blocks is None:
                    if channel != 0x11 or amplitude != -15:
                        raise AssertionError("BEEP changed a channel/envelope outside its contract")
                    if not 0 <= pitch <= 255 or not 1 <= duration <= 102:
                        raise AssertionError("BEEP issued an invalid or indefinite note")
                else:
                    native_sound_blocks.append((7, raw))
                if sound_calls is not None:
                    sound_calls.append(SoundCapture(
                        channel, amplitude, pitch, duration, clock_value, bytes(output),
                    ))
            elif function == 8 and native_sound_blocks is not None:
                native_sound_blocks.append((8, bytes(memory[control:control + 14])))
            elif function == 0x42:
                destination = sum(memory[control + 1 + index] << (8 * index) for index in range(4))
                length = memory[control + 5] | (memory[control + 6] << 8)
                bank = memory[control + 7]
                sideways = memory[control + 8] | (memory[control + 9] << 8)
                if (
                    not 1 <= length <= 32
                    or bank not in banks
                    or not 0x8000 <= sideways < 0xC000
                    or sideways + length > 0xC000
                ):
                    raise AssertionError(
                        "native runtime issued an invalid OSWORD &42 transfer: "
                        f"op={memory[control]:#04x}, length={length}, bank={bank}, "
                        f"address={sideways:#06x}"
                    )
                if memory[control] == 0x80:
                    payload = bytes(memory[destination : destination + length])
                    start = sideways - 0x8000
                    banks[bank][start : start + length] = payload
                    if selected_rom == bank:
                        memory[sideways : sideways + length] = payload
                    if sideways_writes is not None:
                        sideways_writes.append((bank, sideways, payload))
                else:
                    source = (memory[0x8000:0xC000] if selected_rom == bank
                              else banks[bank])
                    memory[destination : destination + length] = source[
                        sideways - 0x8000 : sideways - 0x8000 + length]
                    read_requests.append((bank, sideways, length))
                touched_banks.add(bank)
            elif function == 9:
                x = (memory[control] | (memory[control + 1] << 8)) // 4
                y = (memory[control + 2] | (memory[control + 3] << 8)) // 4
                memory[control + 4] = (
                    graphics_pixels[y * 320 + x]
                    if 0 <= x < 320 and 0 <= y < 256
                    else 0xFF
                )
        cpu.step()
    else:
        raise AssertionError(
            f"native interpreter did not return to its caller (PC={cpu.pc:04X}, "
            f"output tail={bytes(output[-600:])!r})"
        )
    if decimal_flag and not cpu.p & 0x08:
        raise AssertionError("native interpreter did not restore the caller's decimal flag")
    if cpu.p != caller_status:
        raise AssertionError("native interpreter did not restore the caller's processor status")
    if launch_image is None and cpu.sp != caller_stack_pointer:
        raise AssertionError("native interpreter did not restore the caller's stack pointer")
    if file_call_count and bytes(memory[0x202:0x204]) != original_brkv:
        raise AssertionError("persistent save operation did not restore MOS BRKV")
    if native_state is not None:
        native_state.append({
            "zero_page": bytes(memory[0x70:0x76]),
            "rom_shadow": memory[0xF4],
            "rom_select": memory[0xFE30],
            "bank_switches": tuple(bank_switches),
        })

    result = (bytes(output), touched_banks, osword_calls, read_requests)
    if capture_raster_state:
        raster_labels = {
            fields[-1].removeprefix("."): int(fields[1], 16)
            for line in labels.splitlines() if len(fields := line.split()) >= 3
        }
        result = (*result, {
            "upper_palette": bytes(memory[raster_labels["raster_split_palette"]:
                                          raster_labels["raster_split_palette"] + 16]),
            "installed": memory[raster_labels["raster_split_installed"]],
            "active": memory[raster_labels["raster_split_active"]],
            "acccon": memory[0xFE34],
            "irq": bytes(memory[0x204:0x206]),
        })
    if capture_shadow:
        if not v3_raster:
            raise ValueError("raw shadow capture requires the V3 raster build")
        result = (*result, bytes(memory.shadow))
    if capture_flags or capture_objects:
        map_path = image_path.with_suffix(".map")
        map_text = map_path.read_text()
        if capture_flags:
            flags_match = re.search(r"^FLAGS\s+([0-9A-F]{6})", map_text, re.MULTILINE)
            if flags_match is None:
                raise AssertionError("link map does not contain the FLAGS segment")
            flags_start = int(flags_match.group(1), 16)
            result = (*result, bytes(memory[flags_start : flags_start + 256]))
        if capture_objects:
            objects_match = re.search(r"^OBJECTS\s+([0-9A-F]{6})", map_text, re.MULTILINE)
            if objects_match is None:
                raise AssertionError("link map does not contain the OBJECTS segment")
            objects_start = int(objects_match.group(1), 16)
            result = (*result, bytes(memory[objects_start : objects_start + 255]))
    if capture_screen:
        result = (*result, screen.capture())
    if capture_graphics:
        result = (*result, bytes(graphics_pixels))
    if capture_video:
        result = (*result, VideoCapture(
            tuple(palette), text_ink, text_paper,
            tuple(text_writes), tuple(palette_frames),
        ))
    if capture_saved_game:
        saved_record = (
            None if saved_game_data is None or save_metadata is None
            else (saved_game_data, save_metadata)
        )
        result = (*result, saved_record)
    if capture_clock_reads:
        result = (*result, clock_reads)
    if capture_inputs:
        result = (*result, tuple(inputs))
    if capture_font:
        result = (*result, FontCapture(
            tuple(font_glyphs), bytes(memory[0x7800:0x8000]), font_restored,
        ))
    return result


def with_named_test_containers(data: bytes) -> bytes:
    """Give container-response fixtures real objects/descriptions for IDs 1/2."""
    header = parse_ddb_header(BankedFileReader.from_bytes(data))
    result = bytearray(data)
    count = max(header.object_count, 3)
    description = (header.base_address + len(result)).to_bytes(2, "little")
    result.extend(bytes(c ^ 255 for c in b"A test chest.") + b"\xf5")
    for field, name, stride, default in (
        (24, "object_initially_at", 1, b"\0"),
        (26, "object_names", 2, b"\xff\xff"),
        (28, "object_attributes", 1, b"\x40"),
        (30, "object_extra_attributes", 2, b"\0\0"),
        (12, "object_text_lookup", 2, description),
    ):
        offset = header.file_offsets[name]
        original = data[offset:offset + header.object_count * stride]
        result[field:field + 2] = (header.base_address + len(result)).to_bytes(2, "little")
        result.extend(original + default * (count - header.object_count))
    result[3] = count
    result[32:34] = (header.base_address + len(result)).to_bytes(2, "little")
    return bytes(result)


def myadvent_with_object_actions(
    get_actions: bytes = bytes((40, 0, 22)),
    drop_actions: bytes = bytes((41, 0, 22)),
    object_position: int | None = None,
    object_weight: int | None = None,
    object_wearable: bool = False,
    nouns: tuple[int, int] = (100, 100),
    ddb_data: bytes | None = None,
    object_description: str | None = None,
    named_containers: bool = False,
) -> bytes:
    """Expose object condacts in a test copy of MYADVENT's response process."""
    ddb = bytearray(
        ddb_data if ddb_data is not None else MYADVENT_DDB.read_bytes()
    )
    header = parse_ddb_header(BankedFileReader.from_bytes(ddb))
    process_table = header.file_offsets["process_table"]
    process_offset = (
        int.from_bytes(ddb[process_table + 18 : process_table + 20], "little")
        - header.base_address
    )

    for entry_index, (verb, actions) in enumerate(
        ((20, get_actions), (21, drop_actions))
    ):
        entry_offset = process_offset + entry_index * 4
        if ddb[entry_offset : entry_offset + 2] != bytes((31, 101)):
            raise AssertionError("MYADVENT response test entries changed")
        action_offset = (
            int.from_bytes(
                ddb[entry_offset + 2 : entry_offset + 4], "little"
            )
            - header.base_address
        )
        next_action_offset = (
            int.from_bytes(
                ddb[entry_offset + 6 : entry_offset + 8], "little"
            )
            - header.base_address
        )
        if len(actions) > next_action_offset - action_offset:
            raise AssertionError("test condacts do not fit the response entry")
        ddb[entry_offset : entry_offset + 2] = bytes((verb, nouns[entry_index]))
        ddb[action_offset : action_offset + len(actions)] = actions

    if object_position is not None:
        position_offset = header.file_offsets["object_initially_at"]
        if position_offset is None:
            raise AssertionError("MYADVENT has no object position table")
        ddb[position_offset] = object_position
    if object_weight is not None:
        weight_offset = header.file_offsets["object_attributes"]
        if weight_offset is None:
            raise AssertionError("MYADVENT has no object weight table")
        ddb[weight_offset] = object_weight
    if object_wearable:
        weight_offset = header.file_offsets["object_attributes"]
        if weight_offset is None:
            raise AssertionError("MYADVENT has no object attribute table")
        ddb[weight_offset] |= 0x80
    if object_description is not None:
        lookup_offset = header.file_offsets["object_text_lookup"]
        if lookup_offset is None:
            raise AssertionError("MYADVENT has no object text lookup table")
        address = int.from_bytes(
            ddb[lookup_offset : lookup_offset + 2], "little"
        )
        text_offset = address - header.base_address
        next_table_offset = min(
            offset
            for offset in header.file_offsets.values()
            if offset is not None and offset > text_offset
        )
        encoded = bytes(
            character ^ 0xFF for character in object_description.encode("ascii")
        ) + b"\xf5"
        if text_offset + len(encoded) > next_table_offset:
            raise AssertionError("test object description overlaps the next DDB table")
        ddb[text_offset : text_offset + len(encoded)] = encoded
    # Keep the custom test handler's DONE result from falling through to the
    # game's built-in automatic object actions in its caller.
    parent_process = (
        int.from_bytes(ddb[process_table + 10 : process_table + 12], "little")
        - header.base_address
    )
    dispatch_stream = len(ddb)
    ddb.extend((75, 9, 114, 22, 0xFF))
    ddb[parent_process + 2 : parent_process + 4] = (
        header.base_address + dispatch_stream
    ).to_bytes(2, "little")
    ddb[32:34] = (header.base_address + len(ddb)).to_bytes(2, "little")
    return with_named_test_containers(bytes(ddb)) if named_containers else bytes(ddb)


def myadvent_with_two_objects(
    first_position: int,
    first_weight: int,
    second_position: int,
    second_weight: int,
) -> bytes:
    """Append a named second object to MYADVENT for object-weight tests."""
    ddb = bytearray(MYADVENT_DDB.read_bytes())
    header = parse_ddb_header(BankedFileReader.from_bytes(ddb))
    if header.object_count != 1:
        raise AssertionError("MYADVENT object fixture changed")
    vocabulary = DdbContentReader(
        BankedFileReader.from_bytes(ddb), header
    ).read_vocabulary()
    torch_id = next(
        word.value
        for word in vocabulary
        if word.word == b"TORCH" and word.word_type == 2
    )
    bill_id = next(
        word.value
        for word in vocabulary
        if word.word == b"BILL" and word.word_type == 2
    )
    object_text_lookup = header.file_offsets["object_text_lookup"]
    if object_text_lookup is None:
        raise AssertionError("MYADVENT has no object text lookup table")
    first_text_address = int.from_bytes(
        ddb[object_text_lookup : object_text_lookup + 2], "little"
    )
    names_offset = len(ddb)
    ddb.extend((torch_id, 0xFF, bill_id, 0xFF))
    attributes_offset = len(ddb)
    ddb.extend((first_weight | 0x80, second_weight))
    positions_offset = len(ddb)
    ddb.extend((first_position, second_position, 0xFF))
    object_text_lookup_offset = len(ddb)
    second_text_offset = object_text_lookup_offset + 4
    ddb.extend(
        first_text_address.to_bytes(2, "little")
        + (header.base_address + second_text_offset).to_bytes(2, "little")
    )
    second_description = b"A man named Bill."
    ddb.extend(bytes(character ^ 0xFF for character in second_description) + b"\xf5")
    ddb[3] = 2
    for header_offset, file_offset in (
        (12, object_text_lookup_offset),
        (24, positions_offset),
        (26, names_offset),
        (28, attributes_offset),
    ):
        ddb[header_offset : header_offset + 2] = (
            header.base_address + file_offset
        ).to_bytes(2, "little")
    ddb[32:34] = (header.base_address + len(ddb)).to_bytes(2, "little")
    return bytes(ddb)


def assert_reads_stay_within_extents(
    test: unittest.TestCase,
    requests: list[tuple[int, int, int]],
    mapping: bytes,
) -> None:
    extents = []
    for index in range(mapping[0]):
        record = 3 + index * 7
        bank = mapping[record + 2]
        bank_start = int.from_bytes(mapping[record + 3 : record + 5], "little")
        extent_length = int.from_bytes(mapping[record + 5 : record + 7], "little")
        extents.append((bank, bank_start, extent_length))

    for bank, sideways, length in requests:
        bank_offset = sideways - 0x8000
        test.assertTrue(
            any(
                bank == extent_bank
                and extent_start <= bank_offset
                and bank_offset + length <= extent_start + extent_length
                for extent_bank, extent_start, extent_length in extents
            ),
            f"OSWORD read crossed an extent: bank={bank}, offset={bank_offset:#x}, length={length}",
        )


class Master128InterpreterTests(unittest.TestCase):
    def test_pixel_graphics_reaches_every_native_x_without_a_lookup_table(self) -> None:
        from tests.test_master128_process_loop import entry, process_ddb

        builder = CommandStreamBuilder()
        for x in range(320):
            builder.move_abs(x, 0).line_rel(0, 0)
        stream = builder.finish()
        graphics = build_bundle(
            (Entry(entry_id=5, kind=0, stream=stream),),
            (Font(font_id=0, cell_width=6, bitmap=bytes(2048)),),
            default_text_font_id=0,
        )
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                output, _, _, _ = run_interpreter(
                    process_ddb([[entry(84, 5, 28, 0, 22)]]),
                    graphics=graphics, keys=b"", language_profile=profile,
                )
                for x in range(320):
                    expected = (
                        bytes((25, 4))
                        + (x * 4).to_bytes(2, "little")
                        + b"\0\0"
                    )
                    self.assertIn(expected, output, f"pixel X={x}")

    def test_native_picture_draws_relative_lines_with_mos_rasterizer(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154:159] = bytes((84, 5, 28, 0, 22))
        graphics = build_bundle(
            (
                Entry(
                    entry_id=5,
                    kind=0,
                    stream=CommandStreamBuilder().move_abs(0, 0).line_rel(10, 10).finish(),
                ),
            ),
            (Font(font_id=0, cell_width=6, bitmap=bytes(2048)),),
            default_text_font_id=0,
        )

        output, _, _, _ = run_interpreter(
            bytes(ddb), graphics=graphics, keys=b"GO\r\x1b"
        )

        self.assertIn(bytes((25, 4, 0, 0, 0, 0)), output)
        self.assertIn(bytes((25, 5, 40, 0, 40, 0)), output)

    def test_native_picture_draws_blocks_and_bundle_font_text(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154:159] = bytes((84, 5, 28, 0, 22))
        bitmap = bytearray(2048)
        bitmap[0x41 * 8] = 0x80
        graphics = build_bundle(
            (
                Entry(
                    entry_id=5,
                    kind=0,
                    stream=CommandStreamBuilder().move_abs(0, 0).block_to(2, 2).text(0x41, 0, 255).finish(),
                ),
            ),
            (Font(font_id=0, cell_width=6, bitmap=bytes(bitmap)),),
            default_text_font_id=0,
        )

        output, _, _, _ = run_interpreter(
            bytes(ddb), graphics=graphics, keys=b"GO\r\x1b"
        )

        self.assertIn(bytes((25, 5, 8, 0, 8, 0)), output)
        self.assertIn(bytes((25, 69, 0, 0, 252, 3)), output)

    def test_native_picture_calls_scaled_mirrored_subroutine(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154:159] = bytes((84, 5, 28, 0, 22))
        subroutine = Entry(
            entry_id=6,
            kind=1,
            stream=CommandStreamBuilder().move_rel(8, 0).line_rel(0, 8).finish(),
            palette=(0, 0, 0, 0),
            initial_ink=0,
            initial_paper=0,
            line=0,
            column=0,
            height=0,
            width=0,
        )
        picture = Entry(
            entry_id=5,
            kind=0,
            stream=bytes((1, 10, 10, 11, 6, 1, 1, 0)),
        )
        graphics = build_bundle(
            (picture, subroutine),
            (Font(font_id=0, cell_width=6, bitmap=bytes(2048)),),
            default_text_font_id=0,
        )

        output, _, _, _ = run_interpreter(
            bytes(ddb), graphics=graphics, keys=b"GO\r\x1b"
        )

        self.assertIn(bytes((25, 4, 36, 0, 40, 0)), output)
        self.assertIn(bytes((25, 5, 36, 0, 44, 0)), output)

    def test_native_fill_and_shade_use_a_bounded_worklist(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154:159] = bytes((84, 5, 28, 0, 22))
        bitmap = bytearray(2048)
        bitmap[0x41 * 8] = 0x80
        outline = (CommandStreamBuilder().move_abs(10, 10).line_rel(10, 0)
                   .line_rel(0, 10).line_rel(-10, 0).line_rel(0, -10).finish()[:-1])
        bundles = []
        for fill_command in (encode_fill_rel(5, 5), encode_shade_rel(5, 5, 0x41)):
            picture = Entry(
                entry_id=5,
                kind=0,
                stream=outline + fill_command + bytes((0,)),
            )
            bundles.append(
                build_bundle(
                    (picture,),
                    (Font(font_id=0, cell_width=6, bitmap=bytes(bitmap)),),
                    default_text_font_id=0,
                )
            )

        fill_output, _, fill_oswords, _, fill_pixels = run_interpreter(
            bytes(ddb), graphics=bundles[0], keys=b"GO\r\x1b", capture_graphics=True
        )
        shade_output, _, shade_oswords, _, shade_pixels = run_interpreter(
            bytes(ddb), graphics=bundles[1], keys=b"GO\r\x1b", capture_graphics=True
        )

        self.assertGreater(fill_oswords, 20)
        self.assertGreater(shade_oswords, 20)
        self.assertIn(bytes((25, 5, 76, 0, 60, 0)), fill_output)
        self.assertIn(bytes((25, 69, 64, 0, 60, 0)), shade_output)
        self.assertEqual(fill_pixels[15 * 320 + 19], 1)
        self.assertEqual(shade_pixels[15 * 320 + 16], 1)
        self.assertEqual(shade_pixels[15 * 320 + 17], 0)

    def test_native_fill_covers_a_full_screen_without_worklist_overflow(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154:159] = bytes((84, 5, 28, 0, 22))
        graphics = build_bundle(
            (Entry(entry_id=5, kind=0, stream=CommandStreamBuilder().fill_rel(0, 0).finish()),),
            (Font(font_id=0, cell_width=6, bitmap=bytes(2048)),),
            default_text_font_id=0,
        )

        output, _, _, _, pixels = run_interpreter(
            bytes(ddb), graphics=graphics, keys=b"GO\r\x1b", capture_graphics=True,
        )

        self.assertNotIn(b"BAD DDB DATA", output)
        self.assertEqual(pixels, bytes((1,)) * (320 * 256))

    def test_native_picture_rejects_truncated_and_trailing_stream_data(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154:159] = bytes((84, 5, 28, 0, 22))
        base = bytearray(
            build_bundle(
                (Entry(entry_id=5, kind=0, stream=b"\x00"),),
                (Font(font_id=0, cell_width=6, bitmap=bytes(2048)),),
                default_text_font_id=0,
            )
        )
        stream_offset = ENTRY.unpack_from(base, 24)[14]
        truncated = bytearray(base)
        truncated[stream_offset] = 2
        trailing = bytearray(base)
        trailing.append(0xAA)
        trailing[24 + 16 : 24 + 18] = (2).to_bytes(2, "little")

        for graphics in (truncated, trailing):
            with self.subTest(graphics=bytes(graphics[-2:])):
                output, _, _, _ = run_interpreter(
                    bytes(ddb), graphics=bytes(graphics), keys=b"GO\r\x1b"
                )
                self.assertIn(b"BAD DDB DATA", output)

    def test_picture_display_sets_shadow_mode_palette_and_clips_points(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154:159] = bytes((84, 5, 28, 0, 22))
        graphics = build_bundle(
            (
                Entry(
                    entry_id=5,
                    kind=0,
                    palette=(0, 1, 2, 7),
                    line=2,
                    column=3,
                    height=2,
                    width=4,
                    stream=(CommandStreamBuilder().plot_abs(32, 230)
                            .plot_abs(0, 230).plot_abs(32, 200).finish()),
                ),
            ),
            (Font(font_id=0, cell_width=6, bitmap=bytes(2048)),),
            default_text_font_id=0,
        )

        output, banks, _, _ = run_interpreter(
            bytes(ddb), graphics=graphics, keys=b"GO\r\x1b"
        )

        self.assertIn(bytes((22, 129)), output)
        for logical, physical in enumerate((0, 1, 2, 7)):
            self.assertIn(bytes((19, logical, physical, 0, 0, 0)), output)
        # Native pixel (32,230), then BBC PLOT units (128,920).
        self.assertIn(bytes((25, 69, 128, 0, 152, 3)), output)
        self.assertEqual(output.count(bytes((25, 69)), 0, len(output)), 1)
        self.assertEqual(banks, {5, 7})

    def test_picture_stream_crosses_physical_bank_and_logical_extent_boundary(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154:159] = bytes((84, 5, 28, 0, 22))
        graphics = build_bundle(
            (
                Entry(
                    entry_id=5,
                    kind=0,
                    palette=(0, 1, 2, 7),
                    line=2,
                    column=3,
                    height=2,
                    width=4,
                    stream=CommandStreamBuilder().plot_abs(32, 230).finish(),
                ),
            ),
            (Font(font_id=0, cell_width=6, bitmap=bytes(2048)),),
            default_text_font_id=0,
        )
        stream_offset = ENTRY.unpack_from(graphics, 24)[14]
        split_at = stream_offset + 2
        mapping, _ = make_graphics_extent_map(bytes(ddb), graphics, split_at)

        output, banks, _, reads = run_interpreter(
            bytes(ddb),
            graphics=graphics,
            keys=b"GO\r\x1b",
            graphics_split_at=split_at,
        )

        assert_reads_stay_within_extents(self, reads, mapping)
        self.assertTrue(
            any(bank == 7 and address + length == 0xC000 for bank, address, length in reads)
        )
        self.assertTrue(any(bank == 4 for bank, _, _ in reads))
        self.assertIn(bytes((25, 69, 128, 0, 152, 3)), output)
        self.assertEqual(banks, {4, 5, 7})

    def test_text_only_startup_uses_mode_129_without_reading_graphics(self) -> None:
        output, banks, _, _ = run_interpreter(
            build_smoke_ddb(), keys=b"\x1b"
        )
        self.assertIn(bytes((22, 129)), output)
        self.assertNotIn(bytes((22, 132)), output)
        self.assertEqual(banks, {5, 7})

    def test_executes_one_word_and_nested_process_through_two_banks(self) -> None:
        output, banks, osword_calls, reads = run_interpreter(build_smoke_ddb())
        self.assertIn(b"> GO\n\r", output)
        self.assertIn(b"NATIVE PATH OK.\n\r", output)
        self.assertTrue(output.endswith(b"NATIVE PATH OK.\n\r"))
        self.assertEqual(banks, {5, 7})
        self.assertTrue(any(length > 1 for _, _, length in reads))
        self.assertLess(osword_calls, 50)

    def test_rejects_unsupported_ddb_version_clearly(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[0] = 4
        output, _, _, _ = run_interpreter(bytes(ddb), keys=b"")
        self.assertIn(b"UNSUPPORTED DDB", output)

    def test_runs_myadvent_opening_look_from_the_real_ddb(self) -> None:
        output, banks, osword_calls, reads = run_interpreter(
            MYADVENT_DDB.read_bytes(),
            keys=b"\x00LOOK\r\x1b",
        )
        self.assertIn(b"> LOOK\n\r", output)
        self.assertIn(b"EMPTY DATABASE - DAAD V2.", output)
        # "leads" ends exactly at column 40; its following separator is
        # suppressed because MOS has already advanced to the next row.
        self.assertIn(b"I'm at location number one. A road leadsnorth.\n\r", output)
        self.assertIn(b"Visible exits: north", output)
        self.assertNotIn(b"UNSUPPORTED CONDACT", output)
        self.assertEqual(banks, {5, 7})
        self.assertGreater(osword_calls, 50)
        # Real Process-0 execution includes the initialization/presentation
        # processes previously bypassed by the host command loop.
        self.assertLess(osword_calls, 2500)
        self.assertTrue(any(length > 1 for _, _, length in reads))

    def test_myadvent_output_uses_readable_mode4_rows(self) -> None:
        output, _, _, _, screen = run_interpreter(
            MYADVENT_DDB.read_bytes(),
            keys=b"\x00LOOK\r\x1b",
            capture_screen=True,
        )
        command_frames = [
            line for frame in screen.cleared_frames for line in frame
        ]
        self.assertIn("> LOOK", command_frames)

        final_rows = screen.rows
        self.assertEqual(final_rows[:2],
                         ("I'm at location number one. A road leads", "north."))
        self.assertIn("Visible exits: north", final_rows)
        description_row = next(
            index for index, line in enumerate(final_rows)
            if "I'm at location number one." in line
        )
        exits_row = final_rows.index("Visible exits: north")
        prompt_row = next(
            index for index, line in enumerate(final_rows)
            if line == ">"
        )
        self.assertLess(description_row, exits_row)
        self.assertLess(exits_row, prompt_row)
        self.assertIn(b"\n\r", output)

    def test_myadvent_say_bill_runs_response_and_updates_flag(self) -> None:
        output, _, _, _, flags = run_interpreter(
            MYADVENT_DDB.read_bytes(),
            keys=b"\x00SAY BILL\r\x1b",
            capture_flags=True,
        )
        self.assertIn(b"> SAY BILL\n\r", output)
        self.assertNotIn(b"?\r", output)
        self.assertIn(b"\n\rhi\n\r", output)
        self.assertNotIn(b"I can't do that.", output)
        self.assertNotIn(b"I was not able to understand any of that.", output)
        self.assertNotIn(b"UNSUPPORTED CONDACT", output)
        self.assertEqual(flags[64], 1)

    def test_later_say_bill_replies_follow_flag_and_torch_state(self) -> None:
        output, _, _, _, flags, objects = run_interpreter(
            MYADVENT_DDB.read_bytes(),
            keys=(
                b"\x00SAY BILL\r"
                b"SAY BILL\r"
                b"SAY BILL\r"
                b"SAY BILL\r\x1b"
            ),
            capture_flags=True,
            capture_objects=True,
        )

        self.assertIn(b"\n\rhi\n\r", output)
        self.assertIn(b"\n\rwow\n\r", output)
        self.assertIn(b"\n\rno more\n\r", output)
        self.assertEqual(output.count(b"\n\rno more\n\r"), 2)
        self.assertNotIn(b"UNSUPPORTED CONDACT", output)
        self.assertNotIn(b"I can't do that.", output)
        self.assertEqual(flags[64], 255)
        self.assertEqual(flags[1], 0)
        self.assertEqual(objects[0], 252)

    def test_say_bill_asks_where_torch_is_when_it_is_not_carried(self) -> None:
        ddb = bytearray(MYADVENT_DDB.read_bytes())
        header = parse_ddb_header(BankedFileReader.from_bytes(ddb))
        object_table = header.file_offsets["object_initially_at"]
        self.assertIsNotNone(object_table)
        ddb[object_table] = 1

        output, _, _, _, flags, objects = run_interpreter(
            bytes(ddb),
            keys=b"\x00SAY BILL\rSAY BILL\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )

        self.assertIn(b"\n\rhi\n\r", output)
        self.assertIn(b"\n\rwhere torch\n\r", output)
        self.assertNotIn(b"\n\rwow\n\r", output)
        self.assertNotIn(b"UNSUPPORTED CONDACT", output)
        self.assertEqual(flags[64], 1)
        self.assertEqual(flags[1], 1)
        self.assertEqual(objects[0], 1)

    def test_get_drop_and_take_update_object_state_and_messages(self) -> None:
        output, _, _, _, flags, objects = run_interpreter(
            myadvent_with_object_actions(),
            keys=(
                b"\x00GET TORCH\r"
                b"DROP TORCH\r"
                b"TAKE TORCH\r"
                b"DROP TORCH\r"
                b"DROP TORCH\r\x1b"
            ),
            capture_flags=True,
            capture_objects=True,
            auto_more=True,
        )

        self.assertIn(b"I already have the pocket torch. (lit)", output)
        self.assertIn(b"I've dropped the pocket torch. (lit)", output)
        self.assertIn(b"I now have the pocket torch. (lit)", output)
        self.assertIn(b"I don't have the pocket torch. (lit)", output)
        self.assertNotIn(b"(lit).", output)
        self.assertNotIn(b"UNSUPPORTED CONDACT", output)
        self.assertEqual(flags[1], 0)
        self.assertEqual(objects[0], 1)
        # The final failed DROP still refers to the room's torch.
        self.assertEqual(flags[51], 0)
        self.assertEqual(flags[54], 1)

    def test_create_and_destroy_update_object_presence_and_carried_count(self) -> None:
        created_output, _, _, _, created_flags, created_objects = run_interpreter(
            myadvent_with_object_actions(
                get_actions=bytes((51, 1, 0, 44, 0, 22)),
                object_position=252,
            ),
            keys=b"\x00GET TORCH\r\x1b\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertNotIn(b"UNSUPPORTED CONDACT", created_output)
        self.assertEqual(created_objects[0], created_flags[38])
        self.assertEqual(created_flags[1], 0)

        recreated_output, _, _, _, recreated_flags, recreated_objects = (
            run_interpreter(
                myadvent_with_object_actions(
                    get_actions=bytes((51, 1, 0, 40, 0, 44, 0, 22)),
                    object_position=1,
                ),
                keys=b"\x00GET TORCH\r\x1b\x1b",
                capture_flags=True,
                capture_objects=True,
            )
        )
        self.assertNotIn(b"UNSUPPORTED CONDACT", recreated_output)
        self.assertEqual(recreated_objects[0], recreated_flags[38])
        self.assertEqual(recreated_flags[1], 0)

        destroyed_output, _, _, _, destroyed_flags, destroyed_objects = (
            run_interpreter(
                myadvent_with_object_actions(
                    get_actions=bytes((51, 1, 0, 40, 0, 43, 0, 22)),
                    object_position=1,
                ),
                keys=b"\x00GET TORCH\r\x1b\x1b",
                capture_flags=True,
                capture_objects=True,
            )
        )
        self.assertNotIn(b"UNSUPPORTED CONDACT", destroyed_output)
        self.assertEqual(destroyed_objects[0], 252)
        self.assertEqual(destroyed_flags[1], 0)

    def test_swap_exchanges_located_and_absent_objects_and_carried_count(self) -> None:
        output, _, _, _, flags, objects = run_interpreter(
            myadvent_with_object_actions(
                get_actions=bytes((51, 1, 0, 40, 0, 45, 0, 1, 22)),
                ddb_data=myadvent_with_two_objects(1, 0, 1, 0),
            ),
            keys=b"\x00GET TORCH\r\x1b\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertNotIn(b"UNSUPPORTED CONDACT", output)
        self.assertEqual(objects[:2], bytes((1, 254)))
        self.assertEqual(flags[1], 1)

        absent_output, _, _, _, absent_flags, absent_objects = run_interpreter(
            myadvent_with_object_actions(
                get_actions=bytes((51, 1, 0, 45, 0, 1, 22)),
                ddb_data=myadvent_with_two_objects(1, 0, 252, 0),
            ),
            keys=b"\x00GET TORCH\r\x1b\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertNotIn(b"UNSUPPORTED CONDACT", absent_output)
        self.assertEqual(absent_objects[:2], bytes((252, 1)))
        self.assertEqual(absent_flags[1], 0)

    def test_get_checks_presence_carry_count_and_weight(self) -> None:
        missing_output, _, _, _, _, missing_objects = run_interpreter(
            myadvent_with_object_actions(object_position=252),
            keys=b"\x00TAKE TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(b"There isn't one of those here.", missing_output)
        self.assertEqual(missing_objects[0], 252)

        absent_drop_output, _, _, _, _, absent_drop_objects = run_interpreter(
            myadvent_with_object_actions(object_position=252),
            keys=b"\x00DROP TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(b"I don't have one of those.", absent_drop_output)
        self.assertEqual(absent_drop_objects[0], 252)

        worn_output, _, _, _, _, worn_objects = run_interpreter(
            myadvent_with_object_actions(object_position=253),
            keys=b"\x00DROP TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(b"I'm wearing the pocket torch. (lit)", worn_output)
        self.assertEqual(worn_objects[0], 253)

        count_output, _, _, _, count_flags, count_objects = run_interpreter(
            myadvent_with_object_actions(
                get_actions=bytes((51, 37, 0, 40, 0, 22))
            ),
            keys=b"\x00DROP TORCH\rTAKE TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(b"I can't carry any more things.", count_output)
        self.assertEqual(count_flags[37], 0)
        self.assertEqual(count_objects[0], 1)

        weight_output, _, _, _, weight_flags, weight_objects = run_interpreter(
            myadvent_with_object_actions(object_weight=11),
            keys=b"\x00DROP TORCH\rTAKE TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(
            b"The pocket torch. (lit) weighs too much for me.", weight_output
        )
        self.assertEqual(weight_flags[1], 0)
        self.assertEqual(weight_objects[0], 1)

    def test_object_messages_strip_leading_articles_from_descriptions(self) -> None:
        for description in (
            "A pocket torch. (lit)",
            "An old torch. (lit)",
            "The old torch. (lit)",
        ):
            with self.subTest(description=description):
                output, _, _, _ = run_interpreter(
                    myadvent_with_object_actions(object_description=description),
                    keys=b"\x00DROP TORCH\r\x1b",
                    split_at=65,
                )
                self.assertIn(b"I've dropped the ", output)
                self.assertIn(b"torch. (lit)", output)
                self.assertNotIn(b"(lit).", output)

    def test_wear_and_remove_update_object_position_and_carried_count(self) -> None:
        output, _, _, _, flags, objects = run_interpreter(
            myadvent_with_object_actions(
                get_actions=bytes((42, 0, 22)),
                drop_actions=bytes((39, 0, 22)),
                object_position=254,
                object_wearable=True,
            ),
            keys=b"\x00GET TORCH\rDROP TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )

        self.assertIn(b"I'm now wearing the pocket torch. (lit)", output)
        self.assertIn(b"I've removed the pocket torch. (lit)", output)
        self.assertNotIn(b"UNSUPPORTED CONDACT", output)
        self.assertEqual(flags[1], 1)
        self.assertEqual(objects[0], 254)

    def test_wear_and_remove_use_standard_failure_messages(self) -> None:
        output, _, _, _, flags, objects = run_interpreter(
            myadvent_with_object_actions(
                get_actions=bytes((42, 0, 22)),
                drop_actions=bytes((39, 0, 22)),
                object_position=254,
            ),
            keys=b"\x00GET TORCH\rDROP TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(b"I can't wear the pocket torch. (lit)", output)
        self.assertIn(b"I'm not wearing the pocket torch. (lit)", output)
        self.assertEqual(flags[1], 1)
        self.assertEqual(objects[0], 254)

        already_wearing_output, _, _, _, _, already_wearing_objects = (
            run_interpreter(
                myadvent_with_object_actions(
                    get_actions=bytes((42, 0, 22)),
                    object_position=253,
                    object_wearable=True,
                ),
                keys=b"\x00GET TORCH\r\x1b",
                capture_flags=True,
                capture_objects=True,
            )
        )
        self.assertIn(
            b"I'm already wearing the pocket torch. (lit)",
            already_wearing_output.replace(b"\n\r", b""),
        )
        self.assertEqual(already_wearing_objects[0], 253)

        wrong_state_output, _, _, _, _, wrong_state_objects = run_interpreter(
            myadvent_with_object_actions(
                drop_actions=bytes((39, 0, 22)),
                object_position=253,
            ),
            keys=b"\x00DROP TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(
            b"I can't remove the pocket torch. (lit)", wrong_state_output
        )
        self.assertEqual(wrong_state_objects[0], 253)

    def test_remove_respects_carry_limit_and_worn_weight(self) -> None:
        hands_full_output, _, _, _, full_flags, full_objects = run_interpreter(
            myadvent_with_object_actions(
                drop_actions=bytes((51, 37, 0, 39, 0, 22)),
                object_position=253,
                object_wearable=True,
            ),
            keys=b"\x00DROP TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(
            b"I can't remove the pocket torch. (lit)  My hands are full.",
            hands_full_output,
        )
        self.assertEqual(full_flags[1], 1)
        self.assertEqual(full_objects[0], 253)

        weight_output, _, _, _, weight_flags, weight_objects = run_interpreter(
            myadvent_with_object_actions(
                get_actions=bytes((51, 37, 2, 51, 52, 10, 40, 1, 22)),
                nouns=(101, 100),
                ddb_data=myadvent_with_two_objects(253, 6, 1, 6),
            ),
            keys=b"\x00GET BILL\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(
            b"The man named Bill. weighs too much for me.", weight_output
        )
        self.assertEqual(weight_flags[1], 1)
        self.assertEqual(weight_objects[:2], bytes((253, 1)))

    def test_putin_and_takeout_update_container_state_and_carried_count(self) -> None:
        output, _, _, _, flags, objects = run_interpreter(
            myadvent_with_object_actions(
                drop_actions=bytes((91, 0, 2, 22)),
                get_actions=bytes((90, 0, 2, 22)),
                named_containers=True,
                ddb_data=myadvent_with_two_objects(254, 1, 2, 0),
            ),
            keys=b"\x00GET TORCH\rDROP TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )

        self.assertNotIn(b"UNSUPPORTED CONDACT", output)
        self.assertIn(b"The pocket torch. (lit) is in the", output)
        self.assertIn(b"I now have the pocket torch. (lit)", output)
        self.assertEqual(objects[:2], bytes((254, 2)))
        self.assertEqual(flags[1], 1)

    def test_putin_and_takeout_adjust_carried_count(self) -> None:
        putin_output, _, _, _, putin_flags, putin_objects = run_interpreter(
            myadvent_with_object_actions(
                get_actions=bytes((90, 0, 2, 22)),
                named_containers=True,
                object_position=254,
            ),
            keys=b"\x00GET TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(b"The pocket torch. (lit) is in the", putin_output)
        self.assertEqual(putin_objects[0], 2)
        self.assertEqual(putin_flags[1], 0)

        takeout_output, _, _, _, takeout_flags, takeout_objects = run_interpreter(
            myadvent_with_object_actions(
                drop_actions=bytes((91, 0, 2, 22)),
                object_position=2,
            ),
            keys=b"\x00DROP TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(b"I now have the pocket torch. (lit)", takeout_output)
        self.assertEqual(takeout_objects[0], 254)
        self.assertEqual(takeout_flags[1], 2)

    def test_putin_and_takeout_reject_invalid_object_states(self) -> None:
        putin_output, _, _, _, putin_flags, putin_objects = run_interpreter(
            myadvent_with_object_actions(
                get_actions=bytes((90, 0, 0, 22)),
                object_position=2,
            ),
            keys=b"\x00GET TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(b"I don't have one of those.", putin_output)
        self.assertEqual(putin_objects[0], 2)
        self.assertEqual(putin_flags[1], 1)

        takeout_output, _, _, _, takeout_flags, takeout_objects = run_interpreter(
            myadvent_with_object_actions(
                drop_actions=bytes((91, 0, 0, 22)),
                ddb_data=myadvent_with_two_objects(1, 0, 0, 0),
            ),
            keys=b"\x00DROP TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(b"The pocket torch. (lit) isn't in the", takeout_output)
        self.assertEqual(takeout_objects[:2], bytes((1, 0)))
        self.assertEqual(takeout_flags[1], 1)

    def test_container_reference_validation_respects_v2_putin_special_positions(self) -> None:
        for actions, initial_position in (
            (bytes((90, 0, 254, 22)), 254),
            (bytes((91, 0, 254, 22)), 2),
            (bytes((90, 255, 2, 22)), 254),
            (bytes((91, 255, 2, 22)), 2),
        ):
            with self.subTest(actions=actions):
                ddb = myadvent_with_object_actions(
                    get_actions=actions,
                    drop_actions=actions,
                    object_position=initial_position,
                )
                output, _, _, _, flags, objects = run_interpreter(
                    ddb,
                    keys=b"\x00GET TORCH\r\x1b",
                    capture_flags=True,
                    capture_objects=True,
                )
                if actions[:3] == bytes((90, 0, 254)):
                    # Original V2 PUTIN accepts special position bytes without
                    # requiring a container object; see test_master128_putin.
                    self.assertNotIn(b"BAD DDB DATA", output)
                    self.assertEqual(flags[1], 0)
                else:
                    self.assertIn(b"BAD DDB DATA", output)
                    self.assertEqual(flags[1], 1)
                self.assertEqual(objects[0], initial_position)

    def test_takeout_enforces_carried_count_and_weight_limits(self) -> None:
        count_output, _, _, _, count_flags, count_objects = run_interpreter(
            myadvent_with_object_actions(
                get_actions=bytes((51, 37, 0, 22)),
                drop_actions=bytes((91, 0, 2, 22)),
                ddb_data=myadvent_with_two_objects(2, 0, 2, 0),
            ),
            keys=b"\x00GET TORCH\rDROP TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(b"I can't carry any more things.", count_output)
        self.assertEqual(count_objects[:2], bytes((2, 2)))
        self.assertEqual(count_flags[1], 1)

        weight_output, _, _, _, weight_flags, weight_objects = run_interpreter(
            myadvent_with_object_actions(
                get_actions=bytes((51, 52, 5, 22)),
                drop_actions=bytes((91, 0, 2, 22)),
                ddb_data=myadvent_with_two_objects(2, 6, 2, 0),
            ),
            keys=b"\x00GET TORCH\rDROP TORCH\r\x1b",
            capture_flags=True,
            capture_objects=True,
        )
        self.assertIn(b"The pocket torch. (lit) weighs too much for me.", weight_output)
        self.assertEqual(weight_objects[:2], bytes((2, 2)))
        self.assertEqual(weight_flags[1], 1)

    def test_unknown_verb_shows_myadvent_understanding_message(self) -> None:
        output, _, _, _ = run_interpreter(
            MYADVENT_DDB.read_bytes(),
            keys=b"\x00ZEBRA\r\x1b",
        )
        self.assertIn(
            b"I was not able to understand any of that.  Please try again.",
            output.replace(b"\n\r", b""),
        )
        self.assertNotIn(b"I can't do that.", output)
        self.assertNotIn(b"UNSUPPORTED CONDACT", output)

    def test_unknown_noun_after_known_verb_reaches_myadvent_response_table(self) -> None:
        output, _, _, _ = run_interpreter(
            MYADVENT_DDB.read_bytes(),
            keys=b"\x00SAY WALLY\r\x1b",
        )
        # Original V2 ignores WALLY and returns a valid SAY-only sentence;
        # the game, not the parser, supplies the response.
        self.assertIn(b"I can't do that.", output)
        self.assertNotIn(b"I was not able to understand", output)
        self.assertNotIn(b"UNSUPPORTED CONDACT", output)

    def test_unmatched_response_shows_myadvent_cannot_do_that_message(self) -> None:
        output, _, _, _ = run_interpreter(
            MYADVENT_DDB.read_bytes(),
            keys=b"\x00SAY TORCH\r\x1b",
        )
        self.assertIn(b"I can't do that.", output)
        self.assertNotIn(b"I was not able to understand any of that.", output)
        self.assertNotIn(b"UNSUPPORTED CONDACT", output)

    def test_cache_reads_stop_at_extent_and_sideways_bank_boundaries(self) -> None:
        ddb = build_smoke_ddb()
        for split_at in (96, 128):
            with self.subTest(split_at=split_at):
                mapping, _ = make_extent_map(
                    ddb, split_at=split_at, first_bank_offset=0x3F80
                )
                output, banks, _, reads = run_interpreter(
                    ddb, split_at=split_at, first_bank_offset=0x3F80
                )
                self.assertIn(b"NATIVE PATH OK.", output)
                self.assertEqual(banks, {5, 7})
                self.assertTrue(
                    any(bank == 5 and length > 1 for bank, _, length in reads)
                )
                self.assertTrue(
                    any(bank == 7 and length > 1 for bank, _, length in reads)
                )
                assert_reads_stay_within_extents(self, reads, mapping)
                self.assertTrue(
                    all(
                        sideways - 0x8000 + length <= 0x4000
                        for _, sideways, length in reads
                    )
                )

    def test_rejects_unsupported_condact_clearly(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154] = 120  # Native V3 XMES is still unsupported; EXTERN now works.
        output, _, _, _ = run_interpreter(bytes(ddb))
        self.assertIn(b"UNSUPPORTED CONDACT 78", output)

    def test_enforces_the_ten_nested_process_limit(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154:156] = bytes((75, 1))
        output, _, _, _ = run_interpreter(bytes(ddb), decimal_flag=True)
        self.assertIn(b"GAME ERROR 3", output)


if __name__ == "__main__":
    unittest.main()
