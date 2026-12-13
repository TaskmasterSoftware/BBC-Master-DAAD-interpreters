"""Banked DDB byte reader and DAAD DDB v1-v3 header inspector."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

from .master128_memory import BANK_SIZE, ResourceExtent

DDB_V1_HEADER_SIZE = 32
DDB_V2_HEADER_SIZE = 60
DDB_HEADER_SIZE = DDB_V2_HEADER_SIZE
DDB_V1_POINTER_FIELDS = {
    "compressed_text": 8,
    "process_table": 10,
    "object_text_lookup": 12,
    "location_text_lookup": 14,
    "message_text_lookup": 16,
    "system_message_lookup": 18,
    "connections_lookup": 20,
    "vocabulary": 22,
    "object_initially_at": 24,
    "object_names": 26,
    "object_attributes": 28,
}
DDB_POINTER_FIELDS = {
    "compressed_text": 8,
    "process_table": 10,
    "object_text_lookup": 12,
    "location_text_lookup": 14,
    "message_text_lookup": 16,
    "system_message_lookup": 18,
    "connections_lookup": 20,
    "vocabulary": 22,
    "object_initially_at": 24,
    "object_names": 26,
    "object_attributes": 28,
    "object_extra_attributes": 30,
}
DDB_FILE_END_OFFSET = 32
DDB_EXTVEC_OFFSET = 34
DDB_EXTVEC_COUNT = 13
TEXT_XOR = 0xFF
TEXT_TERMINATOR = ord("\n") ^ TEXT_XOR
MAX_TOKEN_COUNT = 129
MAX_TEXT_BYTES = 4096
VOCABULARY_TYPE_NOUN = 2
VOCABULARY_TYPE_ADJECTIVE = 3

MACHINE_NAMES = {
    0: "PC",
    1: "Spectrum",
    2: "Commodore 64",
    3: "Amstrad CPC",
    4: "MSX",
    5: "Atari ST",
    6: "Amiga",
    7: "PCW",
    9: "BBC",
    13: "HTML",
    14: "Commodore Plus/4",
    15: "MSX2",
}
BASE_ADDRESS_BY_MACHINE = {
    0: 0x0000,
    1: 0x8400,
    2: 0x3880,
    3: 0x2880,
    4: 0x0100,
    5: 0x0000,
    6: 0x0000,
    7: 0x0100,
    9: 0x8400,
    13: 0x0000,
    14: 0x7080,
    15: 0x0000,
}
BIG_ENDIAN_MACHINES = frozenset((5, 6))


class DdbReaderError(ValueError):
    """Raised when a bank map or DDB header is invalid."""


class BankedFileReader:
    """Read a file by logical offset across non-contiguous sideways-RAM banks."""

    def __init__(
        self,
        bank_memory: Mapping[int, bytes | bytearray],
        extents: Sequence[ResourceExtent],
        file_size: int,
    ) -> None:
        if isinstance(file_size, bool) or not isinstance(file_size, int) or file_size < 0:
            raise DdbReaderError("file size must be a non-negative integer")
        self.file_size = file_size
        self.extents = tuple(sorted(extents, key=lambda item: item.file_offset))
        self.bank_memory: dict[int, bytes] = {}
        for bank, memory in bank_memory.items():
            if isinstance(bank, bool) or not isinstance(bank, int) or bank not in range(4, 8):
                raise DdbReaderError("bank IDs must be in 4..7")
            if len(memory) != BANK_SIZE:
                raise DdbReaderError(f"ROM {bank} memory image must be exactly {BANK_SIZE} bytes")
            self.bank_memory[bank] = bytes(memory)

        expected_file_offset = 0
        physical_ranges: dict[int, list[tuple[int, int]]] = {}
        for extent in self.extents:
            if extent.length <= 0:
                raise DdbReaderError("file extents must have positive length")
            if extent.file_offset != expected_file_offset:
                raise DdbReaderError("file extents must cover the file exactly without gaps or overlap")
            if extent.bank not in self.bank_memory:
                raise DdbReaderError(f"missing memory image for ROM {extent.bank}")
            if extent.bank_offset < 0 or extent.bank_end > BANK_SIZE:
                raise DdbReaderError(f"extent exceeds the 16 KiB window in ROM {extent.bank}")
            ranges = physical_ranges.setdefault(extent.bank, [])
            if any(max(extent.bank_offset, start) < min(extent.bank_end, end) for start, end in ranges):
                raise DdbReaderError(f"physical extents overlap in ROM {extent.bank}")
            ranges.append((extent.bank_offset, extent.bank_end))
            expected_file_offset = extent.file_end
        if expected_file_offset != file_size:
            raise DdbReaderError("file extents do not cover the declared file size")

    @classmethod
    def from_bytes(
        cls,
        data: bytes,
        banks: Sequence[int] = (4, 5, 6, 7),
    ) -> BankedFileReader:
        """Pack contiguous bytes into page images for tests and host inspection."""
        if not banks and data:
            raise DdbReaderError("at least one bank is required for non-empty data")
        if len(data) > len(banks) * BANK_SIZE:
            raise DdbReaderError("file exceeds the supplied sideways-RAM pages")
        memory = {bank: bytearray(BANK_SIZE) for bank in banks}
        extents: list[ResourceExtent] = []
        file_offset = 0
        for bank in banks:
            length = min(len(data) - file_offset, BANK_SIZE)
            if length <= 0:
                break
            memory[bank][:length] = data[file_offset : file_offset + length]
            extents.append(ResourceExtent(file_offset, bank, 0, length))
            file_offset += length
        return cls(memory, extents, len(data))

    def read(self, file_offset: int, length: int) -> bytes:
        """Return the requested file range, including reads across bank edges."""
        if isinstance(file_offset, bool) or not isinstance(file_offset, int):
            raise DdbReaderError("file offset must be an integer")
        if isinstance(length, bool) or not isinstance(length, int):
            raise DdbReaderError("read length must be an integer")
        if file_offset < 0 or length < 0 or file_offset + length > self.file_size:
            raise DdbReaderError("read range is outside the file")
        if length == 0:
            return b""

        end = file_offset + length
        cursor = file_offset
        result = bytearray()
        for extent in self.extents:
            if extent.file_end <= cursor:
                continue
            if extent.file_offset > cursor:
                break
            take_end = min(end, extent.file_end)
            bank_offset = extent.bank_offset + cursor - extent.file_offset
            result.extend(self.bank_memory[extent.bank][bank_offset : bank_offset + take_end - cursor])
            cursor = take_end
            if cursor == end:
                return bytes(result)
        raise DdbReaderError("read range is not covered by the bank map")


@dataclass(frozen=True)
class DdbHeader:
    version: int
    header_size: int
    machine_id: int
    machine_name: str
    language_id: int
    submachine_id: int
    object_count: int
    location_count: int
    message_count: int
    system_message_count: int
    process_count: int
    base_address: int
    byte_order: str
    absolute_pointers: Mapping[str, int | None]
    file_offsets: Mapping[str, int | None]
    file_end_address: int
    file_size: int
    extern_vectors: tuple[int, ...]


def parse_ddb_header(reader: BankedFileReader) -> DdbHeader:
    """Parse a legacy v1 or DRC v2/v3 header and normalize absolute pointers."""
    if reader.file_size < DDB_V1_HEADER_SIZE:
        raise DdbReaderError(f"DDB is shorter than its {DDB_V1_HEADER_SIZE}-byte v1 header")
    raw = reader.read(0, DDB_V1_HEADER_SIZE)
    version = raw[0]
    if version not in (1, 2, 3):
        raise DdbReaderError(f"unsupported DDB version {version}")
    header_size = DDB_V1_HEADER_SIZE if version == 1 else DDB_V2_HEADER_SIZE
    if reader.file_size < header_size:
        raise DdbReaderError(f"DDB v{version} is shorter than its {header_size}-byte header")
    if header_size > DDB_V1_HEADER_SIZE:
        raw = reader.read(0, header_size)

    machine_and_language = raw[1]
    machine_id = machine_and_language >> 4
    if machine_id not in BASE_ADDRESS_BY_MACHINE:
        raise DdbReaderError(f"unknown DAAD machine ID {machine_id}")
    machine_name = MACHINE_NAMES[machine_id]
    if machine_id == 9 and raw[2] == 1:
        machine_name = "BBC Master"
    elif machine_id == 9 and raw[2] == 2:
        machine_name = "BBC B+ 128"
    byte_order = "big" if machine_id in BIG_ENDIAN_MACHINES else "little"
    base_address = BASE_ADDRESS_BY_MACHINE[machine_id]

    def word_at(offset: int) -> int:
        return int.from_bytes(raw[offset : offset + 2], byte_order)

    pointer_fields = DDB_V1_POINTER_FIELDS if version == 1 else DDB_POINTER_FIELDS
    file_end_offset = 30 if version == 1 else DDB_FILE_END_OFFSET
    file_end_address = word_at(file_end_offset)
    declared_size = file_end_address - base_address
    if declared_size != reader.file_size:
        raise DdbReaderError(
            f"header declares {declared_size} DDB bytes, but bank map contains {reader.file_size}"
        )

    absolute_pointers: dict[str, int | None] = {}
    file_offsets: dict[str, int | None] = {}
    for name, offset in pointer_fields.items():
        address = word_at(offset)
        absolute_pointers[name] = address or None
        if address == 0:
            file_offsets[name] = None
            continue
        file_offset = address - base_address
        if not 0 <= file_offset <= reader.file_size:
            raise DdbReaderError(
                f"{name} pointer {address:#06x} is outside the declared DDB"
            )
        file_offsets[name] = file_offset

    vectors = () if version == 1 else tuple(
        word_at(DDB_EXTVEC_OFFSET + 2 * index) for index in range(DDB_EXTVEC_COUNT)
    )
    return DdbHeader(
        version=version,
        header_size=header_size,
        machine_id=machine_id,
        machine_name=machine_name,
        language_id=machine_and_language & 0x0F,
        submachine_id=raw[2],
        object_count=raw[3],
        location_count=raw[4],
        message_count=raw[5],
        system_message_count=raw[6],
        process_count=raw[7],
        base_address=base_address,
        byte_order=byte_order,
        absolute_pointers=absolute_pointers,
        file_offsets=file_offsets,
        file_end_address=file_end_address,
        file_size=reader.file_size,
        extern_vectors=vectors,
    )


@dataclass(frozen=True)
class DdbConnection:
    direction: int
    destination: int


@dataclass(frozen=True)
class DdbVocabularyWord:
    word: bytes
    value: int
    word_type: int


@dataclass(frozen=True)
class DdbObject:
    index: int
    noun_value: int | None
    adjective_value: int | None
    noun_words: tuple[bytes, ...]
    adjective_words: tuple[bytes, ...]
    initial_value: int
    initial_state: str
    initial_location: int | None


class DdbContentReader:
    """Read common game records from a banked DDB image."""

    def __init__(self, reader: BankedFileReader, header: DdbHeader | None = None) -> None:
        self.reader = reader
        self.header = header or parse_ddb_header(reader)
        self.tokens = self._read_tokens()

    def _lookup_pointer(self, table_name: str, index: int, count: int) -> int:
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < count:
            raise DdbReaderError(f"{table_name} index must be in 0..{count - 1}")
        table_offset = self.header.file_offsets.get(table_name)
        if table_offset is None:
            raise DdbReaderError(f"DDB has no {table_name} table")
        address = int.from_bytes(
            self.reader.read(table_offset + 2 * index, 2), self.header.byte_order
        )
        file_offset = address - self.header.base_address
        if not self.header.header_size <= file_offset < self.reader.file_size:
            raise DdbReaderError(f"{table_name}[{index}] points outside DDB content")
        return file_offset

    def _text_body_offsets(self) -> list[int]:
        offsets: list[int] = []
        for table_name, count in (
            ("location_text_lookup", self.header.location_count),
            ("message_text_lookup", self.header.message_count),
            ("system_message_lookup", self.header.system_message_count),
        ):
            if not count or self.header.file_offsets.get(table_name) is None:
                continue
            for index in range(count):
                offsets.append(self._lookup_pointer(table_name, index, count))
        return offsets

    def _read_tokens(self) -> tuple[bytes, ...]:
        token_start = self.header.file_offsets.get("compressed_text")
        if token_start is None:
            return ()
        next_text = min((offset for offset in self._text_body_offsets() if offset > token_start), default=None)
        if next_text is None:
            return ()
        token_bytes = self.reader.read(token_start, next_text - token_start)
        tokens: list[bytes] = []
        token = bytearray()
        for value in token_bytes:
            if value & 0x80:
                token.append(value & 0x7F)
                tokens.append(bytes(token))
                token.clear()
                if len(tokens) > MAX_TOKEN_COUNT:
                    raise DdbReaderError(f"token table exceeds {MAX_TOKEN_COUNT} entries")
            else:
                token.append(value)
        if any(token):
            raise DdbReaderError("token table ends with an incomplete non-padding token")
        return tuple(tokens)

    def _read_text_entry(self, table_name: str, count: int, index: int) -> bytes:
        offset = self._lookup_pointer(table_name, index, count)
        expanded = bytearray()
        for length in range(MAX_TEXT_BYTES):
            stored = self.reader.read(offset + length, 1)[0]
            character = stored ^ TEXT_XOR
            if stored == TEXT_TERMINATOR:
                return bytes(expanded)
            if self.tokens and 128 <= character <= 255:
                token_index = character - 127
                if token_index >= len(self.tokens):
                    raise DdbReaderError(
                        f"{table_name}[{index}] refers to missing text token {token_index}"
                    )
                expanded.extend(self.tokens[token_index])
            else:
                expanded.append(character)
        raise DdbReaderError(
            f"{table_name}[{index}] has no text terminator within {MAX_TEXT_BYTES} bytes"
        )

    def read_location_description(self, index: int) -> bytes:
        """Return one location description as DAAD character-code bytes."""
        return self._read_text_entry(
            "location_text_lookup", self.header.location_count, index
        )

    def read_message(self, index: int) -> bytes:
        """Return one user message as DAAD character-code bytes."""
        return self._read_text_entry("message_text_lookup", self.header.message_count, index)

    def read_system_message(self, index: int) -> bytes:
        """Return one system message as DAAD character-code bytes."""
        return self._read_text_entry(
            "system_message_lookup", self.header.system_message_count, index
        )

    def read_connections(self, index: int) -> tuple[DdbConnection, ...]:
        """Return one location's (direction, destination) pairs."""
        offset = self._lookup_pointer("connections_lookup", index, self.header.location_count)
        connections: list[DdbConnection] = []
        cursor = offset
        for _ in range(256):
            value = self.reader.read(cursor, 1)[0]
            cursor += 1
            if value == 0xFF:
                return tuple(connections)
            if cursor >= self.reader.file_size:
                raise DdbReaderError(f"location {index} has a truncated connection pair")
            destination = self.reader.read(cursor, 1)[0]
            cursor += 1
            if destination >= self.header.location_count:
                raise DdbReaderError(
                    f"location {index} connection destination {destination} is outside the game"
                )
            connections.append(DdbConnection(value, destination))
        raise DdbReaderError(f"location {index} connections have no terminator")

    def read_vocabulary(self) -> tuple[DdbVocabularyWord, ...]:
        """Read the 5-character, XOR-obfuscated vocabulary records."""
        vocabulary_offset = self.header.file_offsets.get("vocabulary")
        if vocabulary_offset is None:
            raise DdbReaderError("DDB has no vocabulary table")
        vocabulary: list[DdbVocabularyWord] = []
        cursor = vocabulary_offset
        while cursor < self.reader.file_size:
            first = self.reader.read(cursor, 1)[0]
            if first == 0:
                return tuple(vocabulary)
            record = self.reader.read(cursor, 7)
            value = record[5]
            if value == 0 or value == 0xFF:
                raise DdbReaderError(f"vocabulary record at file+{cursor:#x} has invalid value {value}")
            word = bytes(character ^ TEXT_XOR for character in record[:5]).rstrip(b" ")
            vocabulary.append(DdbVocabularyWord(word, value, record[6]))
            cursor += 7
        raise DdbReaderError("vocabulary table has no zero terminator")

    def read_objects(self) -> tuple[DdbObject, ...]:
        """Read object noun/adjective references and starting positions."""
        names_offset = self.header.file_offsets.get("object_names")
        starts_offset = self.header.file_offsets.get("object_initially_at")
        if names_offset is None or starts_offset is None:
            raise DdbReaderError("DDB is missing an object names or initial-positions table")
        names = self.reader.read(names_offset, self.header.object_count * 2)
        starts = self.reader.read(starts_offset, self.header.object_count + 1)
        if starts[-1] != 0xFF:
            raise DdbReaderError("object initial-positions table has no FF terminator")
        vocabulary = self.read_vocabulary()
        words_by_value_and_type: dict[tuple[int, int], list[bytes]] = {}
        for entry in vocabulary:
            words_by_value_and_type.setdefault((entry.value, entry.word_type), []).append(entry.word)

        objects: list[DdbObject] = []
        for index in range(self.header.object_count):
            noun_id, adjective_id = names[2 * index : 2 * index + 2]
            initial_value = starts[index]
            noun_value = noun_id if noun_id not in (0, 0xFF) else None
            adjective_value = adjective_id if adjective_id not in (0, 0xFF) else None
            if initial_value == 0xFC:
                initial_state, initial_location = "not-created", None
            elif initial_value == 0xFD:
                initial_state, initial_location = "worn", None
            elif initial_value == 0xFE:
                initial_state, initial_location = "carried", None
            elif initial_value < 0xFC:
                if initial_value >= self.header.location_count:
                    raise DdbReaderError(
                        f"object {index} starts at undefined location {initial_value}"
                    )
                initial_state, initial_location = "location", initial_value
            else:
                raise DdbReaderError(f"object {index} has invalid initial position {initial_value}")
            objects.append(
                DdbObject(
                    index=index,
                    noun_value=noun_value,
                    adjective_value=adjective_value,
                    noun_words=(
                        tuple(
                            words_by_value_and_type.get(
                                (noun_value, VOCABULARY_TYPE_NOUN), ()
                            )
                        )
                        if noun_value is not None
                        else ()
                    ),
                    adjective_words=(
                        tuple(
                            words_by_value_and_type.get(
                                (adjective_value, VOCABULARY_TYPE_ADJECTIVE), ()
                            )
                        )
                        if adjective_value is not None
                        else ()
                    ),
                    initial_value=initial_value,
                    initial_state=initial_state,
                    initial_location=initial_location,
                )
            )
        return tuple(objects)


def _run_cli(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect a raw DAAD DDB header.")
    parser.add_argument("file", type=Path)
    parser.add_argument(
        "--location",
        type=int,
        action="append",
        default=[],
        help="also print this zero-based location's decoded text bytes and connections",
    )
    parser.add_argument(
        "--objects",
        action="store_true",
        help="also print object vocabulary names and starting positions",
    )
    parser.add_argument(
        "--message",
        type=int,
        action="append",
        default=[],
        help="also print this zero-based user-message text",
    )
    parser.add_argument(
        "--system-message",
        type=int,
        action="append",
        default=[],
        help="also print this zero-based system-message text",
    )
    args = parser.parse_args(argv)
    try:
        reader = BankedFileReader.from_bytes(args.file.read_bytes())
        header = parse_ddb_header(reader)
        print(
            f"DDB v{header.version}: {header.machine_name}, language {header.language_id}, "
            f"{header.file_size} bytes"
        )
        print(
            f"Objects {header.object_count}; locations {header.location_count}; "
            f"messages {header.message_count}; system messages {header.system_message_count}; "
            f"processes {header.process_count}"
        )
        print(f"Original load base: &{header.base_address:04X}; byte order: {header.byte_order}")
        for name, file_offset in header.file_offsets.items():
            absolute = header.absolute_pointers[name]
            shown = "absent" if file_offset is None else f"file+&{file_offset:04X} (abs &{absolute:04X})"
            print(f"{name}: {shown}")
        if args.location or args.message or args.system_message or args.objects:
            content = DdbContentReader(reader, header)
        if args.location:
            for index in args.location:
                print(f"location {index} text bytes: {content.read_location_description(index)!r}")
                print(f"location {index} connections: {content.read_connections(index)!r}")
        if args.objects:
            for item in content.read_objects():
                noun = b"/".join(item.noun_words) or (
                    f"value-{item.noun_value}".encode() if item.noun_value is not None else b"(none)"
                )
                adjective = b"/".join(item.adjective_words) or (
                    f"value-{item.adjective_value}".encode()
                    if item.adjective_value is not None
                    else b"(none)"
                )
                start = (
                    str(item.initial_location)
                    if item.initial_state == "location"
                    else item.initial_state
                )
                print(
                    f"object {item.index}: noun {noun!r}; adjective {adjective!r}; "
                    f"starts {start} (raw {item.initial_value})"
                )
        for index in args.message:
            print(f"message {index} text bytes: {content.read_message(index)!r}")
        for index in args.system_message:
            print(
                f"system message {index} text bytes: "
                f"{content.read_system_message(index)!r}"
            )
        return 0
    except (OSError, DdbReaderError) as error:
        print(f"daad-ddb: error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(_run_cli())
