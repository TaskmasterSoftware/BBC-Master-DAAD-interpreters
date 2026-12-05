"""Same-DDB Spectrum V3 comparisons for V2+, V3 text and V3 raster builds."""

from dataclasses import dataclass
import unittest

from tests.spectrum_v3_original import run_v3_original
from tests.spectrum_original import run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_original_doall import probe_ddb
from tests.test_master128_original_end_quit import modal_ddb
from tests.test_master128_original_object_failures import (
    carry_limit_ddb, marked_messages, recursive_weight_ddb, remove_capacity_ddb,
)
from tests.test_master128_process_loop import entry, process_ddb, with_vocabulary
from tests.test_master128_putin import putin_ddb
from tests.test_master128_ram_snapshot import snapshot_fixture
from tests.test_master128_object_action_input import custom_system_message
from tests.test_master128_synonym import synonym_fixture


@dataclass(frozen=True)
class Probe:
    name: str
    data: bytes
    flags: tuple[int, ...]
    lines: tuple[bytes, ...] = ()
    confirmations: tuple[bytes, ...] = ()
    compare_output: bool = False


def v3(data):
    result = bytearray(data)
    result[0] = 3
    return bytes(result)


def visible_output(raw):
    """Remove MOS commands/parameters, retaining text and logical newlines."""
    result = bytearray()
    index = 0
    parameters = {17: 1, 18: 2, 19: 5, 22: 1, 23: 9, 25: 5, 28: 4, 31: 2}
    while index < len(raw):
        value = raw[index]
        index += 1
        if value in parameters:
            index += parameters[value]
        elif value in (10, 13) or value >= 32:
            result.append(value)
    return bytes(result).replace(b"\n\r", b"\r")


def probes():
    state = tuple(range(100, 110)) + tuple(range(120, 130)) + tuple(range(140, 150))
    for name, options in (
        ("DOALL literal", {}),
        ("DOALL HERE changed during loop",
         dict(prefix=(37, 7), operand=(85, 255), change=(37, 8),
              positions=(252, 7, 8))),
        ("DOALL indirect flag changed",
         dict(prefix=(51, 20, 7), operand=(213, 20), change=(51, 20, 8),
              positions=(252, 7, 8))),
        ("DOALL Flag 50 changed",
         dict(change=(51, 50, 8), positions=(252, 7, 8))),
        ("DOALL empty", dict(positions=(252, 8, 8))),
        ("DOALL exclusions", dict(exclude=True)),
        ("DOALL nested process", dict(nested=True)),
    ):
        yield Probe(name, v3(probe_ddb(**options)), state + (10, 53))

    for opcode, name in ((40, "GET"), (39, "REMOVE"), (91, "TAKEOUT")):
        for limit in ("count", "weight", "both", "neither"):
            count = 1 if limit in ("count", "both") else 10
            weight = 1 if limit in ("weight", "both") else 100
            positions = (253 if opcode == 39 else 3 if opcode == 91 else 0,
                         254, 252, 0)
            body = (opcode, 0, 3) if opcode == 91 else (opcode, 0)
            data = object_ddb([
                [entry(93, count, weight, 51, 1, 1, 75, 1, 51, 92, 1, 22)],
                [entry(*body, 51, 90, 1, 22), entry(51, 91, 1, 22)],
            ], positions, attributes=(0x81, 2, 0, 0x40),
                extra=((0, 0),) * 4)
            data = bytearray(data)
            data[4] = 4  # Container 3 is also a valid location operand.
            yield Probe(f"{name} {limit} limit", marked_messages(data),
                        (1, *range(51, 60), 90, 91, 92), compare_output=True)

    for opcode, name in ((31, "AUTOG"), (32, "AUTOD"), (33, "AUTOW"),
                         (34, "AUTOR"), (104, "AUTOP"), (105, "AUTOT")):
        for noun in (100, 150, 255):
            operands = (opcode, 2) if opcode in (104, 105) else (opcode,)
            data = object_ddb([
                [entry(93, 10, 100, 51, 34, noun, 51, 35, 255,
                       75, 1, 51, 92, 1, 22)],
                [entry(*operands, 51, 90, 1, 22), entry(51, 91, 1, 22)],
            ], (1, 252, 0), attributes=(0x81, 0, 0x40),
                extra=((0, 0),) * 3,
                names=[(100, 255), (101, 255), (102, 255)])
            yield Probe(f"{name} remote noun {noun}", marked_messages(data),
                        (1, *range(51, 60), 90, 91, 92), compare_output=True)

    for reply in (b"Y", b"N", b" Y"):
        data = v3(modal_ddb([
            [entry(75, 1, 51, 82, 1, 22)],
            [entry(20, 114, 51, 80, 1, 22), entry(51, 81, 1, 22)],
        ]))
        yield Probe(f"QUIT reply {reply!r}", data, (80, 81, 82),
                    confirmations=(reply,))

    # END's affirmative response revisits Process 0; a retained marker makes
    # warm versus cold replay observable without infinite confirmation input.
    data = v3(modal_ddb([[
        entry(13, 90, 1, 51, 91, 1, 22),
        entry(51, 90, 1, 37, 2, 21, 51, 92, 1, 22),
    ]], positions=(254,)))
    data = bytearray(data)
    data[4] = 3
    yield Probe("END warm replay", bytes(data), (38, 90, 91, 92),
                confirmations=(b"Y", b"N"))
    data = v3(modal_ddb([[entry(23)]], overrides={15: b"[OK]"}))
    yield Probe("OK newline", data, (), compare_output=True)

    for limit in (0, 90, 255):
        yield Probe(f"RAMLOAD snapshot {limit}",
                    snapshot_fixture(limit, version=3),
                    tuple(range(256)))
    data = process_ddb([
        [entry(75, 1, 51, 94, 99, 22)],
        [entry(63, 255, 51, 90, 77, 22),
         entry(114, 51, 91, 1, 22),
         entry(115, 51, 92, 1, 22)],
    ])
    yield Probe("RAMLOAD without snapshot", data, tuple(range(89, 95)))

    for opcode, name in ((71, "ADD"), (72, "SUB")):
        for a, b in ((250, 20), (20, 250), (0, 255), (255, 0)):
            data = process_ddb([[entry(51, 80, a, 51, 81, b,
                                      opcode, 80, 81, 22)]])
            yield Probe(f"{name} {a} into {b}", data, (80, 81))
    for verb, noun in ((20, 30), (255, 255)):
        yield Probe(f"SYNONYM {verb} {noun}",
                    synonym_fixture(verb, noun, version=3),
                    (33, 34, 200, 201, 202), lines=(b"MATCH ON",))
        for preset in ((), (51, 89, 1)):
            data = process_ddb([
                [entry(51, 33, 10, 51, 34, 11, 75, 1, 22)],
                [entry(*preset, 36, verb, noun, 114, 51, 90, 1, 22),
                 entry(115, 51, 91, 1, 22)],
            ])
            yield Probe(f"SYNONYM isolated {verb} {noun} done={bool(preset)}",
                        data, (33, 34, 90, 91))
    for words in (b"IN ORB", b"GET UNKNOWN", b"UNKNOWN ORB", b"GET ORB"):
        data = with_vocabulary(process_ddb([[
            entry(73, 0, 22), entry(22),
        ]]), [(b"GET", 70, 0), (b"ORB", 100, 2), (b"IN", 5, 4)])
        yield Probe(f"PARSE {words.decode()}", data,
                    tuple(range(33, 37)) + (43, 44, 45, 53), lines=(words,))
    data = with_vocabulary(process_ddb([
        [entry(75, 1, 22)],
        [entry(73, 0, 22), entry(114, 51, 90, 1, 22),
         entry(115, 51, 91, 1, 22)],
    ]), [(b"GET", 70, 0), (b"ORB", 100, 2)])
    yield Probe("PARSE successful ISDONE", data, (90, 91), lines=(b"GET ORB",))
    for opcode, name, operands in (
        (47, "SET", (80,)), (48, "CLEAR", (80,)),
        (49, "PLUS", (80, 20)), (50, "MINUS", (80, 255)),
        (51, "LET", (80, 173)),
    ):
        data = process_ddb([[entry(51, 80, 250, opcode, *operands, 22)]])
        yield Probe(name, data, (80,))
    for alt in (0, 2):
        data = process_ddb([[entry(
            51, 53, alt, 51, 91, 1, 51, 59, 0,
            58, 0, 51, 90, 1, 22,
        ), entry(51, 90, 2, 22)]])
        yield Probe(f"HASAT alternate-bank flag {alt}", data, (90,))
    for positions in ((), (254, 253, 0)):
        data = object_ddb([[entry(51, 1, 7, 127, 51, 90, 1, 22)]],
                          positions)
        yield Probe(f"RESET {len(positions)} objects", data, (1, 90))


def extended_probes():
    """Exercise control flow and weight edges beyond the original audit."""
    for nested in (False, True):
        for opcode in (40, 91):
            for count, weight, weights in (
                (0, 0, (1, 1, 1)),
                (0, 1, (2, 0, 1)),
                (2, 2, (1, 1, 1)),
            ):
                data = carry_limit_ddb(
                    opcode, count_limit=count, weight_limit=weight,
                    weights=weights, nested=nested,
                )
                yield Probe(f"carrying DOALL {opcode} {count}/{weight} nested={nested}",
                            v3(data), (1, 10, 11, 12, 13, *range(50, 60)),
                            lines=(b"GET ORB THEN DROP GEM", b"LOOK GEM"),
                            compare_output=True)
        data = remove_capacity_ddb(nested=nested)
        yield Probe(f"REMOVE DOALL count limit nested={nested}", v3(data),
                    (1, 10, 11, 12, 13, *range(50, 60)),
                    lines=(b"GET ORB THEN DROP GEM", b"LOOK GEM"),
                    compare_output=True)

    for positions, weights, target, location, limit in (
        ((254, 0, 1), (0x41, 4, 1), 2, 1, 5),
        ((254, 0, 1), (0x41, 4, 1), 2, 1, 6),
        ((254, 0, 1, 2), (0x41, 4, 0x41, 4), 2, 1, 9),
        ((254, 0, 1, 2), (0x41, 4, 0x41, 4), 2, 1, 10),
    ):
        data = recursive_weight_ddb(
            40, positions, weights, target=target, location=location,
            weight_limit=limit,
        )
        yield Probe(f"GET recursive weight {positions} limit={limit}", v3(data),
                    (1, *range(51, 60)), lines=(b"GET ORB",),
                    compare_output=True)
    for positions, weights, target, container in (
        ((254, 0), (0x41, 4), 1, 0),
        ((253, 0), (0x41, 4), 1, 0),
        ((254, 0, 1), (0x41, 0x41, 4), 2, 1),
    ):
        data = recursive_weight_ddb(
            91, positions, weights, target=target, location=0,
            weight_limit=1, container=container,
        )
        yield Probe(f"TAKEOUT carried container {positions}", v3(data),
                    (1, *range(51, 60)), lines=(b"GET ORB",),
                    compare_output=True)

    data = object_ddb([
        [entry(75, 1, 22)],
        [entry(85, 7, 114, 49, 80, 1, 22),
         entry(115, 49, 81, 1, 22)],
    ], (252, 7, 7), attributes=(0, 1, 2), extra=((0, 0),) * 3)
    yield Probe("DOALL body is already done", v3(data), (50, 80, 81))

    for initial in (b"yes", b"Yes"):
        for reply in (b"Y", b" Y", b"NO"):
            data = modal_ddb([
                [entry(75, 1, 22)],
                [entry(20, 114, 51, 80, 1, 22),
                 entry(115, 51, 81, 1, 22)],
            ], overrides={30: initial})
            yield Probe(f"QUIT custom initial {initial!r} reply={reply!r}",
                        v3(data), (80, 81), confirmations=(reply,))

    words = [(b"SAY", 70, 0), (b"LOOK", 71, 0), (b"ORB", 100, 2)]
    for line in (b"LOOK ORB", b"UNKNOWN"):
        data = with_vocabulary(process_ddb([
            [entry(75, 1, 22)],
            [entry(73, 0, 51, 92, 1, 22),
             entry(114, 51, 90, 1, 22), entry(115, 51, 91, 1, 22)],
        ]), words)
        yield Probe(f"PARSE main completion {line!r}", data,
                    (90, 91, 92), lines=(line,))
    for line in (b'SAY "LOOK ORB"', b'SAY "UNKNOWN"', b"SAY"):
        data = with_vocabulary(process_ddb([
            [entry(75, 1, 22)],
            [entry(73, 0, 22), entry(73, 1, 51, 92, 1, 22),
             entry(114, 51, 90, 1, 22), entry(115, 51, 91, 1, 22)],
        ]), words)
        yield Probe(f"PARSE secondary completion {line!r}", data,
                    (90, 91, 92), lines=(line,))

    for source, destination in (
        (0, 0), (0, 255), (0, 1), (1, 1), (1, 255),
        (0, 2), (0, 251), (0, 252), (0, 253), (0, 254), (252, 252),
    ):
        data = object_ddb([
            [entry(93, 10, 100, 75, 1, 22)],
            [entry(91, 0, destination, 51, 90, 1, 22)],
        ], (source, 0), attributes=(1, 0x40), extra=((0, 0),) * 2)
        yield Probe(f"TAKEOUT source={source} destination={destination}",
                    marked_messages(v3(data)), (1, 90, *range(51, 60)),
                    compare_output=True)
    for source, destination in (
        (254, 2), (254, 252), (254, 255), (253, 2), (0, 2), (1, 2),
    ):
        data = putin_ddb(source, destination, room_count=3, version=3)
        data = custom_system_message(data, 44, b"INSIDE ")
        data = custom_system_message(data, 51, b".")
        yield Probe(f"PUTIN source={source} destination={destination}", data,
                    (1, *range(51, 60)), compare_output=True)


def compare_probe(probe, profile, build="v3text"):
    original = run_v3_original(
        probe.data, profile=profile, lines=probe.lines,
        confirmations=probe.confirmations,
    )
    keys = b"".join(line + b"\r" for line in (*probe.lines, *probe.confirmations))
    result = run_interpreter(
        probe.data, keys=keys, capture_flags=True, capture_objects=True,
        language_profile=profile, v3_text_only=(build == "v3text"),
        v3_raster=(build == "v3raster"),
    )
    output, flags, objects = result[0], result[4], result[5][:probe.data[3]]
    if b"BAD DDB" in output or b"UNSUPPORTED" in output:
        raise AssertionError(f"invalid native probe: {output[-100:]!r}")
    if original.game_error is not None or b"GAME ERROR" in output:
        raise AssertionError(f"unexpected game error in {probe.name}")
    differences = []
    for index in probe.flags:
        if original.flags[index] != flags[index]:
            differences.append(f"F{index}: {original.flags[index]} / {flags[index]}")
    if original.objects != objects:
        differences.append(f"objects: {original.objects.hex()} / {objects.hex()}")
    if probe.compare_output and original.output != output:
        native_text = visible_output(output)
        # The reference replaces the editor, while BBC executes its own
        # prompt and input echo. Remove only each exact supplied transcript,
        # not newlines produced by action messages.
        for line in probe.lines:
            native_text = native_text.replace(b"\r> " + line.upper() + b"\r", b"", 1)
        if original.output != native_text:
            differences.append(f"text: {original.output!r} / {native_text!r}")
    return differences


class V3BehaviourComparisonTests(unittest.TestCase):
    def test_selected_v2_controls_agree_with_the_original_v3_flags(self):
        controls = {
            "DOALL literal", "GET both limit", "TAKEOUT both limit",
            "QUIT reply b'Y'", "END warm replay", "OK newline",
            "PARSE successful ISDONE",
        }
        for probe in probes():
            if probe.name not in controls:
                continue
            with self.subTest(probe=probe.name):
                data = bytearray(probe.data)
                data[0] = 2
                old = run_original(bytes(data), lines=probe.lines,
                                   confirmations=probe.confirmations)
                new = run_v3_original(probe.data, lines=probe.lines,
                                      confirmations=probe.confirmations)
                self.assertEqual(
                    bytes(old.flags[i] for i in probe.flags),
                    bytes(new.flags[i] for i in probe.flags),
                )
                self.assertEqual(old.objects, new.objects)
                if probe.compare_output:
                    self.assertEqual(old.output, new.output)

    def test_original_v3_behaviour_in_all_six_native_builds(self):
        for build in ("v2plus", "v3text", "v3raster"):
            for probe in (*probes(), *extended_probes()):
                for profile in ("english", "spanish"):
                    with self.subTest(build=build, language=profile, probe=probe.name):
                        differences = compare_probe(probe, profile, build)
                        if probe.name.startswith("RESET "):
                            # Preserve the documented native RESET policy.
                            expected = (
                                ["F1: 7 / 0", "F90: 0 / 1"]
                                if probe.name == "RESET 0 objects" else ["F1: 8 / 1"]
                            )
                            self.assertEqual(differences, expected)
                        else:
                            self.assertEqual(differences, [],
                                             "original Spectrum V3 compatibility")


if __name__ == "__main__":
    unittest.main()
