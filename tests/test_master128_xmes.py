"""XMES behaviour is benchmarked against the supplied Spectrum V3 images."""

import unittest

from tests.spectrum_v3_original import run_v3_original
from tests.test_master128_process_loop import entry, process_ddb, process_ddb_with_objects
from tests.test_master128_interpreter import run_interpreter
from tools.daad_xmes import (
    XMessageError, build_xmessages, decode_message, tokens_from_ddb,
)
from tools.master128_memory import MemoryMapError, plan_assets
from tests.test_master128_system_messages import messages as system_messages


def message_bytes(text):
    return bytes(c ^ 255 for c in text) + b"\xf5"


def xmes_ddb(offset=0, *, indirect=False):
    prefix = (51, 80, offset & 255) if indirect else ()
    return process_ddb([
        [entry(75, 1, 22)],
        [entry(*prefix, 120 | (128 if indirect else 0),
               80 if indirect else offset & 255, offset >> 8,
               114, 51, 90, 1, 22),
         entry(115, 51, 91, 1, 22)],
    ])


def with_tokens(data):
    data = bytearray(data)
    data[8:10] = (0x8400 + len(data)).to_bytes(2, "little")
    data.extend(b"\x80MARKE\xc4")  # Reserved token 0, token 1 = MARKED.
    table = int.from_bytes(data[16:18], "little") - 0x8400
    data[table:table + 2] = (0x8400 + len(data)).to_bytes(2, "little")
    data.extend(message_bytes(b"MARK."))
    data[32:34] = (0x8400 + len(data)).to_bytes(2, "little")
    return bytes(data)


class OriginalXmesTests(unittest.TestCase):
    def test_low_byte_first_indirection_no_added_newline_and_done(self):
        for profile in ("english", "spanish"):
            for offset in (0, 0x123, 0x4100, 0x8100, 0xC100):
                for indirect in (False, True):
                    with self.subTest(profile=profile, offset=offset, indirect=indirect):
                        stream = b"\xf5" * offset + message_bytes(b"External text.\r")
                        result = run_v3_original(
                            xmes_ddb(offset, indirect=indirect),
                            profile=profile, xmessages=stream,
                        )
                        self.assertEqual(result.output, b"External text.\r")
                        self.assertEqual(result.flags[90:92], b"\1\0")
                        self.assertIsNone(result.game_error)


class NativeXmesTests(unittest.TestCase):
    def test_more_prompts_preserve_the_external_cursor_and_dictionary(self):
        data = system_messages(with_tokens(process_ddb([[
            entry(107, 2, 40, 120, 0, 0, 51, 90, 77, 22),
        ]])), {32: b"MORE"})
        stream, _ = build_xmessages({"test": "MARKED\r" * 6}, tokens_from_ddb(data))
        for profile in ("english", "spanish"):
            for raster in (False, True):
                result = run_interpreter(
                    data, v3_text_only=not raster, v3_raster=raster,
                    language_profile=profile, xmessages=stream,
                    auto_more=True, capture_flags=True,
                )
                self.assertNotIn(b"ERROR", result[0])
                self.assertEqual(result[0].count(b"MARKED"), 6)
                self.assertGreaterEqual(result[0].count(b"MORE"), 2)
                self.assertEqual(result[4][90], 77)

    def test_object_substitution_uses_ddb_text_not_the_external_cursor(self):
        data = bytearray(process_ddb_with_objects([[
            entry(120, 0, 0, 22),
        ]], b"\xfc"))
        data[12:14] = (0x8400 + len(data)).to_bytes(2, "little")
        data.extend((0x8400 + len(data) + 2).to_bytes(2, "little"))
        data.extend(message_bytes(b"a brass key."))
        data[32:34] = (0x8400 + len(data)).to_bytes(2, "little")
        stream = message_bytes(b"You see _")
        for profile in ("english", "spanish"):
            original = run_v3_original(bytes(data), profile=profile, xmessages=stream)
            self.assertTrue(original.output.startswith(b"You see "))
            self.assertIn(b"brass key", original.output)
            result = run_interpreter(
                bytes(data), v3_text_only=True,
                language_profile=profile, xmessages=stream,
            )
            self.assertIn(original.output, result[0])
            self.assertNotIn(b"ERROR", result[0])

    def test_shared_dictionary_no_newline_and_switching_back_to_ddb_messages(self):
        data = with_tokens(process_ddb([[
            entry(120, 0, 0, 38, 0, 120, 0, 0, 38, 0, 22),
        ]]))
        tokens = tokens_from_ddb(data)
        self.assertEqual(tokens, (b"\0", b"MARKED"))
        stream, _ = build_xmessages({"test": "MARKED"}, tokens)
        self.assertEqual(stream, b"\x7f\xf5")
        for profile in ("english", "spanish"):
            original = run_v3_original(data, profile=profile, xmessages=stream)
            self.assertEqual(original.output, b"MARKEDMARK.\rMARKEDMARK.\r")
            for raster in (False, True):
                result = run_interpreter(
                    data, v3_text_only=not raster, v3_raster=raster,
                    language_profile=profile, xmessages=stream,
                )
                self.assertEqual(result[0].count(b"MARKEDMARK."), 2)
                self.assertNotIn(b"ERROR", result[0])

    def test_message_can_cross_a_physical_ram_bank_boundary(self):
        initial = xmes_ddb()
        offset = 16384 - len(initial) - 3
        data = xmes_ddb(offset)
        self.assertEqual(len(initial), len(data))
        stream = b"\xf5" * offset + message_bytes(b"Across RAM banks.")
        for raster in (False, True):
            result = run_interpreter(
                data, v3_text_only=not raster, v3_raster=raster,
                xmessages=stream,
            )
            self.assertIn(b"Across RAM banks.", result[0])
            self.assertNotIn(b"ERROR", result[0])

    def test_matches_original_in_both_v3_builds_and_languages(self):
        for profile in ("english", "spanish"):
            for raster in (False, True):
                for offset in (0, 0x123, 0x4100, 0x8100, 0xC100):
                    for indirect in (False, True):
                        with self.subTest(profile=profile, raster=raster,
                                          offset=offset, indirect=indirect):
                            data = xmes_ddb(offset, indirect=indirect)
                            stream = b"\xf5" * offset + message_bytes(b"External text.\r")
                            original = run_v3_original(data, profile=profile, xmessages=stream)
                            result = run_interpreter(
                                data, language_profile=profile,
                                v3_text_only=not raster, v3_raster=raster,
                                xmessages=stream, capture_flags=True,
                            )
                            self.assertIn(b"External text.", result[0])
                            self.assertNotIn(b"ERROR", result[0])
                            self.assertEqual(result[4][90:92], original.flags[90:92])

    def test_missing_bad_offset_unterminated_and_overlong_data_fail_explicitly(self):
        for stream, offset in ((None, 0), (b"\xf5", 1), (b"\xbe", 0),
                               (message_bytes(b"A" * 512), 0)):
            with self.subTest(size=None if stream is None else len(stream), offset=offset):
                result = run_interpreter(
                    xmes_ddb(offset), v3_text_only=True,
                    xmessages=stream, capture_flags=True,
                )
                self.assertIn(b"XMES DATA ERROR", result[0])
                self.assertEqual(result[4][90:92], bytes(2))

    def test_empty_and_511_character_messages(self):
        for text in (b"", b"A" * 511):
            result = run_interpreter(
                xmes_ddb(), v3_text_only=True, xmessages=message_bytes(text),
                capture_flags=True, auto_more=True,
            )
            self.assertNotIn(b"ERROR", result[0])
            self.assertEqual(result[4][90:92], b"\1\0")


class MessageToolsTests(unittest.TestCase):
    def test_offsets_newlines_and_raw_font_codes(self):
        packed, records = build_xmessages({"one": "Hello\n", "two": [14, 65, 15, 65]})
        self.assertEqual(decode_message(packed, records[0]["offset"]), b"Hello\r")
        self.assertEqual(decode_message(packed, records[1]["offset"]), b"\x0eA\x0fA")
        self.assertEqual(records[1]["low"], len(message_bytes(b"Hello\r")))
        self.assertEqual(records[1]["high"], 0)

    def test_limits_and_missing_tokens(self):
        for messages in ({}, {"bad": "x" * 512}, {"bad": [True]}, {"bad": "\u2603"},
                         {str(i): "x" * 511 for i in range(129)}):
            with self.subTest(messages=list(messages)[:2]):
                self.assertRaises(XMessageError, build_xmessages, messages)
        for data, offset, tokens in (
            (b"\xf5", 1, ()), (b"\0", 0, ()), (b"\x7e\xf5", 0, (b"", b"A")),
            (b"\x7f\xf5", 0, (b"", b"A" * 512)),
        ):
            self.assertRaises(XMessageError, decode_message, data, offset, tokens)

    def test_exact_64k_file_and_offsets_remain_representable(self):
        packed, records = build_xmessages({str(i): "x" * 511 for i in range(128)})
        self.assertEqual(len(packed), 65536)
        self.assertEqual(records[-1]["offset"], 65024)
        self.assertEqual(decode_message(packed, 65024), b"x" * 511)

    def test_all_assets_share_capacity_and_leave_only_real_gaps(self):
        layout = plan_assets(30000, 10000, (4, 6, 7), graphics_after_ddb=True,
                             xmessages_size=9000)
        self.assertEqual(layout.free_bytes, 152)
        self.assertEqual(sum(gap.length for gap in layout.free_ranges), 152)
        self.assertEqual(layout.xmessages[0].bank, 7)
        self.assertEqual(layout.xmessages[0].bank_offset, 7232)
        self.assertRaises(MemoryMapError, plan_assets, 30000, 10000, (4, 6, 7),
                          graphics_after_ddb=True, xmessages_size=10000)
        self.assertRaises(MemoryMapError, plan_assets, 30000, 10000, (4, 6, 7),
                          xmessages_size=1)


if __name__ == "__main__":
    unittest.main()
