"""Windows-focused I/O tests for :mod:`uacalc` (paths, encoding, temp files)."""

from __future__ import annotations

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


def _assert_cyclic3_ops(back: ua.Algebra, ref: ua.Algebra) -> None:
    assert back.cardinality() == 3
    assert set(back.operations) == set(ref.operations)
    assert "+" in back.operations
    for a in range(3):
        for b in range(3):
            assert back.op("+")(a, b) == ref.op("+")(a, b)


def test_load_save_uses_pathlib_and_unicode_directory(tmp_path: Path) -> None:
    folder = tmp_path / "café algebras"
    folder.mkdir()
    path = folder / "saved.ua"
    alg = _cyclic3()
    alg.save(path)
    back = ua.load(path)
    _assert_cyclic3_ops(back, alg)


def test_ua_roundtrip_preserves_crlf_and_lf(tmp_path: Path) -> None:
    alg = _cyclic3()
    crlf_path = tmp_path / "crlf.ua"
    lf_path = tmp_path / "lf.ua"
    alg.save(crlf_path)
    alg.save(lf_path)
    text = crlf_path.read_text(encoding="utf-8")
    crlf_path.write_text(text.replace("\n", "\r\n"), encoding="utf-8")
    lf_path.write_text(text.replace("\r", ""), encoding="utf-8")
    _assert_cyclic3_ops(ua.load(crlf_path), alg)
    _assert_cyclic3_ops(ua.load(lf_path), alg)


def test_tempfile_named_temp_file_closed_before_unlink(tmp_path: Path) -> None:
    """NamedTemporaryFile must be closed on Windows before unlink."""
    alg = ua.Algebra(
        [0, 1],
        {"j": lambda a, b: max(a, b), "m": lambda a, b: min(a, b)},
        name="lat2",
    )
    with tempfile.NamedTemporaryFile(
        suffix=".ua", delete=False, dir=str(tmp_path)
    ) as tmp:
        path = Path(tmp.name)
    try:
        alg.save(path)
        back = ua.load(path)
        assert back.cardinality() == 2
        assert set(back.operations) == {"j", "m"}
        assert back.op("j")(0, 1) == 1
    finally:
        path.unlink(missing_ok=True)


def test_load_accepts_forward_slashes_on_windows(tmp_path: Path) -> None:
    nested = tmp_path / "nested" / "deep"
    nested.mkdir(parents=True)
    path = nested / "copy.ua"
    ref = _cyclic3()
    ref.save(path)
    loaded = ua.load(Path(path.as_posix()))
    _assert_cyclic3_ops(loaded, ref)