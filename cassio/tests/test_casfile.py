import unittest

from cassio.blocks import DataBlock, HeaderBlock
from cassio.casfile import CasFile, FileType, Header, Record

HEADER_MARKER = 0xA5
GOLDEN_HEADER = bytes.fromhex("a548492020202020204011006000fc1200")
GOLDEN_PAYLOAD = b'1 PRINT "Hello!"\r'
GOLDEN_BLOCKS = [HeaderBlock(GOLDEN_HEADER), DataBlock(GOLDEN_PAYLOAD)]
GOLDEN_HEADER_OBJ = Header.from_bytes(GOLDEN_HEADER)
GOLDEN_CAS = CasFile(GOLDEN_HEADER_OBJ, (Record(GOLDEN_PAYLOAD, True),))
GOLDEN_TXT = (
    "0xa5\n"
    "0x48 0x49 0x20 0x20 0x20 0x20 0x20 0x20\n"
    "0x40\n"
    "0x11 0x0\n"
    "0x60 0x0\n"
    "0xfc 0x12\n"
    "0x0\n"
    "\n"
    '1 PRINT "Hello!"\n'
)


def header_with(size: int = 17, marker: int = HEADER_MARKER) -> bytes:
    raw = bytearray(GOLDEN_HEADER)
    raw[0] = marker
    raw[10:12] = size.to_bytes(2, "little")
    return bytes(raw)


def header_lines(raw: bytes) -> list[str]:
    groups = ((0, 1), (1, 9), (9, 10), (10, 12), (12, 14), (14, 16), (16, 17))
    return [" ".join(f"0x{byte:x}" for byte in raw[start:end]) for start, end in groups]


def txt_with(header: bytes, payload: str) -> str:
    return "\n".join(header_lines(header)) + "\n\n" + payload


class HeaderTests(unittest.TestCase):
    def test_golden_fields(self) -> None:
        self.assertEqual(GOLDEN_HEADER_OBJ.name, "HI")
        self.assertEqual(GOLDEN_HEADER_OBJ.kind, FileType.ASCII)
        self.assertEqual(GOLDEN_HEADER_OBJ.size, 17)
        self.assertEqual(GOLDEN_HEADER_OBJ.load_seg, 0x60)
        self.assertEqual(GOLDEN_HEADER_OBJ.load_offset, 0x12FC)
        self.assertEqual(GOLDEN_HEADER_OBJ.reserved, 0)

    def test_roundtrip(self) -> None:
        self.assertEqual(GOLDEN_HEADER_OBJ.to_bytes(), GOLDEN_HEADER)

    def test_rejects_bad_marker(self) -> None:
        with self.assertRaises(ValueError):
            Header.from_bytes(header_with(marker=0xA4))

    def test_rejects_wrong_length(self) -> None:
        for size in (0, 16, 18):
            with self.subTest(size=size):
                with self.assertRaises(ValueError):
                    Header.from_bytes(b"\x00" * size)


class CasFileBlockTests(unittest.TestCase):
    def test_from_blocks_golden(self) -> None:
        cas = CasFile.from_blocks(GOLDEN_BLOCKS)

        self.assertEqual(cas.header, GOLDEN_HEADER_OBJ)
        self.assertEqual(cas.records, (Record(GOLDEN_PAYLOAD, True),))

    def test_to_blocks_golden(self) -> None:
        self.assertEqual(GOLDEN_CAS.to_blocks(), GOLDEN_BLOCKS)

    def test_blocks_roundtrip(self) -> None:
        self.assertEqual(CasFile.from_blocks(GOLDEN_BLOCKS).to_blocks(), GOLDEN_BLOCKS)

    def test_blocks_roundtrip_non_golden_payload_size(self) -> None:
        header = header_with(size=4)
        blocks = [HeaderBlock(header), DataBlock(b"A\rB\r")]

        cas = CasFile.from_blocks(blocks)

        self.assertEqual(cas.header, Header.from_bytes(header))
        self.assertEqual(cas.records, (Record(b"A\rB\r", True),))
        self.assertEqual(cas.to_blocks(), blocks)

    def test_from_blocks_rejects_no_blocks(self) -> None:
        with self.assertRaises(ValueError):
            CasFile.from_blocks([])

    def test_from_blocks_rejects_wrong_first_block(self) -> None:
        with self.assertRaises(ValueError):
            CasFile.from_blocks([DataBlock(GOLDEN_PAYLOAD)])

    def test_from_blocks_rejects_missing_data(self) -> None:
        with self.assertRaises(ValueError):
            CasFile.from_blocks([HeaderBlock(GOLDEN_HEADER)])

    def test_from_blocks_rejects_short_non_final_record(self) -> None:
        with self.assertRaises(ValueError):
            CasFile.from_blocks(GOLDEN_BLOCKS + [DataBlock(b"x")])

    def test_from_blocks_accepts_multi_record_chain(self) -> None:
        header = header_with(size=0)
        blocks = [
            HeaderBlock(header),
            DataBlock(b"a" * 255),
            DataBlock(b"b"),
        ]

        cas = CasFile.from_blocks(blocks)

        self.assertEqual(
            cas.records,
            (Record(b"a" * 255, False), Record(b"b", True)),
        )
        self.assertEqual(cas.to_blocks(), blocks)

    def test_from_blocks_accepts_empty_payload_record(self) -> None:
        header = header_with(size=0)
        blocks = [HeaderBlock(header), DataBlock(b"")]

        cas = CasFile.from_blocks(blocks)

        self.assertEqual(cas.records, (Record(b"", True),))
        self.assertEqual(cas.to_blocks(), blocks)

    def test_from_blocks_rejects_final_full_record(self) -> None:
        with self.assertRaises(ValueError):
            CasFile.from_blocks(
                [HeaderBlock(header_with(size=0)), DataBlock(b"a" * 255)]
            )

    def test_from_blocks_rejects_bad_header_marker(self) -> None:
        with self.assertRaises(ValueError):
            CasFile.from_blocks(
                [HeaderBlock(header_with(marker=0xA4)), DataBlock(GOLDEN_PAYLOAD)]
            )

    def test_from_blocks_preserves_header_size(self) -> None:
        header = header_with(size=16)
        cas = CasFile.from_blocks(
            [HeaderBlock(header), DataBlock(GOLDEN_PAYLOAD)]
        )

        self.assertEqual(cas.header.size, 16)
        self.assertEqual(cas.records, (Record(GOLDEN_PAYLOAD, True),))

    def test_to_blocks_rejects_empty_records(self) -> None:
        with self.assertRaises(ValueError):
            CasFile(GOLDEN_HEADER_OBJ, ()).to_blocks()

    def test_to_blocks_accepts_multi_record_chain(self) -> None:
        header = header_with(size=0)
        cas = CasFile(
            Header.from_bytes(header),
            (Record(b"a" * 255, False), Record(b"b", True)),
        )

        self.assertEqual(
            cas.to_blocks(),
            [HeaderBlock(header), DataBlock(b"a" * 255), DataBlock(b"b")],
        )

    def test_to_blocks_rejects_short_non_final_record(self) -> None:
        with self.assertRaises(ValueError):
            CasFile(
                GOLDEN_HEADER_OBJ,
                (Record(b"a", False), Record(b"b", True)),
            ).to_blocks()

    def test_to_blocks_rejects_non_final_last(self) -> None:
        with self.assertRaises(ValueError):
            CasFile(
                GOLDEN_HEADER_OBJ,
                (Record(b"a" * 255, True), Record(b"b", True)),
            ).to_blocks()

    def test_to_blocks_rejects_not_last(self) -> None:
        with self.assertRaises(ValueError):
            CasFile(
                GOLDEN_HEADER_OBJ,
                (Record(GOLDEN_PAYLOAD, False),),
            ).to_blocks()

    def test_to_blocks_rejects_final_full_record(self) -> None:
        with self.assertRaises(ValueError):
            CasFile(
                GOLDEN_HEADER_OBJ,
                (Record(b"a" * 255, True),),
            ).to_blocks()

    def test_to_blocks_preserves_header_size(self) -> None:
        header = header_with(size=16)
        cas = CasFile(
            Header.from_bytes(header),
            (Record(GOLDEN_PAYLOAD, True),),
        )

        self.assertEqual(
            cas.to_blocks(),
            [HeaderBlock(header), DataBlock(GOLDEN_PAYLOAD)],
        )

    def test_to_blocks_accepts_empty_payload(self) -> None:
        header = header_with(size=0)
        cas = CasFile(
            Header.from_bytes(header),
            (Record(b"", True),),
        )

        self.assertEqual(
            cas.to_blocks(),
            [HeaderBlock(header), DataBlock(b"")],
        )


class TxtTests(unittest.TestCase):
    def test_to_txt_golden(self) -> None:
        self.assertEqual(GOLDEN_CAS.to_txt(), GOLDEN_TXT)

    def test_from_txt_golden(self) -> None:
        cas = CasFile.from_txt(GOLDEN_TXT)

        self.assertEqual(cas.header, GOLDEN_HEADER_OBJ)
        self.assertEqual(cas.records, (Record(GOLDEN_PAYLOAD, True),))

    def test_txt_roundtrip(self) -> None:
        self.assertEqual(CasFile.from_txt(GOLDEN_TXT).to_txt(), GOLDEN_TXT)

    def test_cross_roundtrip_to_blocks(self) -> None:
        self.assertEqual(CasFile.from_txt(GOLDEN_TXT).to_blocks(), GOLDEN_BLOCKS)

    def test_cross_roundtrip_to_txt(self) -> None:
        self.assertEqual(CasFile.from_blocks(GOLDEN_BLOCKS).to_txt(), GOLDEN_TXT)

    def test_from_txt_translates_lf_to_cr(self) -> None:
        text = txt_with(header_with(size=4), "A\nB\n")
        cas = CasFile.from_txt(text)

        self.assertEqual(cas.records, (Record(b"A\rB\r", True),))

    def test_from_txt_records_follow_chaining_rule(self) -> None:
        cases = (
            (0, (0,)),
            (1, (1,)),
            (17, (17,)),
            (254, (254,)),
            (255, (255, 0)),
            (256, (255, 1)),
            (257, (255, 2)),
            (510, (255, 255, 0)),
            (750, (255, 255, 240)),
        )
        for size, expected in cases:
            with self.subTest(size=size):
                payload_text = "" if size == 0 else "A" * (size - 1) + "\n"
                text = txt_with(header_with(size=0), payload_text)
                cas = CasFile.from_txt(text)

                self.assertEqual(
                    tuple(len(record.data) for record in cas.records),
                    expected,
                )
                self.assertEqual(
                    tuple(record.last for record in cas.records),
                    tuple(index == len(expected) - 1 for index in range(len(expected))),
                )
                self.assertEqual(cas.to_txt(), text)

    def test_non_golden_payload_size_roundtrip(self) -> None:
        header = Header.from_bytes(header_with(size=4))
        cas = CasFile(header, (Record(b"A\rB\r", True),))
        text = txt_with(header_with(size=4), "A\nB\n")

        self.assertEqual(cas.to_txt(), text)
        self.assertEqual(CasFile.from_txt(text), cas)

    def test_from_txt_preserves_blank_payload_line(self) -> None:
        text = txt_with(header_with(size=5), "A\n\nB\n")
        cas = CasFile.from_txt(text)

        self.assertEqual(cas.records, (Record(b"A\r\rB\r", True),))
        self.assertEqual(cas.to_txt(), text)

    def test_from_txt_preserves_name_linefeed_as_hex(self) -> None:
        raw = bytearray(GOLDEN_HEADER)
        raw[1:9] = b"A\nB     "
        header = Header.from_bytes(bytes(raw))
        cas = CasFile(header, (Record(GOLDEN_PAYLOAD, True),))

        text = cas.to_txt()

        self.assertIn("0xa", text.splitlines()[1].split())
        self.assertEqual(CasFile.from_txt(text), cas)

    def test_from_txt_rejects_missing_final_lf_with_matching_size(self) -> None:
        with self.assertRaises(ValueError):
            CasFile.from_txt(txt_with(header_with(size=3), "A\nB"))

    def test_from_txt_accepts_empty_payload(self) -> None:
        text = txt_with(header_with(size=0), "")
        cas = CasFile.from_txt(text)

        self.assertEqual(cas.records, (Record(b"", True),))
        self.assertEqual(cas.to_txt(), text)

    def test_from_txt_rejects_token_without_0x_prefix(self) -> None:
        lines = GOLDEN_TXT.splitlines()
        lines[0] = "a5"

        with self.assertRaises(ValueError):
            CasFile.from_txt("\n".join(lines) + "\n")

    def test_from_txt_rejects_crlf(self) -> None:
        with self.assertRaises(ValueError):
            CasFile.from_txt(GOLDEN_TXT.replace("\n", "\r\n"))

    def test_from_txt_rejects_missing_final_lf(self) -> None:
        with self.assertRaises(ValueError):
            CasFile.from_txt(GOLDEN_TXT[:-1])

    def test_from_txt_rejects_legacy_header_crc_line(self) -> None:
        lines = GOLDEN_TXT.splitlines()
        lines.insert(7, "0x31 0x8e")

        with self.assertRaises(ValueError):
            CasFile.from_txt("\n".join(lines) + "\n")

    def test_from_txt_rejects_wrong_header_token_count(self) -> None:
        lines = GOLDEN_TXT.splitlines()
        lines[1] = " ".join(lines[1].split()[:-1])

        with self.assertRaises(ValueError):
            CasFile.from_txt("\n".join(lines) + "\n")

    def test_from_txt_rejects_wrong_header_line_shape(self) -> None:
        lines = GOLDEN_TXT.splitlines()
        first = lines[0].split()
        second = lines[1].split()
        lines[0] = " ".join(first + second[:1])
        lines[1] = " ".join(second[1:])

        with self.assertRaises(ValueError):
            CasFile.from_txt("\n".join(lines) + "\n")

    def test_from_txt_rejects_bad_hex(self) -> None:
        lines = GOLDEN_TXT.splitlines()
        lines[0] = "0xz5"

        with self.assertRaises(ValueError):
            CasFile.from_txt("\n".join(lines) + "\n")

    def test_from_txt_rejects_missing_blank_line(self) -> None:
        lines = GOLDEN_TXT.splitlines()
        del lines[7]

        with self.assertRaises(ValueError):
            CasFile.from_txt("\n".join(lines) + "\n")

    def test_from_txt_preserves_header_size(self) -> None:
        lines = GOLDEN_TXT.splitlines()
        lines[3] = "0x10 0x0"
        text = "\n".join(lines) + "\n"

        cas = CasFile.from_txt(text)

        self.assertEqual(cas.header.size, 16)
        self.assertEqual(cas.records, (Record(GOLDEN_PAYLOAD, True),))
        self.assertEqual(cas.to_txt(), text)

    def test_to_txt_rejects_empty_records(self) -> None:
        with self.assertRaises(ValueError):
            CasFile(GOLDEN_HEADER_OBJ, ()).to_txt()

    def test_to_txt_concatenates_multi_record_payload(self) -> None:
        cas = CasFile(
            GOLDEN_HEADER_OBJ,
            (Record(b"A" * 255, False), Record(b"B\r", True)),
        )

        self.assertEqual(
            cas.to_txt(),
            txt_with(GOLDEN_HEADER, "A" * 255 + "B\n"),
        )

    def test_to_txt_rejects_missing_final_cr(self) -> None:
        with self.assertRaises(ValueError):
            CasFile(
                Header.from_bytes(header_with(size=16)),
                (Record(GOLDEN_PAYLOAD[:-1], True),),
            ).to_txt()

    def test_to_txt_rejects_not_last(self) -> None:
        with self.assertRaises(ValueError):
            CasFile(
                GOLDEN_HEADER_OBJ,
                (Record(GOLDEN_PAYLOAD, False),),
            ).to_txt()

    def test_to_txt_preserves_header_size(self) -> None:
        cas = CasFile(
            Header.from_bytes(header_with(size=16)),
            (Record(GOLDEN_PAYLOAD, True),),
        )

        self.assertEqual(
            cas.to_txt(),
            txt_with(header_with(size=16), '1 PRINT "Hello!"\n'),
        )


if __name__ == "__main__":
    unittest.main()
