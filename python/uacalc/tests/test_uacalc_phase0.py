"""Phase 0 tests: package surface, errors, and uacalc_lib bridge."""

from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType

import pytest

import uacalc
import uacalc._bridge as bridge
from uacalc._bridge import lib_call, translate_lib_exception


_ALLOWED_PUBLIC_SUBMODULES = frozenset(
    {
        "algebra",
        "constructions",
        "errors",
        "free",
        "io",
        "lat",
        "limits",
        "malcev",
        "operation",
        "terms",
    }
)


def _non_private_names(mod) -> set[str]:
    """Names visible without a leading single underscore."""
    return {n for n in dir(mod) if not n.startswith("_")}


class TestPackageSurface:
    def test_all_exports_defined(self):
        for name in uacalc.__all__:
            assert hasattr(uacalc, name)
        assert uacalc.__version__

    def test_bridge_helpers_not_public(self):
        for name in ("get_lib", "lib_available", "lib_call"):
            assert name not in uacalc.__all__
            assert not hasattr(uacalc, name)

    def test_no_uacalc_lib_namespace_leak(self):
        public = _non_private_names(uacalc)
        assert public <= set(uacalc.__all__) | _ALLOWED_PUBLIC_SUBMODULES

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

    def test_memory_limits_are_memory_error(self):
        for cls in (uacalc.MemoryLimitError, uacalc.SizeLimitError):
            assert issubclass(cls, MemoryError)


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (MemoryError("memory limit exceeded: used 1, limit 0"), uacalc.MemoryLimitError),
        (MemoryError("element limit exceeded: kept 10, limit 5"), uacalc.SizeLimitError),
        (TimeoutError("time limit exceeded"), uacalc.TimeLimitError),
        (TimeoutError("socket timed out"), TimeoutError),
        (MemoryError("cannot allocate memory"), MemoryError),
        (ValueError("memory limit exceeded: used 1, limit 0"), uacalc.MemoryLimitError),
        (ValueError("bad equation"), ValueError),
        (uacalc.UACalcError("x"), uacalc.UACalcError),
        (KeyError("time limit"), KeyError),
        (FileNotFoundError("memory limit.ua"), FileNotFoundError),
        (RuntimeError("Element Limit"), RuntimeError),
    ],
)
def test_translate_lib_exception(exc: BaseException, expected: type):
    out = translate_lib_exception(exc)
    assert type(out) is expected


class TestBridge:
    def test_lib_available_true_when_built(self):
        pytest.importorskip("uacalc_lib")
        assert bridge.lib_available() is True

    def test_get_lib_returns_module(self):
        uacalc_lib = pytest.importorskip("uacalc_lib")
        assert bridge.get_lib() is uacalc_lib
        assert hasattr(bridge.get_lib(), "alg")

    def test_lib_call_translates(self):
        def boom() -> None:
            raise MemoryError("element limit exceeded: kept 1, limit 0")

        with pytest.raises(uacalc.SizeLimitError):
            lib_call(boom)

    def test_lib_call_preserves_plain_memory_error(self):
        def oom() -> None:
            raise MemoryError("out of memory")

        with pytest.raises(MemoryError) as err:
            lib_call(oom)
        assert type(err.value) is MemoryError

    def test_namespace_stub_not_available(self, monkeypatch: pytest.MonkeyPatch):
        stub = ModuleType("uacalc_lib")
        stub.__path__ = []  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "uacalc_lib", stub)
        monkeypatch.setattr(bridge, "_LIB", None, raising=False)
        assert bridge.lib_available() is False
        with pytest.raises(uacalc.UACalcError, match="maturin develop"):
            bridge.get_lib()