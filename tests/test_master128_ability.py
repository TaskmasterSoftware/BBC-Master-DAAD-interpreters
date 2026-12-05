"""Execute ABILITY in assembled English/Spanish interpreters and full Dawn Patrol."""
import unittest

from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import ROOT, run_interpreter
from tests.test_master128_process_loop import entry, process_ddb


DAWN = ROOT / "attached_assets/DAWNPAT_1796239200584.DDB"


class AbilityTests(unittest.TestCase):
    def test_direct_and_indirect_limits_in_all_versions_and_profiles(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for count, weight in ((0, 0), (1, 255), (255, 1), (10, 10)):
                    for indirect in (False, True):
                        with self.subTest(version=version, profile=profile,
                                          count=count, weight=weight, indirect=indirect):
                            # Flag[weight] deliberately differs from weight:
                            # only the first ABILITY operand may be indirect.
                            stream = (51, weight, 77, 51, 70, count,
                                      93 | (128 if indirect else 0),
                                      70 if indirect else count, weight)
                            data = process_ddb([[
                                entry(*stream, 38, 0, 22),
                            ]], version=version)
                            output, _, _, _, flags = run_interpreter(
                                data, keys=b"", capture_flags=True,
                                language_profile=profile,
                            )
                            self.assertEqual((flags[37], flags[52]), (count, weight))
                            self.assertIn(b"MARK.", output)
                            self.assertNotIn(b"UNSUPPORTED", output)
                            self.assertNotIn(b"BAD DDB", output)

    def test_lower_limits_do_not_change_existing_inventory_or_flag_1(self):
        data = object_ddb([[
            entry(93, 0, 0, 38, 0, 22),
        ]], (254, 253, 254), attributes=(5, 7, 9))
        output, _, _, _, flags, objects = run_interpreter(
            data, keys=b"", capture_flags=True, capture_objects=True,
        )
        self.assertEqual((flags[37], flags[52]), (0, 0))
        self.assertEqual(flags[1], 2)
        self.assertEqual(objects[:3], bytes((254, 253, 254)))
        self.assertIn(b"MARK.", output)

    def test_get_uses_new_count_and_weight_limits(self):
        for limit, setup in (
            ("count", (93, 0, 255)),
            ("weight", (93, 255, 0)),
        ):
            with self.subTest(limit=limit):
                data = object_ddb([[
                    entry(*setup, 40, 0, 22),
                ]], (0,), attributes=(1,))
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"", capture_flags=True, capture_objects=True,
                )
                self.assertEqual(objects[0], 0)
                self.assertEqual(flags[1], 0)
                self.assertNotIn(b"BAD DDB", output)
                self.assertNotIn(b"UNSUPPORTED", output)

    def test_ability_sets_isdone_and_keeps_process_execution_running(self):
        # PROCESS clears ISDONE; ABILITY must set it again, like other actions.
        data = process_ddb([
            [entry(75, 1, 22)],
            [entry(93, 6, 12, 114, 51, 20, 123, 22)],
        ])
        _, _, _, _, flags = run_interpreter(data, keys=b"", capture_flags=True)
        self.assertEqual((flags[37], flags[52], flags[20]), (6, 12, 123))

    def test_increased_ability_allows_get_beyond_startup_defaults(self):
        for count, weight, positions, attributes in (
            (6, 10, (0, 254, 254, 254, 254, 254), (1, 0, 0, 0, 0, 0)),
            (4, 25, (0,), (20,)),
        ):
            with self.subTest(count=count, weight=weight):
                data = object_ddb([[
                    entry(93, count, weight, 40, 0, 22),
                ]], positions, attributes=attributes)
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"", capture_flags=True, capture_objects=True,
                )
                self.assertEqual(objects[0], 254)
                self.assertEqual(flags[1], positions.count(254) + 1)
                self.assertNotIn(b"BAD DDB", output)

    def test_complete_dawn_patrol_reaches_input_and_moves(self):
        output, _, _, _, flags = run_interpreter(
            DAWN.read_bytes(), keys=b"\0E\rW\r\x1b", capture_flags=True,
        )
        self.assertNotIn(b"UNSUPPORTED", output)
        self.assertNotIn(b"BAD DDB", output)
        self.assertIn(b"I stand in the castle stables", output)
        self.assertIn(b"I am in the castle courtyard.", output)
        self.assertEqual((flags[37], flags[52]), (10, 10))
        self.assertEqual(flags[38], 1)
