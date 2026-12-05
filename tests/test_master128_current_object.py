"""Referred-object snapshots in the assembled 6502 runtime (not a Python model)."""

import unittest

from tests.test_master128_doall import doall_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, with_vocabulary


def object_ddb(processes, positions, *, version=3, attributes=None, extra=None, names=None):
    """Small V1/V2/V3 DDB with real banked metadata and action-message tables."""
    data = bytearray(doall_ddb(
        processes, bytes(positions), version=version, names=names
    ))
    count = len(positions)

    def table(field, contents):
        data[field:field + 2] = (0x8400 + len(data)).to_bytes(2, "little")
        data.extend(contents)

    if attributes is not None:
        table(28, bytes(attributes))
    if extra is not None and version != 1:
        table(30, bytes(value for pair in extra for value in pair))
    text = 0x8400 + len(data)
    data.extend(bytes(char ^ 255 for char in b"An orb.") + b"\xf5")
    table(12, text.to_bytes(2, "little") * count)
    data[6] = 53
    table(18, text.to_bytes(2, "little") * 53)
    end = 30 if version == 1 else 32
    data[end:end + 2] = (0x8400 + len(data)).to_bytes(2, "little")
    return bytes(data)


class Master128CurrentObjectTests(unittest.TestCase):
    def run_game(self, data, keys=b""):
        output, _, _, _, flags, objects = run_interpreter(
            data, keys=keys, capture_flags=True, capture_objects=True,
        )
        self.assertNotIn(b"BAD DDB", output)
        self.assertNotIn(b"UNSUPPORTED", output)
        self.assertNotIn(b"GAME ERROR", output)
        return flags, objects

    def assert_reference(self, flags, objno, location, attr, extra=(0x12, 0xA5),
                         *, weight=None):
        self.assertEqual(flags[51], objno)
        self.assertEqual(flags[54:60], bytes((
            location, attr & 63 if weight is None else weight, (attr & 64) << 1, attr & 128,
            extra[1], extra[0],
        )))

    def test_setco_decodes_banked_metadata_and_indirection_in_each_version(self):
        for version in (1, 2, 3):
            for indirect in (False, True):
                for attr in (0, 63, 64, 128, 255):
                    with self.subTest(version=version, indirect=indirect, attr=attr):
                        stream = (51, 70, 1, 56 | 128, 70) if indirect else (56, 1)
                        flags, objects = self.run_game(object_ddb(
                            [[entry(51, 34, 77, 51, 35, 88, *stream)]], (0, 252), version=version,
                            attributes=(0xFF, attr), extra=((0xFF, 0xFF), (0x12, 0xA5)),
                        ))
                        self.assert_reference(
                            flags, 1, 252, attr,
                            (0, 0) if version == 1 else (0x12, 0xA5),
                        )
                        self.assertEqual(objects[:2], bytes((0, 252)))
                        self.assertEqual(flags[1], 0)
                        self.assertEqual(flags[50], 0)
                        self.assertEqual(flags[34:36], bytes((77, 88)))

    def test_reselection_clears_old_bits_and_reads_live_location(self):
        flags, objects = self.run_game(object_ddb(
            [[entry(56, 0, 46, 1, 253, 56, 1)]], (0, 254),
            attributes=(255, 0), extra=((255, 255), (0, 0)),
        ))
        self.assert_reference(flags, 1, 253, 0, (0, 0))
        self.assertEqual(objects[:2], bytes((0, 253)))
        self.assertEqual(flags[1], 0)

    def test_hasat_and_hasnat_test_all_sixteen_current_object_attributes(self):
        for attribute in range(16):
            extra = ((0, 1 << (attribute - 8)) if attribute >= 8
                     else (1 << attribute, 0),)
            with self.subTest(attribute=attribute):
                flags, _ = self.run_game(object_ddb(
                    [[entry(56, 0, 58, attribute, 51, 10, 1),
                      entry(56, 0, 59, attribute, 51, 11, 1)]],
                    (0,), extra=extra,
                ))
                self.assertEqual(flags[10:12], bytes((1, 0)))

    def test_hasat_hasanat_follow_object_actions_and_reselection(self):
        # DESTROY selects the object before moving it; conditions must see the
        # selected object's original attributes after the action.
        flags, objects = self.run_game(object_ddb(
            [[entry(43, 0, 58, 0, 51, 10, 1),
              entry(56, 1, 58, 0, 51, 11, 1),
              entry(56, 1, 59, 0, 51, 12, 1)]],
            (0, 252), extra=((1, 0), (0, 0)),
        ))
        self.assertEqual(objects[:2], bytes((252, 252)))
        self.assertEqual(flags[10:13], bytes((1, 0, 1)))

    def test_null_object_attribute_selection_has_no_stale_bits(self):
        flags, _ = self.run_game(object_ddb(
            [[entry(56, 0, 58, 0, 51, 10, 1),
              entry(56, 255, 58, 0, 51, 11, 1),
              entry(56, 255, 59, 0, 51, 12, 1)]],
            (253,), extra=((0xFF, 0xFF),),
        ))
        self.assertEqual(flags[10:13], bytes((1, 0, 1)))

    def test_supported_system_attribute_aliases(self):
        cases = (
            # Alias, system flag, bit mask, object weight-attribute byte.
            (23, 57, 0x80, 0x80),
            (31, 56, 0x80, 0x40),
            (55, 53, 0x80, 0),
            (87, 49, 0x80, 0),
            (240, 29, 0x01, 0),
            (247, 29, 0x80, 0),
        )
        for alias, flag, bit, object_attribute in cases:
            for set_bit, opcode in ((True, 58), (False, 59)):
                with self.subTest(alias=alias, set_bit=set_bit):
                    value = bit if set_bit else 0
                    flags, _ = self.run_game(object_ddb(
                        [[entry(51, flag, value, 56, 0, opcode, alias,
                                51, 10, 1)]],
                        (0,), attributes=(object_attribute if set_bit else 0,),
                    ))
                    self.assertEqual(flags[10], 1)

    def test_hasat_uses_v3_alternate_flags_only_when_enabled(self):
        for version, object_attributes, alternate_flags, selector, expected in (
            (3, (0, 0), 1, 2, 1),
            (2, (0, 0), 1, 2, 0),
            (3, (1, 0), 0, 0, 1),
        ):
            with self.subTest(version=version, selector=selector):
                flags, _ = self.run_game(object_ddb(
                    [[entry(51, 91, alternate_flags, 51, 53, selector,
                            56, 0, 58, 0, 51, 10, 1),
                      entry(56, 0, 59, 0, 51, 11, 1)]],
                    (0,), version=version,
                    extra=((object_attributes[0], object_attributes[1]),),
                ))
                self.assertEqual(flags[10:12], bytes((expected, 1 - expected)))

    def test_attribute_255_maps_to_the_last_supported_system_flag_bit(self):
        flags, _ = self.run_game(object_ddb(
            [[entry(51, 28, 0x80, 58, 255, 51, 10, 1),
              entry(51, 28, 0, 59, 255, 51, 11, 1)]],
            (0,),
        ))
        self.assertEqual(flags[10:12], bytes((1, 1)))

    def test_missing_metadata_tables_and_null_object_clear_snapshot(self):
        seed = tuple(value for flag in (54, 55, 56, 57, 58, 59) for value in (51, flag, 255))
        for version in (1, 2, 3):
            for objno in (0, 255):
                with self.subTest(version=version, objno=objno):
                    flags, _ = self.run_game(object_ddb(
                        [[entry(*seed, 56, objno)]], (253,), version=version,
                    ))
                    self.assert_reference(flags, objno, 253 if objno == 0 else 0, 0, (0, 0))

    def test_large_object_index_uses_word_offset_for_user_attributes(self):
        attributes = [0] * 255
        attributes[254] = 0xE7
        extra = [(0, 0)] * 255
        extra[254] = (0x81, 0x42)
        flags, _ = self.run_game(object_ddb(
            [[entry(56, 254)]], [252] * 255, attributes=attributes, extra=extra,
        ))
        self.assert_reference(flags, 254, 252, 0xE7, (0x81, 0x42))

    def test_direct_actions_snapshot_before_success_and_failure_in_each_version(self):
        # opcode, source, destination, attribute, optional setup
        cases = (
            (40, 0, 254, 0xC3, ()), (40, 254, 254, 0xC3, ()),
            (40, 252, 252, 0xC3, ()), (40, 0, 0, 0xC3, (51, 37, 0)),
            (40, 0, 0, 0xCF, ()),
            (41, 254, 0, 0xC3, ()), (41, 253, 253, 0xC3, ()),
            (41, 0, 0, 0xC3, ()), (41, 252, 252, 0xC3, ()),
            (42, 254, 253, 0xC3, ()), (42, 254, 254, 0x43, ()),
            (42, 253, 253, 0xC3, ()), (42, 252, 252, 0xC3, ()),
            (39, 253, 254, 0xC3, ()), (39, 253, 253, 0x43, ()),
            (39, 253, 253, 0xC3, (51, 37, 0)), (39, 0, 0, 0xC3, ()),
            (90, 254, 2, 0xC3, ()), (90, 253, 253, 0xC3, ()),
            (90, 0, 0, 0xC3, ()), (90, 252, 252, 0xC3, ()),
            (91, 2, 254, 0xC3, ()), (91, 254, 254, 0xC3, ()),
            (91, 0, 0, 0xC3, ()), (91, 252, 252, 0xC3, ()),
            (91, 2, 2, 0xC3, (51, 37, 0)), (91, 2, 2, 0xCF, ()),
        )
        for version in (1, 2, 3):
            for opcode, source, destination, attr, setup in cases:
                with self.subTest(version=version, opcode=opcode, source=source, setup=setup):
                    operands = (0, 2) if opcode in (90, 91) else (0,)
                    # Container message tails need a real object 2 description.
                    padding = (0, 0) if opcode in (90, 91) else ()
                    flags, objects = self.run_game(object_ddb(
                        [[entry(*setup, opcode, *operands)]], (source, *padding),
                        version=version, attributes=(attr, *padding),
                        extra=((0x12, 0xA5),) + ((0, 0),) * len(padding),
                    ))
                    self.assert_reference(
                        flags, 0, source, attr,
                        (0, 0) if version == 1 else (0x12, 0xA5),
                        weight=(attr & 63) * 9 if source == 0 else None,
                    )
                    expected_position = destination
                    if version != 1 and opcode == 40 and source == 0 and attr == 0xC3:
                        # V2/V3 recursively count this container's
                        # self-location children; the original rejects this setup.
                        expected_position = source
                    self.assertEqual(objects[0], expected_position)

    def test_create_destroy_place_and_swap_select_the_expected_object(self):
        for opcode, operands, initial, final, selected, snapshot in (
            (43, (0,), (254, 2), (252, 2), 0, 254),
            (44, (0,), (252, 2), (0, 2), 0, 252),
            (46, (0, 253), (254, 2), (253, 2), 0, 254),
            (46, (0, 255), (252, 2), (0, 2), 0, 252),
            (45, (0, 1), (254, 2), (2, 254), 1, 254),
            (45, (1, 1), (254, 2), (254, 2), 1, 2),
        ):
            with self.subTest(opcode=opcode, operands=operands):
                flags, objects = self.run_game(object_ddb(
                    [[entry(opcode, *operands)]], initial,
                    attributes=(0xC3, 0x85), extra=((0x12, 0xA5), (0x34, 0x56)),
                ))
                self.assert_reference(
                    flags, selected, snapshot, (0xC3, 0x85)[selected],
                    ((0x12, 0xA5), (0x34, 0x56))[selected],
                )
                self.assertEqual(objects[:2], bytes(final))

    def auto_game(self, opcode, positions, *, adjective=255, attributes=None, setup=(),
                  version=3, indirect=False):
        operands = (70 if indirect else 2,) if opcode in (104, 105) else ()
        data = object_ddb(
            [[entry(51, 52, 255, 51, 70, 2, *setup, 56, 3, 73, 0, 22),
              entry(opcode | (128 if indirect else 0), *operands)]],
            (*positions, 252), names=[(100, 4), (100, 5), (100, 4), (101, 255)],
            attributes=attributes or (0xC3, 0x85, 0xC7, 0),
            extra=((0x12, 0xA5), (0x34, 0x56), (0x78, 0x9A), (0, 0)),
            version=version,
        )
        data = with_vocabulary(data, [(b"GO", 7, 0), (b"ORB", 100, 2), (b"RED", 4, 3)])
        keys = b"GO RED ORB\r" if adjective != 255 else b"GO ORB\r"
        return self.run_game(data, keys)

    def test_all_six_automatic_paths_select_by_source_priority_and_adjective(self):
        for opcode, positions, selected, final in (
            (31, (254, 0, 253), 1, 254),
            (32, (0, 253, 254), 2, 0),
            (33, (253, 254, 0), 1, 253),
            (34, (254, 0, 253), 2, 254),
            (104, (0, 254, 253), 1, 2),
            (105, (254, 2, 253), 1, 254),
        ):
            for adjective in (255, 4):
                # For qualified commands only objects 0 and 2 match.
                expected = selected
                if adjective == 4 and selected == 1:
                    expected = {31: 0, 33: 0, 104: 2, 105: 0}[opcode]
                with self.subTest(opcode=opcode, adjective=adjective):
                    flags, objects = self.auto_game(opcode, positions, adjective=adjective)
                    self.assert_reference(
                        flags, expected, positions[expected], (0xC3, 0x85, 0xC7)[expected],
                        ((0x12, 0xA5), (0x34, 0x56), (0x78, 0x9A))[expected],
                            weight=8 if adjective == 4 and opcode == 31 else
                            10 if adjective == 4 and opcode == 33 else None,
                    )
                    if expected == selected:
                        self.assertEqual(objects[selected], final)

    def test_automatic_failures_and_remote_fallbacks_select_original_v2_reference(self):
        for opcode, positions, selected, setup, attrs in (
            (31, (0, 252, 252), 0, (51, 37, 0), None),
            (32, (253, 252, 252), 0, (), None),
            (33, (254, 252, 252), 0, (), (0x43, 0, 0, 0)),
            (34, (253, 252, 252), 0, (51, 37, 0), None),
            (104, (253, 252, 252), 0, (), None),
            (105, (2, 252, 252), 0, (51, 37, 0), None),
        ):
            with self.subTest(opcode=opcode):
                flags, objects = self.auto_game(
                    opcode, positions, setup=setup, attributes=attrs, version=2,
                )
                self.assert_reference(flags, selected, positions[selected], 0x43 if attrs else 0xC3,
                                      weight=27 if opcode == 31 else None)
                self.assertEqual(objects[:3], bytes(positions))
        for opcode in (31, 32, 33, 34, 104, 105):
            flags, _ = self.auto_game(opcode, (252, 252, 252), version=2)
            with self.subTest(version=2, unresolved=opcode):
                self.assert_reference(flags, 0, 252, 0xC3, (0x12, 0xA5))
            with self.subTest(version=3, unresolved=opcode):
                flags, _ = self.auto_game(opcode, (252, 252, 252), version=3)
                self.assert_reference(flags, 0, 252, 0xC3, (0x12, 0xA5))
            with self.subTest(version=1, unresolved=opcode):
                flags, _ = self.auto_game(opcode, (252, 252, 252), version=1)
                self.assertEqual(flags[51], 0 if opcode in (31, 32) else 3)

    def test_automatic_actions_share_selection_across_versions_and_container_indirection(self):
        for version in (1, 2, 3):
            for opcode, positions, destination in (
                (31, (0, 252, 252), 254), (32, (254, 252, 252), 0),
                (33, (254, 252, 252), 253), (34, (253, 252, 252), 254),
                (104, (254, 252, 252), 2), (105, (2, 252, 252), 254),
            ):
                with self.subTest(version=version, opcode=opcode):
                    flags, objects = self.auto_game(
                        opcode, positions, version=version, indirect=opcode in (104, 105),
                    )
                    self.assert_reference(flags, 0, positions[0], 0xC3,
                                          (0, 0) if version == 1 else (0x12, 0xA5),
                                          weight=27 if opcode == 31 else None)
                    self.assertEqual(objects[0], destination)

    def test_autot_prefers_the_requested_container_not_a_different_container(self):
        flags, objects = self.auto_game(105, (1, 2, 252), attributes=(0xC3, 0xC5, 0xC7, 0))
        self.assert_reference(flags, 1, 2, 0xC5, (0x34, 0x56), weight=8)
        self.assertEqual(objects[:3], bytes((1, 254, 252)))

    def test_invalid_explicit_object_does_not_replace_the_previous_reference(self):
        for opcode, operands in ((56, (4,)), (40, (4,)), (90, (4, 2)), (45, (0, 4))):
            with self.subTest(opcode=opcode):
                data = object_ddb(
                    [[entry(56, 0, opcode, *operands)]], (253,),
                    attributes=(0xC3,), extra=((0x12, 0xA5),),
                )
                output, _, _, _, flags = run_interpreter(data, keys=b"", capture_flags=True)
                self.assertIn(b"BAD DDB", output)
                self.assert_reference(flags, 0, 253, 0xC3)

    def test_action_indirection_keeps_the_second_operand_literal(self):
        for opcode, source, destination in (
            (40, 0, 254), (41, 254, 0), (42, 254, 253), (39, 253, 254),
            (90, 254, 2), (91, 2, 254),
        ):
            with self.subTest(opcode=opcode):
                operands = (70, 2) if opcode in (90, 91) else (70,)
                flags, objects = self.run_game(object_ddb(
                    [[entry(51, 70, 1, opcode | 128, *operands)]], (252, source, 0),
                    attributes=(0, 0xC3, 0), extra=((0, 0), (0x12, 0xA5), (0, 0)),
                ))
                self.assert_reference(flags, 1, source, 0xC3)
                self.assertEqual(objects[1], destination)

    def test_metadata_word_crosses_a_sideways_bank_and_extent_boundary(self):
        data = object_ddb(
            [[entry(56, 0)]], (253,), attributes=(0xC3,), extra=((0x12, 0xA5),),
        )
        split = int.from_bytes(data[30:32], "little") - 0x8400 + 1
        output, _, _, _, flags = run_interpreter(
            data, keys=b"", capture_flags=True,
            split_at=split, first_bank_offset=0x4000 - split,
        )
        self.assertNotIn(b"BAD DDB", output)
        self.assert_reference(flags, 0, 253, 0xC3)

    def test_truncated_user_attributes_report_bad_data_without_running_next_action(self):
        data = bytearray(object_ddb(
            [[entry(56, 0, 51, 70, 99)]], (253,), attributes=(0xC3,),
        ))
        data[30:32] = (0x8400 + len(data) - 1).to_bytes(2, "little")
        output, _, _, _, flags = run_interpreter(bytes(data), keys=b"", capture_flags=True)
        self.assertIn(b"BAD DDB", output)
        self.assertEqual(flags[70], 0)

    def test_v3_doall_and_object_actions_refresh_each_iteration(self):
        def snapshot(destination):
            return tuple(value for offset, flag in enumerate((51, 54, 55, 56, 57, 58, 59))
                         for value in (125, flag, destination + offset))

        for automatic in (False, True):
            for opcode, source, destination in (
                (40, 0, 254), (41, 254, 0), (42, 254, 253),
                (39, 253, 254), (90, 254, 2), (91, 2, 254),
            ):
                with self.subTest(automatic=automatic, opcode=opcode):
                    if automatic:
                        auto = {40: 31, 41: 32, 42: 33, 39: 34, 90: 104, 91: 105}[opcode]
                        action = (auto, 2) if auto in (104, 105) else (auto,)
                    else:
                        action = (opcode | 128, 51, 2) if opcode in (90, 91) else (opcode | 128, 51)
                    flags, objects = self.run_game(object_ddb(
                        [
                            [entry(93, 255, 255, 56, 2, 85, source, 75, 1, 75, 2, 49, 10, 1, 22)],
                            [entry(*action)],
                            [entry(13, 51, 0, *snapshot(80)),
                             entry(13, 51, 1, *snapshot(90))],
                        ],
                        (source, source, 252), attributes=(0xC1, 0x82, 0),
                        extra=((0x12, 0xA5), (0x34, 0x56), (0, 0)),
                    ))
                    self.assertEqual(flags[10], 2)
                    self.assertEqual(flags[50], source)
                    self.assertEqual(flags[80:87], bytes((0, source, 27 if source == 0 else 1,
                                                         128, 128, 0xA5, 0x12)))
                    self.assertEqual(flags[90:97], bytes((1, source, 2, 0, 128, 0x56, 0x34)))
                    self.assertEqual(objects[:2], bytes((destination, destination)))

    def test_doall_failure_continuation_and_count_cancellation_keep_correct_snapshot(self):
        for opcode, source, attrs, setup, expected_iterations, final in (
            (42, 254, (0x41, 0x82), (), 2, (254, 253)),
            (40, 0, (0xFF, 0x82), (), 2, (0, 254)),
            (40, 0, (0xC1, 0x82), (51, 37, 0), 1, (0, 0)),
            (91, 2, (0xC1, 0x82), (51, 37, 0), 1, (2, 2)),
        ):
            with self.subTest(opcode=opcode, setup=setup):
                action = (opcode | 128, 51, 2) if opcode == 91 else (opcode | 128, 51)
                flags, objects = self.run_game(object_ddb(
                    [
                        [entry(*setup, *((51, 52, 255) if setup else ()),
                               85, source, 75, 1, 49, 10, 1, 22)],
                        [entry(*action)],
                    ], (source, source), attributes=attrs, extra=((0x12, 0xA5), (0x34, 0x56)),
                ))
                last = expected_iterations - 1
                self.assertEqual(flags[10], expected_iterations)
                self.assertEqual(flags[50], source)
                self.assert_reference(flags, last, source, attrs[last],
                                      ((0x12, 0xA5), (0x34, 0x56))[last],
                                      weight=27 if opcode == 40 and last == 0 else None)
                self.assertEqual(objects[:2], bytes(final))


if __name__ == "__main__":
    unittest.main()
