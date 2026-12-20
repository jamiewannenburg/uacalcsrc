"""Scoped resource limits for :mod:`uacalc` computations.

``ua.limits(...)`` maps onto the thread-local knobs in :mod:`uacalc_lib`
(``set_time_limit``, ``set_memory_limit``, ``set_element_limit``). Nested
scopes save and restore the previous values on both normal and exception exit.

Cancel remains cooperative and global: :func:`cancel` / :func:`clear_cancel`
delegate to :mod:`uacalc_lib`. Polling a cancel request raises
``KeyboardInterrupt`` (``computation interrupted``), not a :mod:`uacalc.errors`
limit type.
"""

from __future__ import annotations

import math
import numbers
from typing import Any

from uacalc._bridge import get_lib

_UNSET = object()
_BYTES_PER_MIB = 1024 * 1024
_U64_MAX = (1 << 64) - 1


def _reject_bool(name: str, value: object) -> None:
    if isinstance(value, bool):
        raise TypeError(f"{name} must be a number, not bool")


def _validate_timeout(value: object) -> float | None:
    if value is None:
        return None
    _reject_bool("timeout", value)
    if not isinstance(value, numbers.Real):
        raise TypeError("timeout must be a non-negative number of seconds or None")
    seconds = float(value)
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("timeout must be a finite non-negative number of seconds")
    return seconds


def _validate_non_negative_int(name: str, value: object) -> int | None:
    if value is None:
        return None
    _reject_bool(name, value)
    if not isinstance(value, numbers.Integral):
        raise TypeError(f"{name} must be a non-negative integer or None")
    number = int(value)
    if number < 0:
        raise ValueError(f"{name} must be a non-negative integer or None")
    if number > _U64_MAX:
        raise ValueError(f"{name} is too large")
    return number


def _memory_mb_to_bytes(memory_mb: int | None) -> int | None:
    if memory_mb is None:
        return None
    if memory_mb > _U64_MAX // _BYTES_PER_MIB:
        raise ValueError("memory_mb is too large")
    return memory_mb * _BYTES_PER_MIB


def _snapshot_limits(lib: Any) -> tuple[int | None, int | None, float | None]:
    return (
        lib.get_memory_limit(),
        lib.get_element_limit(),
        lib.get_time_limit(),
    )


def _restore_limits(
    lib: Any, saved: tuple[int | None, int | None, float | None]
) -> None:
    memory, elements, timeout = saved
    lib.set_memory_limit(memory)
    lib.set_element_limit(elements)
    lib.set_time_limit(timeout)


class limits:
    """Context manager that applies cooperative limits for the current thread.

    Parameters
    ----------
    timeout:
        Wall-clock budget in seconds for each top-level computation. ``None``
        clears the time limit. Omit to inherit the current thread value.
    memory_mb:
        Charged-memory budget in mebibytes (MiB), not process RSS. ``None``
        clears the memory limit. Omit to inherit the current thread value.
    max_size:
        Maximum kept elements (closure / lattice nodes). ``None`` clears the
        element limit. Omit to inherit the current thread value.

    Nested ``with ua.limits(...)`` blocks restore the enclosing limits on exit.
    Code that never enters this context manager keeps the process defaults
    (no limits unless the caller set them on :mod:`uacalc_lib` directly).
    """

    def __init__(
        self,
        *,
        timeout: Any = _UNSET,
        memory_mb: Any = _UNSET,
        max_size: Any = _UNSET,
    ) -> None:
        self._timeout = (
            _UNSET if timeout is _UNSET else _validate_timeout(timeout)
        )
        self._memory_mb = (
            _UNSET
            if memory_mb is _UNSET
            else _validate_non_negative_int("memory_mb", memory_mb)
        )
        self._max_size = (
            _UNSET
            if max_size is _UNSET
            else _validate_non_negative_int("max_size", max_size)
        )
        self._saved: tuple[int | None, int | None, float | None] | None = None

    def __enter__(self) -> limits:
        if self._saved is not None:
            raise RuntimeError("limits context manager is already active")
        lib = get_lib()
        saved = _snapshot_limits(lib)
        self._saved = saved
        try:
            if self._memory_mb is not _UNSET:
                lib.set_memory_limit(_memory_mb_to_bytes(self._memory_mb))
            if self._max_size is not _UNSET:
                lib.set_element_limit(self._max_size)
            if self._timeout is not _UNSET:
                lib.set_time_limit(self._timeout)
        except Exception:
            _restore_limits(lib, saved)
            self._saved = None
            raise
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        saved = self._saved
        self._saved = None
        if saved is None:
            return None
        lib = get_lib()
        try:
            _restore_limits(lib, saved)
        except Exception:
            if exc_type is None:
                raise
        return None


def cancel() -> None:
    """Request cooperative cancellation of the current computation."""
    get_lib().cancel()


def clear_cancel() -> None:
    """Clear a pending cooperative cancel request."""
    get_lib().clear_cancel()


def checkpoint() -> None:
    """Poll limits and cancel from a pure-Python loop."""
    get_lib().checkpoint()
