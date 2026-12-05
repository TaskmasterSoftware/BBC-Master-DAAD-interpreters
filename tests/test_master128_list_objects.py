"""Execute native LISTOBJ/LISTAT and both supplied Spectrum V2 interpreters."""
import unittest

from tests.spectrum_original import original_listing, original_text_glyphs
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry
from tests.test_master128_system_messages import messages, replace_texts
from tests.test_master128_text_font import bundle


DESCRIPTIONS = (b"An orb.", b"A gem.", b"The box.", b"Some coins.")
SYSTEM = {1: b"Here: ", 46: b", ", 47: b" and ", 48: b".\r", 53: b"EMPTY"}
SNAPSHOT = bytes((9, 8, 7, 6, 5, 4))


def listing_ddb(descriptions=DESCRIPTIONS, *, count=None, mode=64,
                action=(60,), version=2, positions=None, prefix=(), suffix=(),
                system=None, token=None):
    if count is None:
        count = len(descriptions)
    if positions is None:
        positions = (0,) * count + (252,) * (len(descriptions) - count)
    seed = tuple(v for flag, value in enumerate(SNAPSHOT, 54)
                 for v in (51, flag, value))
    data = object_ddb(
        [[entry(*prefix, 51, 51, 173, 51, 52, 10, *seed, 51, 53, mode,
                *action, *suffix, 22)]],
        positions, version=version,
    )
    data = replace_texts(data, 12, len(descriptions), dict(enumerate(descriptions)))
    data = bytearray(messages(data, SYSTEM if system is None else system))
    if token is not None:
        data[8:10] = (0x8400 + len(data)).to_bytes(2, "little")
        data.extend(b"\x80" + token[:-1] + bytes((token[-1] | 128,)))
    end = 30 if version == 1 else 32
    data[end:end + 2] = (0x8400 + len(data)).to_bytes(2, "little")
    return bytes(data)


def native_listing(data, profile="english", **options):
    result = run_interpreter(
        data, graphics=bundle(), keys=b"", capture_font=True,
        capture_screen=True, capture_flags=True, capture_objects=True,
        language_profile=profile, **options,
    )
    output, _, _, _, flags, objects, screen, font = result
    for error in (b"BAD DDB", b"UNSUPPORTED", b"GAME ERROR"):
        if error in output:
            raise AssertionError(output)
    glyphs = tuple((g[1][0], g[2], g[3]) for g in font.glyphs)
    return glyphs, screen.cursor, flags, objects


class ObjectListingTests(unittest.TestCase):
    def test_original_message_selection_and_punctuation_have_explicit_landmarks(self):
        system = {1: b"H>", 46: b"<46>", 47: b"<47>", 48: b"<48>", 53: b"<53>"}
        for profile in ("english", "spanish"):
            for count, expected in (
                (0, b""),
                (1, b"H>an orb<48>"),
                (2, b"H>an orb<47>a gem<48>"),
                (4, b"H>an orb<46>a gem<46>the box<47>some coins<48>"),
            ):
                with self.subTest(profile=profile, count=count):
                    data = listing_ddb(count=count, system=system, mode=0xE5)
                    original = original_listing(data, profile=profile)
                    self.assertEqual(original.output, expected)
                    self.assertEqual(original.flags[53], 0xE5 if count else 0x65)
                    self.assertEqual(original.flags[51], 173)
                    self.assertEqual(original.flags[54:60], SNAPSHOT)
                    native = native_listing(data, profile)
                    self.assertEqual(native[:2], (original.glyphs, original.cursor))
                    self.assertEqual(native[2][51:60], original.flags[51:60])

    def test_both_modes_counts_actions_versions_and_profiles(self):
        for profile in ("english", "spanish"):
            for action in ((60,), (74, 0)):
                for mode in (0xA5, 0xE5):
                    for count in (0, 1, 2, 4):
                        reference = original_listing(listing_ddb(
                            count=count, mode=mode, action=action), profile=profile)
                        for version in (1, 2, 3):
                            with self.subTest(profile=profile, action=action,
                                              mode=mode, count=count, version=version):
                                actual = native_listing(listing_ddb(
                                    count=count, mode=mode, action=action,
                                    version=version), profile)
                                self.assertEqual(actual[0], reference.glyphs)
                                # Keep native empty LISTAT's existing automatic
                                # newline; the original prints SM53 verbatim.
                                if count or action == (60,):
                                    self.assertEqual(actual[1], reference.cursor)
                                else:
                                    self.assertEqual(actual[1], (0, 1))
                                self.assertEqual(actual[2][51:60], reference.flags[51:60])
                                self.assertEqual(actual[3][:4], reference.objects)

    def test_here_special_locations_indirection_and_interspersed_objects(self):
        for profile in ("english", "spanish"):
            for location in (1, 252, 253, 254):
                operands = ((74, location), (74 | 128, 70))
                if location == 1:
                    operands += ((74, 255),)
                for operand in operands:
                    prefix = (51, 70, location, 51, 38, 1)
                    # LISTOBJ and literal/indirect LISTAT must skip nonmembers,
                    # including objects after the final matching object.
                    data = listing_ddb(
                        positions=(2, location, 2, location), action=operand,
                        prefix=prefix)
                    reference = original_listing(data, profile=profile)
                    actual = native_listing(data, profile)
                    self.assertEqual(actual[:2], (reference.glyphs, reference.cursor))
                    self.assertEqual(actual[2][51:60], reference.flags[51:60])
                    self.assertEqual(actual[3][:4], reference.objects)

    def test_description_rules_and_vertical_article_policy(self):
        descriptions = (b"  An orb. (lit)", b"HELLO WORLD.", b"T ",
                        b"No period", b"", b"a.b.c", b"El cofre.")
        for profile in ("english", "spanish"):
            for mode in (0, 64):
                data = listing_ddb(descriptions, mode=mode, action=(74, 0))
                reference = original_listing(data, profile=profile)
                actual = native_listing(data, profile)
                self.assertEqual(actual[:2], (reference.glyphs, reference.cursor))
                if mode:
                    self.assertEqual(reference.output,
                                     b"an orb, hELLO WORLD, t , no period, , a and el cofre.\r")

    def test_custom_messages_own_all_continuous_spacing_and_line_breaks(self):
        for profile in ("english", "spanish"):
            for ending in (b"", b"!", b"!\r", b"\r\r"):
                for heading in (b"", b"HEAD", b"HEAD\r"):
                    data = listing_ddb(system={
                        1: heading, 46: b"/", 47: b"+", 48: ending, 53: b"EMPTY"})
                    reference = original_listing(data, profile=profile)
                    actual = native_listing(data, profile)
                    self.assertEqual(actual[:2], (reference.glyphs, reference.cursor))

    def test_tokens_forced_spaces_and_narrow_selected_window_use_whole_words(self):
        descriptions = (b"A red\x7fball.", b"The \x80.")
        token = b"blue\x7fbox"
        for profile in ("english", "spanish"):
            for width in (10, 40):
                reference = original_listing(listing_ddb(
                    descriptions, token=token), profile=profile, width=width)
                for version in (1, 2, 3):
                    # Window 2, nonzero origin, clipped to the same width.
                    data = listing_ddb(
                        descriptions, version=version, token=token,
                        prefix=(78, 2, 82, 3, 0, 107, 20, width))
                    token_start = int.from_bytes(data[8:10], "little") - 0x8400
                    actual = native_listing(data, profile, split_at=token_start + 5)
                    shifted = tuple((g, x, y + 3) for g, x, y in reference.glyphs)
                    self.assertEqual(actual[0], shifted)
                    # ScreenCapture's cursor is window-relative, while font
                    # glyph observations above are absolute screen cells.
                    self.assertEqual(actual[1], reference.cursor)
                    self.assertIn(127, [g[0] for g in actual[0]])
                    self.assertEqual(actual[2][51], 173)

    def test_listing_state_does_not_leak_into_later_substitutions_or_lists(self):
        # GET's substitution must still strip the article and preserve the
        # suffix. Then switch to vertical and continuous listings in one run.
        suffix = (40, 0, 51, 53, 0, 74, 0, 51, 53, 64, 74, 0)
        data = listing_ddb((b"An orb. (lit)", b"A gem."),
                           action=(74, 0), suffix=suffix)
        data = messages(data, {36: b"GOT _."})
        expected = b"an orb and a gem.\rGOT orb. (lit)\rA gem.\ra gem.\r"
        for profile in ("english", "spanish"):
            actual = native_listing(data, profile)
            glyphs, cursor = original_text_glyphs((expected,), profile=profile)
            self.assertEqual(actual[:2], (tuple(glyphs), cursor))
            self.assertEqual(actual[2][51], 0)  # GET selected object 0
            self.assertEqual(actual[2][53], 192)

    def test_native_expanded_tokens_share_description_rules_and_word_buffer(self):
        # Native token expansion happens before description filtering. Do not
        # emulate V2's encoded-token-index modification at description start.
        for profile in ("english", "spanish"):
            for version in (1, 2, 3):
                data = listing_ddb(
                    (b"\x80 (lit)", b"A red\x7fball."), token=b"The box.",
                    version=version, prefix=(107, 32, 10))
                actual = native_listing(data, profile)
                expected, cursor = original_text_glyphs(
                    (b"Here: the box and a red\x7fball.\r",),
                    width=10, profile=profile)
                self.assertEqual(actual[:2], (tuple(expected), cursor))

    def test_spanish_accent_glyphs_survive_continuous_description_insertion(self):
        descriptions = (b"Un ba\x10l.", b"El ni\x11o.")
        reference = original_listing(
            listing_ddb(descriptions), profile="spanish")
        self.assertIn(16, [g[0] for g in reference.glyphs])
        self.assertIn(17, [g[0] for g in reference.glyphs])
        for version in (1, 2, 3):
            actual = native_listing(
                listing_ddb(descriptions, version=version), "spanish")
            self.assertEqual(actual[:2], (reference.glyphs, reference.cursor))

    def test_compact_article_matcher_retains_existing_substitution_policy(self):
        # Listing never strips articles. A subsequent GET still strips only
        # A/An/The plus an ordinary space, including mixed-case spellings.
        for text, stripped in (
            (b"A ball.", b"ball."), (b"aN orb.", b"orb."),
            (b"tHe box.", b"box."), (b"A", b"A"), (b"An", b"An"),
            (b"T", b"T"), (b"Th", b"Th"), (b"The", b"The"),
            (b"T axe.", b"T axe."), (b"TH axe.", b"TH axe."),
            (b"Another.", b"Another."), (b"Theme.", b"Theme."),
            (b"A\x7fball.", b"A\x7fball."), (b"A n.", b"n."),
        ):
            for profile in ("english", "spanish"):
                data = listing_ddb(
                    (text,), mode=0, action=(74, 0), suffix=(40, 0))
                data = messages(data, {36: b"[_]"})
                actual = native_listing(data, profile)
                glyphs, cursor = original_text_glyphs(
                    (text + b"\r[" + stripped + b"]\r",), profile=profile)
                self.assertEqual(actual[:2], (tuple(glyphs), cursor))

    def test_zero_objects_and_maximum_object_count_are_bounded(self):
        for count in (0, 255):
            descriptions = (b"x",) * count
            data = listing_ddb(descriptions, mode=64,
                               system={1: b"", 46: b"", 47: b"", 48: b"", 53: b""})
            for profile in ("english", "spanish"):
                actual = native_listing(data, profile)
                reference = original_listing(data, profile=profile)
                self.assertEqual(actual[:2], (reference.glyphs, reference.cursor))
                self.assertEqual(len(actual[0]), count)
                self.assertEqual(actual[2][51], 173)
                self.assertEqual(actual[2][53], 192 if count else 64)


if __name__ == "__main__":
    unittest.main()
