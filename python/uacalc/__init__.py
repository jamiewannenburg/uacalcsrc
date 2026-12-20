"""
UACalc — Pythonic universal algebra on top of the Rust core.

Import :mod:`uacalc_lib` directly only when you need the low-level binding
surface (for example :mod:`org.uacalc` shims). The public :mod:`uacalc` package
will grow phase by phase; see ``docs/python_api_design.md``.
"""

from uacalc._bridge import get_lib, lib_available, lib_call
from uacalc.errors import (
    LimitError,
    MemoryLimitError,
    SizeLimitError,
    TimeLimitError,
    UACalcError,
)

__version__ = "0.1.1"
__author__ = "UACalc Contributors"
__license__ = "MIT"

__all__ = [
    "LimitError",
    "MemoryLimitError",
    "SizeLimitError",
    "TimeLimitError",
    "UACalcError",
    "__version__",
    "get_lib",
    "lib_available",
    "lib_call",
]