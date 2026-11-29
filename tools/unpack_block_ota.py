#!/usr/bin/env python3
"""Safely extract raw logical partition images from a block-based Android OTA ZIP."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import threading
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Iterable

BLOCK_SIZE = 4096
CHUNK_SIZE = 8 * 1024 * 1024
DEFAULT_PARTITIONS = ("system", "product", "system_ext", "vendor")
SUPPORTED_OPERATIONS = {"new", "zero", "erase"}


class ExtractionError(Exception):
    """Raised when an OTA archive cannot be safely extracted."""


@dataclass(frozen=True)
class Operation:
    name: str
    ranges: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class TransferList:
    version: int
    header_block_count: int
    operations: tuple[Operation, ...]


def parse_transfer_list(contents: str) -> TransferList:
    lines = [line.strip() for line in contents.splitlines() if line.strip()]
    if len(lines) < 4:
        raise ExtractionError("transfer list is truncated")

    try:
        version = int(lines[0])
        header_block_count = int(lines[1])
        int(lines[2])
        int(lines[3])
    except ValueError as exc:
        raise ExtractionError("transfer list header is not numeric") from exc

    if version not in {1, 2, 3, 4}:
        raise ExtractionError(f"unsupported transfer-list version: {version}")
    if header_block_count <= 0:
        raise ExtractionError("transfer list has an invalid header block count")

    operations: list[Operation] = []
    for line_number, line in enumerate(lines[4:], start=5):
        if line.startswith("#"):
            continue
        parts = line.split(None, 1)
        name = parts[0]
        if name not in SUPPORTED_OPERATIONS:
            raise ExtractionError(
                f"unsupported transfer-list command on line {line_number}: {name}"
            )
        if len(parts) != 2:
            raise ExtractionError(f"missing ranges on transfer-list line {line_number}")

        try:
            values = [int(value) for value in parts[1].split(",")]
        except ValueError as exc:
            raise ExtractionError(
                f"invalid range data on transfer-list line {line_number}"
            ) from exc
        if not values or values[0] <= 0 or values[0] != len(values) - 1:
            raise ExtractionError(
                f"range count mismatch on transfer-list line {line_number}"
            )
        range_values = values[1:]
        if len(range_values) % 2:
            raise ExtractionError(
                f"range pairs are incomplete on transfer-list line {line_number}"
            )

        ranges: list[tuple[int, int]] = []
        for index in range(0, len(range_values), 2):
            start, end = range_values[index : index + 2]
            if start < 0 or end <= start:
                raise ExtractionError(
                    f"invalid extent on transfer-list line {line_number}"
                )
            ranges.append((start, end))
        operations.append(Operation(name, tuple(ranges)))

    new_ranges = sorted(
        extent
        for operation in operations
        if operation.name == "new"
        for extent in operation.ranges
    )
    for previous, current in zip(new_ranges, new_ranges[1:]):
        if current[0] < previous[1]:
            raise ExtractionError("overlapping new extents in transfer list")

    return TransferList(version, header_block_count, tuple(operations))


def parse_partition_sizes(contents: str) -> dict[str, int]:
    sizes: dict[str, int] = {}
    for line in contents.splitlines():
        fields = line.split()
        if not fields or fields[0].startswith("#") or fields[0] != "resize":
            continue
        if len(fields) != 3:
            raise ExtractionError(f"malformed dynamic partition resize: {line}")
        name = fields[1]
        try:
            byte_count = int(fields[2])
        except ValueError as exc:
            raise ExtractionError(f"invalid partition size in: {line}") from exc
        if byte_count <= 0 or byte_count % BLOCK_SIZE:
            raise ExtractionError(f"invalid block-aligned partition size in: {line}")
        if name in sizes:
            raise ExtractionError(f"duplicate dynamic partition size: {name}")
        sizes[name] = byte_count
    return sizes


def validate_partition_extents(transfer: TransferList, partition_bytes: int) -> int:
    if partition_bytes <= 0 or partition_bytes % BLOCK_SIZE:
        raise ExtractionError("partition size is not block-aligned")
    partition_blocks = partition_bytes // BLOCK_SIZE
    max_extent = max(
        (end for operation in transfer.operations for _, end in operation.ranges),
        default=0,
    )
    if max_extent > partition_blocks:
        raise ExtractionError(
            f"transfer extent {max_extent} exceeds declared partition size "
            f"{partition_blocks} blocks"
        )
    return partition_blocks


def _copy_exact(source: BinaryIO, destination: BinaryIO, byte_count: int) -> None:
    remaining = byte_count
    while remaining:
        chunk = source.read(min(remaining, CHUNK_SIZE))
        if not chunk:
            raise ExtractionError("decompressed partition data ended unexpectedly")
        destination.write(chunk)
        remaining -= len(chunk)


def _feed_brotli(source: BinaryIO, destination: BinaryIO, errors: list[Exception]) -> None:
    try:
        while chunk := source.read(CHUNK_SIZE):
            destination.write(chunk)
    except (BrokenPipeError, OSError, zipfile.BadZipFile) as exc:
        errors.append(exc)
    finally:
        destination.close()


class PythonBrotliReader:
    def __init__(self, source: BinaryIO) -> None:
        try:
            import brotli
        except ImportError as exc:
            raise ExtractionError(
                "install the Brotli CLI or Python dependency from requirements.txt"
            ) from exc
        self._source = source
        self._decoder = brotli.Decompressor()
        self._buffer = bytearray()
        self._offset = 0
        self._finished = False

    def read(self, size: int = -1) -> bytes:
        if size < 0:
            raise ValueError("unbounded reads are not supported")
        while len(self._buffer) - self._offset < size and not self._finished:
            compressed = self._source.read(CHUNK_SIZE)
            if compressed:
                self._buffer.extend(self._decoder.process(compressed))
            else:
                self._finished = True
                if not self._decoder.is_finished():
                    raise ExtractionError("Brotli stream ended before completion")
        result = bytes(self._buffer[self._offset : self._offset + size])
        self._offset += len(result)
        if self._offset == len(self._buffer):
            self._buffer.clear()
            self._offset = 0
        return result


def extract_partition(
    archive: zipfile.ZipFile,
    entries: dict[str, zipfile.ZipInfo],
    partition: str,
    partition_bytes: int,
    output_dir: Path,
) -> tuple[Path, str, int]:
    transfer_name = f"{partition}.transfer.list"
    data_name = f"{partition}.new.dat.br"
    if transfer_name not in entries or data_name not in entries:
        raise ExtractionError(f"archive is missing {transfer_name} or {data_name}")

    transfer_contents = archive.read(entries[transfer_name]).decode("ascii")
    transfer = parse_transfer_list(transfer_contents)
    validate_partition_extents(transfer, partition_bytes)
    required_bytes = sum(
        (end - start) * BLOCK_SIZE
        for operation in transfer.operations
        if operation.name == "new"
        for start, end in operation.ranges
    )
    if entries[data_name].file_size > partition_bytes or required_bytes > partition_bytes:
        raise ExtractionError(f"{partition} OTA data exceeds its declared partition size")
    free_bytes = shutil.disk_usage(output_dir).free
    if partition_bytes > free_bytes:
        raise ExtractionError(
            f"not enough free space to extract {partition}: "
            f"need {partition_bytes} bytes, have {free_bytes}"
        )
    final_path = output_dir / f"{partition}.img"
    partial_path = output_dir / f".{partition}.img.partial"
    if final_path.exists() or partial_path.exists():
        raise ExtractionError(f"refusing to overwrite existing output for {partition}")

    digest = hashlib.sha256()
    process = None
    feeder = None
    try:
        with partial_path.open("x+b") as destination:
            destination.truncate(partition_bytes)
            with archive.open(entries[data_name]) as compressed:
                try:
                    process = subprocess.Popen(
                        ["brotli", "-d", "-c"],
                        stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                    )
                except FileNotFoundError:
                    decoded = PythonBrotliReader(compressed)
                    feed_errors = []
                else:
                    if process.stdin is None or process.stdout is None:
                        raise ExtractionError("failed to start brotli streaming pipes")
                    feed_errors = []
                    feeder = threading.Thread(
                        target=_feed_brotli,
                        args=(compressed, process.stdin, feed_errors),
                        daemon=True,
                    )
                    feeder.start()
                    decoded = process.stdout
                for operation in transfer.operations:
                    if operation.name != "new":
                        continue
                    for start, end in operation.ranges:
                        destination.seek(start * BLOCK_SIZE)
                        _copy_exact(
                            decoded,
                            destination,
                            (end - start) * BLOCK_SIZE,
                        )

                if decoded.read(1):
                    raise ExtractionError("partition data has unexpected trailing bytes")
                if process is not None:
                    if feeder is not None:
                        feeder.join()
                    stderr = process.stderr.read() if process.stderr is not None else b""
                    return_code = process.wait()
                    if feed_errors:
                        raise ExtractionError(f"failed reading OTA ZIP entry: {feed_errors[0]}")
                    if return_code:
                        raise ExtractionError(
                            "brotli failed: " + stderr.decode("utf-8", errors="replace").strip()
                        )
                destination.flush()
                os.fsync(destination.fileno())
                destination.seek(0)
                while chunk := destination.read(CHUNK_SIZE):
                    digest.update(chunk)

        os.link(partial_path, final_path)
        partial_path.unlink()
    except Exception:
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait()
        if feeder is not None:
            feeder.join()
        partial_path.unlink(missing_ok=True)
        raise

    return final_path, digest.hexdigest(), partition_bytes


def inspect_archive(
    archive_path: Path,
) -> tuple[zipfile.ZipFile, dict[str, zipfile.ZipInfo], dict[str, int]]:
    try:
        archive = zipfile.ZipFile(archive_path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise ExtractionError(f"cannot open ZIP archive: {exc}") from exc

    entries: dict[str, zipfile.ZipInfo] = {}
    for item in archive.infolist():
        if item.filename in entries:
            archive.close()
            raise ExtractionError(f"duplicate ZIP entry: {item.filename}")
        entries[item.filename] = item
    metadata = entries.get("META-INF/com/android/metadata")
    dynamic_sizes = entries.get("dynamic_partitions_op_list")
    if metadata is None or dynamic_sizes is None:
        archive.close()
        raise ExtractionError("archive lacks Android OTA metadata or dynamic partition sizes")

    metadata_lines = archive.read(metadata).decode("utf-8", errors="replace").splitlines()
    values = dict(line.split("=", 1) for line in metadata_lines if "=" in line)
    if values.get("pre-device") != "y2s":
        archive.close()
        raise ExtractionError(
            f"expected a y2s OTA, found pre-device={values.get('pre-device', 'missing')}"
        )
    try:
        partition_sizes = parse_partition_sizes(
            archive.read(dynamic_sizes).decode("ascii")
        )
    except (UnicodeDecodeError, ExtractionError):
        archive.close()
        raise
    missing_sizes = set(DEFAULT_PARTITIONS) - partition_sizes.keys()
    if missing_sizes:
        archive.close()
        raise ExtractionError(
            "dynamic partition metadata is missing sizes for: "
            + ", ".join(sorted(missing_sizes))
        )
    print(
        "Input OTA: y2s, Android SDK "
        + values.get("post-sdk-level", "unknown")
        + "; this tool extracts partitions only and does not create a flashable ROM."
    )
    return archive, entries, partition_sizes


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Extract system/product/system_ext/vendor images from a y2s block OTA ZIP. "
            "This does not modify or create a flashable ROM."
        )
    )
    parser.add_argument("archive", type=Path, help="LineageOS y2s install ZIP")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("work/partitions"),
        help="output directory (default: work/partitions)",
    )
    args = parser.parse_args(argv)

    if not args.archive.is_file():
        parser.error(f"archive does not exist: {args.archive}")

    try:
        args.output.mkdir(parents=True, exist_ok=True)
        archive, entries, partition_sizes = inspect_archive(args.archive)
        with archive:
            total_bytes = 0
            for partition in DEFAULT_PARTITIONS:
                path, sha256, size = extract_partition(
                    archive,
                    entries,
                    partition,
                    partition_sizes[partition],
                    args.output,
                )
                total_bytes += size
                print(f"{partition}: {path} ({size} bytes, sha256 {sha256})")
            free_bytes = shutil.disk_usage(args.output).free
            print(f"Extracted raw image bytes: {total_bytes}; remaining free space: {free_bytes}")
    except (ExtractionError, OSError, UnicodeDecodeError, zipfile.BadZipFile) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
