"""Build a self-checking, three-page DROPALL DDB for a BBC Master hardware test."""

from __future__ import annotations

import argparse
from pathlib import Path


BASE = 0x8400
INITIAL_POSITIONS = bytes((254, 254, 253, 0, 1, 2, 252))
FINAL_POSITIONS = bytes((1, 1, 1, 0, 1, 2, 252))
TOTAL_FAILURES = 200
PAGE_FAILURES = 201


def build_dropall_ddb() -> bytes:
    """Build a Spectrum-format V3 DDB; only Process 0 controls the test."""
    data = bytearray(60)
    texts: list[bytes] = []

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
        raw = value.encode("ascii")
        if raw not in texts:
            texts.append(raw)
        return [38, texts.index(raw)]  # MESSAGE, with a final newline.

    def checks(positions: bytes) -> list[bytes]:
        entries = [bytes((51, PAGE_FAILURES, 0))]
        labels = ("sack", "torch", "coat", "coin", "stone", "ticket", "absent object")
        places = {0: "inside sack", 1: "room 1", 2: "room 2",
                  252: "not created", 253: "worn", 254: "carried"}
        for obj, (label, position) in enumerate(zip(labels, positions)):
            # SETCO reads the object's actual location into Flag 54. Each
            # positive/negative branch tests that live value, not a label.
            entries.extend((
                bytes((56, obj)),
                bytes((13, 54, position, *message(f"PASS {label}: {places[position]}"))),
                bytes((79, 54, position, 49, TOTAL_FAILURES, 1, 49, PAGE_FAILURES, 1,
                       *message(f"FAIL {label}: wrong location"))),
            ))
        carried = positions.count(254)
        entries.extend((
            bytes((13, 1, carried, *message(f"PASS carried count: {carried}"))),
            bytes((79, 1, carried, 49, TOTAL_FAILURES, 1, 49, PAGE_FAILURES, 1,
                   *message("FAIL carried count"))),
        ))
        return entries

    before = checks(INITIAL_POSITIONS)
    after = checks(FINAL_POSITIONS)
    page_summary = [
        bytes((11, PAGE_FAILURES, *message("ALL CHECKS PASSED"), 22)),
        bytes((*message("CHECK FAILED - note the screen"), 22)),
    ]
    overall_summary = [
        bytes((11, TOTAL_FAILURES, *message("OVERALL PASS"), 22)),
        bytes((*message("OVERALL FAIL - note the screen"), 22)),
    ]
    main = bytes((
        37, 1, 51, TOTAL_FAILURES, 0, 29,  # GOTO 1; reset total; CLS.
        *message("DROPALL DIRECT CONDACT TEST"),
        *message("BEFORE: carried and worn objects"),
        *message("This test calls opcode 30, not DOALL."),
        75, 1, 75, 3, 24,  # Before checks, summary, ANYKEY.
        29, *message("AFTER DROPALL"),
        30, 75, 2, 75, 3, 24,  # Actual DROPALL; after checks; ANYKEY.
        29, *message("EMPTY INVENTORY RETEST"),
        30, 75, 2, 75, 3, 75, 4,  # DROPALL again, same checks, total result.
        *message("Next key returns to BASIC."),
        24, 110, 0,  # ANYKEY, EXIT 0.
    ))
    processes = [[main], before, after, page_summary, overall_summary]
    data[:8] = bytes((3, 0x10, 0, 7, 3, len(texts), 17, len(processes)))

    # Complete, uncompressed location/message/object tables; no BDG is needed.
    room_texts = [text("Unused room."), text("DROPALL test room."), text("Other room.")]
    data[14:16] = pointer(store(b"".join(pointer(p) for p in room_texts)))
    user_texts = [text(value.decode("ascii")) for value in texts]
    data[16:18] = pointer(store(b"".join(pointer(p) for p in user_texts)))
    empty = text("")
    anykey = text("Press SPACE to continue.")
    data[18:20] = pointer(store(b"".join(
        pointer(anykey if index == 16 else empty) for index in range(17)
    )))
    descriptions = [text(value) for value in (
        "A sack.", "A torch.", "A coat.", "A coin.", "A stone.", "A ticket.",
        "An absent object.",
    )]
    data[12:14] = pointer(store(b"".join(pointer(p) for p in descriptions)))
    data[24:26] = pointer(store(INITIAL_POSITIONS + b"\xff"))
    data[26:28] = pointer(store(bytes(v for obj in range(7) for v in (100 + obj, 255))))
    data[28:30] = pointer(store(bytes((0x41, 1, 0x81, 1, 1, 1, 1))))
    data[30:32] = pointer(store(bytes(14)))
    vocab = bytearray()
    for obj, word in enumerate((b"SACK", b"TORCH", b"COAT", b"COIN",
                                 b"STONE", b"TICKE", b"ABSEN")):
        vocab.extend(c ^ 255 for c in word.ljust(5, b" "))
        vocab.extend((100 + obj, 2))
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


def write_dropall_ddb(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(build_dropall_ddb())
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=Path("generated-artifacts/DROPALL.DDB"))
    args = parser.parse_args()
    output = write_dropall_ddb(args.output)
    print(f"Wrote {output} ({output.stat().st_size} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
