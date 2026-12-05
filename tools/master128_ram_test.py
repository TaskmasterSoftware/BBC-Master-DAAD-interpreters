"""Build a self-checking RAMSAVE/RAMLOAD DDB for a physical BBC Master."""

from __future__ import annotations

import argparse
from pathlib import Path


BASE = 0x8400
DFS_BASENAME = "RAMTEST"
TOTAL_FAILURES = 200
PAGE_FAILURES = 201
POSITIONS_A = bytes((254, 254, 253, 0, 1, 2, 252))
POSITIONS_B = bytes((1, 253, 254, 2, 252, 0, 1))
FLAGS_A = {1: 2, 90: 10, 254: 14, 255: 15}
FLAGS_B = {1: 1, 90: 20, 254: 24, 255: 25}
PAGE_TITLES = (
    "1 SAVE A: BEFORE RAMSAVE",
    "2 CHANGED B: BEFORE FULL LOAD",
    "3 RAMLOAD 255: ALL OF A",
    "4 CHANGED B: BEFORE PARTIAL LOAD",
    "5 RAMLOAD 254: A, EXCEPT FLAG 255",
    "6 OVERWRITE: RAMSAVE B",
    "7 CHANGED A: BEFORE REPLACED LOAD",
    "8 RAMLOAD 255: REPLACED BY B",
    "9 MUTATE A, RAMLOAD 255 AGAIN: B",
)


def build_ram_ddb() -> bytes:
    """Use real CondActs; expected values are only used by live-state checks."""
    data = bytearray(60)
    texts: list[str] = []
    processes: list[list[bytes]] = [[]]  # Process 0 is filled in last.

    def pointer(offset: int) -> bytes:
        return (BASE + offset).to_bytes(2, "little")

    def store(payload: bytes) -> int:
        offset = len(data)
        data.extend(payload)
        return offset

    def text(value: str) -> int:
        raw = value.encode("ascii")
        if b"\n" in raw or len(raw) > 39:
            raise ValueError("Test messages must fit a 40-column screen.")
        return store(bytes(c ^ 255 for c in raw) + b"\xf5")

    def message(value: str) -> list[int]:
        if value not in texts:
            texts.append(value)
        return [38, texts.index(value)]

    def process(entries: list[bytes]) -> int:
        processes.append(entries)
        return len(processes) - 1

    def guarded_action(code: bytes, *, saving: bool = False) -> int:
        # RAMLOAD overwrites the test's flag counters too. Encode the old
        # failure latch in the caller's continuation, outside snapshot state.
        # Every save stores a zero latch; the failing branch reinstates it
        # after the action returns. Never rely on a restored counter as history.
        action = process([code + bytes((22,))])
        return process([
            bytes((11, TOTAL_FAILURES, 75, action, 22)),
            bytes((*((51, TOTAL_FAILURES, 0) if saving else ()),
                   75, action, 51, TOTAL_FAILURES, 1, 22)),
        ])

    save = guarded_action(bytes((62,)), saving=True)
    load_full = guarded_action(bytes((63, 255)))
    load_partial = guarded_action(bytes((63, 254)))

    def state(positions: bytes, flags: dict[int, int]) -> list[int]:
        # PLACE and LET create deliberately different live states only BEFORE
        # saves/loads. No expected state is written after a RAMLOAD.
        return [v for obj, position in enumerate(positions) for v in (46, obj, position)] + [
            v for flag, value in flags.items() for v in (51, flag, value)
        ]

    def checks(positions: bytes, flags: dict[int, int]) -> int:
        entries = [bytes((51, PAGE_FAILURES, 0))]

        def check(flag: int, expected: int, label: str) -> None:
            entries.extend((
                bytes((13, flag, expected, *message(f"PASS {label}"))),
                bytes((79, flag, expected, 51, TOTAL_FAILURES, 1,
                       49, PAGE_FAILURES, 1, *message(f"FAIL {label}"))),
            ))

        labels = ("sack", "torch", "coat", "coin", "stone", "ticket", "absent")
        places = {0: "inside sack", 1: "room 1", 2: "room 2",
                  252: "not created", 253: "worn", 254: "carried"}
        for obj, (label, position) in enumerate(zip(labels, positions)):
            entries.append(bytes((56, obj)))  # SETCO -> live location in Flag 54.
            check(54, position, f"{label}: {places[position]}")
        for flag, value in flags.items():
            check(flag, value, f"Flag {flag} = {value}")
        return process(entries)

    check_a = checks(POSITIONS_A, FLAGS_A)
    check_b = checks(POSITIONS_B, FLAGS_B)
    check_partial = checks(POSITIONS_A, {**FLAGS_A, 255: FLAGS_B[255]})
    summary = process([
        bytes((11, PAGE_FAILURES, *message("ALL CHECKS PASSED"), 22)),
        bytes((*message("CHECK FAILED - note the screen"), 22)),
    ])
    overall = process([
        bytes((11, TOTAL_FAILURES, *message("OVERALL PASS"), 22)),
        bytes((*message("OVERALL FAIL - note the screen"), 22)),
    ])

    main = [37, 1, 51, TOTAL_FAILURES, 0]

    def page(index: int, action: list[int], checker: int, *, final: bool = False) -> None:
        main.extend((29, *message("RAMSAVE / RAMLOAD DIRECT TEST"),
                     *message(PAGE_TITLES[index]), *action,
                     75, checker, 75, summary))
        if final:
            main.extend((75, overall, *message("Next key returns to BASIC.")))
        main.append(24)  # ANYKEY: one deliberate pause on every page.

    page(0, state(POSITIONS_A, FLAGS_A) + [75, save], check_a)
    page(1, state(POSITIONS_B, FLAGS_B), check_b)
    page(2, [75, load_full], check_a)
    page(3, state(POSITIONS_B, FLAGS_B), check_b)
    page(4, [75, load_partial], check_partial)
    page(5, state(POSITIONS_B, FLAGS_B) + [75, save], check_b)
    page(6, state(POSITIONS_A, FLAGS_A), check_a)
    page(7, [75, load_full], check_b)
    page(8, state(POSITIONS_A, FLAGS_A) + [75, load_full], check_b, final=True)
    main.extend((110, 0))  # EXIT to BASIC.
    processes[0] = [bytes(main)]
    data[:8] = bytes((3, 0x10, 0, 7, 3, len(texts), 17, len(processes)))

    rooms = [text("Unused room."), text("RAM test room."), text("Other room.")]
    data[14:16] = pointer(store(b"".join(pointer(p) for p in rooms)))
    no_exits = store(b"\xff")
    data[20:22] = pointer(store(pointer(no_exits) * len(rooms)))
    messages = [text(value) for value in texts]
    data[16:18] = pointer(store(b"".join(pointer(p) for p in messages)))
    empty, anykey = text(""), text("Press SPACE to continue.")
    data[18:20] = pointer(store(b"".join(
        pointer(anykey if i == 16 else empty) for i in range(17)
    )))
    descriptions = [text(f"A {name}.") for name in
                    ("sack", "torch", "coat", "coin", "stone", "ticket", "absent object")]
    data[12:14] = pointer(store(b"".join(pointer(p) for p in descriptions)))
    data[24:26] = pointer(store(POSITIONS_A + b"\xff"))
    data[26:28] = pointer(store(bytes(v for obj in range(7) for v in (100 + obj, 255))))
    data[28:30] = pointer(store(bytes((0x41, 1, 0x81, 1, 1, 1, 1))))
    data[30:32] = pointer(store(bytes(14)))
    vocab = bytearray()
    for obj, word in enumerate(("SACK", "TORCH", "COAT", "COIN", "STONE", "TICKE", "ABSEN")):
        vocab.extend(c ^ 255 for c in word.ljust(5).encode("ascii"))
        vocab.extend((100 + obj, 2))
    data[22:24] = pointer(store(bytes(vocab) + b"\0"))
    tables = []
    for entries in processes:
        streams = [store(code + b"\xff") for code in entries]
        tables.append(store(b"".join(b"\xff\xff" + pointer(p) for p in streams) + b"\0"))
    data[10:12] = pointer(store(b"".join(pointer(p) for p in tables)))
    data[32:34] = pointer(len(data))
    return bytes(data)


def write_ram_ddb(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(build_ram_ddb())
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=Path(f"generated-artifacts/{DFS_BASENAME}.DDB"))
    args = parser.parse_args()
    output = write_ram_ddb(args.output)
    print(f"Wrote {output} ({output.stat().st_size} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
