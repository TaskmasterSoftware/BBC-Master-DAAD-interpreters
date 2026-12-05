"""Unmodified Spanish games: real input, database prompts and replay state.

These test the current BBC policy, not original V2 interpreter equivalence.
See docs/daad-maroland-end-quit.md for the real dialogue/object route.
"""
import re
import unittest

from tests.test_master128_interpreter import ROOT, run_interpreter
from tools.daad_ddb import BankedFileReader, DdbContentReader


class Maroland:
    def __init__(self, part):
        filename = ("maroland1_1796229359877" if part == 1
                    else "maroland2_1796229359879")
        self.data = (ROOT / "attached_assets" / filename).read_bytes()
        self.content = DdbContentReader(BankedFileReader.from_bytes(self.data))
        self.vocabulary = self.content.read_vocabulary()
        self.yes = self.content.read_system_message(30)[:1]
        self.no = self.content.read_system_message(31)[:1]
        self.quit = self.word(b"FIN") + b"\r"
        self.look = self.word(b"MIRAR") + b"\r"
        self.join = self.word(b"Y", 5)
        self.part = part
        if part == 2:
            self.gate = next(
                i for i in range(self.content.header.location_count)
                if b"clave de acceso" in self.content.read_location_description(i)
            )
        # Resolve FIN's entry selector from the vocabulary, then inspect its
        # actual script. Part 1 deliberately has two QUIT/END entries.
        quit_id = self.lookup(b"FIN").value
        self.quit_checks = []
        for verb, noun, actions in self.entries(5):
            if verb == quit_id and noun == 255:
                if self.data[actions:actions + 3] == bytes((20, 21, 255)):
                    self.quit_checks.append(actions)
                elif (part == 2 and self.data[actions:actions + 5]
                      == bytes((1, self.gate, 20, 21, 255))):
                    self.quit_checks.append(actions)
        if not self.quit_checks:
            raise AssertionError("FIN no longer selects a known QUIT/END script")
        if part == 1:
            # PAUSE/ANYKEY inputs in the unchanged introduction, not PARSE lines.
            self.start = b"\0" * 10
        else:
            # Find the access location and the entry accepting a vocabulary
            # word there. Type that word; do not patch location, code or flags.
            accepted = [
                verb for verb, noun, actions in self.entries(5)
                if self.data[actions:actions + 3] == bytes((0, self.gate, 38))
                and verb != 255
            ]
            if len(accepted) != 1:
                raise AssertionError("access-word script changed")
            code = next(v.word for v in self.vocabulary
                        if v.word_type == 0 and v.value == accepted[0])
            self.start = b"\0" + code + b"\r\0"

    def lookup(self, word, word_type=0):
        return next(v for v in self.vocabulary
                    if v.word == word[:5] and v.word_type == word_type)

    def word(self, word, word_type=0):
        self.lookup(word, word_type)
        return word

    def entries(self, process):
        header = self.content.header

        def pointer(offset):
            return (int.from_bytes(self.data[offset:offset + 2], "little")
                    - header.base_address)

        offset = pointer(header.file_offsets["process_table"] + 2 * process)
        while self.data[offset]:
            yield self.data[offset], self.data[offset + 1], pointer(offset + 2)
            offset += 4

    def prompt(self, index):
        # Only the codes present in these two decoded messages are needed.
        message = self.content.read_system_message(index)
        assert message.startswith(b"\x12") and message.endswith(b"\r")
        return b"?" + message[1:].replace(b"\r", b"\n\r") + b"\n\r> "

    def council_to_tunic(self, *, auto_more=False):
        """Six council pauses, optional manual More, then three overnight pauses."""
        assert self.part == 2
        return (
            self.word(b"N", 2) + b"\r"
            + self.word(b"DI") + b" " + self.word(b"SOLREA", 2)
            # ANYKEY retains the V2 More counter. An additional, empty-SM32
            # paging prompt occurs during this long council at 40 columns.
            + b' "' + self.word(b"GED", 2) + b'"\r' + b"\0" * (6 if auto_more else 7)
            + self.word(b"DORMIR") + b"\r" + b"\0" * 3
            + self.word(b"COGE") + b" " + self.word(b"TUNICA", 2) + b"\r"
        )


class MarolandEndQuitTests(unittest.TestCase):
    def run_game(self, game, keys):
        # The suffix must remain unread after negative END. No Escape fallback:
        # run_interpreter verifies native return, processor status and stack.
        sentinel = b"SHOULD NOT BE READ\r"
        output, _, _, _, inputs = run_interpreter(
            game.data, keys=keys + sentinel, language_profile="spanish",
            split_at=0x3F00, capture_inputs=True, decimal_flag=True,
        )
        self.assertEqual(bytes(t.key for t in inputs), keys)
        self.assertNotIn(b"UNSUPPORTED", output)
        self.assertNotIn(b"BAD DDB", output)
        self.assertNotIn(b"GAME ERROR", output)
        self.assertEqual((game.yes, game.no), (b"S", b"N"))
        self.assertNotEqual(game.yes, b"Y")
        return output, inputs

    def test_decline_resumes_play_and_confirmation_runs_the_game_end_script(self):
        for part in (1, 2):
            with self.subTest(part=part):
                game = Maroland(part)
                declines = (game.no + b"\r") * len(game.quit_checks)
                first = game.start + game.quit + declines
                keys = first + game.look + game.quit + game.yes + b"\r" + game.no + b"\r"
                output, trace = self.run_game(game, keys)
                self.assertEqual(len(game.quit_checks), 2 if part == 1 else 1)
                self.assertEqual(output.count(game.prompt(12)), len(game.quit_checks) + 1)
                self.assertEqual(output.count(game.prompt(13)), 1)
                resumed = trace[len(first)]
                self.assertEqual(resumed.key, game.look[0])
                self.assertNotIn(game.prompt(13), output[:resumed.output_offset])
                # MIRAR produced another description and a new normal prompt
                # before FIN was entered again: declining did not end the game.
                after_look = trace[len(first) + len(game.look)]
                description = game.content.read_location_description(resumed.flags[38])
                prefix = re.split(rb"[\x00-\x1f\x7f-\xff]", description)[0]
                self.assertGreater(len(prefix), 20)
                # Compare wording independently of word-wrap line breaks and
                # the suppressed separator after an exact right-edge fill.
                printed = output[resumed.output_offset:after_look.output_offset]
                self.assertIn(prefix.translate(None, b" \r\n"),
                              printed.translate(None, b" \r\n"))
                self.assertEqual(after_look.flags[38], resumed.flags[38])
                self.assertEqual(output.count(b"LOS ELFOS DE MAROLAND"), 1)

    def test_replay_resets_state_and_discards_queued_spanish_clause(self):
        for part in (1, 2):
            with self.subTest(part=part):
                game = Maroland(part)
                if part == 1:
                    dirty = (game.word(b"DEJA") + b" " + game.word(b"PERGAMINO", 2)
                             + b"\r" + game.word(b"EXAMINA") + b" "
                             + game.word(b"CUBO", 2) + b" " + game.word(b"VACIO", 3) + b"\r")
                    noun = game.lookup(b"CUBO", 2).value
                    adjective = game.lookup(b"VACIO", 3).value
                else:
                    # Quote the real name to Solrea, sleep, then take the tunic
                    # on the boat. No object/location/flag injection.
                    dirty = (game.council_to_tunic()
                             + game.word(b"EXAMINA") + b" "
                             + game.word(b"TUNICA", 2) + b" " + game.word(b"BLANDO", 3) + b"\r")
                    noun = game.lookup(b"TUNICA", 2).value
                    adjective = game.lookup(b"BLANDO", 3).value
                queued = game.quit[:-1] + b" " + game.join + b" " + game.look
                before_replay = (game.start + dirty + queued
                                 + game.yes + b"\r" + game.yes + b"\r")
                # DEJALO is a real enclitic vocabulary entry in both games.
                pronoun = game.word(b"DEJALO") + b"\r"
                keys = (before_replay + game.start + pronoun + game.quit
                        + game.yes + b"\r" + game.no + b"\r")
                output, trace = self.run_game(game, keys)
                baseline = trace[len(game.start)]
                changed = trace[len(game.start) + len(dirty)]
                fresh = trace[len(before_replay) + len(game.start)]
                after_pronoun = trace[len(before_replay) + len(game.start) + len(pronoun)]
                self.assertEqual(changed.flags[46:48], bytes((noun, adjective)))
                self.assertNotEqual(changed.flags[31:33], baseline.flags[31:33])
                self.assertEqual(fresh.flags, baseline.flags)
                count = game.content.header.object_count
                initial = bytes(o.initial_value for o in game.content.read_objects())
                self.assertEqual(fresh.objects[:count], initial)
                self.assertEqual(fresh.objects, baseline.objects)
                self.assertNotEqual(changed.objects, baseline.objects)
                if part == 2:
                    tunic = next(o for o in game.content.read_objects()
                                 if o.noun_value == noun)
                    self.assertEqual(baseline.objects[tunic.index], tunic.initial_value)
                    self.assertEqual(changed.objects[tunic.index], 254)
                self.assertEqual(fresh.flags[46:48], b"\xff\xff")
                self.assertEqual(after_pronoun.flags[34:36], b"\xff\xff")
                self.assertEqual(after_pronoun.flags[46:48], b"\xff\xff")
                self.assertEqual(output.count(game.prompt(12)), 2)
                self.assertEqual(output.count(game.prompt(13)), 2)
                self.assertEqual(output.count(b"LOS ELFOS DE MAROLAND"), 2)
                # A queued MIRAR would consume a turn after startup.
                self.assertEqual(fresh.flags[31:33], baseline.flags[31:33])

    def test_part_two_access_gate_rejects_fin_instead_of_quitting(self):
        game = Maroland(2)
        output, _, _, _, flags = run_interpreter(
            game.data, keys=b"\0" + game.quit + b"\0\x1b",
            language_profile="spanish", split_at=0x3F00, capture_flags=True,
        )
        self.assertIn(b"Clave incorrecta.", output)
        self.assertNotIn(game.prompt(12), output)
        self.assertNotIn(game.prompt(13), output)
        self.assertNotIn(b"UNSUPPORTED", output)
        self.assertEqual(flags[38], game.gate)


if __name__ == "__main__":
    unittest.main()
