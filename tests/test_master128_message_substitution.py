"""Generic MESSAGE/MES/SYSMESS substitutions against both V2 originals."""

import unittest

from tests.spectrum_original import original_listing
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry
from tests.test_master128_system_messages import messages, replace_texts
from tests.test_master128_text_font import bundle


def substitution_ddb(actions, name, text, *, version=2, token=None):
    data = object_ddb([[entry(56, 0, *actions, 22)]], (0,), version=version)
    data = replace_texts(data, 12, 1, {0: name})
    data = replace_texts(data, 16, 1, {0: text})
    data = messages(data, {0: text, 32: b"MORE"})
    if token is not None:
        data = bytearray(data)
        data[8:10] = (0x8400 + len(data)).to_bytes(2, "little")
        data.extend(b"\x80" + token[:-1] + bytes((token[-1] | 128,)))
        end = 30 if version == 1 else 32
        data[end:end+2] = (0x8400 + len(data)).to_bytes(2, "little")
    return bytes(data)


class MessageSubstitutionTests(unittest.TestCase):
    def test_plain_substitutions_and_newlines_match_both_originals(self):
        for profile in ("english", "spanish"):
            for opcode in (38, 77, 54):
                for name in (b"An orb.", b"The Red sword. Tail", b"Una espada.",
                             b"Un libro.", b"Unos libros.", b"Unas espadas.",
                             b"Crystal orb.", b"  A sword.", b"Sword.", b"",
                             b"A _ @ orb."):
                    with self.subTest(profile=profile, opcode=opcode, name=name):
                        text = b"[_][@][_]."
                        data = substitution_ddb((opcode, 0), name, text)
                        original = original_listing(data, profile=profile)
                        result = run_interpreter(
                            data, graphics=bundle(), language_profile=profile,
                            keys=b"", capture_flags=True, capture_screen=True,
                            capture_font=True)
                        self.assertNotIn(b"BAD DDB", result[0])
                        glyphs = [(g[1][0], g[2], g[3]) for g in result[-1].glyphs]
                        self.assertEqual(glyphs, list(original.glyphs))
                        self.assertEqual(result[-2].cursor, original.cursor)
                        self.assertEqual(result[4][51], 0)

    def test_shared_concatenation_indirection_and_reference_flags_all_versions(self):
        for profile in ("english", "spanish"):
            for version in (1, 2, 3):
                actions = (51, 90, 0, 77 | 128, 90, 54 | 128, 90, 38 | 128, 90)
                data = substitution_ddb(actions, b"Una espada.", b"[_]",
                                        version=version)
                result = run_interpreter(
                    data, graphics=bundle(), language_profile=profile, keys=b"",
                    capture_flags=True, capture_objects=True, capture_font=True)
                glyphs = bytes(g[1][0] for g in result[-1].glyphs)
                expected = b"[espada]" if profile == "english" else b"[la espada]"
                self.assertEqual(glyphs, expected*3)
                self.assertEqual(result[4][51], 0)
                self.assertEqual(result[5][0], 0)
                self.assertTrue(result[0].endswith(b"\n\r"))

    def test_token_started_description_and_placeholders_inside_tokens(self):
        # Native operates on expanded glyphs rather than reproducing the
        # originals' encoded-first-byte corruption (see object-list evidence).
        for profile in ("english", "spanish"):
            data = substitution_ddb(
                (77, 0, 54, 0, 38, 0), b"An \x80. Tail", b"<_>",
                token=b"orb")
            result = run_interpreter(data, graphics=bundle(),
                                     language_profile=profile, keys=b"",
                                     capture_font=True)
            expected = b"<orb>" if profile == "english" else b"<An orb>"
            self.assertEqual(bytes(g[1][0] for g in result[-1].glyphs), expected*3)
            data = substitution_ddb(
                (77, 0, 38, 0), b"An orb.", b"\x80", token=b"[_][@]")
            result = run_interpreter(data, graphics=bundle(),
                                     language_profile=profile, keys=b"",
                                     capture_font=True)
            expected = b"[orb][@]" if profile == "english" else b"[An orb][An orb]"
            self.assertEqual(bytes(g[1][0] for g in result[-1].glyphs), expected*2)

    def test_invalid_reference_is_omitted_without_changing_it(self):
        for profile in ("english", "spanish"):
            data = substitution_ddb((51, 51, 255, 54, 0), b"An orb.", b"[_]")
            original = original_listing(data, profile=profile)
            result = run_interpreter(
                data, graphics=bundle(), language_profile=profile, keys=b"",
                capture_flags=True, capture_font=True)
            self.assertEqual(bytes(g[1][0] for g in result[-1].glyphs), b"[]")
            self.assertEqual(bytes(g[0] for g in original.glyphs), b"[]")
            self.assertEqual(result[4][51], 255)


if __name__ == "__main__":
    unittest.main()
