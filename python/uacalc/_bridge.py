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


def translate_lib_exception(exc: BaseException) -> BaseException:
    """Map limit failures from :mod:`uacalc_lib` into :mod:`uacalc.errors` types."""
    if isinstance(exc, UACalcError):
        return exc
    if not isinstance(exc, (MemoryError, TimeoutError, ValueError)):
        return exc

    msg = str(exc)
    lower = msg.lower()
    # Same phrase order as uacalc_lib::limit_string_to_py (resource.rs).
    if _MSG_MEMORY_LIMIT in lower:
        return MemoryLimitError(msg)
    if _MSG_ELEMENT_LIMIT in lower:
        return SizeLimitError(msg)
    if _MSG_TIME_LIMIT in lower:
        return TimeLimitError(msg)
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