"""ISAT/ISNOTAT share byte-position comparison without changing game state."""

import unittest

from tests.spectrum_original import run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry


POSITIONS = bytes((0, 1, 2, 252, 253, 254, 7, 1))
LOCATIONS = (0, 1, 2, 7, 252, 253, 254, 255)
CASES = tuple((opcode, obj, location) for opcode in (55, 88)
              for obj in range(len(POSITIONS)) for location in LOCATIONS)


def location_fixture(*, version=3, indirect=False, already_done=False, cases=CASES):
    status = 114 if already_done else 115
    setup = [37, 1, 51, 52, 255, 56, 7]
    # Prove that the second operand stays literal, even for an indirect
    # first operand, and that HERE reads Flag 38 rather than Flag 255.
    for flag in LOCATIONS:
        setup.extend((51, flag, 99))
    children = []
    expected = bytearray()
    for index, (opcode, obj, location) in enumerate(cases):
        result = 80 + index
        setup.extend((51, 70, obj, 75, index + 1, 49, 12, 1))
        entries = [entry(51, 30, 0)] if already_done else []
        entries.extend((
            entry(opcode | (128 if indirect else 0), 70 if indirect else obj, location,
                  status, 51, result, 1, 22),
            entry(status, 51, result, 2, 22),
        ))
        children.append(entries)
        if obj >= len(POSITIONS):
            succeeds = False  # Native safety policy, not original invalid-index evidence.
        else:
            equal = POSITIONS[obj] == (1 if location == 255 else location)
            succeeds = equal if opcode == 55 else not equal
        expected.append(1 if succeeds else 2)
    setup.append(22)
    data = object_ddb(
        [[entry(*setup)], *children], POSITIONS, version=version,
        # Zero-weight contents isolate location tests from the native engine's
        # already documented recursive-container-weight limitation.
        attributes=(1, 1, 1, 1, 1, 1, 0, 0x41),
        extra=((0, 0),) * len(POSITIONS),
    )
    return data, bytes(expected)


class ObjectLocationTests(unittest.TestCase):
    def test_conditions_do_not_select_the_object_they_test(self):
        for opcode, location in ((55, 0), (88, 1)):
            data, expected = location_fixture(version=2, cases=((opcode, 0, location),))
            original = run_original(data)
            for profile in ("english", "spanish"):
                _, _, _, _, flags = run_interpreter(
                    data, keys=b"", language_profile=profile, capture_flags=True,
                )
                self.assertEqual(flags[80:81], expected)
                self.assertEqual(flags[51], 7)  # Tested object 0 must not replace object 7.
                self.assertEqual(flags[51:60], original.flags[51:60])

    def test_last_valid_object_in_a_255_object_database(self):
        positions = bytes((2,)) * 254 + b"\x01"
        for version in (1, 2, 3):
            for opcode in (55, 88):
                for indirect in (False, True):
                    data = object_ddb([
                        [entry(37, 1, 51, 70, 254, 75, 1, 22)],
                        [entry(opcode | (128 if indirect else 0),
                               70 if indirect else 254, 255, 51, 20, 1, 22),
                         entry(51, 21, 1, 22)],
                    ], positions, version=version)
                    for profile in ("english", "spanish"):
                        _, _, _, _, flags, objects = run_interpreter(
                            data, keys=b"", language_profile=profile,
                            capture_flags=True, capture_objects=True,
                        )
                        self.assertEqual(flags[20:22], bytes((opcode == 55, opcode == 88)))
                        self.assertEqual(objects[:255], positions)
                        if version == 2 and profile == "english":
                            self.assertEqual(run_original(data).flags[20:22], flags[20:22])

    def test_both_predicates_all_positions_here_indirection_and_live_status(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for indirect in (False, True):
                    for done in (False, True):
                        with self.subTest(version=version, profile=profile,
                                          indirect=indirect, done=done):
                            data, expected = location_fixture(
                                version=version, indirect=indirect, already_done=done,
                            )
                            output, _, _, _, flags, objects = run_interpreter(
                                data, keys=b"", language_profile=profile,
                                capture_flags=True, capture_objects=True, decimal_flag=True,
                            )
                            self.assertEqual(flags[80:80 + len(CASES)], expected)
                            self.assertEqual(flags[12], len(CASES))
                            self.assertEqual(objects[:len(POSITIONS)], POSITIONS)
                            self.assertEqual(flags[38], 1)
                            self.assertEqual(flags[51:60],
                                             bytes((7, 255, 0, 1, 1, 128, 0, 0, 0)))
                            for flag in LOCATIONS:
                                self.assertEqual(flags[flag], 99)
                            self.assertNotIn(b"UNSUPPORTED", output)
                            self.assertNotIn(b"BAD DDB", output)
                            if version == 2 and profile == "english":
                                original = run_original(data)
                                self.assertEqual(original.flags[80:80 + len(CASES)], expected)
                                self.assertEqual(original.flags[12], flags[12])
                                self.assertEqual(original.objects, POSITIONS)
                                self.assertEqual(original.flags[51:60], flags[51:60])

    def test_invalid_objects_fail_both_conditions_without_replacing_reference(self):
        cases = tuple((op, obj, loc) for op in (55, 88)
                      for obj in (len(POSITIONS), 254, 255) for loc in (1, 254, 255))
        for profile in ("english", "spanish"):
            for indirect in (False, True):
                data, expected = location_fixture(cases=cases, indirect=indirect)
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"", language_profile=profile,
                    capture_flags=True, capture_objects=True,
                )
                self.assertEqual(flags[80:80 + len(cases)], expected)
                self.assertEqual(expected, bytes((2,)) * len(cases))
                self.assertEqual(flags[51], 7)
                self.assertEqual(objects[:len(POSITIONS)], POSITIONS)
                self.assertNotIn(b"UNSUPPORTED", output)
