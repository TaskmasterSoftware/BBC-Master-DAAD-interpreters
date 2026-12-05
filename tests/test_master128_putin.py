"""PUTIN is checked against the same-DDB original Spectrum V2 interpreters."""

import unittest

from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_object_action_input import custom_system_message
from tests.test_master128_original_object_failures import EVENTS, marked_messages
from tests.test_master128_process_loop import entry
from tests.spectrum_original import run_original


def putin_ddb(source_position, destination, *, room_count=1, version=2):
    object_count = 3
    positions = [source_position, 0, 0]
    data = bytearray(object_ddb(
        [[entry(37, 0, 51, 1, int(source_position == 254), 51, 52, 10,
                75, 1, 22)],
         [entry(90, 0, destination, 22)]],
        positions,
        version=version,
        attributes=(0, 0, 0x40),
        extra=((0, 0),) * object_count,
        names=[(100 + index, 255) for index in range(object_count)],
    ))
    data[4] = room_count
    return marked_messages(bytes(data))


class PutInTests(unittest.TestCase):
    def compare(self, data, profile):
        original = run_original(data, profile=profile)
        native = run_interpreter(
            data,
            language_profile=profile,
            capture_flags=True,
            capture_objects=True,
        )
        output, flags, objects = native[0], native[4], native[5]
        self.assertNotIn(b"BAD DDB", output)
        self.assertNotIn(b"UNSUPPORTED", output)
        self.assertEqual(EVENTS.findall(output), EVENTS.findall(original.output))
        self.assertEqual(flags[1], original.flags[1])
        self.assertEqual(flags[51:60], original.flags[51:60])
        self.assertEqual(objects[:3], original.objects)
        return original, native

    def test_putin_accepts_a_container_object_id_above_the_room_count(self):
        # DAAD positions can name object containers. Their IDs are bounded by
        # object count, not the number of rooms in the game.
        data = putin_ddb(254, 2, room_count=1)
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                original, native = self.compare(data, profile)
                self.assertEqual(EVENTS.findall(original.output), [b"[SM44]", b"[SM51]"])
                self.assertEqual(original.objects[0], 2)
                self.assertEqual(native[5][0], 2)
                self.assertEqual(native[4][1], 0)

    def test_putin_preserves_special_positions_and_skips_container_text(self):
        # V2 stores special position operands verbatim; 255 is not rewritten
        # to the current room. These codes have no container description.
        for destination in range(252, 256):
            data = putin_ddb(254, destination, room_count=1)
            for profile in ("english", "spanish"):
                with self.subTest(destination=destination, profile=profile):
                    original, native = self.compare(data, profile)
                    self.assertEqual(EVENTS.findall(original.output),
                                     [b"[SM44]", b"[SM51]"])
                    self.assertEqual(original.objects[0], destination)
                    self.assertEqual(native[5][0], destination)
                    self.assertEqual(native[4][1], 0)
                    self.assertNotIn(b"orb", original.output.lower())
                    self.assertNotIn(b"orb", native[0].lower())

    def test_putin_container_description_and_punctuation_match_v2(self):
        data = putin_ddb(254, 2, room_count=3)
        data = custom_system_message(data, 44, b"INSIDE ")
        data = custom_system_message(data, 51, b".")
        for profile, expected in (("english", b"INSIDE orb."),
                                  ("spanish", b"INSIDE An orb.")):
            with self.subTest(profile=profile):
                original, native = self.compare(data, profile)
                self.assertIn(expected, original.output)
                self.assertIn(expected, native[0])

    def test_putin_failure_messages_and_state_match_both_original_languages(self):
        for position, room_count, message in (
            (253, 1, 24),  # worn
            (0, 1, 49),    # already here
            (1, 2, 28),    # elsewhere
        ):
            data = putin_ddb(position, 2, room_count=room_count)
            for profile in ("english", "spanish"):
                with self.subTest(position=position, profile=profile):
                    original, _ = self.compare(data, profile)
                    self.assertEqual(EVENTS.findall(original.output),
                                     [f"[SM{message}]".encode()])
                    self.assertEqual(original.objects[0], position)

    def test_native_v1_and_v3_keep_the_shared_putin_position_rules(self):
        for version in (1, 3):
            for destination in (2, 255):
                data = putin_ddb(254, destination, room_count=1, version=version)
                for profile in ("english", "spanish"):
                    with self.subTest(version=version, destination=destination,
                                      profile=profile):
                        native = run_interpreter(
                            data,
                            language_profile=profile,
                            capture_flags=True,
                            capture_objects=True,
                        )
                        self.assertNotIn(b"BAD DDB", native[0])
                        self.assertEqual(native[5][0], destination)
                        self.assertEqual(native[4][1], 0)


if __name__ == "__main__":
    unittest.main()
