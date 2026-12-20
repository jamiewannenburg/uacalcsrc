"""
UACalc — Pythonic universal algebra on top of the Rust core.

Import :mod:`uacalc_lib` directly when you need the low-level binding surface
(for example :mod:`org.uacalc` shims). The public :mod:`uacalc` package grows
phase by phase; see ``docs/python_api_design.md``.
"""

from uacalc.algebra import Algebra
from uacalc.constructions import (
    homomorphic_image,
    power,
    product,
    quotient,
    reduct,
    subalgebra,
    subdirect_product,
)
from uacalc.free import FreeAlgebra, find_equation_of_a_not_b, free_algebra
from uacalc.io import load, save
from uacalc.errors import (
    LimitError,
    MemoryLimitError,
    SizeLimitError,
    TimeLimitError,
    UACalcError,
)
from . import limits
from uacalc.operation import Operation

__version__ = "0.1.1"
__author__ = "UACalc Contributors"
__license__ = "MIT"

__all__ = [
    "Algebra",
    "FreeAlgebra",
    "LimitError",
    "MemoryLimitError",
    "Operation",
    "SizeLimitError",
    "TimeLimitError",
    "UACalcError",
    "__version__",
    "find_equation_of_a_not_b",
    "free_algebra",
    "homomorphic_image",
    "limits",
    "load",
    "power",
    "product",
    "quotient",
    "reduct",
    "save",
    "subalgebra",
    "subdirect_product",
]
