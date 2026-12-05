from __future__ import annotations

import re
import unittest

from tests.test_master128_interpreter import (
    ROOT,
    build_image,
    myadvent_with_object_actions,
    myadvent_with_two_objects,
    run_interpreter,
)
from tests.test_master128_process_loop import entry, process_ddb, with_vocabulary
from tools.daad_ddb import BankedFileReader, DdbContentReader


def spanish_sentence_pair(*, hablar_id: int = 31) -> bytes:
    """Build two PARSE turns that expose prior-noun and second-noun flags."""
    words = [
        (b"COGE", 70, 0),
        (b"COGEL", 70, 0),
        (b"HABLA", hablar_id, 0),
        (b"CON", 4, 4),
        (b"LIBRO", 60, 2),
        (b"ROJO", 11, 3),
        (b"PERSON", 71, 2),
        (b"Y", 2, 5),
    ]
    return with_vocabulary(
        process_ddb(
            [[
                entry(73, 0, 22),
                entry(125, 34, 10, 125, 35, 11, 73, 0, 22),
                entry(
                    125, 34, 12,
                    125, 35, 13,
                    125, 44, 14,
                    125, 45, 15,
                    125, 33, 16,
                    22,
                )
            ]]
        ),
        words,
    )


class Master128SpanishParserTests(unittest.TestCase):
    def run_spanish(self, data: bytes, keys: bytes):
        output, _, _, _, flags = run_interpreter(
            data,
            keys=keys,
            capture_flags=True,
            language_profile="spanish",
        )
        self.assertNotIn(b"BAD DDB", output)
        self.assertNotIn(b"UNSUPPORTED DDB", output)
        self.assertNotIn(b"UNSUPPORTED CONDACT", output)
        return output, flags

    def test_adjective_after_noun_is_kept_with_the_spanish_pronoun(self) -> None:
        _, flags = self.run_spanish(
            spanish_sentence_pair(),
            b"COGE EL LIBRO ROJO\rCOGELO PERSONAJE\r",
        )
        self.assertEqual(flags[10:12], bytes((60, 11)))
        self.assertEqual(flags[12:17], bytes((60, 11, 71, 255, 70)))
        self.assertEqual(flags[46:48], bytes((60, 11)))

    def test_each_supported_enclitic_suffix_injects_the_previous_object(self) -> None:
        for suffix in (b"COGELO", b"COGELA", b"COGELOS", b"COGELAS"):
            with self.subTest(suffix=suffix):
                _, flags = self.run_spanish(
                    spanish_sentence_pair(),
                    b"COGE LIBRO ROJO\r" + suffix + b" PERSONAJE\r",
                )
                self.assertEqual(flags[12:16], bytes((60, 11, 71, 255)))

    def test_habla_is_not_interpreted_as_a_clitic_when_verb_id_is_not_31(self) -> None:
        _, flags = self.run_spanish(
            spanish_sentence_pair(hablar_id=99),
            b"COGE LIBRO ROJO\rHABLA CON PERSONAJE\r",
        )
        self.assertEqual(flags[12:16], bytes((71, 255, 255, 255)))
        self.assertEqual(flags[46], 71)

    def test_enclitic_without_a_previous_referent_uses_the_explicit_noun(self) -> None:
        data = with_vocabulary(
            process_ddb(
                [[entry(73, 0, 22), entry(125, 34, 10, 22)]]
            ),
            [
                (b"COGEL", 70, 0),
                (b"LIBRO", 60, 2),
            ],
        )
        _, flags = self.run_spanish(data, b"COGELO LIBRO\r")
        self.assertEqual(flags[10], 60)

    def test_english_profile_does_not_apply_spanish_enclitic_inference(self) -> None:
        _, _, _, _, flags = run_interpreter(
            spanish_sentence_pair(),
            keys=b"COGE LIBRO ROJO\rCOGELO PERSONAJE\r",
            capture_flags=True,
            language_profile="english",
        )
        self.assertEqual(flags[12], 71)
        self.assertEqual(flags[14], 255)

    def test_queued_clause_retains_the_previous_object_without_another_prompt(self) -> None:
        output, flags = self.run_spanish(
            spanish_sentence_pair(),
            b"COGE LIBRO ROJO Y COGELO PERSONAJE\r",
        )
        self.assertEqual(output.count(b"> "), 1)
        self.assertEqual(flags[12:16], bytes((60, 11, 71, 255)))

    def test_adjective_qualifies_the_preceding_noun_not_the_first_empty_slot(self) -> None:
        for command, expected in (
            (b"COGE LIBRO CON PERSONAJE ROJO", (255, 11)),
            (b"COGE ROJO LIBRO", (255, 255)),
            (b"COGE LIBRO ROJO CON PERSONAJE ROJO", (11, 11)),
        ):
            with self.subTest(command=command):
                # A single fresh PARSE: no clitic/reference involved.
                data = with_vocabulary(
                    process_ddb([[entry(73, 0, 22), entry(22)]]),
                    [
                        (b"COGE", 70, 0), (b"LIBRO", 60, 2),
                        (b"PERSON", 71, 2), (b"ROJO", 11, 3),
                        (b"CON", 4, 4),
                    ],
                )
                _, flags = self.run_spanish(data, command + b"\r")
                self.assertEqual((flags[35], flags[45]), expected)

    def test_spanish_does_not_merge_synonymous_compound_nouns(self) -> None:
        data = with_vocabulary(
            process_ddb([[entry(73, 0, 22), entry(22)]]),
            [
                (b"PINTA", 70, 0),
                (b"BANCO", 60, 2), (b"PARQUE", 60, 2),
                (b"CON", 4, 4), (b"PINCEL", 71, 2),
            ],
        )
        _, flags = self.run_spanish(data, b"PINTA BANCO PARQUE CON PINCEL\r")
        self.assertEqual((flags[34], flags[44]), (60, 60))

    def test_vocabulary_pronoun_restores_both_noun_and_adjective(self) -> None:
        data = with_vocabulary(
            spanish_sentence_pair(),
            [
                (b"COGE", 70, 0), (b"LIBRO", 60, 2),
                (b"ROJO", 11, 3), (b"ESO", 1, 6),
            ],
        )
        _, flags = self.run_spanish(data, b"COGE LIBRO ROJO\rCOGE ESO\r")
        self.assertEqual(flags[12:16], bytes((60, 11, 255, 255)))

    def test_proper_nouns_are_not_saved_as_the_object_reference(self) -> None:
        data = with_vocabulary(
            spanish_sentence_pair(),
            [
                (b"COGE", 70, 0), (b"COGEL", 70, 0),
                (b"PERSON", 40, 2), (b"LIBRO", 60, 2),
            ],
        )
        _, flags = self.run_spanish(data, b"COGE PERSONAJE\rCOGELO LIBRO\r")
        self.assertEqual(flags[10], 40)
        self.assertEqual(flags[12:16], bytes((60, 255, 255, 255)))

    def test_short_verbs_require_database_synonyms_before_enclitic_processing(self) -> None:
        data = with_vocabulary(
            spanish_sentence_pair(),
            [(b"COGE", 70, 0), (b"LIBRO", 60, 2), (b"PERSON", 71, 2)],
        )
        output, flags = self.run_spanish(
            data, b"COGE LIBRO\rCOGELO PERSONAJE\r"
        )
        self.assertNotIn(b"GAME ERROR", output)
        # No COGEL synonym: do not strip LO and invent a vocabulary match.
        self.assertEqual(flags[33], 255)
        # V2 still accepts the explicitly recognized noun-only sentence.
        self.assertEqual(flags[12], 71)

    def test_v3_pronoun_suppression_only_applies_to_high_verbs(self) -> None:
        for version, verb, control, expected in (
            (1, 250, 4, 60),
            (2, 250, 4, 60),
            (3, 250, 0, 60),
            (3, 250, 4, 71),
            (3, 70, 4, 60),
        ):
            with self.subTest(version=version, verb=verb, control=control):
                data = with_vocabulary(
                    process_ddb([[
                        entry(51, 53, control, 73, 0, 22),
                        entry(73, 0, 22),
                        entry(22),
                    ]], version=version),
                    [
                        (b"COGE", verb, 0), (b"COGEL", verb, 0),
                        (b"LIBRO", 60, 2), (b"PERSON", 71, 2),
                    ],
                )
                _, flags = self.run_spanish(
                    data, b"COGE LIBRO\rCOGELO PERSONAJE\r"
                )
                self.assertEqual(flags[34], expected)
                self.assertEqual(flags[53], control)

    def test_both_maroland_vocabularies_supply_their_own_hablar_id(self) -> None:
        for filename, hablar_id, pergamino_id, anciano_id in (
            ("maroland1_1796229359877", 31, 80, 30),
            ("maroland2_1796229359879", 32, 75, 145),
        ):
            with self.subTest(filename=filename):
                uploaded = (ROOT / "attached_assets" / filename).read_bytes()
                vocabulary = DdbContentReader(
                    BankedFileReader.from_bytes(uploaded)
                ).read_vocabulary()
                data = with_vocabulary(
                    spanish_sentence_pair(),
                    [(v.word, v.value, v.word_type) for v in vocabulary],
                )
                _, flags = self.run_spanish(
                    data, b"COGE PERGAMINO\rHABLA CON ANCIANO\r"
                )
                self.assertEqual(flags[10], pergamino_id)
                self.assertEqual(flags[12], anciano_id)
                self.assertEqual(flags[14], 255)
                self.assertEqual(flags[16], hablar_id)

    def test_spanish_adjectives_select_the_right_object_in_automatic_get(self) -> None:
        data = bytearray(myadvent_with_object_actions(
            ddb_data=myadvent_with_two_objects(1, 1, 1, 1),
            get_actions=bytes((31, 22)),
        ))
        content = DdbContentReader(BankedFileReader.from_bytes(data))
        names = content.header.file_offsets["object_names"]
        data[names : names + 4] = bytes((100, 11, 100, 12))
        data = with_vocabulary(bytes(data), [
            (b"COGE", 20, 0), (b"ANTOR", 100, 2),
            (b"ROJA", 11, 3), (b"VERDE", 12, 3),
        ])
        for adjective, expected in ((b"ROJA", (254, 1)), (b"VERDE", (1, 254))):
            with self.subTest(adjective=adjective):
                output, _, _, _, objects = run_interpreter(
                    data, keys=b"\0COGE ANTORCHA " + adjective + b"\r\x1b",
                    capture_objects=True, language_profile="spanish",
                )
                self.assertNotIn(b"UNSUPPORTED", output)
                self.assertEqual(objects[:2], bytes(expected))

    def test_full_exit_resets_the_pronoun_but_restart_preserves_it(self) -> None:
        words = [
            (b"COGE", 70, 0), (b"COGEL", 70, 0),
            (b"LIBRO", 60, 2), (b"PERSON", 71, 2),
        ]
        exit_data = with_vocabulary(
            process_ddb([[
                entry(73, 0, 22),
                entry(110, 1, verb=70, noun=60),
                entry(125, 34, 12, 22),
            ]]),
            words,
        )
        _, flags = self.run_spanish(
            exit_data, b"COGE LIBRO\rCOGELO PERSONAJE\r"
        )
        self.assertEqual(flags[12], 71)
        restart_data = with_vocabulary(
            process_ddb([[
                entry(73, 0, 22),
                entry(11, 10, 51, 10, 1, 117),
                entry(125, 34, 12, 125, 44, 13, 22),
            ]]),
            words,
        )
        _, flags = self.run_spanish(
            restart_data, b"COGE LIBRO\rCOGELO PERSONAJE\r"
        )
        self.assertEqual(flags[12:14], bytes((60, 71)))

    def test_a_nounless_sentence_does_not_erase_the_previous_reference(self) -> None:
        data = with_vocabulary(
            process_ddb([[
                entry(73, 0, 22),
                entry(73, 0, 22),
                entry(73, 0, 22),
                entry(22),
            ]]),
            [
                (b"COGE", 70, 0), (b"COGEL", 70, 0),
                (b"LIBRO", 60, 2), (b"ROJO", 11, 3),
                (b"HABLA", 31, 0),
            ],
        )
        _, flags = self.run_spanish(
            data, b"COGE LIBRO ROJO\rHABLA\rCOGELO\r"
        )
        self.assertEqual(flags[34:36], bytes((60, 11)))
        self.assertEqual(flags[46:48], bytes((60, 11)))

    def test_quoted_enclitic_uses_the_previous_noun_and_stops_before_the_quote(self) -> None:
        data = with_vocabulary(
            process_ddb([[
                entry(73, 0, 22),
                entry(73, 0, 22),
                entry(73, 1, 51, 90, 1, 22),
                entry(22),
            ]]),
            [
                (b"COGE", 70, 0), (b"COGEL", 70, 0),
                (b"LIBRO", 60, 2), (b"ROJO", 11, 3),
                (b"DI", 32, 0), (b"ANYA", 23, 2),
            ],
        )
        output, flags = self.run_spanish(
            data, b'COGE LIBRO ROJO\rDI ANYA "COGELO"\r',
        )
        self.assertEqual(flags[90], 0)
        self.assertEqual(flags[33:36], bytes((70, 60, 11)))
        self.assertEqual(flags[46:48], bytes((60, 11)))
        self.assertEqual(output.count(b"> "), 2)

    def test_profiles_keep_identical_shared_opcode_tables(self) -> None:
        images = {}
        tables = {}
        for profile in ("english", "spanish"):
            image = build_image(profile)
            images[profile] = image
            map_file = (
                ROOT / "generated-artifacts" /
                f"master128_interpreter_{profile}.map"
            )
            match = re.search(
                r"^TABLES\s+([0-9A-F]{6})\s+[0-9A-F]{6}\s+([0-9A-F]{6})",
                map_file.read_text(), re.MULTILINE,
            )
            self.assertIsNotNone(match)
            start = int(match.group(1), 16) - 0x0E00
            size = int(match.group(2), 16)
            # The first 32 bytes contain relocated native addresses.
            # The action-class/128-parameter-count tables and graphics data
            # that follow must not vary with the language profile.
            tables[profile] = image[start + 32 : start + size]
        self.assertEqual(tables["english"], tables["spanish"])
        self.assertNotEqual(images["english"], images["spanish"])
        self.assertEqual(images["english"], build_image())


if __name__ == "__main__":
    unittest.main()
