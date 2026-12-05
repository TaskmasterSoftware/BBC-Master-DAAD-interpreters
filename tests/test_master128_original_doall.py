"""Isolate DOALL state before any object action can replace the snapshot.

Both CPUs receive identical English V2 DDB bytes. The original runner checks
the supplied interpreter's SHA-256 before executing its actual Z80 code.
V1/V3 are deliberately not inferred from this binary.
"""

import unittest

from tests.spectrum_original import run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry


STATE = (50, 51, 54, 55, 56, 57, 58, 59, 34, 35)


def snapshot(destination):
    return tuple(value for offset, flag in enumerate(STATE)
                 for value in (125, flag, destination + offset))


def probe_ddb(*, operand=(85, 7), prefix=(), change=(), nested=False,
              positions=(252, 7, 7), action=(), exclude=False,
              attributes=(3, 0xC5, 0x46)):
    """Objects differ from their search location and have distinct metadata."""
    setup = (*prefix, 56, 0, 51, 34, 100, 51, 35, 255,
             51, 44, 101 if exclude else 255,
             51, 45, 4 if exclude else 255)
    body = [
        entry(*operand),
        entry(*snapshot(100), *change, *action, 22, noun=101),
        entry(*snapshot(120), *action, 22, noun=102),
    ]
    if nested:
        # The loop's owner calls a child before snapshots and after them; an
        # unrelated SETCO in the child must not change the private loop cursor.
        body = [
            entry(*operand, 75, 2, 49, 10, 1, 22),
        ]
        child = [
            entry(*snapshot(100), *change, *action, 56, 0, 22, noun=101),
            entry(*snapshot(120), *action, 56, 0, 103, noun=102),
        ]
        processes = [[entry(*setup, 75, 1, *snapshot(140), 22)], body, child]
    else:
        processes = [[entry(*setup, 75, 1, *snapshot(140), 22)], body]
    data = bytearray(object_ddb(
        processes, positions, version=2, attributes=attributes,
        extra=((1, 2), (0x12, 0xA5), (0x34, 0x56)),
        names=[(100, 255), (101, 4), (102, 6)],
    ))
    data[4] = 9  # GOTO 7/8 are valid; no location text is requested.
    return bytes(data)


class OriginalDoallTests(unittest.TestCase):
    def compare(self, data):
        original = run_original(data)
        output, _, _, _, flags, objects = run_interpreter(
            data, keys=b"", capture_flags=True, capture_objects=True,
            language_profile="english",
        )
        for error in (b"BAD DDB", b"UNSUPPORTED", b"GAME ERROR"):
            self.assertNotIn(error, output)
        for start, end in ((10, 11), (20, 22), (34, 36), (50, 52), (54, 60),
                           (100, 110), (120, 130), (140, 150)):
            self.assertEqual(flags[start:end], original.flags[start:end],
                             f"flags {start}..{end - 1}")
        self.assertEqual(objects[:data[3]], original.objects)
        return original

    def test_literal_here_and_indirect_select_each_object_before_any_action(self):
        for prefix, operand in (
            ((), (85, 7)), ((37, 7), (85, 255)),
            ((51, 20, 7), (85 | 128, 20)),
            ((51, 50, 7), (85 | 128, 50)),
            ((37, 7, 51, 20, 255), (85 | 128, 20)),
        ):
            with self.subTest(operand=operand, prefix=prefix):
                result = self.compare(probe_ddb(prefix=prefix, operand=operand))
                self.assertEqual(result.flags[100:110],
                                 bytes((7, 1, 7, 5, 128, 128, 0xA5, 0x12, 101, 4)))
                self.assertEqual(result.flags[120:130],
                                 bytes((7, 2, 7, 6, 128, 0, 0x56, 0x34, 102, 6)))
                self.assertEqual(result.flags[140:150], result.flags[120:130])

    def test_here_and_indirection_are_resolved_once(self):
        for prefix, operand, change in (
            ((37, 7), (85, 255), (37, 8)),
            ((51, 20, 7), (85 | 128, 20), (51, 20, 8)),
        ):
            with self.subTest(operand=operand):
                # Room 8 must not become the search location after iteration 1.
                result = self.compare(probe_ddb(
                    prefix=prefix, operand=operand, change=change,
                    positions=(252, 7, 8),
                ))
                self.assertEqual(result.flags[100], 7)
                self.assertEqual(result.flags[120:130], bytes(10))
                self.assertEqual(result.flags[140:150], result.flags[100:110])

    def test_writing_flag_50_changes_the_next_search_location(self):
        result = self.compare(probe_ddb(
            change=(51, 50, 8), positions=(252, 7, 8),
        ))
        self.assertEqual(result.flags[100:102], bytes((7, 1)))
        self.assertEqual(result.flags[120:123], bytes((8, 2, 8)))

    def test_child_calls_and_reselection_do_not_advance_or_reset_the_loop(self):
        for prefix, operand in (
            ((), (85, 7)), ((37, 7), (85, 255)),
            ((51, 20, 7), (85 | 128, 20)),
        ):
            with self.subTest(operand=operand):
                result = self.compare(probe_ddb(
                    prefix=prefix, operand=operand, nested=True,
                ))
                self.assertEqual(result.flags[10], 2)
                self.assertEqual(result.flags[100:102], bytes((7, 1)))
                self.assertEqual(result.flags[120:122], bytes((7, 2)))
                self.assertEqual(result.flags[140:143], bytes((7, 0, 252)))

    def test_indirect_actions_through_location_and_referred_object_are_distinct(self):
        for opcode, destination in ((43, 252), (40, 254)):
            for flag in (50, 51):
                with self.subTest(opcode=opcode, flag=flag):
                    # Location 2 is a valid object number, but is not the first
                    # iterated object. @50 must act on object 2. Use non-container
                    # attributes to isolate references from recursive weights.
                    result = self.compare(probe_ddb(
                        prefix=(37, 2, 93, 10, 100),
                        operand=(85, 2), positions=(252, 2, 2),
                        action=(opcode | 128, flag),
                        attributes=(3, 0x85, 0x86),
                    ))
                    self.assertEqual(result.objects, bytes((
                        252, 2 if flag == 50 else destination, destination,
                    )))
                    self.assertEqual(result.flags[100:102], bytes((2, 1)))
                    self.assertEqual(result.flags[50], 2)
                    self.assertEqual(result.flags[120:130] != bytes(10), flag == 51)

    def test_excluded_objects_do_not_replace_the_referred_object(self):
        result = self.compare(probe_ddb(exclude=True))
        self.assertEqual(result.flags[100:110], bytes(10))
        self.assertEqual(result.flags[120:122], bytes((7, 2)))

    def test_initial_empty_search_keeps_seeded_reference_and_search_location(self):
        result = self.compare(probe_ddb(positions=(252, 8, 8)))
        self.assertEqual(result.flags[100:110], bytes(10))
        self.assertEqual(result.flags[120:130], bytes(10))
        self.assertEqual(result.flags[140:148], bytes((7, 0, 252, 3, 0, 0, 2, 1)))

    def test_empty_and_exhausted_searches_return_the_original_completion_status(self):
        for positions in ((), (8, 8), (7, 7)):
            for ending in ((22,), (103,), ()):
                with self.subTest(positions=positions, ending=ending):
                    result = self.compare(object_ddb(
                        [[entry(51, 34, 100, 51, 35, 255,
                                75, 1, 114, 51, 20, 1, 22),
                          entry(115, 51, 21, 1, 22)],
                         [entry(85, 7, *ending)]],
                        positions, version=2, attributes=(0,) * len(positions),
                        extra=((0, 0),) * len(positions),
                    ))
                    done = positions == (7, 7) and ending != (103,)
                    self.assertEqual(result.flags[20:22],
                                     bytes((1, 0) if done else (0, 1)))
                    self.assertEqual(result.flags[50], 7)

    def test_successful_selection_is_already_done_before_any_body_action(self):
        for condition, expected in ((114, 1), (115, 0)):
            with self.subTest(condition=condition):
                result = self.compare(object_ddb(
                    [[entry(75, 1, 22)],
                     [entry(85, 7, condition, 51, 10, 1, 22)]],
                    (7,), version=2, attributes=(0,), extra=((0, 0),),
                ))
                self.assertEqual(result.flags[10], expected)


if __name__ == "__main__":
    unittest.main()
