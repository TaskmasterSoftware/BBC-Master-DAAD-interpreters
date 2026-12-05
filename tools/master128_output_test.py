"""Build flat English/Spanish Master arithmetic and output test packages."""

import argparse
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

from tools.bdg import Entry, Font, build_bundle


ROOT = Path(__file__).resolve().parents[1]
FONT = ROOT / "attached_assets/0_AD8x8_1796108909879.CHR"


def build_output_ddb(profile="english"):
    if profile not in ("english", "spanish"):
        raise ValueError("unknown language profile")
    texts = (
        b"ARITHMETIC AND OUTPUT TEST\rExpected numbers: 255 0 0\rActual: ",
        b" ",
        b"\rSM + MES + MESSAGE must share one line:\r",
        b"MES:",
        b"MESSAGE.",
        b"\rObject substitution: [_][@][_].",
        b"\rNormal: ABC xyz\r",
        b"Upper: ABC xyz\x0f NORMAL AGAIN\r",
        b"\rPress a key for paging tests.",
        b"Line one\rLine two\rLine three\rLine four\rLine five\rLine six\r",
        b"Window 1: no More, upper glyphs\rA\rB\rC\rD\r",
        b"\rFinished. A short beep should sound.\rPress a key for BASIC.",
    )
    actions = (
        81, 2, 29, 77, 0,
        51, 90, 250, 51, 91, 12, 71, 90, 91, 53, 91, 77, 1,
        72, 90, 91, 53, 91, 77, 1, 72, 90, 90, 53, 90,
        77, 2, 54, 0, 77, 3, 38, 4,
        56, 0, 38, 5, 77, 6, 81, 3, 77, 7,
        38, 8, 24,
        82, 0, 0, 107, 4, 40, 29, 81, 0, 77, 9,
        78, 1, 82, 8, 0, 107, 4, 40, 29, 81, 3, 77, 10,
        78, 0, 77, 9,
        81, 2, 82, 0, 0, 107, 32, 40, 29, 38, 11,
        64, 12, 138, 24, 22, 255,
    )
    data = bytearray(60)
    data[:8] = bytes((3, 0x11 if profile == "spanish" else 0x10,
                      0, 1, 1, len(texts), 33, 1))

    def pointer(offset):
        return (0x8400 + offset).to_bytes(2, "little")

    def store(payload):
        offset = len(data)
        data.extend(payload)
        return offset

    def string(text):
        return store(bytes(c ^ 255 for c in text) + b"\xf5")

    def table(field, offsets):
        data[field:field+2] = pointer(store(b"".join(pointer(p) for p in offsets)))

    empty = string(b"")
    table(16, [string(text) for text in texts])
    systems = [empty]*33
    for index, text in {0: b"SM:", 16: b"Press a key.", 32: b"[More]"}.items():
        systems[index] = string(text)
    table(18, systems)
    table(12, [string(b"Una espada." if profile == "spanish" else b"A sword.")])
    table(14, [empty])
    table(20, [store(b"\xff")])
    data[22:24] = pointer(store(b"\0"))
    for field, payload in ((24, b"\0"), (26, b"\x01\xff"),
                           (28, b"\1"), (30, b"\0\0")):
        data[field:field+2] = pointer(store(payload))
    stream = store(bytes(actions))
    table(10, [store(b"\xff\xff" + pointer(stream) + b"\0")])
    data[32:34] = pointer(len(data))
    return bytes(data)


def package(output):
    output.mkdir(parents=True, exist_ok=True)
    subprocess.run(["make", "-C", str(ROOT / "src/master128"), "profiles"], check=True)
    graphics = build_bundle(
        (Entry(0, 1, b"\0", palette=(0, 0, 0, 0),
               initial_ink=0, height=0, width=0),),
        (Font(0, 8, FONT.read_bytes()),), 0)
    archives = []
    for profile in ("english", "spanish"):
        files = {
            "DAADRUN": (ROOT / f"generated-artifacts/master128_interpreter_{profile}.bin").read_bytes(),
            "OUTDB": build_output_ddb(profile),
            "OUTGR": graphics,
            "LOADER.bas": (ROOT / "src/master128/master128_asset_loader.bas").read_bytes(),
            "README.txt": (
                f"{profile.upper()} MASTER 128 OUTPUT TEST\n\n"
                "Import DAADRUN, OUTDB and OUTGR in the current DFS directory.\n"
                "DAADRUN is the extensionless binary at this ZIP's root, load/exec &0E00.\n"
                "Use your working paired asset loader; choose game name OUT.\n"
                "LOADER.bas is an ASCII listing, not a tokenized BASIC program.\n\n"
                "1. Actual arithmetic must read 6 12 0.\n"
                "2. SM:MES:MESSAGE. must occupy one line.\n"
                "3. English: [sword][@][sword]. Spanish: [la espada][La espada][la espada].\n"
                "4. Upper glyphs must use the supplied font's upper half. Embedded control\n"
                "   15 returns to ordinary glyphs. Physical graphics mode must not change.\n"
                "5. Press a key. The four-row first window must pause at [More] after\n"
                "   every three lines. Press space each time; the prompt must disappear.\n"
                "6. Window 1 must use upper glyphs without any More pauses. Returning to\n"
                "   window 0 must restore normal glyphs and its own paging behavior.\n"
                "7. Finished: one short tone, then a key returns to BASIC.\n\n"
                "CPU/MOS-stub tested, not yet confirmed on physical hardware.\n"
                "More TIME expiry is not included. More is clipped to the available row.\n"
            ).encode("ascii"),
        }
        for name in ("DAADRUN", "OUTDB", "OUTGR"):
            address = "00000E00" if name == "DAADRUN" else "00000000"
            files[name+".inf"] = f"$.{name} {address} {address}\n".encode("ascii")
        archive = output / f"master128-output-{profile}.zip"
        with ZipFile(archive, "w", ZIP_DEFLATED) as zipped:
            for name, payload in files.items():
                zipped.writestr(name, payload)
        archives.append(archive)
    return archives


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "generated-artifacts/output-test")
    for archive in package(parser.parse_args().output):
        print(archive)


if __name__ == "__main__":
    main()
