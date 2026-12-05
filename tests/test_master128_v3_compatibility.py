"""Remaining bounded gameplay checks against the supplied Spectrum V3 CPUs.

These extend the separate V3 builds, not the frozen V2+ compatibility surface.
Text fixtures stay below either machine's line width: a stubbed reference
renderer cannot be evidence about wrapping, cursor movement or editor timing.
"""

import unittest

from tests.spectrum_v3_original import run_v3_original
from tests.test_master128_list_objects import listing_ddb
from tests.test_master128_original_doall import probe_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb, with_vocabulary
from tests.test_master128_v3_behaviour import Probe, compare_probe, v3, visible_output


def list_probes():
    descriptions = (b"An orb.", b"A gem.", b"The box.", b"Coins.")
    for action in ((60,), (74, 0), (74, 255), (202, 80)):
        for mode in (0x25, 0x65, 0xA5, 0xE5):
            for count in (0, 1, 2, 4):
                yield Probe(
                    f"listing {action} mode={mode} count={count}",
                    listing_ddb(
                        descriptions, version=3, action=action, mode=mode,
                        count=count, prefix=(51, 80, 0),
                    ),
                    tuple(range(51, 60)), compare_output=True,
                )
    for location in (1, 252, 253, 254):
        yield Probe(
            f"LISTAT position {location}",
            listing_ddb(descriptions, version=3, action=(74, location),
                        positions=(location, 0, location, 0)),
            tuple(range(51, 60)), compare_output=True,
        )


VOCABULARY = [
    (b"GET", 70, 0), (b"DROP", 71, 0), (b"SAY", 72, 0),
    (b"ORB", 100, 2), (b"GEM", 101, 2),
    (b"RED", 10, 3), (b"QUICK", 20, 1), (b"IN", 5, 4),
    # Only documented vocabulary classes 0..6: type 7 would exercise the
    # originals' unchecked out-of-range dispatch rather than valid grammar.
    (b"THEN", 2, 5), (b"IT", 1, 6),
    (b"NORTH", 3, 2), (b"SHINY", 11, 3),
    (b"COGE", 240, 0), (b"COGER", 73, 0),
]
PARSER_FLAGS = (33, 34, 35, 36, 43, 44, 45, 46, 47, 53)


def parser_probes():
    for seed in (0, 0xCF, 0xFF):
        for line in (
            b"IN ORB", b"GET UNKNOWN", b"UNKNOWN GET ORB",
            b"GET ORB UNKNOWN", b"IN GET ORB", b"GET IN ORB",
            b"GET ORB IN GEM", b"GET ORB QUICK", b"GET RED ORB",
            b"GET ORB RED", b"UNKNOWN", b"ORB", b"GET GET ORB",
            b"IT", b"GET IT", b"GET ORB IN IT", b"NORTH",
            b"NORTH UNKNOWN", b"NORTH GET UNKNOWN", b"NORTH GET ORB",
            b"GET NORTH UNKNOWN",
            b"GET QUICK ORB", b"GET RED SHINY ORB", b"GET ORB GEM",
            b"COGELO", b"COGERLO",
        ):
            data = with_vocabulary(process_ddb([[
                entry(51, 46, 100, 51, 47, 255, 51, 53, seed,
                      73, 0, 22),
                entry(22),
            ]]), VOCABULARY)
            yield Probe(f"parser {line!r} seed={seed}", data, PARSER_FLAGS,
                        lines=(line,))
    # Copy each sentence's parser-owned flags before parsing its queued clause.
    for separator in (b" THEN ", b", ", b". "):
        data = with_vocabulary(process_ddb([[
            entry(51, 53, 0xCF, 73, 0),
            entry(125, 53, 90, 125, 33, 91, 125, 34, 92, 73, 0),
            entry(125, 53, 93, 125, 33, 94, 125, 34, 95, 22),
        ]]), VOCABULARY)
        yield Probe(
            f"queued parser {separator!r}", data, tuple(range(90, 96)),
            lines=(b"GET UNKNOWN IN ORB" + separator + b"DROP GEM",),
        )
    for line in (b'SAY "GET UNKNOWN IN ORB"', b'SAY "DROP GEM"',
                 b'SAY "UNKNOWN"', b"SAY"):
        data = with_vocabulary(process_ddb([
            [entry(51, 46, 100, 51, 47, 255, 51, 53, 0xCF, 75, 1, 22)],
            [entry(73, 0, 22), entry(73, 1, 51, 92, 1, 22),
             entry(114, 51, 90, 1, 22), entry(115, 51, 91, 1, 22)],
        ]), VOCABULARY)
        yield Probe(f"secondary parser flags {line!r}", data,
                    PARSER_FLAGS + (90, 91, 92), lines=(line,))


def flag_probes():
    for destination in (33, 34, 38, 43, 44, 45, 50, 51, 53, 59, 80):
        for opcode, operands in (
            (47, (destination,)), (48, (destination,)),
            (49, (destination, 1)), (50, (destination, 1)),
            (51, (destination, 2)),
        ):
            # Avoid invalid HERE writes here; unchecked original errors are
            # not evidence for reproducing unsafe native memory accesses.
            if destination == 38 and opcode == 47:
                continue
            for indirect in (False, True):
                instruction = (opcode | 128, 81, *operands[1:]) if indirect else (
                    opcode, *operands)
                data = bytearray(process_ddb([[
                    entry(51, 81, destination, 51, destination, 1, *instruction,
                          125, destination, 90, 22),
                ]]))
                data[4] = 3
                yield Probe(f"flag write {opcode} F{destination} indirect={indirect}",
                            bytes(data), (destination, 90))
    for destination, initial in ((33, 70), (34, 100)):
        for opcode, tail, expected in ((47, (), 255), (48, (), 0),
                                       (49, (1,), initial + 1),
                                       (50, (1,), initial - 1), (51, (2,), 2)):
            # Verb zero is the original process-table terminator, not a valid
            # response row. Test CLEAR/SET by rejecting the old cached word.
            matched = initial if expected in (0, 255) else expected
            data = process_ddb([
                [entry(51, 33, 70, 51, 34, 100, 75, 1, 22)],
                [entry(opcode, destination, *tail),
                 entry(51, 90, 1, 22,
                       verb=matched if destination == 33 else 70,
                       noun=matched if destination == 34 else 100),
                 entry(51, 91, 1, 22)],
            ])
            yield Probe(f"immediate entry matching {opcode} F{destination}",
                        data, (33, 34, 90, 91))


def doall_probes():
    for operand in ((85, 252), (85, 253), (85, 254), (213, 80)):
        for nested in (False, True):
            yield Probe(
                f"DOALL special {operand} nested={nested}",
                v3(probe_ddb(
                    operand=operand, prefix=(51, 80, 254), nested=nested,
                    positions=(254, 253, 252), attributes=(1, 2, 4),
                )),
                tuple(range(100, 110)) + tuple(range(120, 130))
                + tuple(range(140, 150)) + (10, 53),
            )


class RemainingV3CompatibilityTests(unittest.TestCase):
    def test_reference_landmarks_make_the_new_observations_nonvacuous(self):
        for profile in ("english", "spanish"):
            empty = run_v3_original(listing_ddb(
                version=3, count=0, action=(74, 0), mode=0xE5,
            ), profile=profile)
            self.assertEqual(empty.output, b"EMPTY")
            self.assertEqual(empty.flags[53], 0x65)
            selected = {probe.name: probe for probe in parser_probes()}
            for line, words, status in (
                (b"NORTH UNKNOWN", (3, 3), 0),
                (b"NORTH GET UNKNOWN", (70, 3), 32),
                (b"GET NORTH UNKNOWN", (70, 3), 32),
            ):
                probe = selected[f"parser {line!r} seed=0"]
                result = run_v3_original(probe.data, profile=profile, lines=probe.lines)
                self.assertEqual(tuple(result.flags[33:35]), words)
                self.assertEqual(result.flags[53], status)
            probe = selected["parser b'GET RED SHINY ORB' seed=0"]
            result = run_v3_original(probe.data, profile=profile, lines=probe.lines)
            self.assertEqual((result.flags[35], result.flags[45]),
                             (10 if profile == "english" else 255, 255))
            for probe in parser_probes():
                if probe.name.startswith("queued"):
                    result = run_v3_original(probe.data, profile=profile, lines=probe.lines)
                    self.assertEqual(tuple(result.flags[90:96]),
                                     (0xFF, 70, 100, 0xCF, 71, 101))
            for probe in flag_probes():
                if probe.name.startswith("immediate entry matching"):
                    result = run_v3_original(probe.data, profile=profile)
                    expected = ((0, 1) if any(
                        f"matching {opcode} " in probe.name for opcode in (47, 48)
                    ) else (1, 0))
                    self.assertEqual(tuple(result.flags[90:92]), expected)

    def test_older_database_list_output_is_preserved_in_v3_builds(self):
        for version in (1, 2):
            for profile in ("english", "spanish"):
                for build in ("v3text", "v3raster"):
                    with self.subTest(version=version, language=profile, build=build):
                        data = listing_ddb(version=version, count=0, action=(74, 0))
                        output = run_interpreter(
                            data, language_profile=profile, keys=b"",
                            v3_text_only=build == "v3text", v3_raster=build == "v3raster",
                        )[0]
                        self.assertEqual(visible_output(output), b"EMPTY\r")

    def test_older_parser_paths_remain_equal_to_the_frozen_build(self):
        selected = {probe.name: probe for probe in parser_probes()}
        for line in (b"NORTH UNKNOWN", b"NORTH GET UNKNOWN", b"GET RED SHINY ORB"):
            probe = selected[f"parser {line!r} seed=0"]
            data = bytes((2,)) + probe.data[1:]
            keys = line + b"\r"
            for profile in ("english", "spanish"):
                expected = run_interpreter(
                    data, language_profile=profile, keys=keys, capture_flags=True,
                )[4]
                for build in ("v3text", "v3raster"):
                    actual = run_interpreter(
                        data, language_profile=profile, keys=keys, capture_flags=True,
                        v3_text_only=build == "v3text", v3_raster=build == "v3raster",
                    )[4]
                    self.assertEqual(tuple(actual[i] for i in PARSER_FLAGS),
                                     tuple(expected[i] for i in PARSER_FLAGS))

    def test_remaining_v3_cases_match_the_spectrum_in_both_languages(self):
        for factory in (list_probes, parser_probes, flag_probes, doall_probes):
            for probe in factory():
                for build in ("v3text", "v3raster"):
                    for profile in ("english", "spanish"):
                        with self.subTest(case=probe.name, build=build, language=profile):
                            self.assertEqual(compare_probe(probe, profile, build), [])


if __name__ == "__main__":
    unittest.main()
