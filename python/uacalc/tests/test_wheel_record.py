"""RECORD hashes for the macOS universal2 wheel repack."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

_TOOLS = Path(__file__).resolve().parents[3] / "tools"
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import wheel_record  # noqa: E402


def _load_release():
    spec = importlib.util.spec_from_file_location("uacalc_release", _TOOLS / "release.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_unpacked(root: Path, payload: bytes, *, comma_name: bool = False) -> None:
    pkg = root / "recordfix"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_bytes(payload)
    if comma_name:
        (pkg / "a,b.py").write_text("value = 1\n", encoding="utf-8")
    dist = root / "recordfix-0.0.0.dist-info"
    dist.mkdir()
    (dist / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: recordfix\nVersion: 0.0.0\n",
        encoding="utf-8",
    )
    (dist / "WHEEL").write_text(
        "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        encoding="utf-8",
    )
    (dist / "RECORD").write_text("stale,,\n", encoding="utf-8")


def test_digest_is_unpadded_urlsafe_sha256():
    assert wheel_record.file_digest(b"hello") == "sha256=LPJNul-wow4m6DsqxbninhsWHlwfp0JecwQzYpOLmCQ"
    encoded = wheel_record.file_digest(bytes(range(64)))
    token = encoded.removeprefix("sha256=")
    assert encoded.startswith("sha256=")
    assert "=" not in token and "+" not in token and "/" not in token
    assert "-" in token or "_" in token


def test_rewrite_is_idempotent_and_matches_bytes(tmp_path: Path):
    unpacked = tmp_path / "unpacked"
    _write_unpacked(unpacked, b"print(1)\n")
    wheel_record.rewrite_record(unpacked)
    first = (unpacked / "recordfix-0.0.0.dist-info" / "RECORD").read_bytes()
    wheel_record.rewrite_record(unpacked)
    assert (unpacked / "recordfix-0.0.0.dist-info" / "RECORD").read_bytes() == first
    text = first.decode()
    assert text.endswith("recordfix-0.0.0.dist-info/RECORD,,\n")
    assert "sha256=" in text
    init_py = (unpacked / "recordfix" / "__init__.py").read_bytes()
    assert f"recordfix/__init__.py,{wheel_record.file_digest(init_py)},{len(init_py)}" in text


def test_pack_accepts_fresh_record_and_rejects_stale_bytes(tmp_path: Path):
    unpacked = tmp_path / "unpacked"
    _write_unpacked(unpacked, b"\xff\xfe binary", comma_name=True)
    wheel = tmp_path / "recordfix-0.0.0-py3-none-any.whl"
    wheel_record.pack_wheel(unpacked, wheel)
    wheel_record.check_wheel(wheel)

    stale = tmp_path / "stale.whl"
    payload = (unpacked / "recordfix" / "__init__.py").read_bytes()
    (unpacked / "recordfix" / "__init__.py").write_bytes(payload + b"\n")
    with zipfile.ZipFile(stale, "w") as zf:
        for path in unpacked.rglob("*"):
            if path.is_file():
                zf.write(path, path.relative_to(unpacked).as_posix())
    with pytest.raises(wheel_record.WheelRecordError, match="stale RECORD"):
        wheel_record.check_wheel(stale)


def test_pip_installs_packed_wheel(tmp_path: Path):
    """pip accepts the repacked zip. Hash mismatches are rejected by check_wheel.

    pip 26 copies RECORD hashes into the install without comparing them, so a
    stale archive can still install. The packed wheel must still be a layout
    pip will install, and check_wheel must reject the stale bytes.
    """
    unpacked = tmp_path / "unpacked"
    _write_unpacked(unpacked, b"marker = 'ok'\n")
    wheel = tmp_path / "recordfix-0.0.0-py3-none-any.whl"
    wheel_record.pack_wheel(unpacked, wheel)
    target = tmp_path / "site"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-deps",
            "--no-index",
            "--disable-pip-version-check",
            "--target",
            str(target),
            str(wheel),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert (target / "recordfix" / "__init__.py").read_text(encoding="utf-8") == "marker = 'ok'\n"


def test_release_check_does_not_rewrite_files(tmp_path: Path):
    release = _load_release()
    cargo = tmp_path / "Cargo.toml"
    cargo.write_text('[package]\nversion = "0.1.1"\n', encoding="utf-8")
    config = release.VERSION_FILES["Cargo.toml"]
    changed, error = release.update_file_version(cargo, "0.2.0", config, write=False)
    assert error is None and changed is True
    assert cargo.read_text(encoding="utf-8") == '[package]\nversion = "0.1.1"\n'
    changed, error = release.update_file_version(cargo, "0.2.0", config, write=True)
    assert error is None and changed is True
    assert 'version = "0.2.0"' in cargo.read_text(encoding="utf-8")
