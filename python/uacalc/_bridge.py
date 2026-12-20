"""Private bridge to :mod:`uacalc_lib` (import, availability, error translation)."""

from __future__ import annotations

import sys
from collections.abc import Callable
from types import ModuleType
from typing import Any, TypeVar

from uacalc.errors import (
    MemoryLimitError,
    SizeLimitError,
    TimeLimitError,
    UACalcError,
)

_LIB: ModuleType | None = None

_T = TypeVar("_T")

_LIB_BUILD_HINT = (
    "uacalc_lib module not found. Build and install the Rust extension "
    "(for example `maturin develop` in the repository root) before using uacalc."
)

_MSG_ELEMENT_LIMIT = "element limit"
_MSG_MEMORY_LIMIT = "memory limit"
_MSG_TIME_LIMIT = "time limit"


def lib_available() -> bool:
    """Return whether the compiled :mod:`uacalc_lib` extension is importable."""
    try:
        _ensure_lib()
        return True
    except (ImportError, UACalcError):
        return False


def get_lib() -> ModuleType:
    """Return the :mod:`uacalc_lib` module, or raise if the extension is missing."""
    return _ensure_lib()


def _is_built_extension(mod: ModuleType) -> bool:
    """Reject the repo's namespace-package stub (no ``.so``, no ``alg`` submodule)."""
    if getattr(mod, "__file__", None) is None:
        return False
    return hasattr(mod, "alg")


def _ensure_lib() -> ModuleType:
    global _LIB
    if _LIB is not None:
        return _LIB
    try:
        import uacalc_lib as lib
    except ModuleNotFoundError as exc:
        if exc.name == "uacalc_lib":
            raise ImportError(_LIB_BUILD_HINT) from exc
        raise
    if not _is_built_extension(lib):
        raise UACalcError(_LIB_BUILD_HINT)
    _LIB = lib
    return _LIB


def _resource_limit_error_type() -> type | None:
    """Return ``uacalc_lib.ResourceLimitError`` when the extension is already loaded."""
    lib = _LIB if _LIB is not None else sys.modules.get("uacalc_lib")
    if lib is None:
        return None
    cls = getattr(lib, "ResourceLimitError", None)
    return cls if isinstance(cls, type) else None


def _limit_metadata(exc: BaseException) -> tuple[str | None, Any, Any]:
    """Read structured limit fields from a library exception, if present."""
    kind = getattr(exc, "limit_kind", None)
    if not isinstance(kind, str):
        raw_kind = getattr(exc, "kind", None)
        kind = raw_kind if isinstance(raw_kind, str) else None
    return kind, getattr(exc, "current", None), getattr(exc, "limit", None)


def _memory_limit_error(msg: str, current: Any, limit: Any) -> MemoryLimitError:
    return MemoryLimitError(msg, kind="memory", current=current, limit=limit)


def _size_limit_error(msg: str, current: Any, limit: Any) -> SizeLimitError:
    return SizeLimitError(msg, kind="element", current=current, limit=limit)


def _time_limit_error(msg: str, current: Any, limit: Any) -> TimeLimitError:
    return TimeLimitError(msg, kind="time", current=current, limit=limit)


def translate_lib_exception(exc: BaseException) -> BaseException:
    """Map limit failures from :mod:`uacalc_lib` into :mod:`uacalc.errors` types.

    Only ``ResourceLimitError`` and the exact builtin types ``MemoryError``,
    ``TimeoutError``, and ``ValueError`` are candidates. Subclasses used by
    :mod:`org.uacalc` (for example ``OutOfMemoryError``) are left unchanged.
    """
    if isinstance(exc, UACalcError):
        return exc

    kind, current, limit = _limit_metadata(exc)
    resource_cls = _resource_limit_error_type()
    if resource_cls is not None and isinstance(exc, resource_cls):
        msg = str(exc)
        if kind == "memory":
            return _memory_limit_error(msg, current, limit)
        if kind == "element":
            return _size_limit_error(msg, current, limit)
        lower = msg.lower()
        if _MSG_MEMORY_LIMIT in lower:
            return _memory_limit_error(msg, current, limit)
        if _MSG_ELEMENT_LIMIT in lower:
            return _size_limit_error(msg, current, limit)
        return exc

    # Exact builtins only: org.uacalc.OutOfMemoryError subclasses MemoryError.
    if type(exc) not in (MemoryError, TimeoutError, ValueError):
        return exc

    msg = str(exc)
    lower = msg.lower()
    # Same phrase order as uacalc_lib::limit_string_to_py (resource.rs).
    if _MSG_MEMORY_LIMIT in lower:
        return _memory_limit_error(msg, current, limit)
    if _MSG_ELEMENT_LIMIT in lower:
        return _size_limit_error(msg, current, limit)
    if _MSG_TIME_LIMIT in lower:
        return _time_limit_error(msg, current, limit)
    return exc


def lib_call(func: Callable[..., _T], /, *args: Any, **kwargs: Any) -> _T:
    """Call a :mod:`uacalc_lib` entry point and translate limit-related exceptions."""
    try:
        return func(*args, **kwargs)
    except Exception as exc:
        translated = translate_lib_exception(exc)
        if translated is not exc:
            raise translated from exc
        raise


def algebra_parts(alg: Any) -> tuple[Any, tuple[Any, ...]]:
    """Return ``(small_algebra, universe)`` for a public :class:`~uacalc.algebra.Algebra`."""
    raw = getattr(alg, "small_algebra", None)
    universe = getattr(alg, "universe", None)
    if not callable(raw) or universe is None:
        raise TypeError("expected a uacalc.Algebra")
    return raw(), tuple(universe)
