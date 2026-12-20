"""
UACalc — Pythonic universal algebra on top of the Rust core.

Import :mod:`uacalc_lib` directly when you need the low-level binding surface
(for example :mod:`org.uacalc` shims). The public :mod:`uacalc` package grows
phase by phase; see ``docs/uacalc_guide.md`` and ``docs/python_api_design.md``.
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
from . import lat
from . import limits
from uacalc.operation import Operation
from uacalc.terms import (
    Eq,
    Equation,
    SymbolicOperation,
    Term,
    op,
    parse_eq,
    parse_term,
    term_ops,
    vars,
)
from uacalc import malcev

__version__ = "0.1.1"
__author__ = "UACalc Contributors"
__license__ = "MIT"

__all__ = [
    "Algebra",
    "Eq",
    "Equation",
    "FreeAlgebra",
    "LimitError",
    "MemoryLimitError",
    "Operation",
    "SizeLimitError",
    "SymbolicOperation",
    "Term",
    "TimeLimitError",
    "UACalcError",
    "__version__",
    "find_equation_of_a_not_b",
    "free_algebra",
    "homomorphic_image",
    "lat",
    "limits",
    "load",
    "malcev",
    "op",
    "parse_eq",
    "parse_term",
    "power",
    "product",
    "quotient",
    "reduct",
    "save",
    "subalgebra",
    "subdirect_product",
    "term_ops",
    "vars",
]
