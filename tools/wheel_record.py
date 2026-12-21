#!/usr/bin/env python3
"""Rewrite and verify wheel RECORD hashes (PEP 427).

File digests are ``sha256`` encoded as URL-safe base64 without padding.
The ``.dist-info/RECORD`` entry itself is listed with an empty hash and size.
``python -m zipfile`` does not refresh RECORD, so pip rejects a macOS
universal2 wheel after ``lipo`` and the platform-tag edit unless this runs
before the archive is packed.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import stat
import sys
import zipfile
from pathlib import Path, PurePosixPath


class WheelRecordError(Exception):
    """RECORD is missing, stale, or not a valid wheel layout."""


def file_digest(data: bytes) -> str:
    """Return the PEP 427 digest for ``data``."""
    token = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode("ascii")
    return "sha256=" + token.rstrip("=")


def _dist_info_name(root: Path) -> str:
    matches = [
        path.name
        for path in root.iterdir()
        if path.is_dir() and path.name.endswith(".dist-info")
    ]
    if len(matches) != 1:
        raise WheelRecordError(
            f"{root} must contain exactly one .dist-info directory, found {matches}"
        )
    return matches[0]


def _regular_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if path.is_symlink():
            rel = path.relative_to(root).as_posix()
            raise WheelRecordError(f"wheel entries must be regular files, found symlink {rel}")
        if path.is_file():
            files.append(path)
    return files


def record_rows(root: Path) -> list[tuple[str, str, str]]:
    """Build RECORD rows for an unpacked wheel, excluding a hash of RECORD."""
    record_rel = f"{_dist_info_name(root)}/RECORD"
    rows: list[tuple[str, str, str]] = []
    for path in _regular_files(root):
        rel = path.relative_to(root).as_posix()
        if rel == record_rel:
            continue
        data = path.read_bytes()
        rows.append((rel, file_digest(data), str(len(data))))
    rows.sort()
    rows.append((record_rel, "", ""))
    return rows


def render_record(rows: list[tuple[str, str, str]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def rewrite_record(root: Path) -> None:
    """Overwrite ``*.dist-info/RECORD`` so every other file's hash and size match."""
    root = root.resolve()
    rows = record_rows(root)
    record_path = root / rows[-1][0]
    record_path.write_bytes(render_record(rows))


def parse_record(text: str) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for row in csv.reader(io.StringIO(text, newline="")):
        if not row or row == [""]:
            continue
        if len(row) != 3:
            raise WheelRecordError(f"RECORD row must have 3 fields, got {row!r}")
        rows.append((row[0], row[1], row[2]))
    if not rows:
        raise WheelRecordError("RECORD is empty")
    return rows


def _zip_file_names(zf: zipfile.ZipFile) -> list[str]:
    names: list[str] = []
    for info in zf.infolist():
        if info.is_dir() or info.filename.endswith("/"):
            continue
        names.append(info.filename)
    return names


def check_wheel(wheel: Path) -> None:
    """Raise WheelRecordError when ``wheel`` RECORD hashes or sizes do not match."""
    wheel = Path(wheel)
    if not wheel.is_file():
        raise WheelRecordError(f"wheel not found: {wheel}")
    with zipfile.ZipFile(wheel) as zf:
        names = _zip_file_names(zf)
        records = [
            name
            for name in names
            if PurePosixPath(name).name == "RECORD" and ".dist-info/" in name
        ]
        if len(records) != 1:
            raise WheelRecordError(f"expected one .dist-info/RECORD, found {records}")
        record_name = records[0]
        rows = parse_record(zf.read(record_name).decode("utf-8"))
        listed = [row[0] for row in rows]
        if listed.count(record_name) != 1:
            raise WheelRecordError(f"RECORD must list {record_name} exactly once")
        record_row = next(row for row in rows if row[0] == record_name)
        if record_row[1] != "" or record_row[2] != "":
            raise WheelRecordError(
                f"{record_name} must have an empty hash and size, got {record_row[1:]}"
            )
        extras = sorted(set(names) - set(listed))
        missing = sorted(set(listed) - set(names))
        if extras or missing:
            raise WheelRecordError(f"RECORD does not match zip members: extra={extras} missing={missing}")
        for rel, digest, size in rows:
            if rel == record_name:
                continue
            data = zf.read(rel)
            actual = file_digest(data)
            if digest != actual or size != str(len(data)):
                raise WheelRecordError(
                    f"stale RECORD entry for {rel}: listed {digest} size {size}, "
                    f"actual {actual} size {len(data)}"
                )


def pack_wheel(root: Path, dest: Path) -> None:
    """Refresh RECORD and write a wheel zip whose member names match it."""
    root = Path(root)
    dest = Path(dest)
    rewrite_record(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w") as zf:
        for path in _regular_files(root):
            rel = path.relative_to(root).as_posix()
            info = zipfile.ZipInfo(filename=rel)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            zf.writestr(info, path.read_bytes())
    check_wheel(dest)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    rewrite = sub.add_parser("rewrite", help="rewrite RECORD in an unpacked wheel directory")
    rewrite.add_argument("unpacked")

    pack = sub.add_parser("pack", help="rewrite RECORD and write a wheel archive")
    pack.add_argument("unpacked")
    pack.add_argument("wheel")

    check = sub.add_parser("check", help="verify RECORD hashes in a wheel archive")
    check.add_argument("wheel")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "rewrite":
            rewrite_record(Path(args.unpacked))
        elif args.cmd == "pack":
            pack_wheel(Path(args.unpacked), Path(args.wheel))
        else:
            check_wheel(Path(args.wheel))
    except WheelRecordError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
