"""SYNONYM rewrites the live logical sentence like the original V2 engines."""

import unittest

from tests.spectrum_original import run_original
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb, with_vocabulary


VOCABULARY = [
    (b"MATCH", 10, 0),
    (b"ON", 11, 2),
    (b"LIGHT", 20, 0),
    (b"THING", 30, 2),
]


def synonym_fixture(
    verb: int,
    noun: int,
    *,
    version: int = 2,
    indirect: bool = False,
    indirect_value: int = 20,
) -> bytes:
    setup_and_parse = [73, 0, 22]
    if indirect:
        setup_and_parse = [51, 80, indirect_value, *setup_and_parse]
    synonym_opcode = 36 | (0x80 if indirect else 0)
    entries = [
        entry(*setup_and_parse),
        entry(synonym_opcode, 80 if indirect else verb, noun),
        entry(114, 51, 201, 1),  # Mark ISDONE.
        entry(115, 51, 202, 1),  # Mark ISNDONE.
        entry(51, 200, 1, verb=verb if verb != 255 else 10,
              noun=noun if noun != 255 else 11),
        entry(22),
    ]
    return with_vocabulary(
        process_ddb([entries], version=version),
        VOCABULARY,
    )


class Master128SynonymTests(unittest.TestCase):
    def run_native(self, data: bytes, profile: str) -> bytes:
        output, _, _, _, flags = run_interpreter(
            data,
            keys=b"MATCH ON\r",
            capture_flags=True,
            language_profile=profile,
        )
        self.assertNotIn(b"UNSUPPORTED CONDACT", output)
        self.assertNotIn(b"BAD DDB", output)
        self.assertNotIn(b"UNSUPPORTED DDB", output)
        return flags

    def test_v2_replacements_nullwords_and_entry_matching_match_both_originals(
        self,
    ) -> None:
        for verb, noun, expected_verb, expected_noun in (
            (20, 30, 20, 30),
            (20, 255, 20, 11),
            (255, 30, 10, 30),
            (255, 255, 10, 11),
        ):
            data = synonym_fixture(verb, noun)
            for profile in ("english", "spanish"):
                with self.subTest(
                    verb=verb, noun=noun, profile=profile,
                ):
                    native = self.run_native(data, profile)
                    original = run_original(
                        data,
                        lines=(b"MATCH ON",),
                        profile=profile,
                    )
                    for flags in (native, original.flags):
                        self.assertEqual(
                            flags[33:35],
                            bytes((expected_verb, expected_noun)),
                        )
                        # The following response entry must match the rewritten
                        # sentence, not the words the player originally typed.
                        self.assertEqual(flags[200], 1)
                        self.assertEqual(flags[201:203], bytes((1, 0)))

    def test_v2_first_operand_indirection_matches_original_builds(self) -> None:
        data = synonym_fixture(20, 30, indirect=True, indirect_value=20)
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                native = self.run_native(data, profile)
                original = run_original(
                    data,
                    lines=(b"MATCH ON",),
                    profile=profile,
                )
                for flags in (native, original.flags):
                    self.assertEqual(flags[33:35], bytes((20, 30)))
                    self.assertEqual(flags[200], 1)

    def test_done_status_after_parse_and_synonym(self) -> None:
        for version in (1, 2, 3):
            data = synonym_fixture(20, 30, version=version)
            # V3 SYNONYM preserves the true status supplied by successful PARSE.
            expected_status_markers = bytes((1, 0))
            for profile in ("english", "spanish"):
                with self.subTest(version=version, profile=profile):
                    flags = self.run_native(data, profile)
                    self.assertEqual(
                        flags[201:203],
                        expected_status_markers,
                    )
                    self.assertEqual(flags[33:35], bytes((20, 30)))
                    self.assertEqual(flags[200], 1)

    def test_v3_synonym_preserves_an_already_true_done_status(self) -> None:
        data = with_vocabulary(
            process_ddb([[
                entry(73, 0, 22),
                entry(51, 80, 1, 36, 20, 30),
                entry(114, 51, 201, 1),
                entry(115, 51, 202, 1),
                entry(51, 200, 1, verb=20, noun=30),
                entry(22),
            ]], version=3),
            VOCABULARY,
        )
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                flags = self.run_native(data, profile)
                self.assertEqual(flags[201:203], bytes((1, 0)))
                self.assertEqual(flags[33:35], bytes((20, 30)))
                self.assertEqual(flags[200], 1)
