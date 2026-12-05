"""Check pixel counts from the optional instrumented BeebEm split probe."""

import argparse
from pathlib import Path
import re


def check_capture(text: str, *, production: bool = False) -> int:
    """Reject missing/incomplete captures or any measured colour contamination."""
    if "PROBE START " not in text or "PROBE RETURN " not in text:
        raise ValueError("diagnostic did not start and return to the probe caller")
    frames = re.findall(
        r"PIXELS (\d+) red=(\d+) yellow=(\d+) blue=(\d+) upper_bad=(\d+)"
        r"(?: lower_bad=(\d+))?",
        text,
    )
    if production:
        phases = {
            name: int(cycle)
            for name, cycle in re.findall(r"PHASE (SCROLL|IDLE|CLEANUP) (\d+)", text)
        }
        if set(phases) != {"SCROLL", "IDLE", "CLEANUP"}:
            raise ValueError("missing scrolling, idle or cleanup phase")
        if not phases["SCROLL"] < phases["IDLE"] < phases["CLEANUP"]:
            raise ValueError("out-of-order production phases")
        # Discard startup/first partial frames, and the cleanup mode change.
        frames = [
            frame for frame in frames
            if phases["SCROLL"] + 2 * 39936 <= int(frame[0]) < phases["CLEANUP"]
        ]
        cycles = [int(frame[0]) for frame in frames]
        if cycles != sorted(set(cycles)):
            raise ValueError("production frame timestamps must increase without duplicates")
        for name, start, end in (
            ("scrolling", phases["SCROLL"], phases["IDLE"]),
            ("idle", phases["IDLE"], phases["CLEANUP"]),
        ):
            count = sum(start <= int(frame[0]) < end and int(frame[3]) > 0 for frame in frames)
            if count < 20:
                raise ValueError(f"too few {name} frames: {count} (need 20)")
        if any(not frame[5] for frame in frames):
            raise ValueError("production capture needs complete lower-region colour counts")
    if len(frames) < 200:
        raise ValueError(f"too few measured frames: {len(frames)} (need 200)")
    for cycle, red, yellow, blue, upper_bad, lower_bad in frames:
        if (int(red) or int(yellow) or int(upper_bad)
                or int(lower_bad or 0) or (not production and not int(blue))):
            raise ValueError(
                f"unclean frame at cycle {cycle}: red={red}, yellow={yellow}, "
                f"blue={blue}, upper_bad={upper_bad}, lower_bad={lower_bad or 0}"
            )
    return len(frames)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--production", action="store_true")
    args = parser.parse_args()
    try:
        count = check_capture(args.log.read_text(), production=args.production)
    except ValueError as error:
        parser.exit(1, f"FAIL: {error}\n")
    print(f"PASS: {count} frames, clean blue text and red/black upper region.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
