"""Logical sentence conditions run in the actual assembled 6502 engine."""
import unittest

from tests.spectrum_original import run_original
from tests.test_master128_interpreter import ROOT, run_interpreter
from tests.test_master128_process_loop import (
    entry,
    process_ddb,
    process_ddb_with_objects,
    with_vocabulary,
)


def condition_result_fixture(room, object_position, version=2):
    """Batch condition cases into one DDB; each successful condition sets a marker."""
    entries = [
        # Test live ISDONE before any action succeeds, then after ISNDONE does.
        entry(114, 51, 80, 1),
        entry(115, 51, 81, 1),
        entry(114, 51, 82, 1),
        entry(115, 51, 83, 1),
    ]
    cases = []

    def add(opcode, operands=(), setup=(), expected=False, label=""):
        marker = 160 + len(cases)
        entries.append(entry(*setup, opcode, *operands, 51, marker, 1))
        cases.append((marker, bool(expected), label or f"CondAct {opcode}"))

    if room:
        entries.append(entry(37, room))

    for operand in (0, 1, 255):
        for opcode in (0, 1, 2, 3):
            expected = {
                0: room == operand,
                1: room != operand,
                2: room > operand,
                3: room < operand,
            }[opcode]
            add(opcode, (operand,), expected=expected,
                label=f"room {opcode} {operand}")

    for opcode, expected in (
        (4, object_position in (room, 253, 254)),
        (5, object_position not in (room, 253, 254)),
        (6, object_position == 253),
        (7, object_position != 253),
        (8, object_position == 254),
        (9, object_position != 254),
    ):
        add(opcode, (0,), expected=expected, label=f"object state {opcode}")

    for opcode, value in ((11, 0), (11, 1), (11, 255),
                          (12, 0), (12, 1), (12, 255)):
        expected = (value == 0) if opcode == 11 else (value != 0)
        add(opcode, (90,), setup=(51, 90, value), expected=expected,
            label=f"flag {opcode} value {value}")

    for opcode, left, right in (
        (13, 0, 0), (13, 0, 1), (13, 255, 255),
        (14, 0, 0), (14, 1, 0), (14, 254, 255), (14, 255, 254),
        (15, 0, 1), (15, 1, 0), (15, 254, 255), (15, 255, 254),
    ):
        expected = {13: left == right, 14: left > right, 15: left < right}[opcode]
        add(opcode, (90, right), setup=(51, 90, left), expected=expected,
            label=f"flag compare {opcode} {left}/{right}")

    for opcode, flag, value, query in (
        (16, 35, 1, 1), (16, 35, 1, 0), (16, 35, 255, 255),
        (17, 36, 1, 1), (17, 36, 1, 0), (17, 36, 255, 255),
    ):
        add(opcode, (query,), setup=(51, flag, value), expected=value == query,
            label=f"sentence value {opcode} {value}/{query}")

    for opcode in (55, 88):
        for location in (room, 0, 1, 253, 254, 255):
            equal = object_position == (room if location == 255 else location)
            add(opcode, (0, location), expected=equal if opcode == 55 else not equal,
                label=f"position {opcode} {object_position}/{location}")

    for opcode, attribute, expected in (
        (58, 0, True), (58, 1, False), (59, 0, False), (59, 1, True),
    ):
        add(opcode, (attribute,), setup=(51, 59, 1), expected=expected,
            label=f"attribute {opcode} {attribute}")

    for opcode, first, second in (
        (76, 0, 0), (76, 1, 1), (76, 0, 1),
        (80, 0, 0), (80, 1, 1), (80, 0, 1),
    ):
        add(opcode, (90, 91), setup=(51, 90, first, 51, 91, second),
            expected=(first == second) if opcode == 76 else (first != second),
            label=f"flag pair {opcode} {first}/{second}")

    for opcode, value, literal in (
        (79, 0, 0), (79, 1, 0), (79, 255, 255),
    ):
        add(opcode, (90, literal), setup=(51, 90, value), expected=value != literal,
            label=f"flag literal {opcode} {value}/{literal}")

    for opcode, first, second in (
        (112, 0, 0), (112, 1, 0), (112, 254, 255), (112, 255, 254),
        (113, 0, 1), (113, 1, 0), (113, 254, 255), (113, 255, 254),
    ):
        expected = first > second if opcode == 112 else first < second
        add(opcode, (90, 91), setup=(51, 90, first, 51, 91, second),
            expected=expected, label=f"two-flag compare {opcode} {first}/{second}")

    # INKEY is included in the native table but cannot be exercised by the
    # Spectrum harness, whose keyboard replacement only models line editing.
    # It is checked separately with the native OSBYTE polling fixture below.
    return process_ddb_with_objects(
        [entries], bytes((object_position,)), version=version
    ), cases


class SentenceConditionTests(unittest.TestCase):
    def test_condition_results_match_declared_v1_v2_v3_semantics_and_original_v2(self):
        # These expectations describe native results for every version and
        # profile. Only English V2 is compared with the original binary; V1/V3
        # are not inferred from that reference.
        for room in (0, 1):
            for object_position in (0, 1, 252, 253, 254, 255):
                for version in (1, 2, 3):
                    data, cases = condition_result_fixture(
                        room, object_position, version=version,
                    )
                    for profile in ("english", "spanish"):
                        with self.subTest(room=room, object_position=object_position,
                                          version=version, profile=profile):
                            output, _, _, _, flags = run_interpreter(
                                data, keys=b"", capture_flags=True,
                                language_profile=profile,
                            )
                            expected = bytes(
                                int(succeeds) for _, succeeds, _ in cases
                            )
                            self.assertEqual(flags[80:84], bytes((0, 1, 1, 0)))
                            self.assertEqual(flags[160:160 + len(cases)], expected)
                            self.assertNotIn(b"UNSUPPORTED", output)
                            self.assertNotIn(b"BAD DDB", output)
                            if version == 2 and profile == "english":
                                original = run_original(data)
                                self.assertEqual(
                                    original.flags[80:84], flags[80:84],
                                )
                                reference_expected = bytearray(expected)
                                if object_position == 255:
                                    # Deliberate compatibility difference:
                                    # original English V2 treats position 255
                                    # as PRESENT, while native PRESENT requires
                                    # HERE, carried, or worn. Override only
                                    # these two reference results; every other
                                    # condition still compares against native.
                                    marker_by_label = {
                                        label: marker for marker, _, label in cases
                                    }
                                    present_marker = marker_by_label["object state 4"]
                                    absent_marker = marker_by_label["object state 5"]
                                    self.assertEqual(flags[present_marker], 0)
                                    self.assertEqual(flags[absent_marker], 1)
                                    self.assertEqual(
                                        original.flags[present_marker], 1,
                                    )
                                    self.assertEqual(
                                        original.flags[absent_marker], 0,
                                    )
                                    reference_expected[present_marker - 160] = 1
                                    reference_expected[absent_marker - 160] = 0
                                self.assertEqual(
                                    original.flags[160:160 + len(cases)],
                                    bytes(reference_expected),
                                )

    def test_inkey_condition_reports_available_and_missing_keys(self):
        for version in (1, 2, 3):
            data = process_ddb([[entry(111, 51, 100, 1)]], version=version)
            for profile in ("english", "spanish"):
                for keys, expected in ((b"", 0), (b"K", 1)):
                    with self.subTest(version=version, profile=profile, keys=keys):
                        output, _, _, _, flags = run_interpreter(
                            data, keys=keys, capture_flags=True,
                            language_profile=profile,
                        )
                        self.assertEqual(flags[100], expected)
                        self.assertNotIn(b"UNSUPPORTED", output)

    def test_sentence_words_compare_their_own_flags_with_direct_or_indirect_operands(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for opcode, flag, other in ((68, 43, 36), (69, 44, 34), (70, 45, 35)):
                    for value in (0, 4, 110, 255):
                        for matches in (True, False):
                            for indirect in (False, True):
                                with self.subTest(version=version, profile=profile,
                                                  opcode=opcode, value=value,
                                                  matches=matches, indirect=indirect):
                                    wanted = value if matches else (value + 1) & 255
                                    data = process_ddb([
                                        [entry(51, flag, value, 51, other, wanted,
                                               51, 70, wanted, 75, 1, 22)],
                                        [entry(opcode | (128 if indirect else 0),
                                               70 if indirect else wanted,
                                               115, 51, 20, 1, 22),
                                         entry(115, 51, 21, 1, 22)],
                                    ], version=version)
                                    output, _, _, _, flags = run_interpreter(
                                        data, keys=b"", capture_flags=True,
                                        language_profile=profile,
                                    )
                                    self.assertEqual(flags[20:22],
                                                     bytes((int(matches), int(not matches))))
                                    self.assertEqual(flags[flag], value)
                                    self.assertEqual(flags[other], wanted)
                                    self.assertNotIn(b"UNSUPPORTED", output)
                                    self.assertNotIn(b"BAD DDB", output)
                                    if version == 2 and profile == "english":
                                        original = run_original(data)
                                        self.assertEqual(original.flags[20:22], flags[20:22])
                                        self.assertEqual(original.flags[flag], flags[flag])

    def test_sentence_conditions_preserve_an_already_set_isdone(self):
        for opcode, flag in ((68, 43), (69, 44), (70, 45)):
            data = process_ddb([[
                entry(51, flag, 4, opcode, 4, 114, 51, 20, 123, 22),
            ]])
            _, _, _, _, flags = run_interpreter(data, keys=b"", capture_flags=True)
            self.assertEqual(flags[20], 123)

    def test_adject2_uses_the_second_adjective_from_real_parser_input(self):
        for profile in ("english", "spanish"):
            verb, noun1, noun2, adjective1, adjective2, prep = (
                (b"PUT", b"ORB", b"BOX", b"RED", b"BLUE", b"IN")
                if profile == "english" else
                (b"PON", b"ORBE", b"CAJA", b"ROJO", b"AZUL", b"EN")
            )
            for version in (1, 2, 3):
                for first, second, query in ((4, 5, 5), (5, 4, 5), (4, 255, 255), (4, 255, 5)):
                    with self.subTest(profile=profile, version=version,
                                      first=first, second=second, query=query):
                        data = with_vocabulary(process_ddb([
                            [entry(73, 0, 22), entry(75, 1, 22)],
                            [entry(70, query, 51, 20, 1, 22), entry(51, 21, 1, 22)],
                        ], version=version), [
                            (verb, 70, 0), (noun1, 100, 2), (noun2, 101, 2),
                            (adjective1, 4, 3), (adjective2, 5, 3), (prep, 4, 4),
                        ])
                        adj = {4: adjective1, 5: adjective2}
                        if profile == "english":
                            words = [verb, adj[first], noun1, prep]
                            if second != 255:
                                words.append(adj[second])
                            words.append(noun2)
                        else:
                            words = [verb, noun1, adj[first], prep, noun2]
                            if second != 255:
                                words.append(adj[second])
                        line = b" ".join(words)
                        output, _, _, _, flags = run_interpreter(
                            data, keys=line+b"\r", capture_flags=True,
                            language_profile=profile, decimal_flag=True,
                        )
                        self.assertEqual((flags[35], flags[45]), (first, second))
                        self.assertEqual(flags[20:22],
                                         bytes((int(second == query), int(second != query))))
                        self.assertNotIn(b"UNSUPPORTED", output)
                        if version == 2 and profile == "english":
                            original = run_original(data, lines=(line,))
                            self.assertEqual(original.flags[20:22], flags[20:22])
                            self.assertEqual(original.flags[45], flags[45])

    def test_complete_dawn_patrol_parses_poke_torch_in_fire(self):
        data = (ROOT / "attached_assets/DAWNPAT_1796239200584.DDB").read_bytes()
        output, _, _, _, flags = run_interpreter(
            data, keys=b"\0POKE TORCH IN FIRE\r\x1b", capture_flags=True,
        )
        self.assertNotIn(b"UNSUPPORTED", output)
        self.assertNotIn(b"BAD DDB", output)
        self.assertEqual(flags[43:46], bytes((4, 110, 255)))
        self.assertEqual(output.count(b"> "), 2)

    def test_complete_dawn_patrol_lights_torch_only_for_in_fire(self):
        data = (ROOT / "attached_assets/DAWNPAT_1796239200584.DDB").read_bytes()
        for command, lit in (
            (b"POKE TORCH IN FIRE", True),
            (b"POKE TORCH WITH FIRE", False),
            (b"POKE TORCH IN HORSE", False),
        ):
            with self.subTest(command=command):
                # Collect the unlit torch, then walk to the guard-room fire.
                keys = b"\0U\rGET TORCH\rD\rW\rN\r" + command + b"\rI\r\x1b"
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=keys, capture_flags=True, capture_objects=True,
                )
                self.assertNotIn(b"UNSUPPORTED", output)
                self.assertNotIn(b"BAD DDB", output)
                self.assertEqual(flags[38], 7)
                self.assertEqual(flags[1], 1)
                self.assertEqual(objects[:2], bytes((254, 252) if lit else (252, 254)))
                self.assertEqual(b"it bursts into flame." in output, lit)
                if lit:
                    self.assertIn(b"a lit torch.", output.split(b"> I\n\r")[-1])
