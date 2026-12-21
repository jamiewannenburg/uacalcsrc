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
import sys
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from types import ModuleType
from typing import Any

from uacalc._bridge import get_lib, lib_call

__all__ = [
    "Limits",
    "cancel",
    "checkpoint",
    "clear_cancel",
    "limits",
]


class _UnsetType:
    """Sentinel for omitted ``ua.limits(...)`` parameters."""

    def __repr__(self) -> str:
        return "UNSET"


_UNSET = _UnsetType()
_BYTES_PER_MIB = 1024 * 1024
_U64_MAX = (1 << 64) - 1
# Well below Rust Instant/Duration overflow on Linux, macOS, and Windows.
_MAX_TIMEOUT_SECS = 1e12


def _reject_bool(name: str, value: object) -> None:
    if isinstance(value, bool):
        raise TypeError(f"{name} must be a number, not bool")


def _validate_timeout(value: object) -> float | None:
    if value is None:
        return None
    _reject_bool("timeout", value)
    if not isinstance(value, numbers.Real):
        raise TypeError("timeout must be a non-negative number of seconds or None")
    try:
        seconds = float(value)
    except OverflowError as exc:
        raise ValueError("timeout is too large") from exc
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("timeout must be a finite non-negative number of seconds")
    if seconds > _MAX_TIMEOUT_SECS:
        raise ValueError("timeout is too large")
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


def _validate_memory_mb(value: object) -> int | None:
    memory_mb = _validate_non_negative_int("memory_mb", value)
    if memory_mb is not None and memory_mb > _U64_MAX // _BYTES_PER_MIB:
        raise ValueError("memory_mb is too large")
    return memory_mb


def _memory_mb_to_bytes(memory_mb: int | None) -> int | None:
    if memory_mb is None:
        return None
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
    first_error: BaseException | None = None
    for setter, value in (
        (lib.set_memory_limit, memory),
        (lib.set_element_limit, elements),
        (lib.set_time_limit, timeout),
    ):
        try:
            setter(value)
        except BaseException as exc:
            if first_error is None:
                first_error = exc
    if first_error is not None:
        raise first_error


def _apply_limits(
    lib: Any,
    *,
    timeout: Any,
    memory_mb: Any,
    max_size: Any,
) -> None:
    if memory_mb is not _UNSET:
        lib.set_memory_limit(_memory_mb_to_bytes(memory_mb))
    if max_size is not _UNSET:
        lib.set_element_limit(max_size)
    if timeout is not _UNSET:
        lib.set_time_limit(timeout)


class Limits:
    """Context manager that applies cooperative limits for the current thread.

    Omitted parameters inherit the current thread value. Explicit ``None``
    clears that dimension. Nested scopes restore the enclosing limits on exit.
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
            _UNSET if memory_mb is _UNSET else _validate_memory_mb(memory_mb)
        )
        self._max_size = (
            _UNSET
            if max_size is _UNSET
            else _validate_non_negative_int("max_size", max_size)
        )
        self._saved: tuple[int | None, int | None, float | None] | None = None

    def __enter__(self) -> Limits:
        if self._saved is not None:
            raise RuntimeError("limits context manager is already active")
        lib = get_lib()
        saved = _snapshot_limits(lib)
        self._saved = saved
        try:
            _apply_limits(
                lib,
                timeout=self._timeout,
                memory_mb=self._memory_mb,
                max_size=self._max_size,
            )
        except BaseException:
            try:
                _restore_limits(lib, saved)
            finally:
                self._saved = None
            raise
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        saved = self._saved
        self._saved = None
        if saved is None:
            return None
        try:
            _restore_limits(get_lib(), saved)
        except BaseException as restore_err:
            if exc is not None:
                raise restore_err from exc
            raise
        return None


@contextmanager
def call_limits(
    *,
    timeout: Any = _UNSET,
    memory_mb: Any = _UNSET,
    max_size: Any = _UNSET,
) -> Iterator[None]:
    """Apply overrides before starting a fresh budget, shared by nested calls."""
    inherit = timeout is _UNSET and memory_mb is _UNSET and max_size is _UNSET
    overrides = nullcontext() if inherit else limits(
        timeout=timeout, memory_mb=memory_mb, max_size=max_size
    )
    with overrides, get_lib().ComputationScope():
        yield


def limits(
    *,
    timeout: Any = _UNSET,
    memory_mb: Any = _UNSET,
    max_size: Any = _UNSET,
) -> Limits:
    """Return a context manager that applies cooperative limits on this thread.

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
    """
    return Limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size)


def cancel() -> None:
    """Request cooperative cancellation of the current computation."""
    get_lib().cancel()


def clear_cancel() -> None:
    """Clear a pending cooperative cancel request."""
    get_lib().clear_cancel()


def checkpoint() -> None:
    """Poll limits and cancel from a pure-Python loop.

    The underlying :mod:`uacalc_lib` poll is amortized (every 256 calls).
    Limit failures are translated into :mod:`uacalc.errors` types.
    """
    lib_call(get_lib().checkpoint)


class _CallableLimitsModule(ModuleType):
    """Allow ``ua.limits(...)`` while keeping ``uacalc.limits`` a module."""

    def __call__(
        self,
        *,
        timeout: Any = _UNSET,
        memory_mb: Any = _UNSET,
        max_size: Any = _UNSET,
    ) -> Limits:
        """Return a context manager that applies cooperative limits on this thread."""
        return limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size)


sys.modules[__name__].__class__ = _CallableLimitsModule
