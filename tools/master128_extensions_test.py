"""Build English/Spanish Master 128 diagnostics for native extensions."""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

from tools.bdg import Entry, Font, build_bundle


ROOT = Path(__file__).resolve().parents[1]
PROFILES = ("english", "spanish")
FONT_PATH = ROOT / "attached_assets/0_AD8x8_1796108909879.CHR"
DFS_STEMS = ("EXT", "HOOK")

ENVELOPE = bytes((1, 1, 0, 0, 0, 1, 1, 1, 126, 0, 0, 255, 126, 90))
SOUND = bytes((0x12, 0, 1, 0, 53, 0, 10, 0))

# These are the same inline-reader calls exercised by the real BBC fixtures in
# tests/test_master128_extensions.py. The routine stays position-independent.
EXTERN_READER = bytes((
    0x48,                         # PHA: retain the resolved first operand.
    0xA0, 200, 0x68, 0x91, 0x70,  # Flag 200 = first operand.
    0x20, 0x06, 0x0E,             # NEXT: read first inline byte.
    0xA0, 201, 0x91, 0x70,        # Flag 201 = first inline byte.
    0x20, 0x06, 0x0E,             # NEXT: read second inline byte.
    0xA0, 202, 0x91, 0x70,        # Flag 202 = second inline byte.
    0x60,
))

BANKED_CALL_READER = bytes((
    0x20, 0x03, 0x0E,             # PEEK: read first inline byte.
    0xA0, 203, 0x91, 0x70,        # Flag 203 = first inline byte.
    0x20, 0x06, 0x0E,             # NEXT: read second inline byte.
    0xA0, 204, 0x91, 0x70,        # Flag 204 = second inline byte.
    0xE6, 0x74, 0xD0, 0x02, 0xE6, 0x75,  # Resume after both bytes.
    0x60,
))

OVERRIDE_SFX = bytes((
    0x48,                         # Save first operand.
    0x98,                         # A = second operand.
    0xA0, 211, 0x91, 0x70,        # Flag 211 = second operand.
    0x68,                         # A = first operand.
    0xA0, 210, 0x91, 0x70,        # Flag 210 = first operand.
    0xA0, 212, 0xB1, 0x70,        # Increment hook call count.
    0x18, 0x69, 0x01, 0x91, 0x70,
    0x60,
))


def build_graphics() -> bytes:
    """Provide a valid paired BDG asset and the real diagnostic font."""
    return build_bundle(
        (Entry(0, 1, b"\0", palette=(0, 0, 0, 0),
               initial_ink=0, height=0, width=0),),
        (Font(0, 8, FONT_PATH.read_bytes()),),
        0,
    )


def _database(profile: str, *, override_sfx: bool = False) -> bytes:
    if profile not in PROFILES:
        raise ValueError("unknown language profile")

    if override_sfx:
        messages = (
            "SFX OVERRIDE TEST\rThe hook replaces default MOS sound.",
            "SFX 17 9: an unknown default service is accepted.",
            "SFX 100 7: no default sound should be submitted.",
            "Callbacks returned. Press a key or wait one second.",
            "PASS: the overriding SFX hook handled both calls.",
            "FAIL: the overriding SFX hook was not called twice.",
            "Keyboard/clock OK after SFX hook.",
            "Finished. Hardware checks remain outstanding.",
        )
        pass_flags = ((210, 100), (211, 7), (212, 2))
        actions = bytearray((38, 0, 24, 38, 1, 18, 17, 9,
                             38, 2, 18, 100, 7, 83, 1, 4,
                             38, 3, 24, 38, 6))
        sfx_hook = OVERRIDE_SFX
        extern_hook = None
        call_code = None
    else:
        messages = (
            "BBC NATIVE EXTENSIONS\rDefault sound, EXTERN and CALL tests.",
            "SFX ENVELOPE service 8, then SOUND service 7.",
            "EXTERN reads two inline bytes; banked CALL reads two more.",
            "CALL to MOS OSNEWL (&FFE7) should add a blank line.",
            "Callbacks returned. Press a key or wait one second.",
            "PASS: EXTERN received its first operand.",
            "PASS: EXTERN read both inline bytes.",
            "PASS BANKED CALL inline bytes.",
            "FAIL: a callback value did not match.",
            "Keyboard/clock OK after callbacks.",
            "Finished. Hardware checks remain outstanding.",
        )
        pass_flags = ((200, 17), (201, 0xFE), (202, 0xFC),
                      (203, 0xFE), (204, 0xFC))
        actions = bytearray((38, 0, 24, 38, 1))
        actions.extend(value for flag, value in enumerate(ENVELOPE, 110)
                       for value in (51, flag, value))
        actions.extend((18, 110, 8))
        actions.extend(value for flag, value in enumerate(SOUND, 100)
                       for value in (51, flag, value))
        actions.extend((18, 100, 7, 38, 2,
                        61, 17, 93, 0xFE, 0xFC))
        banked_address_patch = len(actions) + 1
        actions.extend((101, 0xEE, 0xEE, 0xFE, 0xFC,
                        101, 0xE7, 0xFF, 38, 3,
                        83, 1, 4, 38, 4, 24, 38, 9))
        sfx_hook = None
        extern_hook = EXTERN_READER
        call_code = BANKED_CALL_READER

    fail_message = messages.index(
        "FAIL: a callback value did not match."
        if not override_sfx else
        "FAIL: the overriding SFX hook was not called twice."
    )
    pass_messages = (
        (messages.index("PASS: EXTERN received its first operand."),
         messages.index("PASS: EXTERN read both inline bytes."),
         messages.index("PASS BANKED CALL inline bytes."))
        if not override_sfx else
        (messages.index("PASS: the overriding SFX hook handled both calls."),)
    )

    data = bytearray(60)
    data[:8] = bytes((
        2, 0x11 if profile == "spanish" else 0x10,
        0, 0, 0, len(messages), 17, 1,
    ))

    def pointer(offset: int) -> bytes:
        return (0x8400 + offset).to_bytes(2, "little")

    def store(payload: bytes) -> int:
        offset = len(data)
        data.extend(payload)
        return offset

    def text(value: str) -> int:
        return store(bytes(char ^ 0xFF for char in value.encode("ascii")) + b"\xf5")

    empty = text("")
    message_offsets = [text(value) for value in messages]
    data[16:18] = pointer(store(b"".join(pointer(offset) for offset in message_offsets)))
    system_offsets = [empty] * 17
    system_offsets[16] = text("Press a key or wait for the timeout.")
    data[18:20] = pointer(store(b"".join(pointer(offset) for offset in system_offsets)))
    data[22:24] = pointer(store(b"\0"))

    entry_streams: list[bytes] = []
    entry_streams.append(bytes(actions))
    if override_sfx:
        for flag, expected in pass_flags:
            entry_streams.append(bytes((13, flag, expected, 38, pass_messages[0])))
            entry_streams.append(bytes((141, flag, expected, 38, fail_message)))
    else:
        for (flag, expected), message_index in zip(pass_flags, (
            pass_messages[0], pass_messages[1], pass_messages[1],
            pass_messages[2], pass_messages[2],
        )):
            entry_streams.append(bytes((13, flag, expected, 38, message_index)))
            entry_streams.append(bytes((141, flag, expected, 38, fail_message)))
    entry_streams.append(bytes((38, len(messages) - 1, 22)))

    stream_offsets = [store(stream + b"\xff") for stream in entry_streams]
    entry_table = store(b"".join(
        b"\xff\xff" + pointer(stream_offset)
        for stream_offset in stream_offsets
    ) + b"\0")
    data[10:12] = pointer(store(pointer(entry_table)))

    if extern_hook is not None:
        data[34:36] = pointer(len(data))
        data.extend(extern_hook)
    if sfx_hook is not None:
        data[36:38] = pointer(len(data))
        data.extend(sfx_hook)
    if call_code is not None:
        address = 0x8400 + len(data)
        data.extend(call_code)
        actions_offset = stream_offsets[0]
        data[actions_offset + banked_address_patch:
            actions_offset + banked_address_patch + 2] = address.to_bytes(2, "little")

    data[32:34] = pointer(len(data))
    return bytes(data)


def build_default_database(profile: str = "english") -> bytes:
    """Build EXTDB, which exercises default MOS SFX and native calls."""
    return _database(profile)


def build_override_database(profile: str = "english") -> bytes:
    """Build HOOKDB, which proves an SFX hook replaces both MOS services."""
    return _database(profile, override_sfx=True)


README = """BBC MASTER 128 - NATIVE EXTENSION TEST

Choose one language folder and keep all files from that folder together.
Do not mix English and Spanish DAADRUN builds.

LOAD THE INTERPRETER
1. Import DAADRUN and its .inf file, EXTDB/EXTGR and their .inf files, and
   HOOKDB/HOOKGR and their .inf files into the same current DFS directory.
2. Load/execute DAADRUN at &0E00. It is the extensionless interpreter binary.
3. Run your working paired-asset loader and enter EXT or HOOK. LOADER.bas is
   supplied as the current ASCII listing, not as a tokenized BASIC program.

DEFAULT SERVICES - choose game EXT
1. Press a key at the opening screen.
2. The interpreter submits one ENVELOPE block through SFX service 8, then one
   SOUND block through service 7. A short note at BBC pitch 53 should sound.
3. EXTERN should report PASS for its first operand and both inline bytes.
   The banked CALL should report PASS for both inline bytes.
4. CALL to MOS OSNEWL at &FFE7 should return and add a blank line.
5. At the final timed ANYKEY, press a key and confirm it continues. Relaunch
   EXT, reach the same prompt, and leave it idle; it should continue after
   about one second. This checks MOS clock and keyboard operation after the
   extension callbacks.
6. The database prints a final message only after returning to normal DAAD
   execution. It does not claim the physical sound or callback checks passed
   automatically; compare the PASS markers and the expected sound above.

OVERRIDING SFX HOOK - choose game HOOK
1. Press a key at the opening screen.
2. The SFX hook receives service 9 (which the default handler rejects) and
   then service 7. No default MOS sound should be submitted or heard.
3. The hook should report PASS after both calls. BAD DDB DATA means the hook
   was not used to replace default service handling.
4. At the final timed ANYKEY, press a key, then relaunch HOOK and let the
   timeout expire. Both returns should leave keyboard and clock operation
   working normally.

Before using these databases, run only trusted code assembled for this BBC
interface. CALL is native machine code, not sandboxed, and can crash a Master.

CPU tests execute these DDBs and the real extension fixtures in
tests/test_master128_extensions.py with MOS stubs. They verify packaging,
flag-block arguments, inline reads, callback continuation and simulated
keyboard/clock behavior. They do NOT verify physical audible sound, hardware
interrupt preservation, or banked calls into MOS. Those three hardware checks
remain outstanding until tested on a physical Master.
"""


def package(output: Path) -> Path:
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["make", "-C", str(ROOT / "src/master128"), "profiles"],
        check=True,
    )
    graphics = build_graphics()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("README.txt", README)
        for profile in PROFILES:
            files = {
                "DAADRUN": (
                    ROOT / f"generated-artifacts/master128_interpreter_{profile}.bin"
                ).read_bytes(),
                "EXTDB": build_default_database(profile),
                "EXTGR": graphics,
                "HOOKDB": build_override_database(profile),
                "HOOKGR": graphics,
                "LOADER.bas": (
                    ROOT / "src/master128/master128_asset_loader.bas"
                ).read_bytes(),
            }
            for name in ("DAADRUN", "EXTDB", "EXTGR", "HOOKDB", "HOOKGR"):
                address = "00000E00" if name == "DAADRUN" else "00000000"
                files[name + ".inf"] = (
                    f"$.{name} {address} {address}\n"
                ).encode("ascii")
            for name, payload in files.items():
                archive.writestr(f"{profile}/{name}", payload)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "docs/downloads/master128-native-extensions-test.zip",
    )
    print(package(parser.parse_args().output))


if __name__ == "__main__":
    main()
