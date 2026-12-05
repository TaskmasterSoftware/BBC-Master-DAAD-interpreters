"""Build a small DAAD v3 database for the BBC native-runtime smoke test."""

from __future__ import annotations

import argparse
from pathlib import Path

SPECTRUM_BASE = 0x8400
SMOKE_FILE_SIZE = 320


def _absolute_pointer(file_offset: int) -> bytes:
    return (SPECTRUM_BASE + file_offset).to_bytes(2, "little")


def build_smoke_ddb(message: bytes = b"NATIVE PATH OK.") -> bytes:
    """Create a no-compression V3 DDB exercising parser, PROCESS, and MESSAGE."""
    if len(message) > 53:
        raise ValueError("smoke message must fit before the first system message")
    data = bytearray(SMOKE_FILE_SIZE)
    data[0:8] = bytes((3, 0x10, 0, 0, 0, 1, 0, 2))
    data[10:12] = _absolute_pointer(218)  # Process pointer table.
    data[16:18] = _absolute_pointer(74)  # User-message lookup.
    data[22:24] = _absolute_pointer(76)  # Vocabulary table.
    data[32:34] = _absolute_pointer(SMOKE_FILE_SIZE)

    # Process 0 owns input: PARSE succeeds by advancing to the GO entry.
    # Invalid input executes REDO; there is no automatic host command loop.
    data[200:204] = bytes((0xFF, 0xFF)) + _absolute_pointer(160)
    data[204:208] = bytes((7, 0xFF)) + _absolute_pointer(150)
    data[208:213] = bytes((0xFF, 0xFF)) + _absolute_pointer(164) + bytes((0,))
    # Process 1: MESSAGE 0 -> DONE.
    data[213:218] = bytes((0xFF, 0xFF)) + _absolute_pointer(154) + bytes((0,))
    data[218:222] = _absolute_pointer(200) + _absolute_pointer(213)
    data[74:76] = _absolute_pointer(100)

    word = b"GO   "
    # DAAD word type 0 is VERB; type 1 is ADVERB.
    data[76:83] = bytes(character ^ 0xFF for character in word) + bytes((7, 0))
    data[83] = 0
    data[100 : 100 + len(message)] = bytes(character ^ 0xFF for character in message)
    data[100 + len(message)] = 0xF5

    data[150:153] = bytes((75, 1, 22))
    data[154:157] = bytes((38, 0, 22))
    data[160:164] = bytes((73, 0, 108, 0xFF))
    data[164:166] = bytes((108, 0xFF))
    # System messages are part of a playable DDB, including input prompts.
    data[6] = 17
    data[18:20] = _absolute_pointer(222)
    for index in range(17):
        offset = 256 if 2 <= index <= 5 else 265 if index == 16 else 280
        data[222 + index * 2:224 + index * 2] = _absolute_pointer(offset)
    for offset, text in ((256, b"Command?"), (265, b"Press any key.")):
        data[offset:offset + len(text)] = bytes(c ^ 255 for c in text)
        data[offset + len(text)] = 0xF5
    data[280] = 0xF5
    return bytes(data)


def write_smoke_ddb(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(build_smoke_ddb())
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("generated-artifacts/master128-native-smoke.DDB"),
    )
    args = parser.parse_args()
    output = write_smoke_ddb(args.output)
    print(f"Wrote {output} ({output.stat().st_size} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
