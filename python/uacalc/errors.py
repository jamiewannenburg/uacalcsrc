"""Exception types for the :mod:`uacalc` public Python API."""

from __future__ import annotations

from typing import Any


class UACalcError(Exception):
    """Base exception for the :mod:`uacalc` Python API."""


class LimitError(UACalcError):
    """Resource limit exceeded during a :mod:`uacalc` computation."""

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
        self.kind = kind
        self.current = current
        self.limit = limit


class TimeLimitError(LimitError, TimeoutError):
    """Wall-clock time budget exceeded."""

    def __init__(
        self,
        message: str = "",
        *,
        kind: str | None = "time",
        current: Any = None,
        limit: Any = None,
    ) -> None:
        LimitError.__init__(self, message, kind=kind, current=current, limit=limit)


class MemoryLimitError(LimitError, MemoryError):
    """Allocated/charged memory budget exceeded."""

    def __init__(
        self,
        message: str = "",
        *,
        kind: str | None = "memory",
        current: Any = None,
        limit: Any = None,
    ) -> None:
        LimitError.__init__(self, message, kind=kind, current=current, limit=limit)


class SizeLimitError(LimitError, MemoryError):
    """Kept-element (closure / lattice size) budget exceeded."""

    def __init__(
        self,
        message: str = "",
        *,
        kind: str | None = "element",
        current: Any = None,
        limit: Any = None,
    ) -> None:
        LimitError.__init__(self, message, kind=kind, current=current, limit=limit)
