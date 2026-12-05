"""Same-DDB comparison with the supplied original English Spectrum interpreter."""

import re
import unittest

from tests.spectrum_original import run_original
from tests.test_master128_current_object import object_ddb
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_object_action_input import custom_system_message
from tests.test_master128_process_loop import entry, with_vocabulary


# Action, operands, direct failure messages, DOALL location/failure messages.
CASES = (
    ("GET", (40, 0), (26,), 1, (26,)),
    ("WEAR", (42, 0), (28,), 0, (49,)),
    ("REMOVE", (39, 0), (23,), 0, (50,)),
    ("PUTIN", (90, 0, 2), (28,), 0, (49,)),
    ("TAKEOUT", (91, 0, 2), (52, 51), 0, (45, 51)),
)
EVENTS = re.compile(rb"\[(?:BEGIN|SM\d+|RETURN|FRESH|QUEUED|UNREACHABLE|SUCCESS)\]")
LINES = (b"GET ORB THEN DROP GEM", b"LOOK GEM")


def failure_ddb(action, location, *, loop=False, nested=False,
                explicit_done=False):
    """A valid uncompressed V2 DDB, identical on both CPUs.

    Flags 10/11 count queued/fresh clauses, 12 counts attempted objects, and
    13 detects execution after an action that should have terminated its entry.
    Removing the failing action in the control proves the queue is really used.
    """
    opcode, *arguments = action
    operation = (22,) if explicit_done else action
    # Dispatch on the iterated nouns and use literal action operands so both
    # objects fail independently. Flag 50 is the search location on both CPUs.
    actions = [
        entry(54, 0, 85, location, verb=70),
        *(
            entry(49, 12, 1, opcode, obj, *arguments[1:],
                  49, 13, 1, 54, 8, verb=70, noun=100 + obj)
            for obj in (0, 1)
        ),
    ] if loop else [
        entry(54, 0, 49, 12, 1, *operation,
              49, 13, 1, 54, 8, verb=70),
    ]
    body = [
        entry(73, 0),
        *actions,
        entry(49, 10, 1, 54, 9, 22, verb=71, noun=101),
        entry(49, 11, 1, 54, 10, 22, verb=72, noun=101),
        entry(22),
    ]
    processes = [
        [entry(93, 10, 10, 75, 1, 54, 1, 75, 1, 22)],
        [entry(75, 2), entry(22)] if nested else body,
    ]
    if nested:
        processes.append(body)
    positions = (location, location, 252) if loop else (1, 0, 252)
    data = object_ddb(
        processes, positions, version=2,
        attributes=(0, 0, 0x40), extra=((0, 0),) * 3,
        names=[(100, 255), (101, 255), (102, 255)],
    )
    data = with_vocabulary(data, [
        (b"GET", 70, 0), (b"ORB", 100, 2), (b"THEN", 2, 5),
        (b"DROP", 71, 0), (b"GEM", 101, 2), (b"LOOK", 72, 0),
    ])
    return marked_messages(data)


def marked_messages(data):
    """Identify action results independently of platform screen rendering."""
    for index in range(53):
        data = custom_system_message(data, index, f"[SM{index}]".encode())
    for index, text in (
        (0, b"[BEGIN]"), (1, b"[RETURN]"), (8, b"[UNREACHABLE]"),
        (9, b"[QUEUED]"), (10, b"[FRESH]"), (11, b"[SUCCESS]"),
        *((index, b"") for index in (2, 3, 4, 5, 33)),
    ):
        data = custom_system_message(data, index, text)
    return data


def carry_limit_ddb(opcode, *, count_limit=10, weight_limit=10,
                    weights=(1, 1, 1), nested=False, loop=True):
    """Three eligible targets; TAKEOUT's empty, uncarried container is ID 3.

    Literal operands selected by DOALL's nouns avoid assuming that Flag 50
    contains an object number. No recursive/container-carried weight is used.
    Flags 10/11 count queued/fresh clauses, 12 attempts, 13 successful actions.
    """
    location = 0 if opcode == 40 else 3
    actions = [
        entry(54, 0, 85, location, verb=70),
        *(
            entry(49, 12, 1, opcode, obj, *((3,) if opcode == 91 else ()),
                  49, 13, 1, 54, 11, 22, verb=70, noun=100 + obj)
            for obj in range(3)
        ),
    ] if loop else [
        entry(54, 0, 49, 12, 1, opcode, 0, *((3,) if opcode == 91 else ()),
              49, 13, 1, 54, 11, 22, verb=70),
    ]
    body = [
        entry(73, 0),
        *actions,
        entry(49, 10, 1, 54, 9, 22, verb=71, noun=101),
        entry(49, 11, 1, 54, 10, 22, verb=72, noun=101),
        entry(22),
    ]
    processes = [
        [entry(93, count_limit, weight_limit, 75, 1, 54, 1, 75, 1, 22)],
        [entry(75, 2), entry(22)] if nested else body,
    ]
    if nested:
        processes.append(body)
    data = bytearray(object_ddb(
        processes, (location, location, location, 252), version=2,
        attributes=(*weights, 0x40), extra=((0, 0),) * 4,
        names=[(100 + obj, 255) for obj in range(4)],
    ))
    data[4] = 4  # TAKEOUT validates its container ID as a location too.
    data = with_vocabulary(data, [
        (b"GET", 70, 0), (b"ORB", 100, 2), (b"THEN", 2, 5),
        (b"DROP", 71, 0), (b"GEM", 101, 2), (b"LOOK", 72, 0),
    ])
    return marked_messages(data)


def recursive_weight_ddb(opcode, positions, weights, *, target, location,
                        weight_limit, container=None):
    """Carry nested contents into V2 GET/TAKEOUT weight comparisons."""
    count = len(positions)
    arguments = (target,) if container is None else (target, container)
    process_zero = entry(
        37, location, 51, 1, positions.count(254),
        93, 10, weight_limit, 75, 1, 22,
    )
    process_one = [
        entry(73, 0),
        entry(opcode, *arguments, 22, verb=70, noun=100),
    ]
    names = [(101, 255)] * count
    names[target] = (100, 255)
    data = bytearray(object_ddb(
        [[process_zero], process_one], positions, version=2,
        attributes=weights, extra=((0, 0),) * count, names=names,
    ))
    data[4] = max(count, location + 1, (container + 1) if container is not None else 0)
    data = with_vocabulary(data, [
        (b"GET", 70, 0), (b"ORB", 100, 2),
    ])
    return marked_messages(data)


def direct_action_ddb(opcode, position, attributes, *,
                      count_limit=10, weight_limit=10):
    """Run one GET/WEAR/REMOVE branch directly against the original V2 CPU."""
    data = object_ddb(
        [[entry(51, 1, int(position == 254), 93, count_limit, weight_limit,
               opcode, 0, 22)]],
        (position,), version=2, attributes=(attributes,), extra=((0, 0),),
    )
    return marked_messages(data)


def remove_capacity_ddb(*, count_limit=1, loop=True, nested=False):
    """Three wearable worn targets plus one already-carried object.

    Seed Flag 1 to match object 3 on both CPUs (the original harness bypasses
    startup). ABILITY changes only the limit, not that inventory. All weights
    are 1 and strength is 10, isolating the carry-count path.
    """
    actions = [
        entry(54, 0, 85, 253, verb=70),
        *(
            entry(49, 12, 1, 39, obj, 49, 13, 1, 54, 11, 22,
                  verb=70, noun=100 + obj)
            for obj in range(3)
        ),
    ] if loop else [
        entry(54, 0, 49, 12, 1, 39, 0, 49, 13, 1, 54, 11, 22,
              verb=70),
    ]
    body = [
        entry(73, 0),
        *actions,
        entry(49, 10, 1, 54, 9, 22, verb=71, noun=101),
        entry(49, 11, 1, 54, 10, 22, verb=72, noun=101),
        entry(22),
    ]
    processes = [
        [entry(51, 1, 1, 93, count_limit, 10, 75, 1, 54, 1, 75, 1, 22)],
        [entry(75, 2), entry(22)] if nested else body,
    ]
    if nested:
        processes.append(body)
    data = object_ddb(
        processes, (253, 253, 253, 254), version=2,
        attributes=(0x81, 0x81, 0x81, 1), extra=((0, 0),) * 4,
        names=[(100 + obj, 255) for obj in range(4)],
    )
    data = with_vocabulary(data, [
        (b"GET", 70, 0), (b"ORB", 100, 2), (b"THEN", 2, 5),
        (b"DROP", 71, 0), (b"GEM", 101, 2), (b"LOOK", 72, 0),
    ])
    return marked_messages(data)


class OriginalObjectFailureTests(unittest.TestCase):
    def run_pair(self, data):
        """Run identical bytes, including cases with a documented discrepancy."""
        original = run_original(data, LINES)
        output, _, _, _, flags, objects = run_interpreter(
            data, keys=b"\r".join(LINES) + b"\r",
            capture_flags=True, capture_objects=True,
            language_profile="english",
        )
        for error in (b"BAD DDB", b"UNSUPPORTED", b"GAME ERROR"):
            self.assertNotIn(error, output)
        return original, (output, flags, objects[:data[3]])

    def compare(self, data, *, doall_location=None):
        original, (output, flags, objects) = self.run_pair(data)
        # Compare message IDs/order, not machine-specific cursor/line rendering.
        self.assertEqual(EVENTS.findall(output), EVENTS.findall(original.output))
        self.assertEqual(flags[10:14], original.flags[10:14])
        self.assertEqual(flags[1], original.flags[1])
        self.assertEqual(flags[50], original.flags[50])
        if doall_location is not None:
            self.assertEqual(original.flags[50], doall_location)
        self.assertEqual(flags[51], original.flags[51])
        self.assertEqual(flags[54:60], original.flags[54:60])
        self.assertEqual(objects[:data[3]], original.objects)
        return original

    def assert_carry_outcome(self, output, flags, objects, *, location,
                             messages, attempts, successes, selected,
                             selected_weight=1, failed=True, loop=True):
        """Assert each CPU's complete observable result, not just its error."""
        self.assertEqual(EVENTS.findall(output), [
            b"[BEGIN]", *messages, b"[RETURN]",
            b"[FRESH]" if failed else b"[QUEUED]",
        ])
        self.assertEqual(flags[10:14],
                         bytes((not failed, failed, attempts, successes)))
        self.assertEqual(flags[1], successes)
        self.assertEqual(flags[50], location if loop else 0)
        self.assertEqual(flags[51], selected)
        self.assertEqual(flags[54:60],
                         bytes((location, selected_weight, 0, 0, 0, 0)))
        self.assertEqual(objects, bytes(
            [254] * successes + [location] * (3 - successes) + [252]
        ))

    def test_simultaneous_carry_failures_match_v2_weight_first_order(self):
        # Original V2 checks weight before count. A weight failure preserves
        # DOALL; a later count failure cancels it.
        cases = (
            # count, weight, weights, successes, original errors, attempts, last
            (0, 0, (1, 1, 1), 0, (43, 43, 43), 3, 2),
            (1, 1, (1, 1, 1), 1, (43, 43), 3, 2),
            # A later weight-valid target must still reach the count check.
            (0, 1, (2, 1, 1), 0, (43, 27), 2, 1),
        )
        for opcode in (40, 91):
            for nested in (False, True):
                for count, weight, weights, successes, errors, attempts, last in cases:
                    with self.subTest(opcode=opcode, nested=nested,
                                      count=count, weight=weight):
                        location = 0 if opcode == 40 else 3
                        original, native = self.run_pair(carry_limit_ddb(
                            opcode, count_limit=count, weight_limit=weight,
                            weights=weights, nested=nested,
                        ))
                        prefix = [b"[SM36]", b"[SUCCESS]"] * successes
                        self.assert_carry_outcome(
                            original.output, original.flags, original.objects,
                            location=location,
                            messages=prefix + [f"[SM{n}]".encode() for n in errors],
                            attempts=attempts, successes=successes, selected=last,
                        )
                        self.assertEqual(original.lines_read, 2)
                        self.assert_carry_outcome(
                            *native, location=location,
                            messages=prefix + [f"[SM{n}]".encode() for n in errors],
                            attempts=attempts, successes=successes,
                            selected=last, selected_weight=weights[last],
                        )

    def test_direct_simultaneous_failure_matches_v2_weight_first_message(self):
        for opcode in (40, 91):
            for nested in (False, True):
                with self.subTest(opcode=opcode, nested=nested):
                    original, native = self.run_pair(carry_limit_ddb(
                        opcode, count_limit=0, weight_limit=0,
                        nested=nested, loop=False,
                    ))
                    for result in (
                        (original.output, original.flags, original.objects),
                        native,
                    ):
                        self.assert_carry_outcome(
                            *result, location=0 if opcode == 40 else 3,
                            messages=[b"[SM43]"], attempts=1,
                            successes=0, selected=0, loop=False,
                        )
                    self.assertEqual(original.lines_read, 2)

    def test_simultaneous_carry_failures_match_original_spanish_v2(self):
        cases = (
            (40, 0, 0, (1, 1, 1), (b"[SM43]",)),
            (91, 0, 0, (1, 1, 1), (b"[SM43]",)),
            (40, 0, 1, (2, 1, 1), (b"[SM43]", b"[SM27]")),
            (91, 0, 1, (2, 1, 1), (b"[SM43]", b"[SM27]")),
        )
        for opcode, count, weight, weights, expected in cases:
            data = carry_limit_ddb(
                opcode, count_limit=count, weight_limit=weight,
                weights=weights, loop=len(expected) > 1,
            )
            original = run_original(data, LINES, profile="spanish")
            output, _, _, _, flags, objects = run_interpreter(
                data, keys=b"\r".join(LINES)+b"\r", capture_flags=True,
                capture_objects=True, language_profile="spanish",
            )
            self.assertEqual(EVENTS.findall(output), EVENTS.findall(original.output))
            self.assertEqual(
                [event for event in EVENTS.findall(output) if event.startswith(b"[SM")],
                list(expected),
            )
            self.assertEqual(flags[10:14], original.flags[10:14])
            self.assertEqual(flags[1], original.flags[1])
            self.assertEqual(flags[50:60], original.flags[50:60])
            self.assertEqual(objects[:data[3]], original.objects)

    def test_v2_get_counts_nested_carried_and_candidate_weight(self):
        cases = (
            ((254, 0, 1), (0x41, 4, 1), 2, 1, 5, 43),
            ((254, 0, 1), (0x41, 4, 1), 2, 1, 6, 36),
            ((254, 0, 1, 2), (0x41, 4, 0x41, 4), 2, 1, 9, 43),
            ((254, 0, 1, 2), (0x41, 4, 0x41, 4), 2, 1, 10, 36),
        )
        for positions, weights, target, location, limit, message in cases:
            data = recursive_weight_ddb(
                40, positions, weights, target=target, location=location,
                weight_limit=limit,
            )
            for profile in ("english", "spanish"):
                with self.subTest(profile=profile, limit=limit, weights=weights):
                    original = run_original(data, (b"GET ORB",), profile=profile)
                    output, _, _, _, flags, objects = run_interpreter(
                        data, keys=b"GET ORB\r", capture_flags=True,
                        capture_objects=True, language_profile=profile,
                    )
                    self.assertEqual(EVENTS.findall(output),
                                     EVENTS.findall(original.output))
                    self.assertEqual(EVENTS.findall(output), [f"[SM{message}]".encode()])
                    self.assertEqual(objects[:len(positions)], original.objects)
                    self.assertEqual(flags[1], original.flags[1])
                    self.assertEqual(flags[51:60], original.flags[51:60])

    def test_v2_takeout_from_carried_container_does_not_add_weight_twice(self):
        cases = (
            ((254, 0), (0x41, 4), 1, 0, 36),
            ((254, 0, 1), (0x41, 0x41, 4), 2, 1, 43),
        )
        for positions, weights, target, container, message in cases:
            data = recursive_weight_ddb(
                91, positions, weights, target=target, location=0,
                weight_limit=1, container=container,
            )
            for profile in ("english", "spanish"):
                with self.subTest(profile=profile, positions=positions):
                    original = run_original(data, (b"GET ORB",), profile=profile)
                    output, _, _, _, flags, objects = run_interpreter(
                        data, keys=b"GET ORB\r", capture_flags=True,
                        capture_objects=True, language_profile=profile,
                    )
                    self.assertEqual(EVENTS.findall(output),
                                     EVENTS.findall(original.output))
                    self.assertEqual(EVENTS.findall(output),
                                     [f"[SM{message}]".encode()])
                    self.assertEqual(objects[:len(positions)], original.objects)
                    self.assertEqual(flags[1], original.flags[1])
                    self.assertEqual(flags[51:60], original.flags[51:60])

    def test_exact_count_and_weight_limits_succeed_and_keep_queue(self):
        for opcode in (40, 91):
            for nested in (False, True):
                for loop in (False, True):
                    with self.subTest(opcode=opcode, nested=nested, loop=loop):
                        successes = 3 if loop else 1
                        result = self.compare(carry_limit_ddb(
                            opcode, count_limit=successes,
                            weight_limit=successes, nested=nested, loop=loop,
                        ))
                        self.assert_carry_outcome(
                            result.output, result.flags, result.objects,
                            location=0 if opcode == 40 else 3,
                            messages=[b"[SM36]", b"[SUCCESS]"] * successes,
                            attempts=successes, successes=successes,
                            selected=successes - 1, failed=False, loop=loop,
                        )
                        self.assertEqual(result.lines_read, 1)

    def test_direct_failures_match_original(self):
        for name, action, messages, location, _ in CASES:
            with self.subTest(action=name):
                result = self.compare(failure_ddb(action, location))
                self.assertEqual(EVENTS.findall(result.output), [
                    b"[BEGIN]", *(f"[SM{n}]".encode() for n in messages),
                    b"[RETURN]", b"[FRESH]",
                ])
                self.assertEqual(result.flags[10:14], bytes((0, 1, 1, 0)))
                self.assertEqual(result.lines_read, 2)
                self.assertEqual(result.objects, bytes((1, 0, 252)))

    def test_get_wear_remove_failures_match_both_original_v2_languages(self):
        for name, action, _, location, _ in CASES[:3]:
            data = failure_ddb(action, location)
            for profile in ("english", "spanish"):
                with self.subTest(action=name, profile=profile):
                    original = run_original(data, LINES, profile=profile)
                    output, _, _, _, flags, objects = run_interpreter(
                        data, keys=b"\r".join(LINES)+b"\r", capture_flags=True,
                        capture_objects=True, language_profile=profile,
                    )
                    self.assertEqual(EVENTS.findall(output),
                                     EVENTS.findall(original.output))
                    self.assertEqual(flags[10:14], original.flags[10:14])
                    self.assertEqual(flags[1], original.flags[1])
                    self.assertEqual(flags[50:60], original.flags[50:60])
                    self.assertEqual(objects[:data[3]], original.objects)

    def test_remove_count_limit_matches_both_original_v2_languages(self):
        for count_limit in (1, 2, 4):
            for nested in (False, True):
                data = remove_capacity_ddb(count_limit=count_limit, nested=nested)
                for profile in ("english", "spanish"):
                    with self.subTest(count_limit=count_limit, nested=nested,
                                      profile=profile):
                        original = run_original(data, LINES, profile=profile)
                        output, _, _, _, flags, objects = run_interpreter(
                            data, keys=b"\r".join(LINES)+b"\r", capture_flags=True,
                            capture_objects=True, language_profile=profile,
                        )
                        self.assertEqual(EVENTS.findall(output),
                                         EVENTS.findall(original.output))
                        self.assertEqual(flags[10:14], original.flags[10:14])
                        self.assertEqual(flags[1], original.flags[1])
                        self.assertEqual(flags[50:60], original.flags[50:60])
                        self.assertEqual(objects[:data[3]], original.objects)

    def test_get_wear_remove_messages_and_state_match_both_original_v2_languages(self):
        cases = (
            (40, 1, 1, 10, 10, 26),       # elsewhere
            (40, 254, 1, 10, 10, 25),     # already carried
            (40, 253, 1, 10, 10, 25),     # already worn
            (40, 0, 1, 0, 10, 27),        # carrying count full
            (40, 0, 1, 10, 0, 43),        # too heavy
            (40, 0, 1, 10, 10, 36),       # successful pickup
            (42, 253, 0x80, 10, 10, 29),  # already wearing
            (42, 0, 0x80, 10, 10, 49),    # here but not carried
            (42, 1, 0x80, 10, 10, 28),    # elsewhere
            (42, 254, 1, 10, 10, 40),     # carried but not wearable
            (42, 254, 0x80, 10, 10, 37), # successful wear
            (39, 254, 0x80, 10, 10, 50), # carried but not worn
            (39, 0, 0x80, 10, 10, 50),   # here but not worn
            (39, 1, 0x80, 10, 10, 23),   # elsewhere
            (39, 253, 1, 10, 10, 41),    # worn but not wearable
            (39, 253, 0x80, 0, 10, 42),  # no free carrying slot
            (39, 253, 0x80, 10, 10, 38), # successful removal
        )
        for opcode, position, attributes, count_limit, weight_limit, message in cases:
            data = direct_action_ddb(
                opcode, position, attributes,
                count_limit=count_limit, weight_limit=weight_limit,
            )
            for profile in ("english", "spanish"):
                with self.subTest(opcode=opcode, position=position,
                                  attributes=attributes, profile=profile):
                    original = run_original(data, profile=profile)
                    output, _, _, _, flags, objects = run_interpreter(
                        data, capture_flags=True, capture_objects=True,
                        language_profile=profile,
                    )
                    self.assertEqual(EVENTS.findall(output),
                                     [f"[SM{message}]".encode()])
                    self.assertEqual(EVENTS.findall(output),
                                     EVENTS.findall(original.output))
                    self.assertEqual(flags[1], original.flags[1])
                    self.assertEqual(flags[51:60], original.flags[51:60])
                    self.assertEqual(objects[:1], original.objects)

    def test_failed_actions_continue_doall_and_discard_queued_clause(self):
        for name, action, _, location, messages in CASES:
            with self.subTest(action=name):
                result = self.compare(failure_ddb(
                    action, location, loop=True,
                ), doall_location=location)
                self.assertEqual(EVENTS.findall(result.output), [
                    b"[BEGIN]", *(f"[SM{n}]".encode() for n in messages * 2),
                    b"[RETURN]", b"[FRESH]",
                ])
                self.assertEqual(result.flags[10:14], bytes((0, 1, 2, 0)))
                self.assertEqual(result.lines_read, 2)
                self.assertEqual(result.objects, bytes((location, location, 252)))

    def test_nested_failures_discard_callers_queued_clause(self):
        for name, action, _, location, _ in CASES:
            with self.subTest(action=name):
                result = self.compare(failure_ddb(
                    action, location, nested=True,
                ))
                self.assertEqual(result.flags[10:14], bytes((0, 1, 1, 0)))
                self.assertEqual(result.lines_read, 2)

    def test_plain_done_control_keeps_queued_clause(self):
        result = self.compare(failure_ddb(
            (40, 0), 1, explicit_done=True,
        ))
        self.assertEqual(EVENTS.findall(result.output), [
            b"[BEGIN]", b"[RETURN]", b"[QUEUED]",
        ])
        self.assertEqual(result.flags[10:14], bytes((1, 0, 1, 0)))
        self.assertEqual(result.lines_read, 1)

    def test_nested_doall_failures_match_original(self):
        for name, action, _, location, messages in CASES:
            with self.subTest(action=name):
                result = self.compare(failure_ddb(
                    action, location, nested=True, loop=True,
                ), doall_location=location)
                self.assertEqual(EVENTS.findall(result.output), [
                    b"[BEGIN]", *(f"[SM{n}]".encode() for n in messages * 2),
                    b"[RETURN]", b"[FRESH]",
                ])
                self.assertEqual(result.flags[10:14], bytes((0, 1, 2, 0)))
                self.assertEqual(result.lines_read, 2)

    def test_carry_capacity_cancels_doall_after_one_failure(self):
        for opcode in (40, 91):  # GET, TAKEOUT
            for limit in (0, 1):
                for nested in (False, True):
                    with self.subTest(opcode=opcode, limit=limit, nested=nested):
                        location = 0 if opcode == 40 else 3
                        result = self.compare(carry_limit_ddb(
                            opcode, count_limit=limit, nested=nested,
                        ), doall_location=location)
                        self.assertEqual(EVENTS.findall(result.output), [
                            b"[BEGIN]",
                            *([b"[SM36]", b"[SUCCESS]"] * limit),
                            b"[SM27]", b"[RETURN]", b"[FRESH]",
                        ])
                        self.assertEqual(result.flags[10:14],
                                         bytes((0, 1, limit + 1, limit)))
                        self.assertEqual(result.flags[1], limit)
                        self.assertEqual(result.lines_read, 2)
                        self.assertEqual(result.objects, bytes(
                            [254] * limit + [location] * (3 - limit) + [252]
                        ))
                        self.assertEqual(result.flags[51], limit)

    def test_heavy_first_object_leaves_lighter_objects_eligible(self):
        for opcode in (40, 91):
            for nested in (False, True):
                with self.subTest(opcode=opcode, nested=nested):
                    location = 0 if opcode == 40 else 3
                    result = self.compare(carry_limit_ddb(
                        opcode, weight_limit=2, weights=(63, 1, 1),
                        nested=nested,
                    ), doall_location=location)
                    self.assertEqual(EVENTS.findall(result.output), [
                        b"[BEGIN]", b"[SM43]", b"[SM36]", b"[SUCCESS]",
                        b"[SM36]", b"[SUCCESS]", b"[RETURN]", b"[FRESH]",
                    ])
                    self.assertEqual(result.flags[10:14], bytes((0, 1, 3, 2)))
                    self.assertEqual(result.flags[1], 2)
                    self.assertEqual(result.lines_read, 2)
                    self.assertEqual(result.objects,
                                     bytes((location, 254, 254, 252)))
                    self.assertEqual(result.flags[51], 2)

    def test_successful_carry_loop_control_keeps_queued_clause(self):
        for opcode in (40, 91):
            with self.subTest(opcode=opcode):
                location = 0 if opcode == 40 else 3
                result = self.compare(carry_limit_ddb(opcode),
                                      doall_location=location)
                self.assertEqual(EVENTS.findall(result.output), [
                    b"[BEGIN]",
                    *([b"[SM36]", b"[SUCCESS]"] * 3),
                    b"[RETURN]", b"[QUEUED]",
                ])
                self.assertEqual(result.flags[10:14], bytes((1, 0, 3, 3)))
                self.assertEqual(result.flags[1], 3)
                self.assertEqual(result.lines_read, 1)
                self.assertEqual(result.objects, bytes((254, 254, 254, 252)))

    def test_remove_full_inventory_cancels_doall_and_discards_queue(self):
        for limit in (1, 2):
            for nested in (False, True):
                with self.subTest(limit=limit, nested=nested):
                    successes = limit - 1
                    result = self.compare(remove_capacity_ddb(
                        count_limit=limit, nested=nested,
                    ), doall_location=253)
                    self.assertEqual(EVENTS.findall(result.output), [
                        b"[BEGIN]",
                        *([b"[SM38]", b"[SUCCESS]"] * successes),
                        b"[SM42]", b"[RETURN]", b"[FRESH]",
                    ])
                    self.assertEqual(result.flags[10:14],
                                     bytes((0, 1, limit, successes)))
                    self.assertEqual(result.flags[1], limit)
                    self.assertEqual(result.flags[51], successes)
                    self.assertEqual(result.flags[54:60],
                                     bytes((253, 1, 0, 128, 0, 0)))
                    self.assertEqual(result.lines_read, 2)
                    self.assertEqual(result.objects, bytes(
                        [254] * successes + [253] * (3 - successes) + [254]
                    ))

    def test_direct_remove_capacity_failure_and_passing_control(self):
        for limit in (1, 2):
            for nested in (False, True):
                with self.subTest(limit=limit, nested=nested):
                    success = limit == 2
                    result = self.compare(remove_capacity_ddb(
                        count_limit=limit, loop=False, nested=nested,
                    ))
                    self.assertEqual(EVENTS.findall(result.output), [
                        b"[BEGIN]",
                        *([b"[SM38]", b"[SUCCESS]"] if success else [b"[SM42]"]),
                        b"[RETURN]", b"[QUEUED]" if success else b"[FRESH]",
                    ])
                    self.assertEqual(result.flags[10:14],
                                     bytes((success, not success, 1, success)))
                    self.assertEqual(result.flags[1], limit)
                    self.assertEqual(result.flags[51], 0)
                    self.assertEqual(result.flags[54:60],
                                     bytes((253, 1, 0, 128, 0, 0)))
                    self.assertEqual(result.lines_read, 1 if success else 2)
                    self.assertEqual(result.objects, bytes((
                        254 if success else 253, 253, 253, 254,
                    )))

    def test_successful_remove_loop_control_keeps_queued_clause(self):
        for nested in (False, True):
            with self.subTest(nested=nested):
                result = self.compare(remove_capacity_ddb(
                    count_limit=4, nested=nested,
                ), doall_location=253)
                self.assertEqual(EVENTS.findall(result.output), [
                    b"[BEGIN]", *([b"[SM38]", b"[SUCCESS]"] * 3),
                    b"[RETURN]", b"[QUEUED]",
                ])
                self.assertEqual(result.flags[10:14], bytes((1, 0, 3, 3)))
                self.assertEqual(result.flags[1], 4)
                self.assertEqual(result.flags[51], 2)
                self.assertEqual(result.flags[54:60],
                                 bytes((253, 1, 0, 128, 0, 0)))
                self.assertEqual(result.lines_read, 1)
                self.assertEqual(result.objects, bytes((254, 254, 254, 254)))


if __name__ == "__main__":
    unittest.main()
