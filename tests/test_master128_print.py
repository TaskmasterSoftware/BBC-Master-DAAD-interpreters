"""PRINT outputs one unsigned flag without padding, mutation or newline."""

import unittest

from tests.spectrum_original import original_listing, run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import (
    entry, process_ddb, process_ddb_with_locations,
)


def print_fixture(values, flag=100, *, indirect=False, version=3, locations=()):
    stream = [51, 70, flag]
    # Poison an adjacent ordinary flag so accidental DPRINT reads are visible.
    guard = flag + 1 if flag < 255 else 254
    # Flag 38 is HERE, so it must not be poisoned while testing Flag 37.
    if flag == 37:
        guard = 36
    stream.extend((51, guard, 255))
    for value in values:
        stream.extend((51, flag, value, 77, 0,
                       53 | (128 if indirect else 0), 70 if indirect else flag, 77, 1))
    stream.append(22)
    if locations:
        data = process_ddb_with_locations(
            [[entry(*stream)]], locations, version=version,
        )
    else:
        data = process_ddb([[entry(*stream)]], version=version)
    return with_brackets(data, version)


def with_brackets(data, version):
    data = bytearray(data)
    pointers = []
    for text in (b"[", b"]"):
        pointers.append((0x8400 + len(data)).to_bytes(2, "little"))
        data.extend(bytes(c ^ 255 for c in text) + b"\xf5")
    data[16:18] = (0x8400 + len(data)).to_bytes(2, "little")
    data.extend(b"".join(pointers))
    data[5] = 2
    end = 30 if version == 1 else 32
    data[end:end + 2] = (0x8400 + len(data)).to_bytes(2, "little")
    return bytes(data)


class PrintTests(unittest.TestCase):
    def test_every_byte_value_direct_and_indirect_in_both_profiles_and_all_versions(self):
        values = tuple(range(256))
        expected = b"".join(f"[{value}]".encode() for value in values)
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for indirect in (False, True):
                    with self.subTest(version=version, profile=profile, indirect=indirect):
                        data = print_fixture(values, version=version, indirect=indirect)
                        output, _, _, _, flags = run_interpreter(
                            data, keys=b"", capture_flags=True,
                            language_profile=profile, decimal_flag=True,
                        )
                        self.assertTrue(output.endswith(expected), output[-100:])
                        self.assertEqual(flags[100:102], bytes((255, 255)))
                        self.assertEqual(flags[70], 100)
                        if version == 2 and profile == "english":
                            original = run_original(data)
                            self.assertEqual(original.output, expected)
                            self.assertEqual(original.flags[100:102], flags[100:102])

    def test_all_flag_indices_including_255_are_valid_and_unchanged(self):
        for profile in ("english", "spanish"):
            for flag in range(256):
                with self.subTest(profile=profile, flag=flag):
                    # LET may write arbitrary bytes to ordinary flags, but
                    # HERE must remain a valid room. Give it one real room and
                    # print its valid value rather than manufacturing an
                    # invalid location as this fixture did before.
                    value = 0 if flag == 38 else 173
                    data = print_fixture(
                        (value,), flag, locations=(b"Room 0",),
                    )
                    output, _, _, _, flags = run_interpreter(
                        data, keys=b"",
                        language_profile=profile, capture_flags=True,
                    )
                    expected = f"[{value}]".encode()
                    self.assertTrue(output.endswith(expected), output[-50:])
                    self.assertEqual(flags[flag], value)
                    if flag in (37, 38):
                        original_data = print_fixture(
                            (value,), flag, version=2,
                            locations=(b"Room 0",),
                        )
                        original = original_listing(
                            original_data, profile=profile,
                        )
                        self.assertTrue(original.output.endswith(expected))
                        self.assertEqual(original.flags[flag], value)

    def test_indirect_last_flag_and_self_referencing_operand(self):
        for flag, value in ((0, 255), (254, 0), (255, 173), (70, 70)):
            for version in (1, 2, 3):
                data = print_fixture((value,), flag, indirect=True, version=version)
                output, _, _, _, flags = run_interpreter(
                    data, keys=b"", capture_flags=True,
                )
                self.assertTrue(output.endswith(f"[{value}]".encode()), output[-50:])
                self.assertEqual(flags[flag], value)
                if version == 2:
                    self.assertEqual(run_original(data).output, f"[{value}]".encode())

    def test_print_sets_isdone_and_continues_within_a_process(self):
        data = process_ddb([
            [entry(51, 100, 7, 75, 1, 114, 51, 20, 123, 22)],
            [entry(53, 100, 114, 51, 21, 99)],
        ])
        _, _, _, _, flags = run_interpreter(data, keys=b"", capture_flags=True)
        self.assertEqual(flags[20:22], bytes((123, 99)))

    def test_print_does_not_cancel_or_restart_doall(self):
        for profile in ("english", "spanish"):
            data = object_ddb(
                [[entry(51, 100, 7, 85, 0, 53, 100, 49, 10, 1, 22)]],
                (0, 0, 1), names=[(100, 255), (101, 255), (102, 255)],
                version=2,
            )
            output, _, _, _, flags, objects = run_interpreter(
                data, keys=b"", language_profile=profile,
                capture_flags=True, capture_objects=True,
            )
            self.assertTrue(output.endswith(b"77"), output[-50:])
            self.assertEqual(flags[10], 2)
            self.assertEqual(objects[:3], bytes((0, 0, 1)))
            original = run_original(data)
            self.assertEqual(original.output, b"77")
            self.assertEqual(original.flags[10], flags[10])

    def test_print_after_dprint_does_not_reuse_its_high_byte(self):
        data = process_ddb([[
            entry(51, 100, 255, 51, 101, 255, 77, 0, 27, 100, 77, 1,
                  51, 100, 0, 77, 0, 53, 100, 77, 1,
                  51, 100, 9, 77, 0, 53, 100, 77, 1, 22),
        ]])
        output, *_ = run_interpreter(with_brackets(data, 3), keys=b"")
        self.assertTrue(output.endswith(b"[65535][0][9]"), output[-80:])
