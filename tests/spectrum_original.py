"""Run the supplied Spectrum DAAD binaries, not a reimplementation.

This intentionally narrow harness replaces screen/keyboard services only. The
original process dispatcher, parser, messages, object actions and DOALL execute
as Z80 instructions. Addresses are tied to the SHA-256 below; a different binary
must be mapped separately rather than silently using these entry points.
"""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from z80 import Z80Machine


ORIGINAL = Path(__file__).resolve().parents[1] / (
    "attached_assets/ds48ie_1796074674328.p3f"
)
ORIGINAL_SHA256 = "077e2daf883498596721d48a7da11ce708dd7ce4eb4a34b96157840b4d9869a2"
FLAGS = 0x7E55
OBJECTS = 0x7F55


@dataclass(frozen=True)
class TextRenderer:
    image: Path
    sha256: str
    text: int
    token_expansion: int
    flush: int
    draw: int
    paging: int
    clear: int
    key_wait: int
    flags: int
    window: int
    default_window: int
    word_buffer: int
    word_length: int
    word_pointer: int


# Independently mapped from each pinned image, not calculated by relocation.
# In particular Spanish code/buffers move by $c5 but flags/window records by $c7.
TEXT_RENDERERS = {
    "english": TextRenderer(
        ORIGINAL, ORIGINAL_SHA256,
        0x742A, 0x743B, 0x7572, 0x75C0, 0x74EF, 0x73A8, 0x7301,
        0x7E55, 0x7E3C, 0x7D9B, 0x7D60, 0x7D5F, 0x7D88,
    ),
    "spanish": TextRenderer(
        ORIGINAL.with_name("ds48is_1796074674328.p3f"),
        "848c611baca1fe8459eace68a29ab0302e4119cba3dc75358c2574c5ae5f8ecd",
        0x74EF, 0x7500, 0x7637, 0x7685, 0x75B4, 0x746D, 0x73C6,
        0x7F1C, 0x7F03, 0x7E62, 0x7E25, 0x7E24, 0x7E4D,
    ),
}


def original_text_glyphs(chunks, *, width=40, column=0, token=None,
                         profile="english"):
    """Observe the original word buffer, replacing only screen/key services.

    Bytes enter the selected image's text entry (including real token
    expansion); None explicitly calls its flush, as window/cursor changes do.
    Only drawing, paging, clear and key wait are replaced (see TEXT_RENDERERS).
    The buffer, spaces, charset controls and newline decisions run as Z80.
    Coordinates returned are normalized to the MOS's eager-wrap convention.
    """
    if profile not in TEXT_RENDERERS:
        raise ValueError("unknown original text profile")
    renderer = TEXT_RENDERERS[profile]
    image = renderer.image.read_bytes()
    if sha256(image).hexdigest() != renderer.sha256:
        raise ValueError("unrecognized original Spectrum interpreter")
    if not 1 <= width <= 40 or not 0 <= column < width:
        raise ValueError("invalid comparison window")
    if token is not None and (
        not token or len(token) + 1 > 0xF400 - 0x8500
        or any(value >= 128 for value in token)
    ):
        raise ValueError("comparison token must be nonempty, low-bit and fit below stack")
    cpu = Z80Machine()
    cpu.set_memory_block(0x6000, image)
    memory = cpu.memory
    window = renderer.window
    x_address, y_address = window + 13, window + 14
    memory[window:window + 16] = memory[
        renderer.default_window:renderer.default_window + 16]
    memory[window + 9] = width
    memory[window + 12] = 0
    memory[x_address] = column
    memory[y_address] = 0
    memory[renderer.word_pointer:renderer.word_pointer + 2] = (
        renderer.word_buffer.to_bytes(2, "little"))
    memory[renderer.word_length] = 0
    if token is not None:
        memory[renderer.flags - 3] |= 4
        memory[0x8408:0x840A] = b"\x00\x85"
        cpu.set_memory_block(0x8500, b"\x80" + token[:-1] + bytes((token[-1] | 128,)))
    cpu.ix = renderer.flags
    glyphs = []
    for address in (0x5B00, renderer.draw, renderer.paging,
                    renderer.clear, renderer.key_wait):
        cpu.set_breakpoint(address)

    def ret():
        cpu.pc = int.from_bytes(memory[cpu.sp:cpu.sp + 2], "little")
        cpu.sp += 2

    calls = [(renderer.flush, 0)] if not chunks else []
    for chunk in chunks:
        calls.extend([(renderer.flush, 0)] if chunk is None
                     else [(renderer.text, value) for value in chunk])
    calls.append((renderer.flush, 0))
    for address, value in calls:
        cpu.sp = 0xF400
        memory[cpu.sp:cpu.sp + 2] = b"\x00\x5b"
        cpu.pc, cpu.a = address, value
        for _ in range(100):
            cpu.ticks_to_stop = 100_000
            event = cpu.run()
            if not event & cpu._BREAKPOINT_HIT:
                continue
            if cpu.pc == 0x5B00:
                break
            if cpu.pc == renderer.draw:
                if cpu.a == 13:
                    memory[x_address] = 0
                    memory[y_address] += 1
                else:
                    if memory[x_address] == width:
                        memory[x_address] = 0
                        memory[y_address] += 1
                    glyphs.append((cpu.a, memory[x_address], memory[y_address]))
                    memory[x_address] += 1
            elif cpu.pc == renderer.clear:
                memory[x_address:y_address + 1] = b"\0\0"
            ret()
        else:
            raise AssertionError(f"original text exceeded budget at ${cpu.pc:04x}")
    x, y = memory[x_address:y_address + 1]
    return glyphs, ((0, y + 1) if x == width else (x, y))


@dataclass(frozen=True)
class OriginalResult:
    output: bytes
    flags: bytes
    objects: bytes
    lines_read: int
    exited: bool = False
    confirmation_keys_read: int = 0
    restarts: int = 0
    game_error: int | None = None
    window_state: bytes = b""
    editor_glyphs: tuple[tuple[int, int], ...] = ()
    cold_restart: bool = False


@dataclass(frozen=True)
class OriginalListing:
    output: bytes
    flags: bytes
    objects: bytes
    glyphs: tuple[tuple[int, int, int], ...]
    cursor: tuple[int, int]
    page_waits: int = 0


def original_listing(data, *, profile="english", width=40, paging=False):
    """Run listing fixtures through the original V2 dispatcher AND renderer.

    Unlike run_original's process-only text capture, text/flush execute here.
    Only drawing, paging, clear/key waits and the Spectrum ROM row service are
    replaced. Fixtures must finish Process 0 without requesting parser input.
    The two images share Process-0 entry $612d; their other addresses come
    from the independently pinned TEXT_RENDERERS maps.
    """
    renderer = TEXT_RENDERERS[profile]
    image = renderer.image.read_bytes()
    if sha256(image).hexdigest() != renderer.sha256:
        raise ValueError("unrecognized original Spectrum interpreter")
    if data[0] != 2 or not 60 <= len(data) <= 0x7000:
        raise ValueError("listing comparison requires a V2 DDB fitting below the stack")
    if not 1 <= width <= 40:
        raise ValueError("invalid comparison window")
    cpu = Z80Machine()
    cpu.set_memory_block(0x6000, image)
    cpu.set_memory_block(0x8400, data)
    memory = cpu.memory
    flags, objects = renderer.flags, renderer.flags + 256
    memory[flags:flags + 512] = bytes(512)
    start = int.from_bytes(data[24:26], "little") - 0x8400
    memory[objects:objects + data[3]] = data[start:start + data[3]]
    memory[objects + data[3]] = 255
    memory[flags - 3] = 4 if data[8:10] != b"\0\0" else 0
    # Startup caches the compiler's null-word character outside the flag
    # array. Entering Process 0 directly must supply that state as well.
    memory[flags - 6] = ord("_")
    window = renderer.window
    memory[window:window + 16] = memory[
        renderer.default_window:renderer.default_window + 16]
    memory[window + 9] = width
    memory[window + 12:window + 15] = bytes(3)
    memory[renderer.word_length] = 0
    memory[renderer.word_pointer:renderer.word_pointer + 2] = (
        renderer.word_buffer.to_bytes(2, "little"))
    cpu.ix, cpu.iy, cpu.sp, cpu.pc = flags, 0x5C3A, 0xF400, 0x612D
    memory[cpu.sp:cpu.sp + 2] = b"\x00\x5b"
    # The separately pinned blocking keyboard entries used by More.
    blocking_key = {"english": 0x7310, "spanish": 0x73D5}[profile]
    services = (renderer.draw, renderer.clear, renderer.key_wait, 0x0E9E,
                blocking_key) + (() if paging else (renderer.paging,))
    for address in (*services, renderer.text, 0x5B00, 0x6032):
        cpu.set_breakpoint(address)
    output, glyphs = bytearray(), []
    flushing = False
    page_waits = 0
    x_address, y_address = window + 13, window + 14
    for _ in range(5000):
        cpu.ticks_to_stop = 100_000
        event = cpu.run()
        if not event & cpu._BREAKPOINT_HIT:
            continue
        if cpu.pc == 0x6032:
            raise AssertionError(f"original DAAD game error {cpu.d}")
        if cpu.pc == 0x5B00:
            if flushing:
                x, y = memory[x_address:y_address + 1]
                return OriginalListing(
                    bytes(output), bytes(memory[flags:flags + 256]),
                    bytes(memory[objects:objects + data[3]]), tuple(glyphs),
                    (0, y + 1) if x == width else (x, y), page_waits,
                )
            flushing = True
            cpu.sp, cpu.pc = 0xF400, renderer.flush
            memory[cpu.sp:cpu.sp + 2] = b"\x00\x5b"
            continue
        if cpu.pc == renderer.text:
            output.append(cpu.a)
            # Observe, then execute the actual entry instruction.
            cpu.clear_breakpoint(renderer.text)
            cpu.ticks_to_stop = 1
            cpu.run()
            cpu.set_breakpoint(renderer.text)
            continue
        if cpu.pc == renderer.draw:
            if cpu.a == 13:
                memory[x_address] = 0
                memory[y_address] += 1
            elif cpu.a == 8:
                memory[x_address] -= 1
            else:
                if memory[x_address] == width:
                    memory[x_address] = 0
                    memory[y_address] += 1
                glyphs.append((cpu.a, memory[x_address], memory[y_address]))
                memory[x_address] += 1
        elif cpu.pc == renderer.clear:
            memory[x_address:y_address + 1] = b"\0\0"
        elif cpu.pc == blocking_key:
            page_waits += 1
            cpu.a = ord(" ")
        elif cpu.pc == 0x0E9E:
            cpu.hl = 0x4000 | ((cpu.a & 24) << 8) | ((cpu.a & 7) << 5)
        cpu.pc = int.from_bytes(memory[cpu.sp:cpu.sp + 2], "little")
        cpu.sp += 2
    raise AssertionError(f"original listing exceeded budget at ${cpu.pc:04x}")


def run_original(
    data: bytes, lines: tuple[bytes | None, ...] = (),
    *, confirmations: tuple[bytes, ...] = (),
    timed_key_events: tuple[int | None, ...] = (),
    capture_error: bool = False,
    capture_windows: bool = False,
    random_seed: int | None = None,
    profile: str = "english",
    real_parse_editor: bool = False,
    capture_cold_restart: bool = False,
    real_more: bool = False,
) -> OriginalResult:
    """Execute Process 0 once with a bounded instruction budget.

    Enter at $612d (the call from startup at $6126), with the startup flag
    block cleared and initial object locations loaded. Spectrum BASIC/ROM
    startup, interrupts and display-window setup are not needed for these
    process-only fixtures. Keyboard input returns an actual CR-terminated
    line to the *original* parser; it never writes parser flags or clauses.
    A None PARSE frame simulates the line editor's timeout return (carry clear,
    Flag 49 bit 7 set), testing process flow rather than the original clock.

    confirmations supplies raw keyboard frames, each followed by CR, to the
    blocking keyboard routine used by the original modal editor. Empty frames
    are real CR keystrokes, not fabricated empty editor returns: the original
    rejects them and waits for more keys. The editor still performs insertion,
    deletion, length checks, input-pointer updates and ASCII uppercasing.
    Its SM33 table entry must exist, even when empty. No QUIT/END, condition,
    dispatcher, flag, object or restart instruction is replaced. END's own
    stack reset returns to our $5b00 caller on exit, so no fake game reset or
    exit implementation is needed. Result observations distinguish that exit
    from normal Process-0 completion.

    timed_key_events injects a keyboard-interrupt event into the original V2
    timed wait routine. A byte supplies LASTK before the deadline; None advances
    the Spectrum frame counter to the actual deadline. The English and Spanish
    wait entries are independently mapped from their pinned binaries.

    real_more executes the real text/paging path instead of intercepting text
    at its entry. Glyph drawing remains a screen service; option-bit checks,
    prompt selection, blocking/timed waits and flag preservation run as Z80.

    capture_error observes flags/objects at the original game-error trap instead
    of raising. It does not replace the checks leading to that trap or resume
    the failed action; existing callers still raise by default.
    """
    renderer = TEXT_RENDERERS[profile]
    image = (ORIGINAL if profile == "english" else renderer.image).read_bytes()
    if sha256(image).hexdigest() != renderer.sha256:
        raise ValueError("unrecognized original Spectrum interpreter")
    # Independently mapped from the two pinned images. Their early END/QUIT
    # handlers share addresses, but the Spanish parser/editor does not.
    FLAGS, OBJECTS = renderer.flags, renderer.flags + 256
    blocking_key, parse_editor, parser_pointer, line_buffer, cursor_on, cursor_off = {
        "english": (0x7310, 0x7074, 0x7D8E, 0x8055, 0x76E7, 0x76F7),
        "spanish": (0x73D5, 0x70D4, 0x7E53, 0x811C, 0x77AC, 0x77BC),
    }[profile]
    if data[0] != 2 or data[1] != 0x10 or data[8:10] != b"\0\0":
        raise ValueError("this comparison requires an uncompressed English V2 DDB")
    if not 60 <= len(data) <= 0x7000:
        raise ValueError("DDB does not fit below the test stack")
    for frame in confirmations:
        if len(frame) > 120 or b"\r" in frame:
            raise ValueError("confirmation must be one frame of at most 120 characters")
    if any(key is not None and not 0 <= key <= 255 for key in timed_key_events):
        raise ValueError("timed key events must contain byte values or None for expiry")
    cpu = Z80Machine()
    cpu.set_memory_block(0x6000, image)
    cpu.set_memory_block(0x8400, data)
    memory = cpu.memory
    # Spectrum SEED system variable read by the original routine at $6d29.
    # Only its input is controlled; all random/comparison instructions execute.
    if random_seed is not None:
        memory[0x5C76:0x5C78] = random_seed.to_bytes(2, "little")
    memory[FLAGS:FLAGS + 512] = bytes(512)
    # Process-0 entry bypasses startup's SET 7,(IX+29) at $6122.
    # Both Spectrum drawstring builds and BBC MODE 1 are graphics-capable.
    memory[FLAGS + 29] = 128
    start = int.from_bytes(data[24:26], "little") - 0x8400
    memory[OBJECTS:OBJECTS + data[3]] = data[start:start + data[3]]
    memory[OBJECTS + data[3]] = 255  # original object-list sentinel
    # Startup's initial parser line is empty.
    memory[line_buffer] = 13
    memory[parser_pointer:parser_pointer + 2] = line_buffer.to_bytes(2, "little")
    # Startup's default active text window (24 rows, 42 six-pixel cells). The modal
    # editor uses its geometry to bound the line and position the cursor.
    memory[renderer.window - 1] = 0
    memory[renderer.window:renderer.window + 16] = memory[
        renderer.default_window:renderer.default_window + 16]
    cpu.ix = FLAGS
    cpu.iy = 0x5C3A
    cpu.sp = 0xF400
    memory[cpu.sp:cpu.sp + 2] = b"\x00\x5b"
    cpu.pc = 0x612D
    output = bytearray()
    lines_read = 0
    editor_glyphs = []
    confirmation_keys = b"\r".join(confirmations) + (b"\r" if confirmations else b"")
    keys_read = 0
    # Modal input uses the real editor, not PARSE's $7074 entry:
    # $7310 blocking keyboard; window selection at $736d executes normally;
    # $76e7/$76f7 draw/erase cursor; $75c0 unbuffered screen character;
    # ROM $03b5 key-click sound. Editor repaint/cursor calculations at
    # $7286/$7295/$72ab and its geometry calculation at $72ca still execute.
    # In particular $709e, QUIT/END, validation and restart execute.
    modal_services = (blocking_key, cursor_on, cursor_off, renderer.draw, 0x03B5)
    # $742a: character before screen rendering; $7428: newline wrapper.
    # $7074: line editor called by PARSE; $7572: flush screen word buffer.
    # ROM $0e9e maps a character row in A to its bitmap-row address in HL.
    # Window clipping, selection, positioning and saved-position code execute
    # in the original; this models only the unavailable Spectrum ROM service.
    services = (renderer.flush, 0x0E9E)
    if not real_more:
        services += (renderer.text, renderer.text - 2)
    if not real_parse_editor:
        services += (parse_editor,)
    # Read-only observations of END's restart branch and exit epilogue.
    observations = (0x628E, 0x6299)
    exited = False
    restarts = 0
    timed_event_index = 0
    timed_key_wait = {"english": 0x7334, "spanish": 0x73F9}[profile]
    for address in (*services, *modal_services, *observations, timed_key_wait, 0x5B00, 0x6032):
        cpu.set_breakpoint(address)
    if capture_cold_restart:
        # EXIT returns its operand to the original startup caller. Observe
        # that caller's nonzero restart branch or zero RST 0, rather than
        # mistake every visit to EXIT's shared return epilogue for O/S exit.
        cpu.set_breakpoint(0x606F)
        cpu.set_breakpoint(0x612C)

    def ret():
        cpu.pc = int.from_bytes(memory[cpu.sp:cpu.sp + 2], "little")
        cpu.sp += 2

    for _ in range(2000):
        cpu.ticks_to_stop = 100_000
        event = cpu.run()
        if not event & cpu._BREAKPOINT_HIT:
            continue
        if capture_cold_restart and cpu.pc == 0x606F:
            return OriginalResult(
                bytes(output), bytes(memory[FLAGS:FLAGS + 256]),
                bytes(memory[OBJECTS:OBJECTS + data[3]]), lines_read,
                False, keys_read, restarts,
                window_state=bytes(memory[renderer.default_window + 16:renderer.window + 16])
                if capture_windows else b"",
                editor_glyphs=tuple(editor_glyphs), cold_restart=True,
            )
        if cpu.pc == 0x5B00 and capture_cold_restart:
            # Resume the real JP NZ at the instruction after startup's CALL
            # $612D. A and flags are still exactly EXIT's return values.
            cpu.pc = 0x6129
            continue
        if cpu.pc == 0x5B00 or (capture_cold_restart and cpu.pc == 0x612C):
            return OriginalResult(
                bytes(output), bytes(memory[FLAGS:FLAGS + 256]),
                bytes(memory[OBJECTS:OBJECTS + data[3]]), lines_read,
                exited, keys_read, restarts,
                window_state=bytes(memory[renderer.default_window + 16:renderer.window + 16])
                if capture_windows else b"",
                editor_glyphs=tuple(editor_glyphs),
            )
        if cpu.pc in observations:
            address = cpu.pc
            exited |= address == 0x6299
            restarts += address == 0x628E
            # Execute the original instruction, then re-arm the observation.
            cpu.clear_breakpoint(address)
            cpu.ticks_to_stop = 1
            cpu.run()
            cpu.set_breakpoint(address)
            continue
        if cpu.pc == timed_key_wait:
            if timed_event_index >= len(timed_key_events):
                raise AssertionError("original requested an unexpected timed key event")
            key = timed_key_events[timed_event_index]
            timed_event_index += 1
            if key is None:
                # The Spectrum routine compares FRAMES against its computed
                # deadline. Equality follows its real expiry branch.
                memory[0x5C78:0x5C7A] = cpu.de.to_bytes(2, "little")
            else:
                memory[0x5C08] = key  # LASTK
                memory[0x5C3B] |= 0x20  # keyboard interrupt's pending-key bit
            cpu.clear_breakpoint(timed_key_wait)
            cpu.ticks_to_stop = 1
            cpu.run()
            cpu.set_breakpoint(timed_key_wait)
            continue
        if cpu.pc == 0x6032:
            if capture_error:
                return OriginalResult(
                    bytes(output), bytes(memory[FLAGS:FLAGS + 256]),
                    bytes(memory[OBJECTS:OBJECTS + data[3]]), lines_read,
                    exited, keys_read, restarts, game_error=cpu.d,
                    window_state=bytes(memory[renderer.default_window + 16:renderer.window + 16])
                    if capture_windows else b"",
                )
            raise AssertionError(f"original DAAD game error {cpu.d}")
        if cpu.pc == blocking_key:
            if keys_read >= len(confirmation_keys):
                raise AssertionError("original requested unexpected confirmation key")
            cpu.a = confirmation_keys[keys_read]
            keys_read += 1
        elif cpu.pc == 0x0E9E:
            cpu.hl = 0x4000 | ((cpu.a & 24) << 8) | ((cpu.a & 7) << 5)
        elif cpu.pc == parse_editor:
            if lines_read >= len(lines):
                raise AssertionError("original requested unexpected extra input")
            line = lines[lines_read]
            if line is None:
                cpu.set_memory_block(line_buffer, b"\r")
                lines_read += 1
                cpu.hl = line_buffer
                memory[FLAGS + 49] |= 128
                cpu.f &= ~1
                ret()
                continue
            if len(line) > 120 or b"\r" in line:
                raise ValueError("input must be one line of at most 120 characters")
            cpu.set_memory_block(line_buffer, line + b"\r")
            lines_read += 1
            cpu.hl = line_buffer
            memory[FLAGS + 49] &= 127
            cpu.f |= 1  # line editor returns carry for completed input
        elif cpu.pc == renderer.text:
            output.append(cpu.a)
        elif cpu.pc == renderer.draw:
            if real_more:
                output.append(cpu.a)
            editor_glyphs.append((cpu.a, memory[renderer.window - 1]))
        elif cpu.pc == renderer.text - 2:
            output.append(13)
        ret()
    raise AssertionError(f"original exceeded execution budget at ${cpu.pc:04x}")
