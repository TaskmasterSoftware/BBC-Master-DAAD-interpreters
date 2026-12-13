import unittest

from tools.bdg import Entry, Font, build_bundle, validate_bytes
from tools.master128_memory import BANK_SIZE, ResourceExtent
from tools.daad_ddb import (
    BankedFileReader,
    DDB_POINTER_FIELDS,
    DDB_V1_POINTER_FIELDS,
    DdbContentReader,
    DdbConnection,
    DdbReaderError,
    parse_ddb_header,
)


def make_ddb(
    version: int = 3, machine_id: int = 1, file_size: int = 100,
    submachine_id: int = 0x5F,
) -> bytes:
    data = bytearray(file_size)
    data[0] = version
    data[1] = machine_id << 4
    data[2] = submachine_id
    data[3:8] = bytes((1, 2, 3, 4, 5))
    base = {
        1: 0x8400, 2: 0x3880, 3: 0x2880, 4: 0x0100, 5: 0, 9: 0x8400,
    }.get(machine_id, 0)
    byte_order = "big" if machine_id == 5 else "little"
    pointer_fields = DDB_V1_POINTER_FIELDS if version == 1 else DDB_POINTER_FIELDS
    for offset in pointer_fields.values():
        data[offset : offset + 2] = (base + 60).to_bytes(2, byte_order)
    data[8:10] = (0).to_bytes(2, byte_order)  # no compression table
    end_offset = 30 if version == 1 else 32
    data[end_offset : end_offset + 2] = (base + file_size).to_bytes(2, byte_order)
    return bytes(data)


def make_content_ddb() -> bytes:
    data = bytearray(make_ddb(file_size=108))
    base = 0x8400
    data[4] = 2
    data[5] = 1
    data[6] = 1
    data[8:10] = (base + 59).to_bytes(2, "little")
    data[14:16] = (base + 80).to_bytes(2, "little")
    data[16:18] = (base + 94).to_bytes(2, "little")
    data[18:20] = (base + 96).to_bytes(2, "little")
    data[20:22] = (base + 90).to_bytes(2, "little")
    data[59:64] = b"\x80doo\xf2"  # unused token zero, then token 1 "door"
    data[64:66] = bytes((0x7F, 0xF5))  # encoded token 1, then terminator
    data[66:69] = bytes((ord("H") ^ 0xFF, ord("i") ^ 0xFF, 0xF5))
    data[80:84] = (base + 64).to_bytes(2, "little") + (base + 66).to_bytes(2, "little")
    data[84:88] = bytes((2, 1, 0xFF, 0xFF))
    data[90:94] = (base + 84).to_bytes(2, "little") + (base + 87).to_bytes(2, "little")
    data[94:96] = (base + 100).to_bytes(2, "little")
    data[96:98] = (base + 102).to_bytes(2, "little")
    data[100:102] = bytes((0x7F, 0xF5))  # message text reuses token 1
    data[102:104] = bytes((ord("S") ^ 0xFF, 0xF5))
    return bytes(data)


def make_object_ddb() -> bytes:
    data = bytearray(make_ddb(file_size=112))
    base = 0x8400
    data[3] = 4
    data[4] = 3
    data[5] = 0
    data[6] = 0
    data[22:24] = (base + 73).to_bytes(2, "little")
    data[24:26] = (base + 68).to_bytes(2, "little")
    data[26:28] = (base + 60).to_bytes(2, "little")
    data[60:68] = bytes((10, 0xFF, 20, 11, 0xFF, 0xFF, 0xFF, 0xFF))
    data[68:73] = bytes((0, 0xFC, 0xFD, 0xFE, 0xFF))
    vocabulary = bytearray()
    for word, value, word_type in (
        (b"TORCH", 10, 2),
        (b"SMALL", 10, 3),
        (b"SMALL", 11, 3),
        (b"KEY  ", 20, 2),
    ):
        vocabulary.extend(bytes(character ^ 0xFF for character in word))
        vocabulary.extend((value, word_type))
    vocabulary.append(0)
    data[73 : 73 + len(vocabulary)] = vocabulary
    return bytes(data)


class BankedFileReaderTests(unittest.TestCase):
    def test_reads_across_a_16k_bank_boundary(self) -> None:
        content = bytes((index * 13) & 0xFF for index in range(BANK_SIZE + 400))
        reader = BankedFileReader.from_bytes(content, banks=(4, 7))
        self.assertEqual(reader.read(BANK_SIZE - 4, 20), content[BANK_SIZE - 4 : BANK_SIZE + 16])
        self.assertEqual(reader.read(len(content), 0), b"")

    def test_rejects_reads_outside_file_and_missing_extent_coverage(self) -> None:
        reader = BankedFileReader.from_bytes(b"sample")
        with self.assertRaisesRegex(DdbReaderError, "outside"):
            reader.read(5, 2)
        with self.assertRaisesRegex(DdbReaderError, "cover"):
            BankedFileReader(
                {4: bytes(BANK_SIZE)},
                (ResourceExtent(1, 4, 0, 2),),
                3,
            )

    def test_rejects_overlapping_physical_extents(self) -> None:
        with self.assertRaisesRegex(DdbReaderError, "overlap"):
            BankedFileReader(
                {4: bytes(BANK_SIZE)},
                (ResourceExtent(0, 4, 0, 2), ResourceExtent(2, 4, 1, 2)),
                4,
            )

    def test_reads_bdg_bytes_exactly_across_a_16k_bank_boundary(self) -> None:
        picture_stream = bytes((0x01, 0, 0)) * 5_000 + b"\x00"
        graphics = build_bundle(
            (Entry(entry_id=0, kind=0, stream=picture_stream),),
            (Font(font_id=0, cell_width=6, bitmap=bytes(2048)),),
            default_text_font_id=0,
        )
        self.assertGreater(len(graphics), BANK_SIZE)
        self.assertEqual(validate_bytes(graphics).file_size, len(graphics))

        reader = BankedFileReader.from_bytes(graphics, banks=(4, 7))

        self.assertEqual(reader.read(0, len(graphics)), graphics)
        self.assertEqual(
            reader.read(BANK_SIZE - 19, 53),
            graphics[BANK_SIZE - 19 : BANK_SIZE + 34],
        )

    def test_rejects_missing_or_overlapping_bdg_extents(self) -> None:
        graphics = build_bundle(
            (Entry(entry_id=0, kind=0, stream=b"\x00"),),
            (Font(font_id=0, cell_width=6, bitmap=bytes(2048)),),
            default_text_font_id=0,
        )
        with self.assertRaisesRegex(DdbReaderError, "cover the declared file size"):
            BankedFileReader(
                {4: bytes(BANK_SIZE)},
                (ResourceExtent(0, 4, 0, len(graphics) - 1),),
                len(graphics),
            )
        with self.assertRaisesRegex(DdbReaderError, "missing memory image"):
            BankedFileReader(
                {4: bytes(BANK_SIZE)},
                (ResourceExtent(0, 5, 0, len(graphics)),),
                len(graphics),
            )
        with self.assertRaisesRegex(DdbReaderError, "overlap"):
            BankedFileReader(
                {4: bytes(BANK_SIZE)},
                (
                    ResourceExtent(0, 4, 0, 2),
                    ResourceExtent(2, 4, 1, len(graphics) - 2),
                ),
                len(graphics),
            )


class DdbHeaderTests(unittest.TestCase):
    def test_parses_spectrum_header_and_translates_absolute_pointers(self) -> None:
        header = parse_ddb_header(BankedFileReader.from_bytes(make_ddb()))
        self.assertEqual(header.version, 3)
        self.assertEqual(header.machine_name, "Spectrum")
        self.assertEqual(header.base_address, 0x8400)
        self.assertEqual(header.file_size, 100)
        self.assertEqual(header.location_count, 2)
        self.assertIsNone(header.file_offsets["compressed_text"])
        self.assertEqual(header.file_offsets["process_table"], 60)
        self.assertEqual(header.file_end_address, 0x8464)

    def test_parses_bbc_master_identity_with_spectrum_pointer_origin(self) -> None:
        header = parse_ddb_header(BankedFileReader.from_bytes(
            make_ddb(machine_id=9, submachine_id=1)
        ))
        self.assertEqual(header.machine_id, 9)
        self.assertEqual(header.machine_name, "BBC Master")
        self.assertEqual(header.submachine_id, 1)
        self.assertEqual(header.base_address, 0x8400)
        self.assertEqual(header.file_offsets["process_table"], 60)

    def test_parses_bbc_bplus_128_identity_with_spectrum_pointer_origin(self) -> None:
        header = parse_ddb_header(BankedFileReader.from_bytes(
            make_ddb(machine_id=9, submachine_id=2)
        ))
        self.assertEqual(header.machine_id, 9)
        self.assertEqual(header.machine_name, "BBC B+ 128")
        self.assertEqual(header.submachine_id, 2)
        self.assertEqual(header.base_address, 0x8400)
        self.assertEqual(header.file_offsets["process_table"], 60)

    def test_uses_big_endian_words_for_atari_st_header(self) -> None:
        header = parse_ddb_header(BankedFileReader.from_bytes(make_ddb(machine_id=5)))
        self.assertEqual(header.machine_name, "Atari ST")
        self.assertEqual(header.byte_order, "big")
        self.assertEqual(header.file_offsets["process_table"], 60)

    def test_parses_legacy_v1_short_header(self) -> None:
        header = parse_ddb_header(BankedFileReader.from_bytes(make_ddb(version=1, machine_id=4)))
        self.assertEqual(header.version, 1)
        self.assertEqual(header.header_size, 32)
        self.assertEqual(header.machine_name, "MSX")
        self.assertEqual(header.base_address, 0x0100)
        self.assertEqual(header.file_offsets["vocabulary"], 60)
        self.assertNotIn("object_extra_attributes", header.file_offsets)
        self.assertEqual(header.extern_vectors, ())

    def test_reads_header_split_across_unrelated_bank_extents(self) -> None:
        data = make_ddb()
        bank4 = bytearray(BANK_SIZE)
        bank7 = bytearray(BANK_SIZE)
        bank4[:30] = data[:30]
        bank7[100:170] = data[30:]
        reader = BankedFileReader(
            {4: bank4, 7: bank7},
            (
                ResourceExtent(0, 4, 0, 30),
                ResourceExtent(30, 7, 100, 70),
            ),
            len(data),
        )
        self.assertEqual(parse_ddb_header(reader).process_count, 5)

    def test_rejects_header_with_wrong_declared_length(self) -> None:
        data = bytearray(make_ddb())
        data[32:34] = (0x8463).to_bytes(2, "little")
        with self.assertRaisesRegex(DdbReaderError, "declares"):
            parse_ddb_header(BankedFileReader.from_bytes(bytes(data)))

    def test_rejects_unknown_machine_and_short_header(self) -> None:
        data = bytearray(make_ddb())
        data[1] = 0x80
        with self.assertRaisesRegex(DdbReaderError, "unknown DAAD machine"):
            parse_ddb_header(BankedFileReader.from_bytes(bytes(data)))
        with self.assertRaisesRegex(DdbReaderError, "shorter"):
            parse_ddb_header(BankedFileReader.from_bytes(bytes(20)))


class DdbContentTests(unittest.TestCase):
    def test_expands_location_text_tokens_and_reads_connection_pairs(self) -> None:
        reader = BankedFileReader.from_bytes(make_content_ddb())
        content = DdbContentReader(reader)
        self.assertEqual(content.read_location_description(0), b"door")
        self.assertEqual(content.read_location_description(1), b"Hi")
        self.assertEqual(content.read_message(0), b"door")
        self.assertEqual(content.read_system_message(0), b"S")
        self.assertEqual(
            content.read_connections(0),
            (DdbConnection(direction=2, destination=1),),
        )
        self.assertEqual(content.read_connections(1), ())

    def test_rejects_location_indices_outside_the_database(self) -> None:
        content = DdbContentReader(BankedFileReader.from_bytes(make_content_ddb()))
        with self.assertRaisesRegex(DdbReaderError, "index"):
            content.read_location_description(2)

    def test_reads_object_vocabulary_names_and_start_states(self) -> None:
        content = DdbContentReader(BankedFileReader.from_bytes(make_object_ddb()))
        objects = content.read_objects()
        self.assertEqual(objects[0].noun_words, (b"TORCH",))
        self.assertEqual(objects[0].adjective_words, ())
        self.assertEqual(objects[0].initial_state, "location")
        self.assertEqual(objects[0].initial_location, 0)
        self.assertEqual(objects[1].noun_words, (b"KEY",))
        self.assertEqual(objects[1].adjective_words, (b"SMALL",))
        self.assertEqual(objects[1].initial_state, "not-created")
        self.assertEqual(objects[2].initial_state, "worn")
        self.assertEqual(objects[3].initial_state, "carried")


if __name__ == "__main__":
    unittest.main()
