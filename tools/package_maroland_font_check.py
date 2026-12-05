"""Package unchanged Maroland 1 with T1 art; optionally retain a separate text font."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from .bdg import build_bundle, compact_bundle, size_report, validate_bytes
from .cpc_to_bdg import convert, read_cpc

ROOT = Path(__file__).resolve().parents[1]


def game_graphics(*, text_font: bytes | None = None, compact: bool = False) -> bytes:
    source = read_cpc(
        (ROOT / "attached_assets/T1G_1796293897843.BIN").read_bytes()
    )
    if text_font is not None:
        return convert(source, text_font, compact=compact)
    # Historical, explicitly shared-font hardware fixture. A supplied text
    # font always takes the separate-font path above; never substitute for it.
    converted = validate_bytes(convert(source, source.font))
    picture_font = next(font for font in converted.fonts if font.font_id == 1)
    if any(entry.font_id != picture_font.font_id for entry in converted.entries):
        raise ValueError("T1 pictures no longer share the expected font")
    result = build_bundle(converted.entries, (picture_font,), picture_font.font_id)
    return compact_bundle(result) if compact else result


def build_scroll_ddb(picture_ids: tuple[int, ...] = (10, 21), *, lines: int = 24) -> bytes:
    """Explicit picture/display and scrolling probe, not a patched game."""
    if not picture_ids or len(picture_ids) > 20:
        raise ValueError("Provide 1..20 T1 picture IDs")
    allowed = {entry.entry_id for entry in validate_bytes(game_graphics()).entries}
    if any(picture not in allowed for picture in picture_ids):
        raise ValueError("Unknown T1 picture ID")
    if not 0 <= lines <= 24:
        raise ValueError("Provide 0..24 scrolling lines")
    data = bytearray(60)

    def pointer(offset: int) -> bytes:
        return (0x8400 + offset).to_bytes(2, "little")

    def store(payload: bytes) -> int:
        offset = len(data)
        data.extend(payload)
        return offset

    def text(value: str) -> int:
        return store(bytes(c ^ 255 for c in value.encode("ascii")) + b"\xf5")

    captions = [f"T1 picture {p}. Key starts scrolling." for p in picture_ids]
    texts = captions + [
        f"Scroll line {i:02}: ABC abc 0123456789" for i in range(1, lines + 1)
    ] + ["SCROLL DONE - picture still intact?", "Key: next picture, last key exits."]
    data[:8] = bytes((3, 0x10, 0, 0, 0, len(texts), 33, 1))
    data[22:24] = pointer(store(b"\0"))
    offsets = [text(value) for value in texts]
    empty = text("")
    more = text("More - press a key")
    data[16:18] = pointer(store(b"".join(pointer(p) for p in offsets)))
    data[18:20] = pointer(store(b"".join(
        pointer(more if index == 32 else empty) for index in range(33)
    )))
    streams = []
    for index, picture in enumerate(picture_ids):
        # Source T1 art occupies rows 1..13. Rows 15..31 are a text-only window.
        ops = [
            78, 0, 82, 0, 0, 107, 32, 40, 29,
            78, 1, 82, 15, 0, 107, 17, 40,
            78, 0, 84, picture, 28, 0, 78, 1,
            66, 1, 65, 0, 38, index, 24,
        ]
        for message in range(len(captions), len(texts)):
            ops.extend((38, message))
        ops.append(24)
        if index == len(picture_ids) - 1:
            ops.append(22)
        streams.append(store(bytes(ops) + b"\xff"))
    table = store(b"".join(b"\xff\xff" + pointer(p) for p in streams) + b"\0")
    data[10:12] = pointer(store(pointer(table)))
    data[32:34] = pointer(len(data))
    return bytes(data)


def package(
    runtime_archive: Path | None, output: Path, *, picture_check: bool = False,
    text_font: Path | None = None, compact: bool = False, available_banks: int = 4,
) -> dict:
    """Package a current Spanish runtime; never mix v1 code with v2 graphics."""
    if runtime_archive is None:
        subprocess.run(["make", "-C", str(ROOT / "src/master128"), "spanish"],
                       check=True, capture_output=True)
        runtime = (ROOT / "generated-artifacts/master128_interpreter_spanish.bin").read_bytes()
    else:
        with ZipFile(runtime_archive) as archive:
            runtime = archive.read("spanish/DAADRUN")
    if b"BBCG\x02\x00\x01\x00" not in runtime:
        raise ValueError("Archive does not contain a v2-capable Spanish runtime")
    if not 0 < len(runtime) <= 0x4000:
        raise ValueError("Runtime does not fit the loader")
    database = (build_scroll_ddb() if picture_check else
                (ROOT / "attached_assets/maroland1_1796229359877").read_bytes())
    original_graphics = game_graphics(
        text_font=text_font.read_bytes() if text_font is not None else None,
    )
    graphics = compact_bundle(original_graphics) if compact else original_graphics
    total = len(database) + len(graphics)
    report = size_report(
        len(graphics), len(database), available_banks=available_banks,
        saved_bytes=len(original_graphics) - len(graphics),
    )
    report.require_fit()
    stem = "T1" if picture_check else "maro1"
    readme = ("master128-t1-font-scroll-test.md" if picture_check else
              "master128-maro1-t1-test.md")
    payloads = {
        "DAADRUN": runtime,
        stem + "DB" if picture_check else "maro1db": database,
        stem + "GR" if picture_check else "maro1gr": graphics,
        "LOADER.bas": (
            ROOT / "src/master128/master128_asset_loader.bas"
        ).read_bytes(),
        "README.txt": (
            ROOT / "docs" / readme
        ).read_bytes(),
    }
    payloads["README.txt"] = (
        b"BDG V2 BUILD: regenerate all graphics; use this matched runtime.\n"
        b"Previous physical hardware confirmations apply to V1, not this build.\n\n"
        + payloads["README.txt"]
    )
    if text_font is not None or compact:
        payloads["README.txt"] = (
            "GENERATED VARIANT (not the historical shared-font hardware result)\n"
            + ("Separate selected ordinary-text and original CPC picture fonts retained.\n"
               if text_font is not None else "Historical shared CPC font explicitly retained.\n")
            + f"Lossless compaction requested: {compact}\n{report}\n"
            + "See MANIFEST.json for this variant's sizes and checksums. "
            "Historical hardware results below do not qualify this generated variant.\n\n"
        ).encode() + payloads["README.txt"]
    manifest = {
        "combined_asset_bytes": total,
        "required_16k_banks": report.required_banks,
        "size_report": str(report),
        "font_policy": "separate selected text font and CPC picture font" if text_font else "explicit legacy shared CPC font fixture",
        "compaction_requested": compact,
        "picture_ids": [entry.entry_id for entry in validate_bytes(graphics).entries if entry.kind == 0],
        "files": {
            name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            for name, data in payloads.items()
        },
    }
    payloads["MANIFEST.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name, data in payloads.items():
            archive.writestr(name, data)
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise ValueError("Package integrity check failed")
        for name, data in payloads.items():
            if archive.read(name) != data:
                raise ValueError(f"Package payload changed: {name}")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runtime-archive", type=Path,
        help="optional archive containing spanish/DAADRUN; must support BDG v2",
    )
    parser.add_argument(
        "--output", type=Path,
    )
    parser.add_argument("--picture-check", action="store_true")
    parser.add_argument("--font", type=Path, help="retain this separate ordinary-text font; omit only for the historical shared-CPC-font fixture")
    parser.add_argument("--compact", action="store_true", help="lossless command compaction, with no font substitution")
    parser.add_argument("--banks", type=int, default=4, help="free 16 KB banks, 1..4")
    args = parser.parse_args()
    output = args.output or ROOT / "docs/downloads" / (
        "BBC-t1-font-scroll-test.zip" if args.picture_check else
        "BBC-maro1-t1-font-test.zip"
    )
    print(json.dumps(package(
        args.runtime_archive, output, picture_check=args.picture_check,
        text_font=args.font, compact=args.compact, available_banks=args.banks,
    ), indent=2))


if __name__ == "__main__":
    main()
