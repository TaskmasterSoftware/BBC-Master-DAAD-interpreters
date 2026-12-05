"""Database-driven END/QUIT prompts in the assembled machine-code runtime."""
import unittest

from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import ROOT, run_interpreter
from tests.test_master128_process_loop import entry, process_ddb, with_vocabulary
from tests.test_master128_system_messages import messages
from tests.test_master128_text_colours import graphics_bundle
from tools.bdg import Entry


PROMPTS = {12: b"CONFIRM?", 13: b"AGAIN?", 30: b"Yes", 31: b"No"}


def dialogue(data, overrides=None):
    return messages(data, {**PROMPTS, **(overrides or {})})


class EndQuitTests(unittest.TestCase):
    def test_quit_is_a_condition_using_the_database_yes_initial(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for response, yes in (
                    (b"Y", True), (b"yes", True), (b"  Yes please", True),
                    (b"N", False), (b"OTHER", False), (b"", False),
                ):
                    with self.subTest(version=version, profile=profile, response=response):
                        # Spectrum V2/V3 set ISDONE and compare the first byte.
                        match = yes and not (version != 1 and response.startswith(b" "))
                        status = 115 if version == 1 else 114
                        data = dialogue(process_ddb([
                            [entry(75, 1, 22)],
                            [entry(20, status, 51, 80, 1, 22),
                             entry(115, 51, 81, 1, 22)],
                        ], version=version))
                        output, _, _, _, flags = run_interpreter(
                            data, keys=response+b"\r"+(b"N\r" if version == 2 and not response else b""), capture_flags=True,
                            language_profile=profile, decimal_flag=True,
                        )
                        self.assertEqual(flags[80:82], bytes((match, not match)))
                        self.assertIn(b"CONFIRM?\n\r> ", output)
                        self.assertNotIn(b"AGAIN?", output)  # QUIT does not call END itself.
                        self.assertNotIn(b"BAD DDB", output)
                        self.assertNotIn(b"UNSUPPORTED", output)

    def test_quit_keeps_already_set_isdone(self):
        data = dialogue(process_ddb([[
            entry(51, 90, 1, 20, 114, 51, 80, 1, 22),
            entry(114, 51, 81, 1, 22),
        ]]))
        for response, expected in ((b"Y\r", (1, 0)), (b"N\r", (0, 1))):
            _, _, _, _, flags = run_interpreter(data, keys=response, capture_flags=True)
            self.assertEqual(flags[80:82], bytes(expected))

    def test_custom_yes_initial_not_english_y_controls_quit(self):
        for response, yes in ((b"si", True), (b"S", True), (b"YES", False)):
            data = dialogue(process_ddb([[
                entry(20, 51, 80, 1, 22), entry(51, 81, 1, 22),
            ]]), {12: b"Continuar?", 30: b"Si"})
            output, _, _, _, flags = run_interpreter(
                data, keys=response+b"\r", language_profile="spanish", capture_flags=True,
            )
            self.assertEqual(flags[80:82], bytes((yes, not yes)))
            self.assertIn(b"Continuar?\n\r> ", output)
            self.assertNotIn(b"Are you sure", output)

    def test_end_negative_returns_to_basic_and_cancels_nested_processing(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                data = dialogue(process_ddb([
                    [entry(75, 1, 51, 80, 1, 22)],
                    [entry(21, 51, 81, 1, 22)],
                ], version=version))
                output, _, _, _, flags = run_interpreter(
                    data, keys=b"no thanks\r", language_profile=profile,
                    capture_flags=True, decimal_flag=True,
                )
                self.assertEqual(flags[80:82], b"\0\0")
                self.assertIn(b"AGAIN?\n\r> NO THANKS\n\r", output)
                self.assertNotIn(b"UNSUPPORTED", output)

    def test_end_restart_is_fresh_including_flags_objects_video_and_root_sentence(self):
        for version in (1,):  # Spectrum V2/V3 retain state, unlike cold EXIT.
            for profile in ("english", "spanish"):
                for answer in (b"Y", b"OTHER", b""):
                    with self.subTest(version=version, profile=profile, answer=answer):
                        data = dialogue(object_ddb([
                            [entry(51, 91, 77, verb=7),
                             entry(73, 0, 22),
                             entry(51, 90, 99, 93, 0, 0, 43, 0, 66, 2, 65, 3,
                                   75, 1, 51, 80, 1, 22, verb=7),
                             entry(22)],
                            [entry(21, 51, 81, 1, 22)],
                        ], (254, 253, 0), version=version))
                        output, _, _, _, flags, objects, video = run_interpreter(
                            data, keys=b"GO\r"+answer+b"\rNOPE\r",
                            language_profile=profile, capture_flags=True,
                            capture_objects=True, capture_video=True,
                        )
                        self.assertEqual(flags[80:82], b"\0\0")
                        self.assertEqual(flags[90:92], b"\0\0")
                        self.assertEqual((flags[37], flags[52], flags[1]), (4, 10, 1))
                        self.assertEqual(objects[:3], bytes((254, 253, 0)))
                        self.assertEqual((video.text_ink, video.text_paper), (1, 0))
                        self.assertEqual(video.palette, (0, 7, 3, 4))
                        self.assertEqual(output.count(bytes((22, 129))), 2)
                        self.assertNotIn(b"BAD DDB", output)

    def test_repeated_end_restarts_do_not_accumulate_native_stack_frames(self):
        data = dialogue(process_ddb([[entry(21, 51, 80, 1, 22)]]))
        output, _, _, _, flags = run_interpreter(
            data, keys=b"Y\r"*130+b"N\r", capture_flags=True, decimal_flag=True,
        )
        self.assertEqual(output.count(b"AGAIN?"), 131)
        self.assertEqual(flags[80], 0)

    def test_play_again_keeps_bdg_and_font_maps_available(self):
        data = dialogue(process_ddb([[
            entry(73, 0, 22),
            entry(84, 5, 28, 0, 21, verb=7),
            entry(22),
        ]]))
        graphics = graphics_bundle(Entry(5, 0, b"\0", palette=(0, 1, 2, 7)))
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                output, _, _, _, video = run_interpreter(
                    data, graphics=graphics, language_profile=profile,
                    keys=b"GO\rY\rGO\rN\r", capture_video=True,
                )
                self.assertEqual([palette for palette, _ in video.palette_frames],
                                 [(0, 7, 3, 4), (0, 1, 2, 7),
                                  (0, 1, 2, 7)])  # V3 warm replay retains video state.
                self.assertNotIn(b"BAD", output)
                self.assertNotIn(b"UNSUPPORTED", output)

    def test_end_uses_custom_negative_initial(self):
        data = dialogue(process_ddb([[entry(21, 51, 80, 1, 22)]]), {31: b"Detener"})
        output, _, _, _, flags = run_interpreter(
            data, keys=b"N\rdetener\r", capture_flags=True,
        )
        self.assertEqual(output.count(b"AGAIN?"), 2)  # N is not this game's negative.
        self.assertEqual(flags[80], 0)

    def test_modal_input_ignores_parse_timeout_and_preserves_control_flags(self):
        data = dialogue(process_ddb([[
            entry(51, 49, 0xA1, 51, 48, 1, 20, 51, 80, 1, 22),
            entry(51, 81, 1, 22),
        ]]))
        _, _, _, _, flags, clock_reads = run_interpreter(
            data, keys=b"N\r", key_poll_delays=(150, 0), clock_step=1,
            capture_flags=True, capture_clock_reads=True,
        )
        self.assertEqual(flags[80:82], b"\0\1")
        self.assertEqual((flags[48], flags[49], clock_reads), (1, 0xA1, 0))

    def test_quit_discards_previously_queued_clauses_for_yes_and_no(self):
        data = dialogue(with_vocabulary(process_ddb([
            [entry(75, 1, 75, 2, 22)],
            [entry(73, 0, 22), entry(20, 22)],
            [entry(73, 0, 22), entry(51, 80, 1, 22, verb=8),
             entry(51, 81, 1, 22, verb=7)],
        ]), [(b"GO", 7, 0), (b"STOP", 8, 0), (b"THEN", 2, 5)]))
        for answer in (b"Y", b"N"):
            output, _, _, _, flags = run_interpreter(
                data, keys=b"GO THEN GO\r"+answer+b"\rSTOP\r", capture_flags=True,
            )
            self.assertEqual(flags[80:82], b"\1\0")
            self.assertEqual(output.count(b"> "), 3)

    def test_quit_keeps_active_doall_but_end_cancels_it(self):
        for answer, expected in ((b"Y", (2, 0)), (b"N", (0, 2))):
            data = dialogue(object_ddb([
                [entry(85, 0, 75, 1, 22), entry(22)],
                [entry(20, 49, 80, 1, 22), entry(49, 81, 1, 22)],
            ], (0, 0)))
            _, _, _, _, flags = run_interpreter(
                data, keys=(answer+b"\r")*2, capture_flags=True,
            )
            self.assertEqual(flags[80:82], bytes(expected))
        data = dialogue(object_ddb([
            [entry(73, 0, 22), entry(85, 0, 75, 1, 49, 80, 1, 22), entry(22)],
            [entry(21, 49, 81, 1, 22)],
        ], (0, 0)))
        data = with_vocabulary(data, [(b"GO", 7, 0), (b"THEN", 2, 5)])
        output, _, _, _, flags = run_interpreter(
            data, keys=b"GO THEN GO\rY\rNOPE\r", capture_flags=True,
        )
        self.assertEqual(flags[80:82], b"\0\0")
        self.assertEqual(output.count(b"AGAIN?"), 1)

    def test_response_initial_can_come_from_a_compressed_token(self):
        data = bytearray(dialogue(process_ddb([[
            entry(20, 51, 80, 1, 22), entry(51, 81, 1, 22),
        ]])))
        data[8:10] = (0x8400+len(data)).to_bytes(2, "little")
        data.extend(b"skip\xae" + b"S\xe9")  # V3 compares the raw uppercase initial.
        data[32:34] = (0x8400+len(data)).to_bytes(2, "little")
        data = messages(bytes(data), {30: b"\x80"})  # decoded token reference 1
        output, _, _, _, flags = run_interpreter(
            data, keys=b"si\r", capture_flags=True, language_profile="spanish",
        )
        self.assertEqual(flags[80:82], b"\1\0")
        self.assertNotIn(b"skip", output)

    def test_missing_or_empty_response_message_is_an_explicit_data_error(self):
        for opcode, index in ((20, 30), (21, 31)):
            for missing in (False, True):
                data = bytearray(dialogue(process_ddb([[entry(opcode, 22)]]),
                                          {index: b""}))
                if missing:
                    data[6] = index
                output, *_ = run_interpreter(bytes(data), keys=b"")
                self.assertIn(b"BAD DDB DATA", output)

    def test_escape_from_either_confirmation_returns_to_basic(self):
        for opcode in (20, 21):
            data = dialogue(process_ddb([[entry(opcode, 51, 80, 1, 22)]]))
            _, _, _, _, flags = run_interpreter(data, keys=b"\x1b", capture_flags=True)
            self.assertEqual(flags[80], 0)

    def test_edited_confirmation_and_overflow_reprompt(self):
        data = dialogue(process_ddb([[
            entry(20, 51, 80, 1, 22), entry(51, 81, 1, 22),
        ]]))
        output, _, _, _, flags = run_interpreter(
            data, keys=b"Y"*128+b"\rNX\x7f\x7fYES\r", capture_flags=True,
        )
        self.assertEqual(flags[80:82], b"\1\0")
        self.assertEqual(output.count(b"CONFIRM?"), 2)

    def test_dawn_patrol_quit_decline_then_confirm_and_play_again(self):
        data = (ROOT / "attached_assets/DAWNPAT_1796239200584.DDB").read_bytes()
        output, *_ = run_interpreter(
            data, keys=b"\0QUIT\rN\rQUIT\rY\rY\r\0QUIT\rY\rN\r",
        )
        self.assertEqual(output.count(b"DAWN PATROL"), 2)
        self.assertNotIn(b"UNSUPPORTED", output)
        self.assertNotIn(b"BAD DDB", output)

    def test_dawn_patrol_turn_limit_ending_can_return_to_basic(self):
        data = (ROOT / "attached_assets/DAWNPAT_1796239200584.DDB").read_bytes()
        # North is a recognized but blocked move here. Repeating N also
        # supplies a negative reply whenever the game's turn limit is hit.
        output, *_ = run_interpreter(data, keys=b"\0"+b"N\r"*40, auto_more=True)
        self.assertRegex(output, rb"You took [0-9]+ turns\.")
        self.assertNotIn(b"UNSUPPORTED", output)
