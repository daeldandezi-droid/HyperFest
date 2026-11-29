import hashlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from tools.unpack_block_ota import (
    ExtractionError,
    PythonBrotliReader,
    extract_partition,
    parse_partition_sizes,
    parse_transfer_list,
    validate_partition_extents,
)


class TransferListTests(unittest.TestCase):
    def test_parses_new_and_erase_extents(self):
        transfer = parse_transfer_list(
            "4\n8\n0\n0\nerase 2,6,8\nnew 4,0,2,4,6\nzero 2,2,4\n"
        )
        self.assertEqual(transfer.header_block_count, 8)
        self.assertEqual(
            [(op.name, op.ranges) for op in transfer.operations],
            [
                ("erase", ((6, 8),)),
                ("new", ((0, 2), (4, 6))),
                ("zero", ((2, 4),)),
            ],
        )

    def test_rejects_unknown_incremental_commands(self):
        with self.assertRaisesRegex(ExtractionError, "unsupported transfer-list command"):
            parse_transfer_list("4\n8\n0\n0\nmove 2,0,2\n")

    def test_rejects_extent_outside_partition(self):
        transfer = parse_transfer_list("4\n8\n0\n0\nnew 2,7,9\n")
        with self.assertRaisesRegex(ExtractionError, "exceeds declared partition size"):
            validate_partition_extents(transfer, 8 * 4096)

    def test_rejects_overlap_between_new_extents(self):
        with self.assertRaisesRegex(ExtractionError, "overlapping"):
            parse_transfer_list("4\n8\n0\n0\nnew 2,0,4\nnew 2,3,5\n")

    def test_rejects_malformed_range_count(self):
        with self.assertRaisesRegex(ExtractionError, "range count mismatch"):
            parse_transfer_list("4\n8\n0\n0\nnew 4,0,2\n")

    def test_header_count_is_not_used_as_partition_extent_limit(self):
        transfer = parse_transfer_list("4\n5\n0\n0\nnew 2,0,8\n")
        self.assertEqual(transfer.header_block_count, 5)
        self.assertEqual(transfer.operations[0].ranges, ((0, 8),))

    def test_reads_dynamic_partition_sizes(self):
        sizes = parse_partition_sizes(
            "remove_all_groups\nadd_group group 4096\nresize system 1197588480\n"
        )
        self.assertEqual(sizes["system"], 1197588480)

    def test_rejects_unaligned_dynamic_partition_size(self):
        with self.assertRaisesRegex(ExtractionError, "block-aligned"):
            parse_partition_sizes("resize system 4100\n")

    def test_extract_partition_writes_only_new_extents_and_hashes_image(self):
        decoded = b"A" * 4096 + b"B" * 4096
        class FakeProcess:
            def __init__(self):
                self.stdin = io.BytesIO()
                self.stdout = io.BytesIO(decoded)
                self.stderr = io.BytesIO()

            def poll(self):
                return 0

            def wait(self):
                return 0

            def terminate(self):
                return None

        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            archive_path = output_dir / "input.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("system.transfer.list", "4\n1\n0\n0\nnew 2,0,1\nnew 2,2,3\n")
                archive.writestr("system.new.dat.br", b"compressed test bytes")

            with zipfile.ZipFile(archive_path) as archive:
                entries = {item.filename: item for item in archive.infolist()}
                with patch("tools.unpack_block_ota.subprocess.Popen", return_value=FakeProcess()):
                    path, digest, size = extract_partition(
                        archive,
                        entries,
                        "system",
                        partition_bytes=4 * 4096,
                        output_dir=output_dir,
                    )

            expected = b"A" * 4096 + b"\0" * 4096 + b"B" * 4096 + b"\0" * 4096
            self.assertEqual(path.read_bytes(), expected)
            self.assertEqual(size, len(expected))
            self.assertEqual(digest, hashlib.sha256(expected).hexdigest())

    def test_python_brotli_reader_streams_and_checks_complete_input(self):
        import brotli

        payload = b"partition data" * 1000
        encoded = brotli.compress(payload)
        reader = PythonBrotliReader(io.BytesIO(encoded))
        self.assertEqual(reader.read(127), payload[:127])
        self.assertEqual(reader.read(len(payload)), payload[127:])
        self.assertEqual(reader.read(1), b"")

    def test_python_brotli_reader_rejects_truncated_input(self):
        import brotli

        encoded = brotli.compress(b"partition data")[:-2]
        reader = PythonBrotliReader(io.BytesIO(encoded))
        with self.assertRaisesRegex(ExtractionError, "ended before completion"):
            reader.read(1024)


if __name__ == "__main__":
    unittest.main()
