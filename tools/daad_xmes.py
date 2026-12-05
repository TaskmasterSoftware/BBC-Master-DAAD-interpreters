"""Build and inspect BBC V3 RAM XMessages, using the game's DAAD dictionary.

The file has no header: XMES operands are byte offsets into its raw contents.
Each record contains XOR-FF DAAD text ending in F5. Physical RAM-bank
boundaries do not require padding on the BBC.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Mapping, Sequence


MAX_MESSAGE = 511
MAX_PACK = 65536


class XMessageError(ValueError):
    """Malformed or unrepresentable external text."""


def tokens_from_ddb(data: bytes) -> tuple[bytes, ...]:
    from tools.daad_ddb import BankedFileReader, DdbContentReader

    content = DdbContentReader(BankedFileReader.from_bytes(data))
    if content.header.file_offsets.get("compressed_text") is not None and not content.tokens:
        raise XMessageError("cannot determine the DDB dictionary; refusing uncompressed fallback")
    return content.tokens


def decode_message(data: bytes, offset: int, tokens: Sequence[bytes] = ()) -> bytes:
    """Validate one referenced record, including its expanded length."""
    if isinstance(offset, bool) or not isinstance(offset, int) or not 0 <= offset < len(data):
        raise XMessageError("message offset is outside the XM file")
    if len(data) > MAX_PACK:
        raise XMessageError("XMessages exceed 64 KiB")
    result = bytearray()
    for stored in data[offset:offset + MAX_MESSAGE + 1]:
        character = stored ^ 255
        if character == 10:
            return bytes(result)
        if tokens and character >= 128:
            index = character - 127
            if index >= len(tokens):
                raise XMessageError(f"message refers to missing DDB token {index}")
            result.extend(tokens[index])
        else:
            result.append(character)
        if len(result) > MAX_MESSAGE:
            raise XMessageError("expanded message exceeds 511 characters")
    raise XMessageError("message lacks a terminator within 512 encoded bytes")


def build_xmessages(
    messages: Mapping[str, str | bytes | list[int]],
    tokens: Sequence[bytes] = (),
) -> tuple[bytes, list[dict[str, object]]]:
    """Return a pack and named offsets; strings use literal Latin-1 font codes.

    Newlines are encoded as DAAD CR, not its reserved LF terminator. A supplied
    dictionary is indexed exactly like the DDB: token zero is not referenced.
    """
    if not isinstance(messages, Mapping) or not messages:
        raise XMessageError("provide a non-empty object of named messages")
    candidates = sorted(
        ((token, index + 127) for index, token in enumerate(tokens)
         if 1 <= index <= 128 and len(token) > 1),
        key=lambda item: len(item[0]), reverse=True,
    )
    pack = bytearray()
    records = []
    for name, value in messages.items():
        if not isinstance(name, str) or not name:
            raise XMessageError("message names must be non-empty strings")
        if isinstance(value, str):
            try:
                text = value.encode("latin-1")
            except UnicodeEncodeError as error:
                raise XMessageError(
                    f"{name}: use the game's font byte codes, not Unicode beyond Latin-1"
                ) from error
        elif isinstance(value, bytes):
            text = value
        elif isinstance(value, list) and all(
            not isinstance(c, bool) and isinstance(c, int) and 0 <= c <= 255
            for c in value
        ):
            text = bytes(value)
        else:
            raise XMessageError(f"{name}: expected text or a list of font byte codes")
        text = text.replace(b"\r\n", b"\r").replace(b"\n", b"\r")
        if len(text) > MAX_MESSAGE:
            raise XMessageError(f"{name}: message exceeds 511 characters")
        encoded = bytearray()
        position = 0
        while position < len(text):
            match = next(
                ((token, code) for token, code in candidates
                 if text.startswith(token, position)), None,
            )
            if match is not None:
                token, code = match
                encoded.append(code ^ 255)
                position += len(token)
            else:
                character = text[position]
                if tokens and character >= 128:
                    raise XMessageError(
                        f"{name}: font codes 128-255 are token references with this DDB"
                    )
                encoded.append(character ^ 255)
                position += 1
        encoded.append(0xF5)
        offset = len(pack)
        pack.extend(encoded)
        if len(pack) > MAX_PACK:
            raise XMessageError("XMessages exceed 64 KiB")
        if decode_message(bytes(pack), offset, tokens) != text:
            raise XMessageError(f"{name}: text cannot be represented by the DAAD encoding")
        records.append({
            "name": name, "offset": offset, "low": offset & 255,
            "high": offset >> 8, "encoded_bytes": len(encoded),
            "decoded_bytes": len(text),
        })
    return bytes(pack), records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    build = subparsers.add_parser("build", help="build a raw XM pack from named JSON strings")
    build.add_argument("source", type=Path)
    build.add_argument("output", type=Path)
    build.add_argument("--ddb", type=Path, help="use this game's compression dictionary")
    build.add_argument("--offsets", type=Path, help="offset manifest; default OUTPUT.offsets.json")
    build.add_argument("--force", action="store_true")
    inspect = subparsers.add_parser("inspect", help="decode one offset in an existing XM/XMB")
    inspect.add_argument("source", type=Path)
    inspect.add_argument("offset", type=lambda s: int(s, 0))
    inspect.add_argument("--ddb", type=Path)
    args = parser.parse_args()
    try:
        tokens = tokens_from_ddb(args.ddb.read_bytes()) if args.ddb else ()
        if args.command == "inspect":
            print(json.dumps({
                "offset": args.offset,
                "font_bytes": list(decode_message(args.source.read_bytes(), args.offset, tokens)),
            }))
            return
        output_manifest = args.offsets or Path(str(args.output) + ".offsets.json")
        protected = {args.source.resolve()}
        if args.ddb:
            protected.add(args.ddb.resolve())
        destinations = (args.output, output_manifest)
        if len({p.resolve() for p in destinations}) != 2:
            raise XMessageError("XM output and offset manifest must be different files")
        for path in destinations:
            if path.resolve() in protected or (path.exists() and not args.force):
                raise XMessageError(f"refusing to overwrite {path}")
        messages = json.loads(args.source.read_text())
        packed, records = build_xmessages(messages, tokens)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        output_manifest.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(packed)
        output_manifest.write_text(json.dumps({
            "format": "DAAD V3 raw XM", "bytes": len(packed), "messages": records,
        }, indent=2) + "\n")
        print(f"Wrote {len(records)} messages, {len(packed)} bytes to {args.output}")
    except (OSError, ValueError) as error:
        parser.exit(2, f"XMES: {error}\n")


if __name__ == "__main__":
    main()
