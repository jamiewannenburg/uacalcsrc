"""Exception types for the :mod:`uacalc` public Python API."""

from __future__ import annotations


class UACalcError(Exception):
    """Base exception for the :mod:`uacalc` Python API."""


class LimitError(UACalcError):
    """Resource limit exceeded during a :mod:`uacalc` computation."""


class TimeLimitError(LimitError, TimeoutError):
    """Wall-clock time budget exceeded."""


class MemoryLimitError(LimitError, MemoryError):
    """Allocated/charged memory budget exceeded."""


class SizeLimitError(LimitError, MemoryError):
    """Kept-element (closure / lattice size) budget exceeded."""