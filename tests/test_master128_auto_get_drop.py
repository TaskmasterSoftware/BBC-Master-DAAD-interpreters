"""AUTOG/AUTOD resolution, failure messages and original Spectrum V2 evidence."""
import re
import unittest

from tests.spectrum_original import run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, with_vocabulary
from tests.test_master128_system_messages import messages


def auto_fixture(opcode, positions, *, names=None, version=3, setup=(),
                 attributes=None, body=None):
    count = len(positions)
    selected = count - 1 if count else 255
    action = [opcode, 51, 90, 77, 22] if body is None else body
    data = object_ddb([
        [entry(51, 37, 10, 51, 52, 255, 51, 1, positions.count(254),
               *setup, 56, selected, 73, 0, 22),
         entry(75, 1, 114, 51, 91, 88, 22),
         entry(115, 51, 93, 11, 22)],
        [entry(*action), entry(51, 92, 66, 22)],
    ], positions, names=names or [(100, 4)] * count, version=version,
        attributes=attributes or [1] * count,
        extra=[(index & 255, index * 3 & 255) for index in range(count)])
    data = with_vocabulary(data, [
        (b"ACT", 70, 0), (b"ORB", 100, 2), (b"OTHER", 101, 2),
        (b"RED", 4, 3), (b"BLUE", 5, 3),
    ])
    return messages(data, {
        **{index: f"S{index:02}".encode() for index in range(53)},
        2: b"", 3: b"", 4: b"", 5: b"",
    })


class AutoGetDropTests(unittest.TestCase):
    def compare_with_v2(self, data, line):
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile, line=line):
                original = run_original(data, lines=(line,), profile=profile)
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=line+b"\r", language_profile=profile,
                    capture_flags=True, capture_objects=True, decimal_flag=True,
                )
                self.assertEqual(re.findall(rb"S\d\d", output),
                                 re.findall(rb"S\d\d", original.output))
                self.assertEqual(objects[:len(original.objects)], original.objects)
                self.assertEqual(flags[1], original.flags[1])
                self.assertEqual(flags[51:60], original.flags[51:60])
                self.assertEqual(flags[90:94], original.flags[90:94])

    def check_case(self, opcode, positions, *, expected_message, selected,
                   success=False, adjective=False, no_noun=False, names=None,
                   setup=(), attributes=None):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                with self.subTest(opcode=opcode, version=version, profile=profile,
                                  positions=positions, names=names):
                    data = auto_fixture(
                        opcode, positions, names=names, version=version,
                        setup=setup, attributes=attributes,
                    )
                    line = (b"ACT" if no_noun else
                            b"ACT ORB RED" if adjective and profile == "spanish" else
                            b"ACT RED ORB" if adjective else b"ACT ORB")
                    output, _, _, _, flags, objects = run_interpreter(
                        data, keys=line+b"\r", language_profile=profile,
                        capture_flags=True, capture_objects=True, decimal_flag=True,
                    )
                    self.assertEqual(re.findall(rb"S\d\d", output),
                                     [f"S{expected_message:02}".encode()])
                    self.assertEqual(flags[51], selected)
                    self.assertEqual(flags[90:94], bytes((77 if success else 0, 88, 0, 0)))
                    expected = bytearray(positions)
                    if success:
                        expected[selected] = 254 if opcode == 31 else 0
                    self.assertEqual(objects[:len(positions)], expected)
                    self.assertEqual(flags[1], expected.count(254))
                    if selected == 255:
                        self.assertEqual(flags[54:60], bytes(6))
                    else:
                        self.assertEqual(flags[54], positions[selected])
                    self.assertNotIn(b"UNSUPPORTED", output)
                    self.assertNotIn(b"BAD", output)
                    if version == 2 and profile == "english":
                        original = run_original(data, lines=(line,))
                        self.assertEqual(re.findall(rb"S\d\d", original.output),
                                         re.findall(rb"S\d\d", output))
                        self.assertEqual(original.objects, objects[:len(positions)])
                        self.assertEqual(original.flags[51:60], flags[51:60])
                        self.assertEqual(original.flags[90:94], flags[90:94])
                        self.assertEqual(original.flags[1], flags[1])

    def test_source_priorities_and_lowest_matching_index(self):
        for op, positions, selected, message, success in (
            (31, (254, 253, 0), 2, 36, True),
            (31, (253, 254, 1), 1, 25, False),
            (31, (253, 1, 252), 0, 25, False),
            (31, (0, 0, 0), 0, 36, True),
            (32, (0, 253, 254), 2, 39, True),
            (32, (0, 253, 1), 1, 24, False),
            (32, (0, 1, 252), 0, 49, False),
            (32, (254, 254, 254), 0, 39, True),
        ):
            self.check_case(op, positions, selected=selected, expected_message=message,
                            success=success)

    def test_remote_destroyed_and_contained_matches_become_the_reference(self):
        for opcode in (31, 32):
            for position in (1, 2, 252):
                self.check_case(
                    opcode, (position, 2), names=[(100, 4), (101, 255)],
                    selected=0, expected_message=26 if opcode == 31 else 28,
                )
            # Object 2 is inside object 1. It matches but cannot be GET/DROP'd
            # by these automatic actions; TAKEOUT is a separate operation.
            self.check_case(
                opcode, (2, 254, 1), names=[(101, 255), (101, 255), (100, 4)],
                attributes=(1, 0x41, 1), selected=2,
                expected_message=26 if opcode == 31 else 28,
            )

    def test_recognized_noun_without_matching_object_uses_sm8_and_null_reference(self):
        for opcode in (31, 32):
            self.check_case(opcode, (0, 1), names=[(101, 4), (101, 255)],
                            selected=255, expected_message=8)
            self.check_case(opcode, (), selected=255, expected_message=8)

    def test_missing_noun_does_not_select_an_unnamed_object(self):
        for opcode in (31, 32):
            self.check_case(opcode, (0, 254), names=[(255, 255), (101, 255)],
                            no_noun=True, selected=255,
                            expected_message=26 if opcode == 31 else 28)

    def test_adjective_matching_is_exact_unless_query_has_no_adjective(self):
        for opcode in (31, 32):
            primary = 0 if opcode == 31 else 254
            self.check_case(
                opcode, (primary, 1), names=[(100, 5), (101, 255)],
                adjective=True, selected=255, expected_message=8,
            )
            self.check_case(
                opcode, (primary, 1), names=[(100, 255), (101, 255)],
                adjective=True, selected=255, expected_message=8,
            )
            self.check_case(
                opcode, (primary, 1), names=[(100, 255), (100, 4)],
                adjective=True, selected=1,
                expected_message=26 if opcode == 31 else 28,
            )
            self.check_case(
                opcode, (primary, primary), names=[(100, 5), (100, 4)],
                selected=0, expected_message=36 if opcode == 31 else 39, success=True,
            )

    def test_delegates_carry_limits_and_worn_drop_failure(self):
        self.check_case(31, (0,), selected=0, expected_message=27, setup=(51, 37, 0))
        self.check_case(31, (0,), selected=0, expected_message=43, setup=(51, 52, 0))
        self.check_case(32, (253,), selected=0, expected_message=24)

    def test_final_anywhere_match_handles_last_object_and_word_sized_name_offset(self):
        for opcode in (31, 32):
            positions = (252,) * 255
            names = [(101, 255)] * 254 + [(100, 4)]
            self.check_case(opcode, positions, names=names, selected=254,
                            expected_message=26 if opcode == 31 else 28)

    def test_fallback_messages_are_literal_not_object_description_substitutions(self):
        for opcode in (31, 32):
            index = 26 if opcode == 31 else 28
            data = messages(auto_fixture(
                opcode, (1, 252), names=[(100, 4), (101, 255)], version=2,
            ), {index: b"Unavailable _", 8: b"Not an object _"})
            output, *_ = run_interpreter(data, keys=b"ACT ORB\r")
            self.assertIn(b"Unavailable _", output)
            self.assertIn(b"Unavailable _", run_original(data, lines=(b"ACT ORB",)).output)
            data = messages(auto_fixture(
                opcode, (1, 252), names=[(101, 4), (101, 255)], version=2,
            ), {8: b"Not an object _"})
            output, *_ = run_interpreter(data, keys=b"ACT ORB\r")
            self.assertIn(b"Not an object _", output)

    def test_failures_discard_queued_clauses_but_success_retains_them(self):
        for opcode in (31, 32):
            for outcome in ("remote", "not_object", "no_noun", "success"):
                available = outcome == "success"
                position = (0 if opcode == 31 else 254) if available else 1
                names = [(101, 4)] if outcome == "not_object" else [(100, 4)]
                if outcome == "no_noun":
                    names = [(255, 255)]
                data = object_ddb([
                    [entry(51, 37, 10, 51, 52, 255, 51, 1, int(position == 254),
                           75, 1, 75, 2, 22)],
                    [entry(73, 0, 22), entry(opcode, 22)],
                    [entry(73, 0, 22), entry(51, 90, 1, 22, verb=71),
                     entry(51, 91, 1, 22, verb=70)],
                ], (position,), names=names, attributes=(1,), version=2)
                data = with_vocabulary(data, [
                    (b"ACT", 70, 0), (b"STOP", 71, 0), (b"ORB", 100, 2), (b"THEN", 2, 5),
                ])
                data = messages(data, {2: b"", 3: b"", 4: b"", 5: b""})
                first = b"ACT THEN STOP" if outcome == "no_noun" else b"ACT ORB THEN STOP"
                lines = (first,) if available else (first, b"ACT")
                _, _, _, _, flags = run_interpreter(
                    data, keys=b"\r".join(lines)+b"\r", capture_flags=True,
                )
                self.assertEqual(flags[90:92], bytes((available, not available)))
                original = run_original(data, lines=lines)
                self.assertEqual(original.flags[90:92], flags[90:92])
                self.assertEqual(original.lines_read, len(lines))

    def test_remote_failures_continue_the_owning_v2_doall(self):
        for opcode in (31, 32):
            data = object_ddb([
                [entry(51, 37, 10, 51, 52, 255, 73, 0, 22),
                 entry(75, 1, 49, 94, 1, 22)],
                [entry(85, 1, 49, 95, 1, opcode, 49, 96, 1, 22)],
            ], (1, 1), names=[(100, 4), (101, 5)], attributes=(1, 1), version=2)
            data = with_vocabulary(data, [
                (b"ACT", 70, 0), (b"ORB", 100, 2), (b"OTHER", 101, 2),
            ])
            data = messages(data, {index: f"S{index:02}".encode() for index in range(53)})
            original = run_original(data, lines=(b"ACT ORB",))
            for profile in ("english", "spanish"):
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"ACT ORB\r", capture_flags=True, capture_objects=True,
                    language_profile=profile,
                )
                self.assertEqual(flags[94:97], bytes((1, 2, 0)))
                self.assertEqual(flags[94:97], original.flags[94:97])
                self.assertEqual(flags[51:60], original.flags[51:60])
                self.assertEqual(objects[:2], original.objects)
                self.assertEqual(re.findall(rb"S(?:26|28)", output),
                                 re.findall(rb"S(?:26|28)", original.output))

    def test_explicit_drop_all_positions_match_the_original_as_well(self):
        # AUTOD delegates its primary matches to DROP. Also establish DROP's
        # out-of-scope branch independently of AUTOD's new global fallback.
        for position, message in ((0, 49), (1, 28), (252, 28), (253, 24), (254, 39)):
            data = auto_fixture(32, (position, 2), version=2,
                                body=[41, 0, 51, 90, 77, 22])
            original = run_original(data, lines=(b"ACT ORB",))
            self.assertEqual(re.findall(rb"S\d\d", original.output),
                             [f"S{message:02}".encode()])
            for profile in ("english", "spanish"):
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"ACT ORB\r", capture_flags=True, capture_objects=True,
                    language_profile=profile,
                )
                self.assertEqual(re.findall(rb"S\d\d", output),
                                 re.findall(rb"S\d\d", original.output))
                self.assertEqual(flags[51:60], original.flags[51:60])
                self.assertEqual(flags[90:94], original.flags[90:94])
                self.assertEqual(flags[1], original.flags[1])
                self.assertEqual(objects[:2], original.objects)

    def test_auto_family_v2_success_paths_match_both_original_languages(self):
        cases = (
            (31, (0, 252, 252), (1, 1, 1), [36], (254, 252, 252), False),
            (32, (254, 252, 252), (1, 1, 1), [39], (0, 252, 252), False),
            (33, (254, 252, 252), (0x80, 1, 1), [37], (253, 252, 252), False),
            (34, (253, 252, 252), (0x80, 1, 1), [38], (254, 252, 252), False),
            (104, (254, 254, 252), (1, 0x40, 1), [44, 51], (1, 254, 252), True),
            (105, (1, 254, 252), (1, 0x40, 1), [36], (254, 254, 252), True),
        )
        for opcode, positions, attributes, expected_messages, final_positions, has_container in cases:
            body = ([opcode, 1, 51, 90, 77, 22] if has_container else None)
            data = auto_fixture(
                opcode, positions, names=[(100, 4), (101, 255), (102, 255)],
                version=2, attributes=attributes, body=body,
            )
            line = b"ACT ORB"
            with self.subTest(opcode=opcode):
                self.compare_with_v2(data, line)
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=line+b"\r", capture_flags=True, capture_objects=True,
                )
                self.assertEqual(re.findall(rb"S\d\d", output),
                                 [f"S{message:02}".encode() for message in expected_messages])
                self.assertEqual(objects[:3], bytes(final_positions))

    def test_auto_family_v2_unavailable_targets_match_both_original_languages(self):
        fallback = {31: [26], 32: [28], 33: [28], 34: [23], 104: [28], 105: [52, 51]}
        for opcode in (31, 32, 33, 34, 104, 105):
            with self.subTest(opcode=opcode, case="remote"):
                body = [56, 2, opcode, *([1] if opcode in (104, 105) else []),
                        51, 90, 77, 22]
                positions = (2, 0, 252) if opcode == 105 else (1, 2, 252)
                data = auto_fixture(
                    opcode, positions, names=[(100, 4), (101, 255), (102, 255)],
                    version=2, attributes=(1, 0x40, 1), body=body,
                )
                self.compare_with_v2(data, b"ACT ORB")
                original = run_original(data, lines=(b"ACT ORB",), profile="english")
                self.assertEqual(re.findall(rb"S\d\d", original.output),
                                 [f"S{message:02}".encode()
                                  for message in fallback[opcode]])
                self.assertEqual(original.flags[51], 0)

            for line, message_list, case in (
                (b"ACT ORB", [8], "unknown-object"),
                (b"ACT", fallback[opcode], "no-noun"),
            ):
                with self.subTest(opcode=opcode, case=case):
                    body = [56, 2, opcode, *([1] if opcode in (104, 105) else []),
                            51, 90, 77, 22]
                    data = auto_fixture(
                        opcode, (0, 1, 252),
                        names=[(101, 5), (101, 255), (102, 255)],
                        version=2, attributes=(1, 0x40, 1), body=body,
                    )
                    self.compare_with_v2(data, line)
                    output, _, _, _, flags, _ = run_interpreter(
                        data, keys=line+b"\r", capture_flags=True, capture_objects=True,
                    )
                    self.assertEqual(re.findall(rb"S\d\d", output),
                                     [f"S{message:02}".encode()
                                      for message in message_list])
                    self.assertEqual(flags[51], 255)

            with self.subTest(opcode=opcode, case="missing-noun-never-selects-unnamed"):
                positions = {
                    31: (0, 252, 252), 32: (254, 252, 252),
                    33: (254, 252, 252), 34: (253, 252, 252),
                    104: (254, 254, 252), 105: (1, 254, 252),
                }[opcode]
                body = [56, 2, opcode, *([1] if opcode in (104, 105) else []),
                        51, 90, 77, 22]
                data = auto_fixture(
                    opcode, positions, names=[(255, 255)] * 3,
                    version=2, attributes=(1, 0x40, 1), body=body,
                )
                self.compare_with_v2(data, b"ACT")
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"ACT\r", capture_flags=True, capture_objects=True,
                )
                self.assertEqual(re.findall(rb"S\d\d", output),
                                 [f"S{message:02}".encode()
                                  for message in fallback[opcode]])
                self.assertEqual(flags[51], 255)
                self.assertEqual(objects[:3], bytes(positions))
