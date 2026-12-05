"""Unmodified Maroland speech through normal typed gameplay, not state patches."""

import unittest

from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_maroland_end_quit import Maroland


class MarolandDialogueTests(unittest.TestCase):
    def play(self, game, commands):
        keys = game.start + commands + b"\x1b"
        output, _, _, _, trace = run_interpreter(
            game.data, keys=keys, language_profile="spanish",
            split_at=0x3F00, capture_inputs=True, auto_more=True,
        )
        self.assertEqual(bytes(t.key for t in trace), keys)
        for diagnostic in (b"UNSUPPORTED", b"BAD DDB", b"GAME ERROR"):
            self.assertNotIn(diagnostic, output)
        return output, trace

    def test_part_one_speaks_a_greeting_and_a_name_to_anya(self):
        game = Maroland(1)
        route = game.word(b"E", 2) + b"\r"
        say = game.word(b"DI") + b" " + game.word(b"ANYA", 2)
        greeting = say + b' "' + game.word(b"HOLA") + b'"\r'
        name = say + b' "' + game.word(b"GED", 2) + b'"\r'
        output, trace = self.play(game, route + greeting + name)
        self.assertIn(b'"Hola..."', output)
        # This parser-only harness omits the BDG. An unavailable accented
        # glyph now has a visible fallback, rather than silently disappearing.
        self.assertIn(b"Eres el aprendiz del mago Ogi?n", output.replace(b"\n\r", b""))
        after_greeting = trace[len(game.start + route + greeting)]
        self.assertEqual(after_greeting.flags[33], game.lookup(b"HOLA").value)
        self.assertEqual(after_greeting.flags[34], 255)
        self.assertEqual(trace[-1].flags[34], game.lookup(b"GED", 2).value)
        self.assertEqual(trace[-1].flags[38], 4)
        self.assertEqual(output.count(b"> "), 4)

    def test_part_two_missing_quote_recovers_then_real_name_unblocks_objects(self):
        game = Maroland(2)
        missing_quote = game.word(b"DI") + b" " + game.word(b"GED", 2) + b"\r"
        route = game.council_to_tunic(auto_more=True)
        # First reach the council, reproduce DI GED, then use its proper form.
        north, rest = route.split(b"\r", 1)
        output, trace = self.play(game, north + b"\r" + missing_quote + rest)
        self.assertIn(b'Usa la f', output)
        self.assertIn(b'DECIR [ALGUIEN]', output)
        self.assertIn(b"Bienvenido Ged.", output)
        self.assertIn(b"Has cogido una t", output)
        tunic = next(o for o in game.content.read_objects()
                     if o.noun_value == game.lookup(b"TUNICA", 2).value)
        self.assertEqual(trace[-1].objects[tunic.index], 254)
        self.assertNotEqual(tunic.initial_value, 254)
        self.assertEqual(trace[-1].flags[38], 5)
        self.assertEqual(output.count(b"> "), 7)  # Includes the access-code input.


if __name__ == "__main__":
    unittest.main()
