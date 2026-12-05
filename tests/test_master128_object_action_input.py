"""Failed native object actions must discard queued parser clauses."""

import unittest

from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, with_vocabulary


def custom_system_message(data: bytes, index: int, text: bytes) -> bytes:
    """Replace one system message without relocating the existing DDB tables."""
    result = bytearray(data)
    table = int.from_bytes(result[18:20], "little") - 0x8400
    message = len(result)
    result.extend(bytes(char ^ 255 for char in text) + b"\xf5")
    result[table + index * 2 : table + index * 2 + 2] = (
        0x8400 + message
    ).to_bytes(2, "little")
    end = 30 if result[0] == 1 else 32
    result[end : end + 2] = (0x8400 + len(result)).to_bytes(2, "little")
    return bytes(result)


def action_input_ddb(
    *,
    nested: bool = False,
    action: tuple[int, ...] = (40, 0),
    message_index: int = 26,
) -> bytes:
    """A failed object action followed by queued and fresh clauses."""
    action_opcode, *action_arguments = action
    processes = [[entry(75, 1, 75, 1, 22)], [
        entry(73, 0),
        entry(75, 2, verb=70, noun=100) if nested else
        entry(action_opcode, *action_arguments, verb=70, noun=100),
        entry(51, 10, 1, verb=71, noun=101),
        entry(51, 11, 1, verb=72, noun=101),
        entry(22),
    ]]
    if nested:
        processes.append([entry(40, 0, verb=70, noun=100)])
    data = object_ddb(
        processes,
        (1, 0, 0),
        names=[(100, 255), (101, 255), (102, 255)],
    )
    data = with_vocabulary(data, [
        (b"GET", 70, 0), (b"ORB", 100, 2), (b"THEN", 2, 5),
        (b"DROP", 71, 0), (b"GEM", 101, 2), (b"LOOK", 72, 0),
    ])
    return custom_system_message(data, message_index, b"CUSTOM FAILURE.")


class Master128ObjectActionInputTests(unittest.TestCase):
    def run_game(self, data: bytes, keys: bytes):
        output, _, _, _, flags, objects = run_interpreter(
            data,
            keys=keys,
            capture_flags=True,
            capture_objects=True,
        )
        self.assertNotIn(b"BAD DDB", output)
        self.assertNotIn(b"UNSUPPORTED", output)
        return output, flags, objects

    def test_failed_get_discards_queued_clause_and_later_parse_reads_fresh_input(self):
        output, flags, objects = self.run_game(
            action_input_ddb(),
            b"GET ORB THEN DROP GEM\rLOOK GEM\r",
        )
        self.assertIn(b"CUSTOM FAILURE.", output)
        self.assertEqual(output.count(b"> "), 2)
        self.assertEqual(flags[10:12], b"\x00\x01")
        self.assertEqual(objects[0], 1)

    def test_failed_object_action_in_nested_process_discards_callers_queued_clause(self):
        output, flags, objects = self.run_game(
            action_input_ddb(nested=True),
            b"GET ORB THEN DROP GEM\rLOOK GEM\r",
        )
        self.assertIn(b"CUSTOM FAILURE.", output)
        self.assertEqual(output.count(b"> "), 2)
        self.assertEqual(flags[10:12], b"\x00\x01")
        self.assertEqual(objects[0], 1)

    def test_direct_action_failures_all_discard_the_queued_clause(self):
        for action, message_index in (
            ((40, 0), 26),   # GET: object is elsewhere
            ((41, 0), 28),   # DROP: object is elsewhere
            ((42, 0), 28),   # WEAR: object is not carried
            ((39, 0), 23),   # REMOVE: object is elsewhere
            ((90, 0, 2), 28),  # PUTIN: object is elsewhere
            ((91, 0, 2), 52),  # TAKEOUT: object is not in this container
        ):
            with self.subTest(action=action):
                output, flags, _ = self.run_game(
                    action_input_ddb(action=action, message_index=message_index),
                    b"GET ORB THEN DROP GEM\rLOOK GEM\r",
                )
                self.assertIn(b"CUSTOM FAILURE.", output)
                self.assertEqual(flags[10:12], b"\x00\x01")
                self.assertEqual(output.count(b"> "), 2)

    def test_unresolved_automatic_action_discards_the_queued_clause(self):
        output, flags, _ = self.run_game(
            action_input_ddb(action=(31,), message_index=26),
            b"GET ORB THEN DROP GEM\rLOOK GEM\r",
        )
        self.assertIn(b"CUSTOM FAILURE.", output)
        self.assertEqual(flags[10:12], b"\x00\x01")
        self.assertEqual(output.count(b"> "), 2)


if __name__ == "__main__":
    unittest.main()
