"""WHATO/PUTO/SETCO on native CPUs, with identical-DDB original V2 evidence."""

import unittest

from tests.spectrum_original import run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, with_vocabulary
from tests.test_master128_system_messages import messages


class ObjectReferenceTests(unittest.TestCase):
    def check(self, processes, positions, *, attributes=None, names=None,
              extra=None, lines=(), expected=None, **options):
        """Every fixture runs in both builds/V1–V3; only English V2 is an oracle."""
        results = []
        # The original harness enters after startup, so seed the native defaults
        # explicitly in the shared database rather than patching either CPU.
        processes = [[entry(51, 1, positions.count(254), 51, 33, 255, 51, 34, 255,
                            51, 44, 255, 51, 45, 255, 51, 52, 10),
                      *processes[0]], *processes[1:]]
        for version in (1, 2, 3):
            data = object_ddb(processes, positions, version=version,
                              attributes=attributes, names=names, extra=extra)
            data = with_vocabulary(data, [
                (b"ACT", 70, 0), (b"ORB", 100, 2), (b"OTHER", 101, 2),
                (b"RED", 4, 3), (b"BLUE", 5, 3), (b"THEN", 2, 5),
            ])
            data = messages(data, {i: f"S{i:02}".encode() for i in range(53)})
            original = run_original(data, lines=lines) if version == 2 else None
            for profile in ("english", "spanish"):
                with self.subTest(version=version, profile=profile):
                    output, _, _, _, flags, objects = run_interpreter(
                        data, keys=b"\r".join(lines)+(b"\r" if lines else b""),
                        capture_flags=True, capture_objects=True,
                        language_profile=profile, decimal_flag=True, **options,
                    )
                    self.assertNotIn(b"BAD DDB", output)
                    self.assertNotIn(b"UNSUPPORTED", output)
                    self.assertNotIn(b"GAME ERROR", output)
                    # Low-level reference operations must never print responses.
                    for index in (8, 24, 25, 26, 27, 28, 36, 39, 43):
                        self.assertNotIn(f"S{index:02}".encode(), output)
                    if original:
                        for start, end in ((1, 2), (33, 37), (43, 46), (50, 60), (80, 128)):
                            self.assertEqual(flags[start:end], original.flags[start:end])
                        self.assertEqual(objects[:len(positions)], original.objects)
                    if expected:
                        expected(flags, objects, version)
                    results.append((flags, objects))
        return results

    def test_whato_priorities_ties_adjectives_and_final_anywhere_search(self):
        for positions, names, adjective, selected in (
            ((0, 253, 254), [(100, 4)]*3, 255, 2),
            ((0, 253, 1), [(100, 4)]*3, 255, 1),
            ((0, 1, 252), [(100, 4)]*3, 255, 0),
            ((254, 254, 254), [(100, 5)]*3, 255, 0),
            ((254, 253, 0), [(100, 255), (100, 5), (100, 4)], 4, 2),
            ((252, 1, 2), [(100, 4)]*3, 255, 0),
            ((2, 254, 1), [(101, 255), (101, 255), (100, 4)], 4, 2),
            ((254, 253), [(100, 255), (100, 5)], 4, 255),
            ((254, 0), [(101, 4)]*2, 255, 255),
            ((), [], 255, 255),
            ((252,)*255, [(101, 255)]*254+[(100, 4)], 4, 254),
        ):
            def expected(flags, objects, version):
                self.assertEqual(flags[51], selected)
                self.assertEqual(objects[:len(positions)], bytes(positions))
                self.assertEqual(flags[90:92], b"\x01\x01")
                if selected == 255:
                    self.assertEqual(flags[54:60], bytes(6))
                else:
                    self.assertEqual(flags[54], positions[selected])
            self.check([
                [entry(51, 34, 100, 51, 35, adjective, 51, 44, 121,
                       51, 45, 6, 75, 1, 114, 51, 91, 1)],
                [entry(100, 114, 51, 90, 1)],
            ], positions, names=names, attributes=[1]*len(positions), expected=expected)

    def test_whato_missing_and_unknown_nouns_never_match_unnamed_objects(self):
        for line in (b"ACT", b"ACT NONSENSE"):
            def expected(flags, objects, version):
                self.assertEqual(flags[51], 255)
                self.assertEqual(flags[54:60], bytes(6))
                self.assertEqual(flags[90], 1)
            self.check([
                # Both PARSE continuations execute WHATO. Unknown-word parser
                # status policy is separate from object-reference resolution.
                [entry(56, 0, 73, 0, 100, 51, 90, 1, 22), entry(100, 51, 90, 1)],
            ], (254, 0), names=[(255, 255), (101, 255)],
                attributes=(0xC1, 2), lines=(line,), expected=expected)

    def test_puto_direct_indirect_all_destinations_and_live_count_transitions(self):
        for source in (0, 2, 99, 252, 253, 254):
            for destination in (0, 2, 99, 252, 253, 254, 255):
                for indirect in (False, True):
                    target = 1 if destination == 255 else destination
                    def expected(flags, objects, version):
                        self.assertEqual(objects[0], target)
                        self.assertEqual(flags[1], int(target == 254))
                        self.assertEqual(flags[54], source)
                        self.assertEqual(flags[55], 3)
                        self.assertEqual(flags[90:92], b"\x01\x01")
                    self.check([
                        [entry(37, 1, 51, 1, int(source == 254), 51, 37, 0, 51, 52, 0,
                               51, 70, destination, 56, 0, 75, 1, 114, 51, 91, 1)],
                        [entry(102 | (128 if indirect else 0),
                               70 if indirect else destination, 114, 51, 90, 1)],
                    ], (source,), attributes=(3,), extra=((0x12, 0xA5),),
                        expected=expected)

    def test_puto_does_not_refresh_even_manually_overridden_metadata(self):
        seed = tuple(value for flag in range(54, 60) for value in (51, flag, flag))
        def expected(flags, objects, version):
            self.assertEqual(flags[54:60], bytes(range(54, 60)))
            self.assertEqual(flags[1], 0)
            self.assertEqual(objects[:2], bytes((253, 0)))
        self.check([[entry(56, 0, *seed, 102, 254, 102, 253)]],
                   (0, 0), attributes=(65, 7), expected=expected)

    def test_null_puto_preserves_reference_and_matches_sentinel_count_transitions(self):
        for positions in ((), (0,), (252,)*255):
            for moves, count in (((102, 254), 1),
                                 ((102, 254, 102, 254), 1),
                                 ((102, 254, 102, 253), 0)):
                def expected(flags, objects, version):
                    self.assertEqual(flags[1], count)
                    self.assertEqual(flags[51], 255)
                    self.assertEqual(flags[54:60], bytes(6))
                    self.assertEqual(objects[:len(positions)], bytes(positions))
                self.check([[entry(56, 255, *moves, 51, 90, 1)]],
                           positions, expected=expected)

    def test_setco_snapshot_uses_weigh_rules_including_cycles_and_cutoff(self):
        for positions, attributes, weight in (
            ((254,), (63,), 63),
            ((254, 0), (65, 7), 8),
            ((254, 0, 1, 0), (65, 66, 3, 4), 10),
            ((254, 0), (64, 63), 0),
            ((254, 0, 1), (65, 64, 63), 1),
            ((254, 0, 0, 0, 0), (127, 63, 63, 63, 63), 255),
            ((254, *range(9)), (65,)*10, 9),
            ((254, *range(9)), (65,)*9+(63,), 72),
            ((0,), (65,), 9),
            ((1, 0), (65, 65), 9),
        ):
            def expected(flags, objects, version):
                self.assertEqual(flags[55], weight)
                self.assertEqual(flags[90], weight)
                self.assertEqual(flags[56:58], bytes((128 if attributes[0]&64 else 0, 0)))
                self.assertEqual(flags[58:60], bytes(2) if version == 1 else b"\xa5\x12")
            self.check([[entry(56, 0, 125, 55, 90, 56, 255, 56, 0, 89, 0, 91)]],
                       positions, attributes=attributes,
                       extra=[(0x12, 0xA5)]*len(positions), expected=expected)

    def test_selection_weight_and_name_reads_cross_extent_boundaries(self):
        for field in (26, 28, 30):
            data = object_ddb([[entry(51, 52, 10, 51, 34, 100, 51, 35, 4, 100, 102, 253)]],
                              (254, 0), names=[(100, 4), (101, 255)],
                              attributes=(65, 7), extra=((18, 165), (0, 0)), version=2)
            split = int.from_bytes(data[field:field+2], "little")-0x8400+1
            original = run_original(data)
            for profile in ("english", "spanish"):
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"", language_profile=profile,
                    capture_flags=True, capture_objects=True,
                    split_at=split, first_bank_offset=0x4000-split)
                self.assertNotIn(b"BAD", output)
                self.assertEqual(flags[51:60], original.flags[51:60])
                self.assertEqual(flags[55], 8)
                self.assertEqual(objects[:2], original.objects)

    def test_setco_indirection_masks_null_and_v1_absent_user_attributes(self):
        for attribute in (0, 63, 64, 128, 255):
            for indirect in (False, True):
                def expected(flags, objects, version):
                    self.assertEqual(flags[51], 254)
                    self.assertEqual(flags[54:60], bytes((
                        252, attribute & 63, (attribute & 64) << 1,
                        attribute & 128,
                        0 if version == 1 else 0x42,
                        0 if version == 1 else 0x81,
                    )))
                self.check([[entry(56, 255, 51, 70, 254,
                                   56 | (128 if indirect else 0),
                                   70 if indirect else 254)]],
                           (252,)*255, attributes=(0,)*254+(attribute,),
                           extra=[(0, 0)]*254+[(0x81, 0x42)], expected=expected)

    def test_truncated_child_snapshot_fails_before_place_moves_the_object(self):
        data = bytearray(object_ddb([[
            entry(46, 0, 254, 51, 90, 1),
        ]], (253, 0), version=2))
        data[28:30] = (0x8400+len(data)).to_bytes(2, "little")
        data.append(65)  # Container exists; child attribute is past EOF.
        data[32:34] = (0x8400+len(data)).to_bytes(2, "little")
        for profile in ("english", "spanish"):
            output, _, _, _, flags, objects = run_interpreter(
                bytes(data), keys=b"", language_profile=profile,
                capture_flags=True, capture_objects=True)
            self.assertIn(b"BAD DDB DATA", output)
            self.assertEqual(objects[:2], b"\xfd\x00")
            self.assertEqual(flags[1], 0)
            self.assertEqual(flags[90], 0)

    def test_queued_sentences_survive_whato_puto_and_setco(self):
        self.check([
            [entry(73, 0, 22),
             entry(100, 102, 253, 56, 0, 73, 0, 22),
             entry(51, 90, 1, verb=70, noun=101)],
        ], (254,), names=[(100, 4)], attributes=(1,),
            lines=(b"ACT ORB THEN ACT OTHER",),
            expected=lambda f, o, v: self.assertEqual(f[90], 1))

    def test_child_selection_does_not_own_or_rewind_doall(self):
        # Each iteration selects object 2, then moves it, not the DOALL object.
        # V2 auto-selects the loop object; V1/V3 do not: compare counters only.
        for version in (1, 2, 3):
            data = object_ddb([
                [entry(51, 52, 10, 85, 2, 75, 1, 49, 90, 1, 22)],
                [entry(100, 56, 2, 102, 253, 114, 49, 91, 1)],
            ], (2, 2, 254), attributes=(1, 1, 1), version=version)
            for profile in ("english", "spanish"):
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"", language_profile=profile,
                    capture_flags=True, capture_objects=True)
                self.assertNotIn(b"BAD", output)
                self.assertEqual(flags[90:92], b"\x02\x02")
                self.assertEqual(objects[:3], b"\x02\x02\xfd")
                if version == 2:
                    original = run_original(data)
                    self.assertEqual(flags[50:60], original.flags[50:60])
                    self.assertEqual(objects[:3], original.objects)

    def test_invalid_references_fail_without_writing_adjacent_native_state(self):
        for opcode, operands in ((56, (4,)), (102, (254,))):
            data = object_ddb([[entry(51, 51, 4, opcode, *operands, 51, 90, 1)]],
                              (0,), version=2)
            for profile in ("english", "spanish"):
                output, _, _, _, flags, objects = run_interpreter(
                    data, keys=b"", language_profile=profile,
                    capture_flags=True, capture_objects=True)
                self.assertIn(b"BAD DDB", output)
                self.assertEqual(flags[90], 0)
                self.assertEqual(objects[0], 0)
            # Original PUTO has no object bounds guard, so it writes outside
            # the DDB's object list. Record that evidence, not a safety promise.
            if opcode == 102:
                original = run_original(data)
                self.assertEqual(original.flags[1], 1)
                self.assertEqual(original.flags[90], 1)
