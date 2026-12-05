"""Package both native profiles with the GTIME hardware diagnostic."""

import argparse
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

from tools.bdg import CommandStreamBuilder as Stream, Entry, Font, build_bundle


ROOT = Path(__file__).resolve().parents[1]
PROFILES = ("english", "spanish")


def build_graphics():
    return build_bundle((
        Entry(0, 0, Stream().move_abs(20, 245).block_to(100, 210)
              .text(ord("B"), 125, 240).text(ord("B"), 137, 240)
              .text(ord("C"), 149, 240).move_abs(140, 190).finish(),
              initial_ink=1, initial_paper=3, height=12),
        Entry(1, 0, Stream().move_abs(20, 170).line_rel(100, 60)
              .move_abs(140, 190).finish(), palette=(0, 7, 1, 2),
              initial_ink=2, initial_paper=3, height=12),
        Entry(2, 1, Stream().line_rel(80, 0).finish(),
              palette=(0, 0, 0, 0), initial_ink=0, height=0, width=0),
    ), (Font(0, 8, (ROOT / "attached_assets/0_AD8x8_1796108909879.CHR").read_bytes()),), 0)


def build_database(profile="english"):
    if profile not in PROFILES:
        raise ValueError("unknown language profile")
    texts = (
        b"1 DISPLAY 0\rBlue panel: white block and BBC glyphs.\rPress a key.",
        b"2 DISPLAY 1\rSame blue panel, but no block or glyphs.\rPress a key.",
        b"3 PICTURES OFF\rThe white block and BBC must remain.\rPress a key.",
        b"4 PICTURE CONDITIONS AND SUBROUTINE\rYellow horizontal line below the block.\rBoth markers must be zero: ",
        b" ",
        b"\rPress a key.",
        b"5 DEFERRED PALETTE\rGreen panel with a red diagonal line.\rPress a key.",
        b"6 TIMED MORE\rHands off: two More prompts should each\rexpire after about two seconds.",
        b"Page A\rPage B\rPage C\rPage D\rPage E\rPage F\r",
        b"More resumed. Flag 49 must be 130: ",
        b"\r7 TIMED ANYKEY\rHands off: wait about two seconds.",
        b"ANYKEY resumed. Flag 49 must be 132: ",
        b"\r8 LOCATION KEY WAIT\rWait at least three seconds, then press\ra key. TIME must NOT release this wait.",
        b"9 FINISHED\rPress a key to return to BASIC.",
    )
    # The text stream is separate because V2 DISPLAY installs its own window.
    actions = [81, 2, 29, 78, 1, 82, 14, 0, 107, 18, 40, 81, 2]

    def caption(index, phase, *, wait=True):
        actions.extend((78, 1, 29, 51, 100, phase, 38, index))
        if wait:
            actions.append(24)

    actions.extend((78, 0, 84, 0, 28, 0))
    caption(0, 1)
    actions.extend((78, 0, 28, 1))
    caption(1, 2)
    actions.extend((78, 0, 28, 0, 51, 29, 160, 28, 1, 51, 29, 128))
    caption(2, 3)
    actions.extend((78, 0, 51, 90, 0, 75, 1, 28, 0,
                    66, 2, 65, 0, 51, 91, 0, 75, 2))
    caption(3, 4, wait=False)
    actions.extend((53, 90, 77, 4, 53, 91, 38, 5, 24))
    actions.extend((78, 0, 51, 29, 192, 84, 1, 28, 0, 51, 29, 128))
    caption(6, 5)
    caption(7, 6, wait=False)
    actions.extend((51, 49, 128, 83, 2, 2,
                    78, 2, 82, 18, 0, 107, 4, 40, 81, 0, 29, 77, 8,
                    78, 1, 29, 38, 9, 53, 49,
                    51, 100, 7, 38, 10, 83, 2, 4, 24,
                    38, 11, 53, 49, 38, 12, 51, 100, 8,
                    83, 1, 7, 51, 29, 144, 78, 0, 28, 0,
                    51, 29, 128, 83, 0, 0))
    caption(13, 9)
    actions.append(22)

    data = bytearray(60)
    data[:8] = bytes((2, 0x11 if profile == "spanish" else 0x10,
                     0, 0, 1, len(texts), 33, 3))

    def pointer(offset):
        return (0x8400 + offset).to_bytes(2, "little")

    def store(payload):
        offset = len(data)
        data.extend(payload)
        return offset

    def string(text):
        return store(bytes(c ^ 255 for c in text) + b"\xf5")

    def table(field, offsets):
        data[field:field + 2] = pointer(store(b"".join(pointer(p) for p in offsets)))

    empty = string(b"")
    table(16, [string(text) for text in texts])
    systems = [empty] * 33
    systems[16] = string(b" [key]\r")
    systems[32] = string(b"[More]")
    table(18, systems)
    table(14, [empty])
    data[22:24] = pointer(store(b"\0"))

    def entry(ops):
        return b"\xff\xff" + pointer(store(bytes(ops) + b"\xff"))

    # Failure of PICTURE skips its sentinel. The next subroutine entry still
    # draws the buffered kind-1 entry, for a nonzero DISPLAY operand.
    process_entries = (
        (actions,),
        ((84, 255, 51, 90, 1, 22),),
        ((84, 2, 51, 91, 1, 22), (28, 255, 22)),
    )
    process_offsets = []
    for entries in process_entries:
        process_offsets.append(store(b"".join(entry(ops) for ops in entries) + b"\0"))
    table(10, process_offsets)
    data[32:34] = pointer(len(data))
    return bytes(data)


README = """BBC MASTER 128 - DISPLAY, PICTURE AND TIME TEST

Choose either english/ or spanish/. Do not mix the two sets.
Instructions are in English in both builds; the interpreter profiles differ.

IMPORT / LOADING
1. Import DAADRUN, GTIMEDB and GTIMEGR from the chosen folder to the SAME
   current DFS directory. Their .inf sidecars specify $. filenames.
   DAADRUN is the extensionless binary: load/execute address &0E00.
2. Use your working paired-asset loader and enter game name GTIME.
   LOADER.bas is the current ASCII listing, NOT a tokenized BASIC program.
   If you already have the working loader, use that rather than importing
   this listing as an executable BASIC file.
3. Keep both DB and GR: the GR includes the actual Amstrad 8x8 font.
   The loader checks available sideways RAM. Do not run on a non-Master BBC.

VISUAL / KEY CHECKLIST
The top 12 rows are pictures; explanatory text uses a separate lower window.
Press a key at stages 1-5:
1. Blue picture panel: white block and BBC glyphs.
2. DISPLAY 1: the panel clears to blue; the white drawing disappears.
3. Pictures OFF: the redrawn white block/glyphs must NOT disappear.
4. A yellow horizontal line appears below the block, without clearing it.
   Both printed markers must be 0. These test failed PICTURE continuation,
   preserved selection, and a buffered subroutine with DISPLAY 255.
5. Green panel with a red diagonal. Palette installation was deferred until
   drawing completed. The small picture may draw too fast to judge the timing.

For stages 6-7, leave the keyboard alone:
6. Two [More] prompts should each disappear after about two seconds.
   Page output resumes automatically. Printed Flag 49 must be 130.
7. ANYKEY should resume after about two seconds. Flag 49 must be 132.
   These values confirm that the pre-existing bit 7 was preserved.

8. Do NOT press a key immediately. Wait at least THREE seconds.
   It must stay paused despite TIME 1 7. Press a key to continue.
   This tests the independent post-picture wait; no [key] prompt is printed
   for that wait itself.
9. FINISHED: press a key to return to BASIC.

Expected result: no unsupported CondAct, BAD DDB DATA, or BASIC error.
If something differs, report the language, numbered stage and what appeared.
The database and both profiles were CPU/MOS-stub tested before packaging.
These new behaviors still need confirmation on a physical Master.

This is a small diagnostic package, not a replacement T1/T2 artwork archive.
The runtime retains the current BDG v2 format and all existing features.
"""


def package(output):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["make", "-C", str(ROOT / "src/master128"), "profiles"], check=True)
    graphics = build_graphics()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("README.txt", README)
        for profile in PROFILES:
            files = {
                "DAADRUN": (ROOT / f"generated-artifacts/master128_interpreter_{profile}.bin").read_bytes(),
                "GTIMEDB": build_database(profile),
                "GTIMEGR": graphics,
                "LOADER.bas": (ROOT / "src/master128/master128_asset_loader.bas").read_bytes(),
            }
            for name in ("DAADRUN", "GTIMEDB", "GTIMEGR"):
                address = "00000E00" if name == "DAADRUN" else "00000000"
                files[name + ".inf"] = f"$.{name} {address} {address}\n".encode("ascii")
            for name, payload in files.items():
                archive.writestr(f"{profile}/{name}", payload)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / (
        "generated-artifacts/graphics-time-test/master128-display-picture-time.zip"))
    print(package(parser.parse_args().output))


if __name__ == "__main__":
    main()
