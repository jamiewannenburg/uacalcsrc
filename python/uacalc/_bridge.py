"""Private bridge to :mod:`uacalc_lib` (import, availability, error translation)."""

from __future__ import annotations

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
    """Return whether :mod:`uacalc_lib` can be imported in this environment."""
    try:
        _ensure_lib()
        return True
    except ImportError:
        return False


def get_lib() -> ModuleType:
    """Return the :mod:`uacalc_lib` module, raising :exc:`ImportError` if missing."""
    return _ensure_lib()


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
    except ImportError:
        raise
    _LIB = lib
    return _LIB


def translate_lib_exception(exc: BaseException) -> BaseException:
    """Map :mod:`uacalc_lib` limit failures into :mod:`uacalc.errors` types."""
    if isinstance(exc, (UACalcError, KeyboardInterrupt)):
        return exc

    msg = str(exc)
    lower = msg.lower()

    if _MSG_TIME_LIMIT in lower:
        return TimeLimitError(msg)
    if _MSG_ELEMENT_LIMIT in lower:
        return SizeLimitError(msg)
    if _MSG_MEMORY_LIMIT in lower:
        return MemoryLimitError(msg)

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