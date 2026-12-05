"""Build BEEPDB for the native Master sound test (load game stem BEEP)."""

import argparse
from pathlib import Path


def build_beep_ddb() -> bytes:
    messages = (
        "BEEP TEST\rPress a key to start.",
        "C4 - one second",
        "E4 - one second",
        "G4 - one second",
        "C5 - one second",
        "A4 - half second, indirect duration",
        "Zero duration - silent",
        "A4 - shortest nonzero duration",
        "Below BBC pitch range - lowest tone",
        "Above BBC pitch range - highest tone",
        "Finished. Press a key for BASIC.",
    )
    actions = [29, 38, 0, 24, 29]
    for index, tone in enumerate((120, 128, 134, 144), 1):
        actions.extend((38, index, 64, 50, tone, 35, 25))
    actions.extend((
        38, 5, 51, 90, 25, 64 | 128, 90, 138, 35, 25,
        38, 6, 64, 0, 120,
        38, 7, 64, 1, 138, 35, 25,
        38, 8, 64, 12, 0, 35, 25,
        38, 9, 64, 12, 255, 35, 25,
        38, 10, 24, 22, 255,
    ))
    data = bytearray(60)
    data[:8] = bytes((3, 0x10, 0, 0, 0, len(messages), 17, 1))

    def pointer(offset):
        return (0x8400 + offset).to_bytes(2, "little")

    def store(payload):
        offset = len(data)
        data.extend(payload)
        return offset

    empty = store(b"\xf5")
    data[22:24] = pointer(store(b"\0"))
    texts = [store(bytes(c ^ 255 for c in text.encode("ascii")) + b"\xf5")
             for text in messages]
    data[16:18] = pointer(store(b"".join(pointer(p) for p in texts)))
    data[18:20] = pointer(store(pointer(empty) * 17))
    stream = store(bytes(actions))
    process = store(b"\xff\xff" + pointer(stream) + b"\0")
    data[10:12] = pointer(store(pointer(process)))
    data[32:34] = pointer(len(data))
    return bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("generated-artifacts/BEEPDB"))
    output = parser.parse_args().output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(build_beep_ddb())
    print(f"Wrote {output} ({output.stat().st_size} bytes).")


if __name__ == "__main__":
    main()
