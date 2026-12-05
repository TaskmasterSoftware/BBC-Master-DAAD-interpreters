"""Build a five-page, self-checking AUTOG/AUTOD database for the Master."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

BASE = 0x8400
INITIAL_POSITIONS = bytes((253, 254, 1, 1, 2, 252, 1))
TOTAL_FAILURES, PAGE_FAILURES, CASE_FAILURES = 200, 201, 202
COMPLETED, ACTION_DONE = 208, 209


@dataclass(frozen=True)
class Case:
    title: str
    command: str
    opcode: int
    system_message: int
    selected: int
    old_position: int
    success: bool = False

    @property
    def positions(self) -> bytes:
        result = bytearray(INITIAL_POSITIONS)
        if self.success:
            result[self.selected] = 254 if self.opcode == 31 else 1
        return bytes(result)


CASES = (
    # Repeating RED brackets the noun so this one hardware fixture exercises
    # the same named object under both original English and Spanish grammars.
    Case("GET: adjective and source priority", "GET RED ORB RED", 31, 36, 3, 1, True),
    Case("DROP: carried before worn", "DROP ORB RED", 32, 39, 1, 254, True),
    Case("GET: object in another room", "GET REMOTE", 31, 26, 4, 2),
    Case("DROP: object in another room", "DROP REMOTE", 32, 28, 4, 2),
    Case("GET: known noun, no matching object", "GET IDEA", 31, 8, 255, 0),
    Case("DROP: known noun, no matching object", "DROP IDEA", 32, 8, 255, 0),
    Case("GET: no noun, unnamed object present", "GET", 31, 26, 255, 0),
    Case("DROP: no noun, unnamed object present", "DROP", 32, 28, 255, 0),
    Case("GET: not-created object", "GET ABSENT", 31, 26, 5, 252),
    Case("DROP: not-created object", "DROP ABSENT", 32, 28, 5, 252),
)
PAGE_COUNT = len(CASES) // 2
ACTION_PROCESSES = tuple(range(1, len(CASES) + 1))
TEST_KEYS = b"".join(
    case.command.encode("ascii") + b"\r" + (b" " if index % 2 else b"")
    for index, case in enumerate(CASES)
)


def build_auto_ddb() -> bytes:
    """Exercise actual PARSE/AUTOG/AUTOD; never write cached sentence fields."""
    data = bytearray(60)
    texts: list[str] = []

    def pointer(offset: int) -> bytes:
        return (BASE + offset).to_bytes(2, "little")

    def store(payload: bytes) -> int:
        offset = len(data)
        data.extend(payload)
        return offset

    def text(value: str) -> int:
        raw = value.encode("ascii")
        if len(raw) > 39 or b"\n" in raw:
            raise ValueError("Test messages must fit a 40-column screen.")
        return store(bytes(c ^ 255 for c in raw) + b"\xf5")

    def message(value: str) -> list[int]:
        if value not in texts:
            texts.append(value)
        return [38, texts.index(value)]

    def check(flag: int, expected: int, label: str) -> bytes:
        # NOTEQ fails the entry if the live value is correct. Count and print
        # only mismatches, keeping two cases readable on a single screen.
        return bytes((
            79, flag, expected,
            49, TOTAL_FAILURES, 1, 49, PAGE_FAILURES, 1, 49, CASE_FAILURES, 1,
            *message(f"FAIL {label}"),
        ))

    def summary(flag: int, passed: str, failed: str) -> list[bytes]:
        return [
            bytes((11, flag, *message(passed), 22)),
            bytes((*message(failed), 22)),
        ]

    actions = [
        # PARSE skips the rest of its entry when a logical sentence is found.
        [bytes((73, 0, 22)), bytes((case.opcode, 51, COMPLETED, 1, 22))]
        for case in CASES
    ]
    checks = []
    for case in CASES:
        entries = [
            bytes((51, CASE_FAILURES, 0)),
            check(COMPLETED, int(case.success), "action continuation"),
            check(ACTION_DONE, 1, "ISDONE status"),
            check(51, case.selected, "referred object"),
            check(54, case.old_position, "reference old location"),
            check(55, 0 if case.selected == 255 else 1, "reference weight"),
            *(check(flag, 0, f"reference flag {flag}") for flag in (56, 57, 58, 59)),
            check(1, case.positions.count(254), "carried count"),
        ]
        for obj, position in enumerate(case.positions):
            entries.extend((bytes((56, obj)), check(54, position, f"object {obj} location")))
        checks.append(entries)

    case_summary = 1 + len(actions) + len(checks)
    page_summary, overall_summary = case_summary + 1, case_summary + 2
    root = [bytes((37, 1, 51, TOTAL_FAILURES, 0, 51, 42, 2))]
    for index, case in enumerate(CASES):
        if index % 2 == 0:
            root.append(bytes((
                29, 51, PAGE_FAILURES, 0,
                *message(f"AUTOG/AUTOD TEST - PAGE {index // 2 + 1}/5"),
            )))
        setup = [
            *message(case.title), *message(f"Type: {case.command}"),
            *message(f"Expect response: SM{case.system_message:02}"),
            51, COMPLETED, 0, 51, ACTION_DONE, 0,
        ]
        # Reset each case independently. PLACE maintains Flag 1; normalise it
        # afterwards as well, so an earlier faulty action cannot hide a fault.
        for obj, position in enumerate(INITIAL_POSITIONS):
            setup.extend((46, obj, position))
        setup.extend((51, 1, 1, 51, 37, 10, 51, 52, 255, 56, 6, 75, 1 + index))
        root.append(bytes(setup))
        # Capture the child's status before another PROCESS clears ISDONE.
        root.append(bytes((114, 51, ACTION_DONE, 1)))
        root.append(bytes((75, 1 + len(actions) + index, 75, case_summary)))
        if index % 2:
            tail = [75, page_summary]
            if index == len(CASES) - 1:
                tail.extend((75, overall_summary, *message("Next key returns to BASIC.")))
            tail.append(24)
            root.append(bytes(tail))
    root.append(bytes((110, 0)))
    processes = [
        root, *actions, *checks,
        summary(CASE_FAILURES, "PASS state/ref/control", "FAIL - record this screen"),
        summary(PAGE_FAILURES, "PAGE STATE CHECKS PASSED", "PAGE STATE CHECKS FAILED"),
        summary(TOTAL_FAILURES, "OVERALL STATE PASS", "OVERALL STATE FAIL"),
    ]
    data[:8] = bytes((3, 0x10, 0, 7, 3, len(texts), 53, len(processes)))

    room_texts = [text("Unused room."), text("Automatic-action test room."), text("Remote room.")]
    data[14:16] = pointer(store(b"".join(pointer(p) for p in room_texts)))
    user_texts = [text(value) for value in texts]
    data[16:18] = pointer(store(b"".join(pointer(p) for p in user_texts)))
    system_texts = {
        8: "SM08: cannot do that", 16: "Press SPACE to continue.",
        24: "SM24: object is worn", 25: "SM25: already held",
        26: "SM26: not here", 27: "SM27: carrying limit",
        28: "SM28: not carried", 36: "SM36: got object",
        39: "SM39: dropped object", 43: "SM43: too heavy",
        49: "SM49: already here",
    }
    system_offsets = [text(system_texts.get(index, "")) for index in range(53)]
    data[18:20] = pointer(store(b"".join(pointer(p) for p in system_offsets)))
    descriptions = [text(value) for value in (
        "A worn red orb.", "A carried red orb.", "A blue orb.", "A red orb.",
        "A remote token.", "An absent token.", "An unnamed object.",
    )]
    data[12:14] = pointer(store(b"".join(pointer(p) for p in descriptions)))
    data[24:26] = pointer(store(INITIAL_POSITIONS + b"\xff"))
    names = ((100, 4), (100, 4), (100, 5), (100, 4), (101, 255), (102, 255), (255, 255))
    data[26:28] = pointer(store(bytes(value for pair in names for value in pair)))
    data[28:30] = pointer(store(bytes((0x81, 1, 1, 1, 1, 1, 1))))
    data[30:32] = pointer(store(bytes(14)))
    vocab = bytearray()
    for word, value, kind in (
        (b"GET", 70, 0), (b"DROP", 71, 0), (b"ORB", 100, 2),
        (b"REMOT", 101, 2), (b"ABSEN", 102, 2), (b"IDEA", 110, 2),
        (b"RED", 4, 3), (b"BLUE", 5, 3),
    ):
        vocab.extend(c ^ 255 for c in word.ljust(5, b" "))
        vocab.extend((value, kind))
    data[22:24] = pointer(store(bytes(vocab) + b"\0"))
    process_offsets = []
    for entries in processes:
        streams = [store(code + b"\xff") for code in entries]
        process_offsets.append(store(
            b"".join(b"\xff\xff" + pointer(p) for p in streams) + b"\0"
        ))
    data[10:12] = pointer(store(b"".join(pointer(p) for p in process_offsets)))
    data[32:34] = pointer(len(data))
    return bytes(data)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("generated-artifacts/AUTOACT.DDB"))
    output = parser.parse_args().output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(build_auto_ddb())
    print(f"Wrote {output} ({output.stat().st_size} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
