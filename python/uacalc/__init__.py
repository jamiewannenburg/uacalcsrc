"""
UACalc — Pythonic universal algebra on top of the Rust core.

Import :mod:`uacalc_lib` directly when you need the low-level binding surface
(for example :mod:`org.uacalc` shims). The public :mod:`uacalc` package grows
phase by phase; see ``docs/python_api_design.md``.
"""

from uacalc.algebra import Algebra
from uacalc.io import load, save
from uacalc.errors import (
    LimitError,
    MemoryLimitError,
    SizeLimitError,
    TimeLimitError,
    UACalcError,
)
from . import lat
from . import limits
from uacalc.operation import Operation

__version__ = "0.1.1"
__author__ = "UACalc Contributors"
__license__ = "MIT"

__all__ = [
    "Algebra",
    "LimitError",
    "MemoryLimitError",
    "Operation",
    "SizeLimitError",
    "TimeLimitError",
    "UACalcError",
    "__version__",
    "lat",
    "limits",
    "load",
    "save",
]
