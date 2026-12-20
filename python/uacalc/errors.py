"""Exception types for the :mod:`uacalc` public Python API."""

from __future__ import annotations

from typing import Any

__all__ = [
    "LimitError",
    "MemoryLimitError",
    "SizeLimitError",
    "TimeLimitError",
    "UACalcError",
]


class UACalcError(Exception):
    """Base exception for the :mod:`uacalc` Python API."""


class LimitError(UACalcError):
    """Resource limit exceeded during a :mod:`uacalc` computation."""

    default_kind: str | None = None
    kind: str | None
    current: Any
    limit: Any

    def __init__(
        self,
        message: str = "",
        *,
        kind: str | None = None,
        current: Any = None,
        limit: Any = None,
    ) -> None:
        super().__init__(message)
        self.kind = self.default_kind if kind is None else kind
        self.current = current
        self.limit = limit


class TimeLimitError(LimitError, TimeoutError):
    """Wall-clock time budget exceeded."""

    default_kind = "time"


class MemoryLimitError(LimitError, MemoryError):
    """Allocated/charged memory budget exceeded."""

    default_kind = "memory"


class SizeLimitError(LimitError, MemoryError):
    """Kept-element (closure / lattice size) budget exceeded."""

    default_kind = "element"
