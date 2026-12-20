"""Phase 0 tests: package surface, errors, and uacalc_lib bridge."""

from __future__ import annotations

from pathlib import Path

import pytest

import uacalc
from uacalc._bridge import lib_call, translate_lib_exception


_PHASE0_SUBMODULES = frozenset({"errors"})


def _non_private_names(mod) -> set[str]:
    """Names visible without leading underscore (dunders like ``__version__`` excluded)."""
    return {n for n in dir(mod) if not n.startswith("_")}


class TestPackageSurface:
    def test_all_exports_defined(self):
        for name in uacalc.__all__:
            assert hasattr(uacalc, name)
        assert uacalc.__version__

    def test_no_uacalc_lib_namespace_leak(self):
        """Top-level names must stay within ``__all__`` (no accidental re-exports)."""
        public = _non_private_names(uacalc)
        assert public <= set(uacalc.__all__) | _PHASE0_SUBMODULES

    def test_py_typed_marker(self):
        marker = Path(__file__).resolve().parent.parent / "py.typed"
        assert marker.is_file()

    def test_version_metadata(self):
        assert uacalc.__version__
        assert uacalc.__author__
        assert uacalc.__license__


class TestErrorHierarchy:
    def test_limit_errors_under_uacalc_error(self):
        assert issubclass(uacalc.LimitError, uacalc.UACalcError)
        assert issubclass(uacalc.TimeLimitError, uacalc.LimitError)
        assert issubclass(uacalc.MemoryLimitError, uacalc.LimitError)
        assert issubclass(uacalc.SizeLimitError, uacalc.LimitError)

    def test_time_limit_is_timeout_error(self):
        assert issubclass(uacalc.TimeLimitError, TimeoutError)
        assert isinstance(uacalc.TimeLimitError("time limit exceeded"), TimeoutError)

    def test_memory_limits_are_memory_error(self):
        for cls in (uacalc.MemoryLimitError, uacalc.SizeLimitError):
            assert issubclass(cls, MemoryError)
            assert isinstance(cls("element limit exceeded: kept 1, limit 0"), MemoryError)


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (TimeoutError("time limit exceeded"), uacalc.TimeLimitError),
        (TimeoutError("socket timed out"), TimeoutError),
        (MemoryError("element limit exceeded: kept 10, limit 5"), uacalc.SizeLimitError),
        (MemoryError("memory limit exceeded: used 100, limit 50"), uacalc.MemoryLimitError),
        (MemoryError("cannot allocate memory"), MemoryError),
        (ValueError("memory limit exceeded: used 1, limit 0"), uacalc.MemoryLimitError),
        (ValueError("bad equation"), ValueError),
        (uacalc.UACalcError("x"), uacalc.UACalcError),
    ],
)
def test_translate_lib_exception(exc: BaseException, expected: type):
    out = translate_lib_exception(exc)
    assert type(out) is expected


class TestBridge:
    def test_lib_available_true_when_built(self):
        pytest.importorskip("uacalc_lib")
        assert uacalc.lib_available() is True

    def test_get_lib_returns_module(self):
        uacalc_lib = pytest.importorskip("uacalc_lib")
        assert uacalc.get_lib() is uacalc_lib

    def test_lib_call_translates(self):
        def boom() -> None:
            raise MemoryError("element limit exceeded: kept 1, limit 0")

        with pytest.raises(uacalc.SizeLimitError):
            lib_call(boom)

    def test_lib_call_passes_keyboard_interrupt(self):
        def stop() -> None:
            raise KeyboardInterrupt()

        with pytest.raises(KeyboardInterrupt):
            lib_call(stop)

    def test_lib_call_preserves_plain_memory_error(self):
        def oom() -> None:
            raise MemoryError("out of memory")

        with pytest.raises(MemoryError) as err:
            lib_call(oom)
        assert type(err.value) is MemoryError