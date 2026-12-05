"""Same-byte END/QUIT comparisons with pinned English and Spanish V2 binaries."""

import unittest
from unittest.mock import patch

from tests.spectrum_original import run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb, with_vocabulary
from tests.test_master128_system_messages import messages


def modal_ddb(processes, *, positions=None, overrides=None):
    data = (process_ddb(processes, version=2) if positions is None else
            object_ddb(processes, positions, version=2))
    # SM33 is used by the original modal editor too. Leaving the table at
    # 32 entries was the cause of the exploratory stall in message printing.
    return messages(data, {
        **{i: b"" for i in range(34)},
        12: b"[QUIT]", 13: b"[END]", 30: b"Yes", 31: b"No",
        **(overrides or {}),
    })


class OriginalEndQuitTests(unittest.TestCase):
    native_profile = "english"

    def pair(self, data, replies, *, lines=(), native_replies=None):
        original = run_original(data, lines, confirmations=replies,
                                profile=self.native_profile)
        answers = replies if native_replies is None else native_replies
        # Fixtures put ordinary PARSE lines before confirmations, except where
        # a fresh line must be read after one (which supplies explicit keys).
        keys = b"".join(line + b"\r" for line in (*lines, *answers))
        output, _, _, _, flags, objects = run_interpreter(
            data, keys=keys, capture_flags=True, capture_objects=True,
            language_profile=self.native_profile,
        )
        for error in (b"BAD DDB", b"UNSUPPORTED", b"GAME ERROR"):
            self.assertNotIn(error, output)
        return original, (output, flags, objects[:data[3]])

    def test_quit_continues_or_skips_entry_without_implicitly_calling_end(self):
        for nested in (False, True):
            for reply, yes in ((b"Y", True), (b"yes", True), (b"y", True),
                               (b"N", False), (b"OTHER", False)):
                with self.subTest(nested=nested, reply=reply):
                    body = [entry(20, 51, 80, 1, 22),
                            entry(51, 81, 1, 22)]
                    processes = ([[entry(75, 1, 51, 82, 1, 22)], body]
                                 if nested else [body])
                    original, (output, flags, _) = self.pair(
                        modal_ddb(processes), (reply,),
                    )
                    expected = bytes((yes, not yes, nested))
                    self.assertEqual(original.flags[80:83], expected)
                    self.assertEqual(flags[80:83], expected)
                    for text in (output, original.output):
                        self.assertEqual(text.count(b"[QUIT]"), 1)
                        self.assertNotIn(b"[END]", text)
                    self.assertFalse(original.exited)
                    self.assertEqual(original.restarts, 0)
                    self.assertEqual(original.confirmation_keys_read, len(reply) + 1)

    def test_affirmative_quit_sets_isdone_like_original(self):
        for preset in ((), (51, 90, 1)):
            for reply in (b"Y", b"N"):
                with self.subTest(preset=preset, reply=reply):
                    data = modal_ddb([
                        [entry(75, 1, 22)],
                        [entry(*preset, 20, 114, 51, 80, 1, 22),
                         entry(115, 51, 81, 1, 22),
                         entry(114, 51, 82, 1, 22)],
                    ])
                    original, (_, flags, _) = self.pair(data, (reply,))
                    original_expected = (
                        b"\1\0\0" if reply == b"Y" else
                        b"\0\0\1" if preset else b"\0\1\0"
                    )
                    self.assertEqual(original.flags[80:83], original_expected)
                    self.assertEqual(flags[80:83], original_expected)

    def test_original_compares_first_character_without_skipping_spaces(self):
        for reply in (b" Y", b"  yes"):
            with self.subTest(reply=reply):
                data = modal_ddb([[entry(20, 51, 80, 1, 22),
                                   entry(51, 81, 1, 22)]])
                original, (_, flags, _) = self.pair(data, (reply,))
                self.assertEqual(original.flags[80:82], b"\0\1")
                self.assertEqual(flags[80:82], b"\0\1")

    def test_empty_quit_waits_for_nonempty_reply_without_reprompting(self):
        data = modal_ddb([[entry(20, 51, 80, 1, 22),
                           entry(51, 81, 1, 22)]])
        # Both consume the empty CR and the later Y in the same prompt.
        original, (_, flags, _) = self.pair(data, (b"", b"Y"))
        self.assertEqual(original.flags[80:82], b"\1\0")
        self.assertEqual(flags[80:82], b"\1\0")
        self.assertEqual(original.confirmation_keys_read, 3)
        self.assertEqual(original.output.count(b"[QUIT]"), 1)
        with self.assertRaisesRegex(AssertionError, "confirmation key"):
            run_original(data, confirmations=(b"",))

    def test_database_response_initials_control_both_condacts(self):
        # Still an English header/binary, with customized messages; this is
        # not evidence about the separately supplied Spanish interpreter.
        for reply, yes in ((b"S", True), (b"si", True), (b"Y", False)):
            data = modal_ddb([[entry(20, 51, 80, 1, 22),
                               entry(51, 81, 1, 22)]],
                             overrides={30: b"Si"})
            original, (_, flags, _) = self.pair(data, (reply,))
            self.assertEqual(original.flags[80:82], bytes((yes, not yes)))
            self.assertEqual(flags[80:82], original.flags[80:82])
        data = modal_ddb([[entry(21, 51, 80, 1, 22)]],
                         overrides={31: b"Detener"})
        original, (output, flags, _) = self.pair(data, (b"N", b"detener"))
        self.assertEqual(original.restarts, 1)
        self.assertTrue(original.exited)
        self.assertEqual(original.flags[80], 0)
        self.assertEqual(flags[80], 0)
        self.assertEqual(output.count(b"[END]"), 2)
        self.assertEqual(original.output.count(b"[END]"), 2)

    def test_original_does_not_uppercase_database_response_initial(self):
        data = modal_ddb([[entry(20, 51, 80, 1, 22),
                           entry(51, 81, 1, 22)]], overrides={30: b"si"})
        original, (_, flags, _) = self.pair(data, (b"si",))
        self.assertEqual(original.flags[80:82], b"\0\1")
        self.assertEqual(flags[80:82], b"\0\1")
        # A lowercase negative initial is similarly unreachable by the
        # uppercasing editor: original restarts twice and then asks again.
        data = modal_ddb([[entry(21, 22)]], overrides={31: b"no"})
        with self.assertRaisesRegex(AssertionError, "confirmation key"):
            run_original(data, confirmations=(b"N", b"no"))

    def test_end_negative_abandons_following_condacts_and_nested_callers(self):
        for nested in (False, True):
            body = [entry(21, 51, 80, 1, 22), entry(51, 81, 1, 22)]
            processes = ([[entry(75, 1, 51, 82, 1, 22)], body]
                         if nested else [body])
            for reply in (b"N", b"no thanks", b"n"):
                with self.subTest(nested=nested, reply=reply):
                    original, (_, flags, _) = self.pair(
                        modal_ddb(processes), (reply,),
                    )
                    self.assertTrue(original.exited)
                    self.assertEqual(original.restarts, 0)
                    self.assertEqual(original.flags[80:83], bytes(3))
                    self.assertEqual(flags[80:83], bytes(3))

    def test_end_replay_reenters_process_zero_but_does_not_restore_game_state(self):
        data = modal_ddb([
            [entry(73, 0, 22),
             entry(49, 90, 1, 51, 91, 77, 43, 0, 37, 2,
                   75, 1, 51, 80, 1, 22, verb=7),
             entry(22)],
            [entry(21, 51, 81, 1, 22)],
        ], positions=(0, 254, 253))
        data = with_vocabulary(data, [(b"GO", 7, 0), (b"THEN", 2, 5)])
        for reply in (b"Y", b"OTHER"):
            with self.subTest(reply=reply):
                original = run_original(
                    data, (b"GO THEN GO", b"NOPE"), confirmations=(reply,),
                    profile=self.native_profile,
                )
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"GO THEN GO\r" + reply + b"\rNOPE\r",
                    capture_flags=True, capture_objects=True,
                    language_profile=self.native_profile,
                )
                self.assertEqual(original.restarts, 1)
                self.assertFalse(original.exited)
                self.assertEqual(original.lines_read, 2)
                self.assertEqual(original.flags[80:82], b"\0\0")
                self.assertEqual(flags[80:82], b"\0\0")
                self.assertEqual(original.flags[90:92], bytes((1, 77)))
                self.assertEqual(flags[90:92], original.flags[90:92])
                self.assertEqual(original.flags[38], 0)
                self.assertEqual(flags[38], 0)
                self.assertEqual(original.objects, bytes((252, 254, 253)))
                self.assertEqual(objects[:3], original.objects)
                self.assertEqual(original.output.count(b"[END]"), 1)
                self.assertEqual(output.count(b"[END]"), 1)
                self.assertNotIn(b"BAD DDB", output)

    def test_empty_end_waits_for_nonempty_reply_without_restarting(self):
        data = modal_ddb([[entry(21, 51, 80, 1, 22)]])
        original, (output, flags, _) = self.pair(data, (b"", b"N"))
        self.assertTrue(original.exited)
        self.assertEqual(original.restarts, 0)
        self.assertEqual(original.confirmation_keys_read, 3)
        self.assertEqual(original.output.count(b"[END]"), 1)
        self.assertEqual(output.count(b"[END]"), 1)
        self.assertEqual(flags[80], 0)

    def test_quit_discards_queued_clauses_and_returns_to_nested_caller(self):
        data = modal_ddb([
            [entry(75, 1, 75, 2, 22)],
            [entry(73, 0, 22), entry(75, 3, 22)],
            [entry(73, 0, 22), entry(51, 80, 1, 22, verb=8),
             entry(51, 81, 1, 22, verb=7)],
            [entry(20, 51, 82, 1, 22), entry(51, 83, 1, 22)],
        ])
        data = with_vocabulary(data, [
            (b"GO", 7, 0), (b"STOP", 8, 0), (b"THEN", 2, 5),
        ])
        for reply in (b"Y", b"N"):
            with self.subTest(reply=reply):
                original = run_original(
                    data, (b"GO THEN GO", b"STOP"), confirmations=(reply,),
                )
                _, _, _, _, flags = run_interpreter(
                    data, keys=b"GO THEN GO\r" + reply + b"\rSTOP\r",
                    capture_flags=True, language_profile="english",
                )
                expected = bytes((1, 0, reply == b"Y", reply == b"N"))
                self.assertEqual(original.flags[80:84], expected)
                self.assertEqual(flags[80:84], expected)
                self.assertEqual(original.lines_read, 2)

    def test_end_exit_discards_queue_but_keeps_state_at_exit(self):
        data = modal_ddb([
            [entry(73, 0, 22),
             entry(51, 90, 77, 43, 0, 75, 1, 51, 80, 1, 22, verb=7),
             entry(51, 81, 1, 22)],
            [entry(75, 2, 51, 82, 1, 22)],
            [entry(21, 51, 83, 1, 22)],
        ], positions=(0,))
        data = with_vocabulary(data, [(b"GO", 7, 0), (b"THEN", 2, 5)])
        original, (_, flags, objects) = self.pair(
            data, (b"N",), lines=(b"GO THEN GO",),
        )
        self.assertTrue(original.exited)
        self.assertEqual(original.lines_read, 1)
        self.assertEqual(original.flags[80:84], bytes(4))
        self.assertEqual(flags[80:84], bytes(4))
        self.assertEqual(original.flags[90], 77)
        self.assertEqual(flags[90], 77)
        self.assertEqual(original.objects, b"\xfc")
        self.assertEqual(objects, b"\xfc")

    def test_quit_keeps_nested_doall_running_after_both_replies(self):
        for reply in (b"Y", b"N"):
            with self.subTest(reply=reply):
                data = modal_ddb([
                    [entry(85, 0, 75, 1, 22), entry(22)],
                    [entry(20, 49, 80, 1, 22), entry(49, 81, 1, 22)],
                ], positions=(0, 0))
                original, (_, flags, objects) = self.pair(data, (reply, reply))
                expected = bytes((2, 0) if reply == b"Y" else (0, 2))
                self.assertEqual(original.flags[80:82], expected)
                self.assertEqual(flags[80:82], expected)
                self.assertEqual(original.objects, b"\0\0")
                self.assertEqual(objects, b"\0\0")
                self.assertEqual(original.output.count(b"[QUIT]"), 2)

    def test_repeated_original_replay_unwinds_the_stack(self):
        data = modal_ddb([[entry(21, 51, 80, 1, 22)]])
        original, (output, flags, _) = self.pair(data, (b"Y",) * 12 + (b"N",))
        self.assertEqual(original.restarts, 12)
        self.assertTrue(original.exited)
        self.assertEqual(original.output.count(b"[END]"), 13)
        self.assertEqual(output.count(b"[END]"), 13)
        self.assertEqual(original.flags[80], flags[80])

    def test_modal_comparison_refuses_other_images_versions_and_compression(self):
        data = modal_ddb([[entry(20, 22)]])
        with patch("tests.spectrum_original.ORIGINAL") as image:
            image.read_bytes.return_value = b"not the mapped interpreter"
            with self.assertRaisesRegex(ValueError, "unrecognized original"):
                run_original(data, confirmations=(b"Y",))
        for field, value in ((0, 1), (0, 3), (1, 0), (8, 1)):
            changed = bytearray(data)
            changed[field] = value
            with self.subTest(field=field, value=value):
                with self.assertRaisesRegex(ValueError, "uncompressed English V2"):
                    run_original(bytes(changed), confirmations=(b"Y",))
        for frame in (b"N\r", b"Y" * 121):
            with self.assertRaisesRegex(ValueError, "confirmation must be one frame"):
                run_original(data, confirmations=(frame,))


class SpanishNativeEndQuitTests(OriginalEndQuitTests):
    """Use the independently mapped Spanish original and Spanish native build."""
    native_profile = "spanish"


if __name__ == "__main__":
    unittest.main()
