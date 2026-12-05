"""V2 graphics-control flow and More timing, with real Z80/6502 execution."""
import unittest
from hashlib import sha256

from z80 import Z80Machine

from tests.spectrum_original import TEXT_RENDERERS, run_original
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb
from tests.test_master128_system_messages import messages
from tests.test_master128_text_font import bundle, text_ddb
from tools.bdg import CommandStreamBuilder as Stream, Entry, Font, build_bundle


def original_graphics(profile, *, picture=0, mode=0, control=0, kind=0,
                      display_after_failure=False):
    """Execute the original graphics CondActs, replacing only screen services.

    The Spectrum record/table layout and independently mapped Spanish addresses
    are deliberately explicit. No drawing algorithm is compared with BDG.
    """
    renderer = TEXT_RENDERERS[profile]
    image = renderer.image.read_bytes()
    assert sha256(image).hexdigest() == renderer.sha256
    cpu = Z80Machine()
    cpu.set_memory_block(0x6000, image)
    mem = cpu.memory
    window, flags = renderer.window, renderer.flags
    mem[flags:flags + 256] = bytes(256)
    mem[flags + 29] = control
    mem[window:window + 16] = mem[
        renderer.default_window:renderer.default_window + 16]
    mem[renderer.word_length] = 0
    mem[renderer.word_pointer:renderer.word_pointer + 2] = (
        renderer.word_buffer.to_bytes(2, "little"))
    # Spectrum picture record: attributes/location bit, top, left, height, width.
    mem[0xF000:0xF005] = bytes((0x80 if kind == 0 else 0, 3, 5, 6, 9))
    mem[0xFFFD] = 1
    table = {"english": 0x6788, "spanish": 0x678C}[profile]
    picture_handler = int.from_bytes(mem[table + 168:table + 170], "little")
    display_handler = int.from_bytes(mem[table + 56:table + 58], "little")
    graphics_table = {"english": 0x7910, "spanish": 0x79D5}[profile]
    draw = {"english": 0x78EB, "spanish": 0x79B0}[profile]
    pixel_clear = {"english": 0x7752, "spanish": 0x7817}[profile]
    wait = {"english": 0x788D, "spanish": 0x7952}[profile]
    mem[graphics_table:graphics_table + 2] = (0xF000).to_bytes(2, "little")
    stops = (0x6214, 0x61C1, 0x6456)
    services = (draw, pixel_clear, wait, 0x0DD9, 0x0E9E, renderer.flush)
    for address in (*stops, *services):
        cpu.set_breakpoint(address)
    cpu.ix, cpu.iy, cpu.sp = flags, 0x5C3A, 0xF400
    cpu.a, cpu.pc = picture, picture_handler
    counts = {"draw": 0, "clear": 0, "wait": 0}
    selected = None
    for _ in range(300):
        cpu.ticks_to_stop = 100_000
        cpu.run()
        if cpu.pc == 0x6214:
            selected = True
            cpu.a, cpu.pc = mode, display_handler
            continue
        if cpu.pc == 0x61C1:
            selected = False
            if display_after_failure:
                cpu.a, cpu.pc = mode, display_handler
                continue
            break
        if cpu.pc == 0x6456:
            break
        if cpu.pc == draw:
            counts["draw"] += 1
        elif cpu.pc == pixel_clear:
            counts["clear"] += 1
        elif cpu.pc == wait:
            counts["wait"] += 1
            mem[0x5C3B] |= 32
            # Supply the keyboard interrupt, then execute the actual loop
            # exit and attribute-restoration tail rather than returning early.
            cpu.clear_breakpoint(wait)
            cpu.ticks_to_stop = 1
            cpu.run()
            cpu.set_breakpoint(wait)
            continue
        elif cpu.pc == 0x0E9E:
            cpu.hl = 0x4000
        elif cpu.pc not in services:
            raise AssertionError(f"unexpected original graphics stop {cpu.pc:04x}")
        cpu.pc = int.from_bytes(mem[cpu.sp:cpu.sp + 2], "little")
        cpu.sp += 2
    else:
        raise AssertionError("original graphics exceeded budget")
    return selected, counts, bytes(mem[window:window + 16]), mem[flags + 29]


def graphics(sub=None):
    return build_bundle((
        Entry(0, 0, Stream().plot_abs(42, 222).finish(),
              palette=(4, 7, 1, 2), initial_ink=3, initial_paper=2,
              line=3, column=5, height=6, width=9),
        Entry(1, 1, sub or b"\0", palette=(0, 0, 0, 0), initial_ink=0,
              height=0, width=0),
    ), (Font(0, 8, bytes(2048)),), 0)


class DisplayTimeTests(unittest.TestCase):
    def test_original_selection_clear_draw_and_wait(self):
        for profile in TEXT_RENDERERS:
            for picture, kind, selected in ((0, 0, True), (1, 0, False),
                                             (0, 1, False)):
                result = original_graphics(profile, picture=picture, kind=kind)
                self.assertEqual(result[0], selected)
            for control in (0, 8, 16, 32, 48, 64, 80, 128, 255):
                for mode in (0, 1, 255):
                    selected, counts, record, after = original_graphics(
                        profile, mode=mode, control=control)
                    self.assertTrue(selected)
                    self.assertEqual(after, control)
                    self.assertEqual(counts, {
                        "draw": int(not control & 32 and mode == 0),
                        "clear": int(not control & 32),
                        "wait": int(not control & 32 and bool(control & 16)),
                    })
                    if not control & 32:
                        self.assertEqual(tuple(record[9:15]), (9, 5, 3, 5, 5, 3))
            # A subroutine makes PICTURE false but remains buffered. DISPLAY
            # then draws it without clearing, homing, or a post-picture wait.
            for mode in (0, 1, 255):
                selected, counts, _, _ = original_graphics(
                    profile, kind=1, mode=mode, control=16,
                    display_after_failure=True)
                self.assertFalse(selected)
                self.assertEqual(counts, {"draw": 1, "clear": 0, "wait": 0})
            # Out-of-range PICTURE preserves the previously buffered ID (0).
            selected, counts, _, _ = original_graphics(
                profile, picture=255, display_after_failure=True)
            self.assertFalse(selected)
            self.assertEqual(counts, {"draw": 1, "clear": 1, "wait": 0})

    def test_native_picture_failure_skips_the_entry(self):
        for profile in TEXT_RENDERERS:
            for picture in (1, 2, 255):
                data = process_ddb([[
                    entry(84, picture, 51, 90, 99),
                    entry(51, 91, 77, 22),
                ]], version=2)
                result = run_interpreter(data, graphics=graphics(),
                                         language_profile=profile, capture_flags=True)
                self.assertEqual((result[4][90], result[4][91]), (0, 77))

    def test_picture_preserves_execution_status(self):
        for profile in TEXT_RENDERERS:
            for succeeded in (False, True):
                # PROCESS clears ISDONE; LET sets it. PICTURE must not set it.
                ops = (51, 92, 1) if succeeded else ()
                data = process_ddb([
                    [entry(75, 1, 22)],
                    [entry(*ops, 84, 0, 114 if succeeded else 115, 51, 90, 77, 22)],
                ], version=2)
                result = run_interpreter(
                    data, graphics=graphics(), language_profile=profile, capture_flags=True)
                self.assertEqual(result[4][90], 77)

    def test_buffered_subroutine_uses_previous_endpoint_and_live_stream(self):
        for profile in TEXT_RENDERERS:
            for mode in (0, 1, 255):
                data = process_ddb([[
                    entry(84, 0, 28, 0, 84, 1, 51, 90, 99),
                    entry(78, 2, 82, 3, 5, 107, 6, 9, 66, 2, 65, 0,
                          51, 29, 16, 83, 1, 7, 28, mode, 22),
                ]], version=2)
                result = run_interpreter(
                    data, graphics=graphics(Stream().line_rel(3, -2).finish()),
                    language_profile=profile, capture_flags=True,
                    capture_screen=True, capture_graphics=True, capture_inputs=True,
                )
                self.assertEqual(result[4][90], 0)
                self.assertEqual(result[5].bounds, (5, 3, 13, 8))
                self.assertEqual(result[6][220*320 + 45], 2)
                self.assertEqual(result[6][184*320 + 40], 2)  # No second clear.
                self.assertEqual(result[-1], ())

    def test_missing_picture_keeps_the_previous_buffer_and_graphics_is_available(self):
        for profile in TEXT_RENDERERS:
            data = process_ddb([[
                entry(84, 0, 28, 0, 84, 255, 51, 90, 99),
                entry(28, 1, 22),
            ]], version=2)
            result = run_interpreter(
                data, graphics=graphics(), language_profile=profile,
                capture_flags=True, capture_graphics=True)
            self.assertEqual(result[4][29], 128)
            self.assertEqual(result[4][90], 0)
            self.assertEqual(result[5][222*320 + 42], 2)

    def test_native_display_uses_picture_window_paper_and_controls(self):
        for profile in TEXT_RENDERERS:
            for mode, control in ((0, 0), (1, 0), (255, 0), (0, 16), (1, 16),
                                  (0, 32), (1, 48), (0, 64), (0, 80)):
                # Paint the screen pen 1 first, then select a small picture.
                data = process_ddb([[entry(
                    65, 1, 29, 65, 0, 51, 29, control,
                    51, 90, 0, 84 | 128, 90, 51, 91, mode, 28 | 128, 91, 22,
                )]], version=2)
                result = run_interpreter(
                    data, graphics=graphics(), language_profile=profile,
                    capture_screen=True, capture_graphics=True, capture_flags=True,
                    capture_video=True, capture_inputs=True,
                    keys=b" " if control & 16 and not control & 32 else b"",
                )
                output, _, _, _, flags, screen, pixels, video, inputs = result
                self.assertNotIn(b"BAD DDB", output)
                self.assertEqual(flags[29], control)
                expected = bytearray([1] * (320 * 256))
                if not control & 32:
                    for y in range(184, 232):
                        expected[y*320 + 40:y*320 + 112] = bytes((2,)) * 72
                    if mode == 0:
                        expected[222*320 + 42] = 3
                    self.assertEqual(screen.bounds, (5, 3, 13, 8))
                    self.assertEqual(screen.cursor, (0, 0))
                    self.assertEqual((video.text_ink, video.text_paper), (1, 0))
                    self.assertEqual(video.palette, (4, 7, 1, 2))
                self.assertEqual(pixels, bytes(expected), (profile, mode, control))
                self.assertEqual(len(inputs), int(bool(control & 16) and not control & 32))

    def test_location_key_wait_ignores_time_and_palette_can_be_deferred(self):
        for profile in TEXT_RENDERERS:
            for control in (16, 80):
                data = process_ddb([[entry(
                    83, 1, 7, 51, 29, control, 84, 0, 28, 0, 22,
                )]], version=2)
                result = run_interpreter(
                    data, graphics=graphics(), language_profile=profile,
                    keys=b"x", key_poll_delays=(200,), clock_step=100,
                    capture_inputs=True, capture_video=True,
                )
                _, _, _, _, video, inputs = result
                # Even after much more than TIME's interval the actual key
                # is consumed: Flag 29's wait is not a timed ANYKEY.
                self.assertEqual([event.key for event in inputs], [120])
                self.assertEqual(len(video.palette_frames), 2)
                # Palette is installed before plotting normally, after it
                # with bit 6 set. Frames snapshot logical pixels at install.
                self.assertEqual(video.palette_frames[-1][1][222*320 + 42],
                                 3 if control & 64 else 0)

    def test_more_timeout_preserves_flags_and_continues_like_original(self):
        for profile in TEXT_RENDERERS:
            for option in (0, 1, 2, 3, 4, 6, 255):
                for result_bits in (0, 192):
                    timed = bool(option & 2)
                    data = messages(text_ddb(
                        (b"A\r" * 24,),
                        (51, 49, result_bits, 83, 1, option, 107, 24, 40,
                         77, 0, 51, 90, 77, 22), version=2,
                    ), {32: b"MORE"})
                    original = run_original(
                        data, profile=profile, real_more=True,
                        confirmations=() if timed else (b"x",),
                        timed_key_events=(None,) if timed else (),
                    )
                    result = run_interpreter(
                        data, graphics=bundle(), language_profile=profile,
                        keys=b"" if timed else b"x", clock_step=100,
                        capture_flags=True, capture_clock_reads=True,
                    )
                    self.assertEqual(result[4][49], original.flags[49])
                    self.assertEqual(result[4][90], original.flags[90])
                    self.assertEqual(original.confirmation_keys_read, int(not timed))
                    self.assertEqual(result[0].count(b"MORE"), 1)
                    self.assertEqual(result[0].count(b"\x7f"), 4)
                    self.assertEqual(result[-1] > 0, timed)

    def test_more_key_arrival_zero_duration_and_repeated_expiry(self):
        for profile in TEXT_RENDERERS:
            for seconds, option, keys, events in (
                (0, 2, b"xy", ()), (1, 2, b"xy", (120, 121)),
                (255, 2, b"", (None, None)),
            ):
                data = messages(text_ddb(
                    (b"A\r" * 46,),
                    (51, 49, 248, 83, seconds, option, 107, 24, 40,
                     77, 0, 51, 90, 77, 22), version=2,
                ), {32: b"MORE"})
                original = run_original(
                    data, profile=profile, real_more=True,
                    confirmations=(b"x", b"y") if seconds == 0 else (),
                    timed_key_events=events,
                )
                result = run_interpreter(
                    data, graphics=bundle(), language_profile=profile, keys=keys,
                    clock_step=100, clock_ticks=65500, capture_flags=True,
                    capture_clock_reads=True,
                )
                self.assertEqual(result[4][49], original.flags[49])
                self.assertEqual(result[4][90], 77)
                self.assertEqual(result[0].count(b"MORE"), 2)
                self.assertEqual(result[0].count(b"\x7f"), 8)
                self.assertEqual(result[-1] > 0, seconds != 0)

    def test_timed_more_restores_decimal_and_compressed_token_context(self):
        for profile in TEXT_RENDERERS:
            data = messages(text_ddb(
                (b"\x80\x80",),
                (83, 1, 2, 107, 2, 1, 51, 90, 255, 53, 90, 77, 0, 22),
                version=2, token=b"ABCD",
            ), {32: b"MORE"})
            result = run_interpreter(
                data, graphics=bundle(), language_profile=profile, keys=b"",
                clock_step=100, capture_font=True, capture_flags=True,
            )
            self.assertNotIn(b"BAD DDB", result[0])
            self.assertEqual(bytes(g[1][0] for g in result[-1].glyphs), b"255ABCDABCD")
            self.assertEqual(result[4][49], 2)


if __name__ == "__main__":
    unittest.main()
