"""Windows-focused I/O tests for :mod:`uacalc` (paths, encoding, temp files)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

import uacalc as ua

pytest.importorskip("uacalc_lib")

REPO_ROOT = Path(__file__).resolve().parents[3]
CYCLIC3 = REPO_ROOT / "resources" / "algebras" / "cyclic3.ua"


def _cyclic3() -> ua.Algebra:
    if not CYCLIC3.is_file():
        pytest.skip("cyclic3.ua not available")
    return ua.load(CYCLIC3)


def test_load_save_uses_pathlib_and_unicode_directory(tmp_path: Path) -> None:
    folder = tmp_path / "café algebras"
    folder.mkdir()
    path = folder / "saved.ua"
    alg = _cyclic3()
    alg.save(path)
    back = ua.load(path)
    assert back.cardinality() == alg.cardinality()
    assert back.op("+")(0, 1) == alg.op("+")(0, 1)


def test_ua_roundtrip_preserves_crlf_and_lf(tmp_path: Path) -> None:
    alg = _cyclic3()
    crlf_path = tmp_path / "crlf.ua"
    lf_path = tmp_path / "lf.ua"
    alg.save(crlf_path)
    alg.save(lf_path)
    text = crlf_path.read_text(encoding="utf-8")
    crlf_path.write_text(text.replace("\n", "\r\n"), encoding="utf-8")
    lf_path.write_text(text.replace("\r", ""), encoding="utf-8")
    assert ua.load(crlf_path).cardinality() == 3
    assert ua.load(lf_path).cardinality() == 3


def test_tempfile_closed_before_unlink_on_windows(tmp_path: Path) -> None:
    """NamedTemporaryFile must be closed on Windows before unlink."""
    alg = ua.Algebra(
        [0, 1],
        {"j": lambda a, b: max(a, b), "m": lambda a, b: min(a, b)},
        name="lat2",
    )
    fd, name = tempfile.mkstemp(suffix=".ua", dir=str(tmp_path))
    os.close(fd)
    path = Path(name)
    try:
        alg.save(path)
        assert path.is_file()
        back = ua.load(path)
        assert back.cardinality() == 2
    finally:
        path.unlink(missing_ok=True)


def test_load_accepts_forward_slashes_on_windows(tmp_path: Path) -> None:
    nested = tmp_path / "nested" / "deep"
    nested.mkdir(parents=True)
    path = nested / "copy.ua"
    _cyclic3().save(path)
    as_posix = Path(path.as_posix())
    loaded = ua.load(as_posix)
    assert loaded.cardinality() == 3