"""Database-controlled prompts, action responses and message composition."""
import re
import unittest

from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import ROOT, run_interpreter
from tests.test_master128_process_loop import entry, process_ddb, with_vocabulary
from tests.spectrum_original import run_original


def replace_texts(data, field, count, overrides):
    """Retain unmodified banked strings, replacing selected lookup entries."""
    result = bytearray(data)
    previous = int.from_bytes(data[field:field + 2], "little") - 0x8400
    old_count = data[6] if field == 18 else data[3]
    empty = (0x8400 + len(result)).to_bytes(2, "little")
    result.append(0xF5)
    pointers = [data[previous+i*2:previous+i*2+2] if i < old_count else empty
                for i in range(count)]
    for index, text in overrides.items():
        pointers[index] = (0x8400 + len(result)).to_bytes(2, "little")
        result.extend(bytes(c ^ 255 for c in text) + b"\xf5")
    result[field:field + 2] = (0x8400 + len(result)).to_bytes(2, "little")
    result.extend(b"".join(pointers))
    if field == 18:
        result[6] = count
    end = 30 if result[0] == 1 else 32
    result[end:end+2] = (0x8400 + len(result)).to_bytes(2, "little")
    return bytes(result)


def messages(data, overrides):
    return replace_texts(data, 18, max(data[6], max(overrides)+1), overrides)


class SystemMessageTests(unittest.TestCase):
    def test_input_timeout_sets_only_result_bit_and_fails_parse(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for start in (0, 0xFFFF, (1 << 40) - 1):
                    with self.subTest(version=version, profile=profile, start=start):
                        data = process_ddb([[
                            entry(51, 42, 2, 51, 49, 0x78, 83, 1, 1,
                                  73, 0, 51, 10, 1, 22),
                            entry(51, 10, 2, 22),
                        ]], version=version)
                        output, _, _, _, flags, reads = run_interpreter(
                            data, keys=b"", clock_ticks=start,
                            capture_flags=True, capture_clock_reads=True,
                            language_profile=profile, decimal_flag=True,
                        )
                        self.assertEqual(flags[10], 1)  # failure continuation
                        self.assertEqual(flags[49], 0xF9)
                        self.assertEqual(reads, 101)  # start plus 100 cs
                        # The real V2 editor returns before sentence extraction:
                        # a timeout preserves the previous logical sentence.
                        self.assertEqual(flags[33:37], b"\xff\xff\0\0")
                        self.assertEqual(flags[43:46], b"\0\xff\xff")
                        self.assertEqual(output.count(b"> "), 1)
                        self.assertNotIn(b"BAD DDB", output)

    def test_input_timeout_converts_full_byte_seconds_to_centiseconds(self):
        for duration in (2, 255):
            with self.subTest(duration=duration):
                data = process_ddb([[
                    entry(51, 42, 2, 83, duration, 1, 73, 0, 22),
                ]])
                _, _, _, _, flags, reads = run_interpreter(
                    data, keys=b"", clock_ticks=0xFFF0, clock_step=50,
                    capture_flags=True, capture_clock_reads=True,
                )
                # Each empty poll plus clock read advances 100 cs.
                self.assertEqual(reads, duration + 1)
                self.assertEqual(flags[48:50], bytes((duration, 0xC1)))

    def test_input_timer_is_disabled_without_duration(self):
        for duration, options in ((0, 0), (0, 1), (0, 6)):
            with self.subTest(duration=duration, options=options):
                data = process_ddb([[
                    entry(51, 42, 2, 51, 49, 0x80, 83, duration, options,
                          73, 0, 51, 10, 1, 22),
                    entry(51, 10, 2, 22),
                ]])
                _, _, _, _, flags, reads = run_interpreter(
                    data, keys=b"GO\r", key_poll_delays=(500,),
                    capture_flags=True, capture_clock_reads=True,
                )
                self.assertEqual(flags[10], 2)
                self.assertEqual(flags[49], options)
                self.assertEqual(reads, 0)

    def test_first_character_cancels_timeout_even_if_later_keys_are_delayed(self):
        for first_delay in (0, 99):
            with self.subTest(first_delay=first_delay):
                data = process_ddb([[
                    entry(51, 42, 2, 51, 49, 0x80, 83, 1, 1,
                          73, 0, 51, 10, 1, 22),
                    entry(51, 10, 2, 22),
                ]])
                output, _, _, _, flags, reads = run_interpreter(
                    data, keys=b"go\r", key_poll_delays=(first_delay, 500, 500),
                    capture_flags=True, capture_clock_reads=True,
                )
                self.assertEqual(flags[10], 2)
                self.assertEqual(flags[49], 1)
                self.assertEqual(reads, first_delay + 1)
                self.assertIn(b"> GO\n\r", output)

    def test_input_timeout_does_not_consume_a_late_key(self):
        data = process_ddb([[
            entry(51, 42, 2, 83, 1, 1, 73, 0, 51, 10, 1),
            entry(73, 0, 51, 11, 1, 22),
            entry(51, 11, 2, 22),
        ]])
        for delay in (100, 101):
            with self.subTest(delay=delay):
                output, _, _, _, flags, reads = run_interpreter(
                    data, keys=b"GO\r", key_poll_delays=(delay,),
                    capture_flags=True, capture_clock_reads=True,
                )
                self.assertEqual(flags[10:12], b"\x01\x02")
                self.assertEqual(flags[49], 1)
                self.assertEqual(reads, delay + 2)  # two frame-start reads
                self.assertEqual(output.count(b"> "), 2)
                self.assertEqual(output.count(b"GO\n\r"), 1)

    def test_empty_return_and_backspace_do_not_produce_a_stale_sentence(self):
        for keys in (b"\r", b"\x08"):
            with self.subTest(keys=keys):
                data = process_ddb([[
                    entry(51, 42, 2, 83, 1, 1, 73, 0, 51, 10, 1, 22),
                    entry(51, 10, 2, 22),
                ]])
                _, _, _, _, flags = run_interpreter(
                    data, keys=keys, capture_flags=True,
                )
                self.assertEqual(flags[10], 1)
                self.assertEqual(flags[49], 0xC1)

    def test_escape_still_exits_during_timed_input(self):
        data = process_ddb([[
            entry(51, 42, 2, 83, 1, 1, 73, 0, 51, 10, 1, 22),
            entry(51, 10, 2, 22),
        ]])
        _, _, _, _, flags = run_interpreter(
            data, keys=b"\x1b", capture_flags=True,
        )
        self.assertEqual(flags[10], 0)
        self.assertEqual(flags[49], 1)

    def test_queued_clauses_survive_time_changes_without_waiting_or_reprompting(self):
        data = with_vocabulary(process_ddb([[
            entry(51, 42, 2, 83, 1, 1, 73, 0, 22),
            entry(83, 255, 1, 73, 0, 22),
            entry(51, 10, 1, 73, 0, 51, 11, 1, 22),
            entry(51, 11, 2, 22),
        ]]), [(b"GO", 7, 0), (b"THEN", 2, 5)])
        output, _, _, _, flags, reads = run_interpreter(
            data, keys=b"GO THEN GO\r", clock_step=50,
            capture_flags=True, capture_clock_reads=True,
        )
        self.assertEqual(flags[10:12], b"\x01\x01")
        self.assertEqual(flags[49], 0xC1)  # next, fresh frame really expires
        self.assertEqual(reads, 257)  # first key's start, then 256 fresh reads
        self.assertEqual(output.count(b"> "), 2)

    def test_timeout_reenters_process_two_through_the_games_nested_main_loop(self):
        # Process 0 -> Process 1; its REDO calls Process 2 before each PARSE.
        # A timeout is failure, not a hard-coded jump that loses either caller.
        processes = [
            [entry(75, 1, 51, 14, 1, 22)],
            [
                entry(51, 42, 2, 83, 1, 1, 75, 2, 73, 0, 58, 87, 108,
                      51, 12, 1, 22),
                entry(51, 13, 1, 22),
            ],
            [entry(49, 10, 1, 58, 87, 49, 11, 1, 22), entry(22)],
        ]
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                with self.subTest(version=version, profile=profile):
                    data = process_ddb(processes, version=version)
                    output, _, _, _, flags = run_interpreter(
                        data, keys=b"GO\r", key_poll_delays=(101,),
                        capture_flags=True, language_profile=profile,
                    )
                    self.assertEqual(flags[10:15], b"\x02\x01\x00\x01\x01")
                    self.assertEqual(flags[49], 1)
                    self.assertEqual(output.count(b"> "), 2)
                    if version == 2 and profile == "english":
                        from tests.spectrum_original import run_original
                        original = run_original(data, (None, b"GO"))
                        self.assertEqual(flags[10:15], original.flags[10:15])
                        self.assertEqual(flags[49], original.flags[49])

    def test_flag_42_selects_any_valid_message_before_newline_and_input_marker(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for index in (5, 33, 40, 254):
                    with self.subTest(version=version, profile=profile, index=index):
                        data = messages(process_ddb([[
                            entry(51, 42, index, 73, 0, 22), entry(22),
                        ]], version=version), {index: b"Votre commande?"})
                        output, *_ = run_interpreter(
                            data, keys=b"GO\r", language_profile=profile,
                        )
                        self.assertIn(b"Votre commande?\n\r> GO\n\r", output)
                        self.assertNotIn(b"BAD DDB", output)
                        self.assertNotIn(b"Command?", output)

    def test_zero_chooses_all_four_prompts_using_a_clock_seeded_sequence(self):
        data = messages(process_ddb(
            [[entry(73, 0, 22) for _ in range(32)] + [entry(22)]]
        ), {i: f"PROMPT{i}".encode() for i in range(2, 6)})
        sequences = []
        for seed in (1, 12):
            output, _, _, _, flags = run_interpreter(
                data, keys=b"GO\r"*32, clock_ticks=seed, capture_flags=True,
            )
            prompts = re.findall(rb"PROMPT([2-5])\n\r> ", output)
            self.assertEqual(len(prompts), 32)
            self.assertEqual(set(prompts), {b"2", b"3", b"4", b"5"})
            self.assertEqual(flags[42], 0)
            sequences.append(prompts)
        self.assertNotEqual(*sequences)

    def test_queued_clauses_do_not_print_another_prompt(self):
        data = messages(with_vocabulary(
            process_ddb([[entry(73, 0, 22), entry(73, 0, 22), entry(22)]]),
            [(b"GO", 7, 0), (b"THEN", 2, 5)],
        ), {i: b"Next command?" for i in range(2, 6)})
        output, *_ = run_interpreter(data, keys=b"GO THEN GO\r")
        self.assertEqual(output.count(b"Next command?\n\r> "), 1)

    def test_anykey_prints_database_message_16_but_pause_does_not(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for opcode, arguments in ((24, ()), (35, (1,))):
                    with self.subTest(version=version, profile=profile, opcode=opcode):
                        data = messages(process_ddb([[
                            entry(opcode, *arguments, 38, 0, 22),
                        ]], version=version), {16: b"Appuyez sur une touche."})
                        output, *_ = run_interpreter(
                            data, keys=b"x", language_profile=profile,
                            clock_step=1,
                        )
                        self.assertEqual(b"Appuyez sur une touche." in output, opcode == 24)
                        self.assertIn(b"MARK.", output)
                        self.assertNotIn(b"Press any key", output)

    def test_anykey_matches_original_v2_timeout_control_and_key_behavior(self):
        for profile in ("english", "spanish"):
            for initial_flags, time_seconds, time_options in (
                (0x00, 0, 0), (0x80, 0, 0), (0xFF, 0, 0),
                (0xA8, 2, 4), (0x84, 1, 0), (0x2C, 3, 7),
            ):
                with self.subTest(profile=profile, flags=initial_flags,
                                  seconds=time_seconds, options=time_options):
                    actions = [entry(51, 49, initial_flags)]
                    if time_seconds or time_options:
                        actions.append(entry(83, time_seconds, time_options))
                    actions.extend((entry(24), entry(51, 60, ord("X")),
                                    entry(38, 0), entry(22)))
                    data = messages(process_ddb([actions], version=2), {
                        16: b"Custom any-key message",
                    })
                    output, _, _, _, flags, clock_reads = run_interpreter(
                        data, keys=b"x", capture_flags=True,
                        capture_clock_reads=True, language_profile=profile,
                    )
                    timed = bool(time_seconds and (time_seconds or time_options)
                                 and time_options & 4)
                    original = run_original(
                        data, profile=profile,
                        confirmations=() if timed else (b"x",),
                        timed_key_events=(ord("x"),) if timed else (),
                    )
                    self.assertIn(b"Custom any-key message", output)
                    self.assertIn(b"MARK.", output)
                    self.assertEqual(flags[48:50], original.flags[48:50])
                    self.assertEqual(flags[60], original.flags[60])
                    self.assertEqual(
                        clock_reads,
                        int(timed),
                    )

    def test_anykey_timeout_requires_nonzero_time_and_current_flag_49_bit_2(self):
        for profile in ("english", "spanish"):
            for actions, timed in (
                ((entry(51, 48, 1), entry(51, 49, 4), entry(24),
                  entry(38, 0), entry(22)), True),
                ((entry(83, 0, 0), entry(24), entry(38, 0), entry(22)), False),
                ((entry(83, 1, 4), entry(51, 49, 0), entry(24),
                  entry(38, 0), entry(22)), False),
                ((entry(83, 1, 0), entry(51, 49, 4), entry(24),
                  entry(38, 0), entry(22)), True),
                ((entry(83, 1, 4), entry(51, 48, 0), entry(24),
                  entry(38, 0), entry(22)), False),
            ):
                # TIME stores values in Flags 48/49; later writes to either
                # flag change whether ANYKEY uses the timeout.
                with self.subTest(profile=profile, timed=timed, actions=actions):
                    data = messages(process_ddb([list(actions)], version=2), {
                        16: b"Custom any-key message",
                    })
                    output, _, _, _, flags, clock_reads = run_interpreter(
                        data, keys=b"x", capture_flags=True,
                        capture_clock_reads=True, language_profile=profile,
                    )
                    original = run_original(
                        data, profile=profile,
                        confirmations=() if timed else (b"x",),
                        timed_key_events=(ord("x"),) if timed else (),
                    )
                    self.assertIn(b"Custom any-key message", output)
                    self.assertEqual(flags[48:50], original.flags[48:50])
                    self.assertEqual(clock_reads, int(timed))

    def test_anykey_accepts_escape_and_other_keys_without_echo_or_flag_changes(self):
        for profile in ("english", "spanish"):
            for key in (b"x", b"\x1b", b" "):
                with self.subTest(profile=profile, key=key):
                    data = messages(process_ddb([[
                        entry(51, 49, 0x80), entry(24),
                        entry(38, 0), entry(22),
                    ]], version=2), {16: b"Custom any-key message"})
                    output, _, _, _, flags = run_interpreter(
                        data, keys=key, capture_flags=True,
                        language_profile=profile,
                    )
                    original = run_original(
                        data, confirmations=(key,), profile=profile,
                    )
                    self.assertIn(b"Custom any-key message", output)
                    self.assertTrue(
                        output.endswith(b"Custom any-key message\n\rMARK.\n\r"),
                        output[-80:],
                    )
                    self.assertEqual(flags[49], 0x80)
                    self.assertEqual(flags[49], original.flags[49])

    def test_timed_anykey_expiry_matches_original_and_preserves_flag_49(self):
        for profile in ("english", "spanish"):
            for flags_49 in (0x00, 0x80, 0xA8):
                with self.subTest(profile=profile, flags_49=flags_49):
                    data = messages(process_ddb([[
                        entry(51, 49, flags_49), entry(83, 1, 4),
                        entry(24), entry(38, 0), entry(22),
                    ]], version=2), {16: b"Custom any-key message"})
                    output, _, _, _, flags, clock_reads = run_interpreter(
                        data, keys=b"", capture_flags=True, capture_clock_reads=True,
                        clock_ticks=0xFFFF, language_profile=profile,
                    )
                    original = run_original(
                        data, profile=profile, timed_key_events=(None,),
                    )
                    self.assertIn(b"Custom any-key message", output)
                    self.assertIn(b"MARK.", output)
                    self.assertEqual(flags[48:50], original.flags[48:50])
                    self.assertEqual(flags[49], flags_49 | 4)
                    self.assertEqual(clock_reads, 101)

    def test_pause_uses_centiseconds_and_survives_low_clock_wrap(self):
        for version in (1, 2, 3):
            with self.subTest(version=version):
                data = process_ddb([[
                    entry(35, 2, 38, 0, 22),
                ]], version=version)
                output, _, _, _, flags, clock_reads = run_interpreter(
                    data, keys=b"", clock_ticks=0xFFFF, clock_step=1,
                    capture_flags=True, capture_clock_reads=True,
                    decimal_flag=True,
                )
                self.assertEqual(clock_reads, 3)  # start, +1 cs, +2 cs
                self.assertIn(b"MARK.", output)
                self.assertEqual(flags[60:62], b"\0\0")

    def test_pause_zero_waits_256_centiseconds_in_v1_and_v2(self):
        for version in (1, 2):
            with self.subTest(version=version):
                data = process_ddb([[
                    entry(35, 0, 38, 0, 22),
                ]], version=version)
                output, _, _, _, clock_reads = run_interpreter(
                    data, keys=b"", clock_ticks=0xFFFF, clock_step=1,
                    capture_clock_reads=True,
                )
                self.assertEqual(clock_reads, 257)
                self.assertIn(b"MARK.", output)

    def test_v3_pause_zero_waits_for_key_and_returns_key_flags(self):
        data = process_ddb([[
            entry(35, 0, 38, 0, 22),
        ]], version=3)
        output, _, _, _, flags, clock_reads = run_interpreter(
            data, keys=b"Q", capture_flags=True, capture_clock_reads=True,
        )
        self.assertEqual(clock_reads, 0)
        self.assertEqual(flags[60:62], b"Q\0")
        self.assertIn(b"MARK.", output)

    def test_inkey_succeeds_with_key_and_returns_8_bit_key_flags(self):
        data = process_ddb([[
            entry(51, 60, 0xAA, 51, 61, 0xBB, 111, 51, 62, 1, 22),
            entry(51, 62, 2, 22),
        ]])
        _, _, _, _, flags, clock_reads = run_interpreter(
            data, keys=b"Q", capture_flags=True, capture_clock_reads=True,
        )
        self.assertEqual(flags[60:62], b"Q\0")
        self.assertEqual(flags[62], 1)
        self.assertEqual(clock_reads, 0)

    def test_inkey_fails_without_key_and_preserves_key_flags(self):
        data = process_ddb([[
            entry(51, 60, 0xAA, 51, 61, 0xBB, 111, 51, 62, 1, 22),
            entry(51, 62, 2, 22),
        ]])
        _, _, _, _, flags, clock_reads = run_interpreter(
            data, keys=b"", capture_flags=True, capture_clock_reads=True,
        )
        self.assertEqual(flags[60:62], b"\xAA\xBB")
        self.assertEqual(flags[62], 2)
        self.assertEqual(clock_reads, 0)

    def test_missing_selected_prompt_or_anykey_message_fails_without_fallback(self):
        for stream in ((51, 42, 40, 73, 0), (24,)):
            data = bytearray(process_ddb([[entry(*stream, 22)]]))
            data[6] = 1
            output, *_ = run_interpreter(bytes(data), keys=b"")
            self.assertIn(b"BAD DDB DATA", output)
            self.assertNotIn(b"> ", output)

    def test_localized_wear_remove_and_weight_messages_use_correct_ids(self):
        for opcode, position, expected in (
            (42, 0, 49), (42, 2, 28), (42, 254, 40),
            (39, 0, 50), (39, 254, 50), (39, 2, 23),
            (40, 0, 43),
        ):
            with self.subTest(opcode=opcode, position=position):
                data = object_ddb([[entry(opcode, 0, 22)]], (position, 2, 2),
                                  attributes=(63, 0, 0))
                data = messages(data, {
                    i: f"REPONSE{i}:_".encode()
                    for i in (23, 28, 40, 43, 49, 50)
                })
                output, *_ = run_interpreter(data, keys=b"")
                self.assertIn(f"REPONSE{expected}:orb.".encode(), output)
                self.assertNotIn(b"BAD DDB", output)

    def test_container_responses_join_custom_prefix_description_and_suffix(self):
        for version in (1, 2, 3):
            for opcode, position, expected in (
                (90, 254, b"STORED jewel. IN oak box.[END]\n\r"),
                (91, 0, b"MISSING jewel. FROM oak box.[END]\n\r"),
                (91, 1, b"ABSENT FROM oak box.[END]\n\r"),
                (105, 1, b"ABSENT FROM oak box.[END]\n\r"),
            ):
                with self.subTest(version=version, opcode=opcode, position=position):
                    action = (opcode, 2) if opcode == 105 else (opcode, 0, 2)
                    data = object_ddb(
                        [[entry(51, 34, 99, *action, 22)]],
                        (position, 2, 2), version=version, attributes=(1, 0, 64),
                    )
                    data = replace_texts(data, 12, 3, {0: b"A jewel.", 2: b"An oak box."})
                    data = messages(data, {
                        44: b"STORED _ IN ", 45: b"MISSING _ FROM ",
                        52: b"ABSENT FROM ", 51: b"[END]",
                    })
                    output, _, _, _, flags = run_interpreter(
                        data, keys=b"", capture_flags=True,
                    )
                    if version == 3:
                        expected = expected.replace(b"oak box.", b"oak box").removesuffix(b"\n\r")
                    if version != 1 and opcode == 105:
                        # This direct CondAct fixture sets noun 1 to 99, which
                        # matches no defined object. Original V2 therefore
                        # selects SM8 ("An orb." in this DDB), not SM52.
                        expected = b"An orb." + (b"\n\r" if version == 2 else b"")
                        if version == 2:
                            self.assertEqual(run_original(data).output, b"An orb.")
                    self.assertIn(expected, output)
                    self.assertEqual(
                        flags[51],
                        255 if version != 1 and opcode == 105 else 0,
                    )
                    if opcode != 105:
                        self.assertEqual(flags[54], position)
                    self.assertNotIn(b"BAD DDB", output)

    def test_parsed_v2_autot_uses_missing_container_message_for_a_remote_match(self):
        # Use the ordinary parser and an actual matching noun. The direct
        # CondAct fixture above deliberately has no matching noun in Flag 34.
        from tests.test_master128_auto_get_drop import auto_fixture

        data = auto_fixture(
            105, (1, 2, 2), names=[(100, 4), (101, 255), (102, 255)],
            version=2, attributes=(1, 0, 64), body=[105, 2, 22],
        )
        data = replace_texts(data, 12, 3, {0: b"A jewel.", 2: b"An oak box"})
        data = messages(data, {
            8: b"WRONG SYSTEM MESSAGE",
            52: b"ABSENT FROM ",
            51: b"[END]",
        })

        original = run_original(data, lines=(b"ACT ORB",))
        self.assertEqual(original.output, b"ABSENT FROM oak box[END]")

        output, _, _, _, flags = run_interpreter(
            data, keys=b"ACT ORB\r", capture_flags=True,
        )
        self.assertIn(b"ABSENT FROM oak box[END]\n\r", output)
        self.assertEqual(flags[51:60], original.flags[51:60])

    def test_container_description_does_not_duplicate_system_message_51_period(self):
        data = object_ddb([[entry(90, 0, 2, 22)]], (254, 0, 0))
        data = messages(data, {44: b"INSIDE ", 51: b"."})
        output, *_ = run_interpreter(data, keys=b"")
        self.assertIn(b"INSIDE orb.", output)
        self.assertNotIn(b"INSIDE orb.\n\r", output)  # V3 has no forced newline.
        self.assertNotIn(b"orb..", output)

    def test_dawn_patrol_uses_customized_prompts_and_anykey_with_real_game_loop(self):
        data = (ROOT / "attached_assets/DAWNPAT_1796239200584.DDB").read_bytes()
        data = messages(data, {**{i: b"Dawn prompt" for i in range(2, 6)},
                               16: b"Dawn continue"})
        output, *_ = run_interpreter(data, keys=b"xLOOK\r\x1b")
        self.assertIn(b"Dawn continue", output.replace(b"\n\r", b""))
        self.assertIn(b"Dawn prompt\n\r> LOOK", output)
        self.assertNotIn(b"BAD DDB", output)
