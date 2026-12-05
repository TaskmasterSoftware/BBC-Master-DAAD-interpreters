"""Build an automatic V3 XMES/font/bank-switching test and four BBC disks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import zipfile

from tools.daad_xmes import build_xmessages, tokens_from_ddb
from tools.master128_memory import plan_assets
from tools.master128_native_smoke import build_smoke_ddb
from tools.master128_raster_load_fixture import disc_image


ROOT = Path(__file__).resolve().parents[1]
FONT = ROOT / "attached_assets/0_AD8x8_1796108909879.CHR"
PROFILES = tuple(
    f"v3{kind}_{language}"
    for kind in ("text", "raster") for language in ("english", "spanish")
)


def build_demo() -> tuple[bytes, bytes, list[dict[str, object]]]:
    data = bytearray(build_smoke_ddb())
    data[8:10] = (0x8400 + len(data)).to_bytes(2, "little")
    data.extend(b"\x80XME\xd3BB\xc3")  # Reserved token 0, XMES, BBC.
    data[74:76] = (0x8400 + len(data)).to_bytes(2, "little")
    data.extend(bytes(c ^ 255 for c in b"Normal DDB text still works.") + b"\xf5")
    data[32:34] = (0x8400 + len(data)).to_bytes(2, "little")
    tokens = tokens_from_ddb(bytes(data))
    first, records = build_xmessages({
        "heading": "BBC XMES V3 TEST\n",
        "join_left": "No newline: ",
        "join_right": "joined correctly.\n",
        "font": [14, 65, 15, 65, 13],
    }, tokens)
    last, tail_records = build_xmessages({
        "bank": "This XMES came from another RAM bank.\n",
        "passed": "XMES TEST PASSED.\n",
    }, tokens)
    # Deliberate test padding, not a file-format requirement.
    tail_start = 0x4100
    for record in tail_records:
        record["offset"] += tail_start
        record["low"] = record["offset"] & 255
        record["high"] = record["offset"] >> 8
    records += tail_records
    packed = first + b"\xf5" * (tail_start - len(first)) + last
    script = bytearray()
    for record in records:
        if record["name"] == "bank":
            script.extend((38, 0))  # Prove the DDB reader still works.
        script.extend((120, record["low"], record["high"]))
    script.extend((51, 90, 1, 22, 255))
    script_start = len(data)
    data.extend(script)
    entry_start = len(data)
    data.extend(b"\xff\xff" + (0x8400 + script_start).to_bytes(2, "little") + b"\0")
    data[7] = 1
    data[10:12] = (0x8400 + len(data)).to_bytes(2, "little")
    data.extend((0x8400 + entry_start).to_bytes(2, "little"))
    data[32:34] = (0x8400 + len(data)).to_bytes(2, "little")
    return bytes(data), packed, records


def package(output: Path) -> Path:
    subprocess.run(
        ["make", "-C", str(ROOT / "src/master128"),
         "v3text-profiles", "v3raster-profiles"],
        check=True, stdout=subprocess.DEVNULL,
    )
    ddb, messages, records = build_demo()
    font = FONT.read_bytes()
    if len(font) != 2048:
        raise ValueError("test FONT must be exactly 2048 bytes")
    layout = plan_assets(len(ddb), 0, (4, 5, 6, 7),
                         graphics_after_ddb=True, xmessages_size=len(messages))
    readme = """BBC MASTER V3 XMES TEST

Choose one of the four profile folders. V2+ has not acquired XMES.
Mount its test.ssd in a Master emulator, then type:

*EXEC LOADER
RUN

At the game-name prompt enter XMES. The test runs automatically and returns
to BASIC. It should display:
- BBC XMES V3 TEST
- No newline: joined correctly.
- Two A glyphs from the upper/lower halves of the supplied FONT.
- Normal DDB text still works.
- This XMES came from another RAM bank.
- XMES TEST PASSED.

The XM file deliberately contains padding to exercise another RAM bank.
It is not the expected size of these short messages. Normal packs need
no padding. The raster build also supports text-only games without a GR.

For a real game named NAME the loader matches NAMEDB and NAMEXM,
alongside FONT (and NAMEGR for a raster game). All assets share RAM.
See docs/daad-v3-xmessages.md for encoding, limits and building messages.
"""
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("README.txt", readme)
        archive.writestr("offsets.json", json.dumps(records, indent=2) + "\n")
        archive.writestr("ram.json", json.dumps({
            "ddb_bytes": len(ddb), "xmessages_bytes": len(messages),
            "banks": list(layout.banks), "free_bytes": layout.free_bytes,
        }, indent=2) + "\n")
        for profile in PROFILES:
            raster = profile.startswith("v3raster")
            loader = (ROOT / "src/master128" /
                      f"master128_v3_{'raster' if raster else 'text'}_loader.bas").read_text()
            listing = "\r".join(line.lstrip() for line in loader.splitlines()) + "\r"
            runner = (ROOT / "generated-artifacts" /
                      f"master128_interpreter_{profile}.bin").read_bytes()
            files = {"LOADER": listing.encode("ascii"), "DAADRUN": runner,
                     "XMESDB": ddb, "XMESXM": messages, "FONT": font}
            for name, content in files.items():
                archive.writestr(f"{profile}/{name}", content)
            archive.writestr(f"{profile}/LOADER.bas", loader)
            archive.writestr(f"{profile}/test.ssd", disc_image(files))
        for name in ("daad_xmes.py", "daad_ddb.py", "master128_memory.py"):
            archive.write(ROOT / "tools" / name, "tools/" + name)
        archive.write(ROOT / "docs/daad-v3-xmessages.md", "docs/daad-v3-xmessages.md")
    return output


def build_probe_fixtures(directory: Path) -> Path:
    from tools.daad_v3_raster_convert import build_mode1_pack

    ddb, messages, _ = build_demo()
    graphics, _ = build_mode1_pack(16, 8, ((255, 255, 255),) * 128)
    cases = [
        (profile, profile, 0, None) for profile in PROFILES
    ] + [
        ("skip5", "v3raster_english", 2, None),
        ("empty", "v3text_english", 0, "Invalid XM length"),
        ("capacity", "v3text_english", 14, "Assets exceed unused RAM"),
        ("missing", "v3text_english", 0, "XMES DATA ERROR"),
    ]
    manifest = []
    for name, profile, live_mask, expected_error in cases:
        raster = profile.startswith("v3raster")
        target = directory / name
        target.mkdir(parents=True, exist_ok=True)
        runner = (ROOT / "generated-artifacts" /
                  f"master128_interpreter_{profile}.bin").read_bytes()
        source = (ROOT / "src/master128" /
                  f"master128_v3_{'raster' if raster else 'text'}_loader.bas").read_text()
        source = source.replace("liveMask%=0", f"liveMask%={live_mask}")
        files = {"DAADRUN": runner, "CHECKDB": ddb, "FONT": FONT.read_bytes()}
        if raster:
            files["CHECKGR"] = graphics
        if name != "missing":
            files["CHECKXM"] = b"" if name == "empty" else messages
        for filename, content in files.items():
            (target / filename).write_bytes(content)
        (target / "LOADER.bas").write_text(source)
        (target / "bundle.ssd").write_bytes(disc_image(files))
        labels = ROOT / "generated-artifacts" / f"master128_interpreter_{profile}.lbl"
        (target / "runner.lbl").write_bytes(labels.read_bytes())
        manifest.append({
            "name": name, "live_mask": live_mask, "expected_error": expected_error,
            "assets": ["CHECKDB"] + (["CHECKGR"] if raster else [])
                      + (["CHECKXM"] if name != "missing" else []),
        })
    path = directory / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "generated-artifacts/master128-v3-xmes-test.zip")
    parser.add_argument("--probe-dir", type=Path)
    args = parser.parse_args()
    if args.probe_dir:
        print(build_probe_fixtures(args.probe_dir))
    else:
        print(package(args.output))


if __name__ == "__main__":
    main()
