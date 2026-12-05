"""Build the two-page PRNTEST.DDB hardware test for PRINT."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

BASE = 0x8400
TOTAL_FAILURES, PAGE_FAILURES, PRINT_DONE = 200, 201, 170


@dataclass(frozen=True)
class PrintCase:
    label: str
    value: int
    flag: int = 100
    indirect: bool = False
    opcode: int = 53
    inline: bool = False

    @property
    def argument(self) -> int:
        return 70 if self.indirect else self.flag

    @property
    def instruction(self) -> bytes:
        return bytes((self.opcode | (128 if self.indirect else 0), self.argument))

    @property
    def expected_line(self) -> bytes:
        if self.inline:
            return b"Got : You have 42 coins."
        return f"{self.label} [{self.value}] Got [{self.value}]".encode("ascii")


PAGES = (
    tuple(PrintCase("Want", value) for value in (0, 1, 9, 10, 99, 100, 127, 128, 254, 255)),
    (
        PrintCase("Flag 0", 17, flag=0),
        PrintCase("Flag 254", 99, flag=254),
        PrintCase("Flag 255", 173, flag=255),
        PrintCase("Indirect 100", 42, indirect=True),
        PrintCase("Indirect 255", 255, flag=255, indirect=True),
        PrintCase("Self pointer", 70, flag=70, indirect=True),
        PrintCase("DPRINT", 65535, opcode=27),
        PrintCase("PRINT byte", 255),
        PrintCase("Inline", 42, inline=True),
    ),
)
CASES = tuple(case for page in PAGES for case in page)
PRINT_PROCESSES = tuple(range(1, len(CASES) + 1))


def build_print_ddb() -> bytes:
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
            raise ValueError("Messages must fit the 40-column screen.")
        return store(bytes(c ^ 255 for c in raw) + b"\xf5")

    def message(value: str, *, inline: bool = False) -> list[int]:
        if value not in texts:
            texts.append(value)
        return [77 if inline else 38, texts.index(value)]

    def check(flag: int, wanted: int, label: str) -> bytes:
        return bytes((79, flag, wanted, 49, TOTAL_FAILURES, 1,
                      49, PAGE_FAILURES, 1, *message(f"FAIL {label}")))

    def summary(flag: int, passed: str, failed: str) -> list[bytes]:
        return [bytes((11, flag, *message(passed), 22)),
                bytes((*message(failed), 22))]

    # Each child contains only PRINT/DPRINT, so PROCESS clears ISDONE first.
    # Table exhaustion returns without inserting another action before capture.
    processes = [[b""]] + [[case.instruction] for case in CASES]
    check_processes = []
    for case in CASES:
        guard = case.flag + 1 if case.flag < 255 else 254
        entries = [
            check(PRINT_DONE, 1, "PRINT did not set ISDONE"),
            check(case.flag, case.value & 255, "source flag changed"),
            check(guard, 255, "neighbour flag changed"),
        ]
        if case.indirect:
            entries.append(check(70, case.flag, "pointer flag changed"))
        check_processes.append(len(processes))
        processes.append(entries)
    page_summary = len(processes)
    processes.append(summary(PAGE_FAILURES, "PAGE STATE CHECKS PASSED", "PAGE STATE CHECKS FAILED"))
    total_summary = len(processes)
    processes.append(summary(TOTAL_FAILURES, "OVERALL STATE PASS", "OVERALL STATE FAIL"))

    root = [bytes((51, TOTAL_FAILURES, 0))]
    case_index = 0
    for page_index, page in enumerate(PAGES):
        root.append(bytes((
            29, 51, PAGE_FAILURES, 0,
            *message(f"PRINT TEST - PAGE {page_index + 1}/2"),
            *message("Compare wanted and actual text."),
        )))
        for case in page:
            guard = case.flag + 1 if case.flag < 255 else 254
            prefix = [51, guard, 255, 51, case.flag, case.value & 255,
                      51, PRINT_DONE, 0]
            if case.indirect:
                prefix.extend((51, 70, case.flag))
            if case.inline:
                prefix.extend(message("Want: You have 42 coins."))
                prefix.extend(message("Got : You have ", inline=True))
            else:
                prefix.extend(message(f"{case.label} [{case.value}] Got [", inline=True))
            prefix.extend((75, 1 + case_index))
            root.append(bytes(prefix))
            root.append(bytes((114, 51, PRINT_DONE, 1)))
            root.append(bytes((
                *message(" coins." if case.inline else "]"),
                75, check_processes[case_index],
            )))
            case_index += 1
        tail = [75, page_summary]
        if page_index == len(PAGES) - 1:
            tail.extend((75, total_summary, *message("Next key returns to BASIC.")))
        tail.append(24)
        root.append(bytes(tail))
    root.append(bytes((110, 0)))
    processes[0] = root

    data[:8] = bytes((3, 0x10, 0, 0, 1, len(texts), 17, len(processes)))
    room = text("PRINT hardware test.")
    data[14:16] = pointer(store(pointer(room)))
    user_texts = [text(value) for value in texts]
    data[16:18] = pointer(store(b"".join(pointer(p) for p in user_texts)))
    empty, anykey = text(""), text("Press SPACE to continue.")
    data[18:20] = pointer(store(b"".join(
        pointer(anykey if index == 16 else empty) for index in range(17)
    )))
    data[24:26] = pointer(store(b"\xff"))
    data[26:28] = pointer(store(b"\xff\xff"))  # Empty, but present for DDB readers.
    data[22:24] = pointer(store(b"\0"))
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
    parser.add_argument("--output", type=Path, default=Path("generated-artifacts/PRNTEST.DDB"))
    output = parser.parse_args().output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(build_print_ddb())
    print(f"Wrote {output} ({output.stat().st_size} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
