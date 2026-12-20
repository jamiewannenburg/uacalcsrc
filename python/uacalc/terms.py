"""Terms, equations, and symbolic operations for :mod:`uacalc`.

Term strings use UACalc/Java prefix notation, for example ``f(x,y)`` or
``join(meet(x,y),z)``. Parsing follows :func:`uacalc_lib.terms.string_to_term`:
operation names must start with a letter. Symbols such as ``+`` are built with
:func:`op` or :meth:`Algebra.term_ops`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from uacalc._bridge import get_lib, lib_call
from uacalc._universe import label_index_map, require_in_universe

__all__ = [
    "Eq",
    "Equation",
    "SymbolicOperation",
    "Term",
    "op",
    "parse_eq",
    "parse_term",
    "term_ops",
    "vars",
]


def _lib_terms():
    return get_lib().terms


def _lib_alg():
    return get_lib().alg


def _is_lib_term(obj: Any) -> bool:
    terms = _lib_terms()
    return isinstance(obj, (terms.VariableImp, terms.NonVariableTerm))


def _algebra_raw(alg: Any) -> Any:
    raw = getattr(alg, "small_algebra", None)
    if callable(raw):
        return raw()
    raise TypeError("expected a uacalc.Algebra")


def _algebra_universe(alg: Any) -> tuple[Any, ...]:
    universe = getattr(alg, "universe", None)
    if universe is None:
        raise TypeError("expected a uacalc.Algebra")
    return tuple(universe)


def _as_term(obj: Any, *, ops: Mapping[str, Any] | None = None) -> Term:
    if isinstance(obj, Term):
        return obj
    if isinstance(obj, str):
        return Term.parse(obj, ops=ops)
    raise TypeError(f"expected a Term or term string, got {type(obj).__name__}")


def _as_eq(obj: Any) -> Eq:
    if isinstance(obj, Eq):
        return obj
    if isinstance(obj, str):
        return Eq.parse(obj)
    raise TypeError(f"expected an equation or equation string, got {type(obj).__name__}")


def _var_name(obj: Any) -> str:
    if isinstance(obj, Term):
        if not obj.is_variable:
            raise ValueError(f"{obj} is not a variable")
        name = obj.name
        assert name is not None
        return name
    if isinstance(obj, str):
        return obj
    raise TypeError(f"expected a variable name or variable Term, got {type(obj).__name__}")


def _split_equation(text: str) -> tuple[str, str]:
    depth = 0
    split_at: int | None = None
    for i, ch in enumerate(text):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                raise ValueError(f"unbalanced parentheses in equation {text!r}")
        elif ch == "=" and depth == 0:
            if split_at is not None:
                raise ValueError(f"equation {text!r} has more than one '='")
            split_at = i
    if depth != 0:
        raise ValueError(f"unbalanced parentheses in equation {text!r}")
    if split_at is None:
        raise ValueError(f"equation {text!r} is missing '='")
    left = text[:split_at].strip()
    right = text[split_at + 1 :].strip()
    if not left or not right:
        raise ValueError(f"equation {text!r} is missing a side")
    return left, right


def _check_ops(term: Term, ops: Mapping[str, Any] | None) -> None:
    if ops is None or term.is_variable:
        return
    symbol = term.symbol
    arity = term.arity
    if symbol is None or arity is None:
        return
    if symbol not in ops:
        raise ValueError(f"operation {symbol!r} is not in the given signature")
    expected = ops[symbol]
    expected_arity = getattr(expected, "arity", None)
    if expected_arity is not None and int(expected_arity) != arity:
        raise ValueError(
            f"operation {symbol!r} has arity {arity} in the term, "
            f"expected {expected_arity}"
        )
    for child in term.children:
        _check_ops(child, ops)


class SymbolicOperation:
    """A symbolic operation symbol that builds :class:`Term` trees."""

    __slots__ = ("_name", "_arity")

    def __init__(self, name: str, arity: int) -> None:
        if not isinstance(name, str) or not name:
            raise ValueError("operation name must be a non-empty string")
        if not isinstance(arity, int) or isinstance(arity, bool) or arity < 0:
            raise ValueError("operation arity must be a non-negative integer")
        self._name = name
        self._arity = arity

    @property
    def name(self) -> str:
        return self._name

    @property
    def arity(self) -> int:
        return self._arity

    def __call__(self, *args: Any) -> Term:
        if len(args) != self._arity:
            raise TypeError(
                f"operation {self._name!r} expects {self._arity} arguments, got {len(args)}"
            )
        children = tuple(_as_term(arg) for arg in args)
        return Term._compound(self._name, self._arity, children)

    def __repr__(self) -> str:
        return f"SymbolicOperation({self._name!r}, {self._arity})"

    def __str__(self) -> str:
        return f"{self._name}/{self._arity}"


class Term:
    """A UACalc term: a variable or a compound operation application."""

    __slots__ = ("_raw",)

    def __init__(self, spec: str | Term, *, ops: Mapping[str, Any] | None = None) -> None:
        if isinstance(spec, Term):
            parsed = spec
        elif isinstance(spec, str):
            parsed = Term.parse(spec, ops=ops)
        else:
            raise TypeError("Term() expects a prefix-notation string or a Term")
        self._raw = parsed._raw

    @classmethod
    def _from_lib(cls, raw: Any) -> Term:
        if not _is_lib_term(raw):
            raise TypeError("expected a uacalc_lib term object")
        term = cls.__new__(cls)
        term._raw = raw
        return term

    @classmethod
    def parse(cls, text: str, *, ops: Mapping[str, Any] | None = None) -> Term:
        if not isinstance(text, str):
            raise TypeError("term text must be a string")
        raw = lib_call(_lib_terms().string_to_term, text)
        term = cls._from_lib(raw)
        _check_ops(term, ops)
        return term

    @classmethod
    def variable(cls, name: str) -> Term:
        if not isinstance(name, str):
            raise TypeError("variable name must be a string")
        if not lib_call(_lib_terms().is_valid_var_string, name):
            raise ValueError(f"{name!r} is not a valid UACalc variable name")
        raw = lib_call(_lib_terms().VariableImp, name)
        return cls._from_lib(raw)

    @classmethod
    def _compound(cls, name: str, arity: int, children: Sequence[Term]) -> Term:
        symbol = lib_call(_lib_alg().OperationSymbol, name, arity)
        if arity == 0:
            raw = lib_call(_lib_terms().NonVariableTerm.make_constant_term, symbol)
        else:
            raw = lib_call(
                _lib_terms().NonVariableTerm,
                symbol,
                [child._raw for child in children],
            )
        return cls._from_lib(raw)

    def to_uacalc_lib(self) -> Any:
        """Return the underlying :mod:`uacalc_lib` term object."""
        return self._raw

    @property
    def is_variable(self) -> bool:
        return bool(self._raw.isa_variable())

    @property
    def name(self) -> str | None:
        if not self.is_variable:
            return None
        return str(self._raw.get_name())

    @property
    def symbol(self) -> str | None:
        if self.is_variable:
            return None
        leading = self._raw.leading_operation_symbol()
        return None if leading is None else str(leading.name())

    @property
    def arity(self) -> int | None:
        if self.is_variable:
            return None
        leading = self._raw.leading_operation_symbol()
        return None if leading is None else int(leading.arity())

    @property
    def children(self) -> tuple[Term, ...]:
        raw_children = self._raw.get_children()
        if not raw_children:
            return ()
        return tuple(Term._from_lib(child) for child in raw_children)

    def variables(self) -> tuple[Term, ...]:
        """Variables in the order they first appear in this term."""
        return tuple(Term.variable(name) for name in self._raw.get_variable_list())

    def depth(self) -> int:
        return int(self._raw.depth())

    def length(self) -> int:
        return int(self._raw.length())

    def to_string(self) -> str:
        return str(self._raw)

    def eval(
        self,
        alg: Any,
        assignment: Mapping[Any, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        """Evaluate this term in ``alg``, returning a universe label."""
        env: dict[str, Any] = {}
        if assignment is not None:
            for key, value in assignment.items():
                env[_var_name(key)] = value
        env.update(kwargs)
        universe = _algebra_universe(alg)
        index = label_index_map(universe)
        int_env: dict[str, int] = {}
        for var in self.variables():
            name = var.name
            assert name is not None
            if name not in env:
                raise ValueError(f"missing assignment for variable {name!r}")
            int_env[name] = require_in_universe(
                env[name], index=index, what=f"assignment for {name!r}"
            )
        out_index = lib_call(self._raw.eval, _algebra_raw(alg), int_env)
        return universe[_eval_index(out_index, universe)]

    def interpret(
        self,
        alg: Any,
        variables: Sequence[Any] | None = None,
        *,
        use_all: bool | None = None,
    ) -> Any:
        """Interpret this term as an :class:`~uacalc.operation.Operation` on ``alg``.

        With no ``variables``, the operation uses the variables that occur in
        the term, in first-occurrence order (Java ``interpretation(alg)``).
        """
        from uacalc.operation import Operation

        if variables is None:
            names = [v.name for v in self.variables() if v.name is not None]
            resolved_use_all = False if use_all is None else use_all
        else:
            names = [_var_name(v) for v in variables]
            resolved_use_all = True if use_all is None else use_all
        lib_op = lib_call(
            self._raw.interpretation,
            _algebra_raw(alg),
            names,
            resolved_use_all,
        )
        universe = _algebra_universe(alg)
        index = label_index_map(universe)
        return Operation._from_lib(self.to_string(), universe, index, lib_op)

    def substitute(
        self,
        mapping: Mapping[Any, Any] | None = None,
        **kwargs: Any,
    ) -> Term:
        """Replace variables by terms. Unmentioned variables stay unchanged."""
        subst: dict[str, Any] = {}
        if mapping is not None:
            for key, value in mapping.items():
                subst[_var_name(key)] = _as_term(value).to_uacalc_lib()
        for key, value in kwargs.items():
            subst[key] = _as_term(value).to_uacalc_lib()
        raw = lib_call(self._raw.substitute, subst)
        return Term._from_lib(raw)

    def __str__(self) -> str:
        return self.to_string()

    def __repr__(self) -> str:
        return f"Term({self.to_string()!r})"

    def _identity(self) -> tuple[Any, ...]:
        if self.is_variable:
            return ("var", self.name)
        return ("op", self.symbol, self.arity, tuple(child._identity() for child in self.children))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Term):
            return self._identity() == other._identity()
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self._identity())


def _eval_index(out_index: Any, universe: Sequence[Any]) -> int:
    idx = int(out_index)
    if idx < 0 or idx >= len(universe):
        raise ValueError(f"term evaluation produced out-of-range index {idx}")
    return idx


class Eq:
    """An equation between two terms."""

    __slots__ = ("_raw",)

    def __init__(
        self,
        lhs: str | Term,
        rhs: str | Term,
        *,
        variables: Sequence[Any] | None = None,
    ) -> None:
        left = _as_term(lhs)
        right = _as_term(rhs)
        names = None if variables is None else [_var_name(v) for v in variables]
        self._raw = lib_call(_lib_eq().Equation, left._raw, right._raw, names)

    @classmethod
    def _from_lib(cls, raw: Any) -> Eq:
        eq = cls.__new__(cls)
        eq._raw = raw
        return eq

    @classmethod
    def parse(cls, text: str) -> Eq:
        if not isinstance(text, str):
            raise TypeError("equation text must be a string")
        left, right = _split_equation(text)
        return cls(left, right)

    def to_uacalc_lib(self) -> Any:
        return self._raw

    @property
    def lhs(self) -> Term:
        return Term._from_lib(self._raw.left_side_term())

    @property
    def rhs(self) -> Term:
        return Term._from_lib(self._raw.right_side_term())

    def variables(self) -> tuple[Term, ...]:
        return tuple(Term.variable(name) for name in self._raw.get_variable_list())

    def to_string(self) -> str:
        return str(self._raw)

    def find_counterexample(self, alg: Any) -> dict[str, Any] | None:
        """Return a variable assignment of universe labels where the equation fails.

        Returns ``None`` when the equation holds in ``alg``.
        """
        raw_map = lib_call(self._raw.find_failure_map, _algebra_raw(alg))
        if raw_map is None:
            return None
        universe = _algebra_universe(alg)
        return {name: universe[int(idx)] for name, idx in raw_map.items()}

    def holds_in(self, alg: Any) -> bool:
        return self.find_counterexample(alg) is None

    def check(self, alg: Any) -> bool:
        return self.holds_in(alg)

    def __str__(self) -> str:
        return self.to_string()

    def __repr__(self) -> str:
        return f"Eq({self.to_string()!r})"

    def _identity(self) -> tuple[Any, ...]:
        return (self.lhs, self.rhs, tuple(self.variables()))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Eq):
            return self._identity() == other._identity()
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self._identity())


Equation = Eq


def _lib_eq():
    return get_lib().eq


def parse_term(text: str, *, ops: Mapping[str, Any] | None = None) -> Term:
    """Parse a UACalc prefix-notation term string."""
    return Term.parse(text, ops=ops)


def parse_eq(text: str) -> Eq:
    """Parse a UACalc equation string such as ``f(x,y) = f(y,x)``."""
    return Eq.parse(text)


def op(name: str, arity: int) -> SymbolicOperation:
    """Return a symbolic operation builder of the given name and arity."""
    return SymbolicOperation(name, arity)


def vars(*names: str) -> Term | tuple[Term, ...]:
    """Return variable terms.

    ``vars("x y z")``, ``vars("x, y, z")``, and ``vars("x", "y", "z")`` are
    accepted. A single name returns one :class:`Term`; otherwise a tuple.
    """
    if not names:
        raise ValueError("vars() requires at least one variable name")
    resolved: list[str] = []
    if len(names) == 1:
        token = names[0]
        if not isinstance(token, str):
            raise TypeError("variable names must be strings")
        pieces = [p for p in token.replace(",", " ").split() if p]
        if not pieces:
            raise ValueError("vars() requires at least one variable name")
        resolved.extend(pieces)
    else:
        for name in names:
            if not isinstance(name, str):
                raise TypeError("variable names must be strings")
            stripped = name.strip()
            if not stripped:
                raise ValueError("variable names must be non-empty")
            resolved.append(stripped)
    terms = tuple(Term.variable(name) for name in resolved)
    if len(terms) == 1:
        return terms[0]
    return terms


def term_ops(alg: Any) -> dict[str, SymbolicOperation]:
    """Symbolic term-operation builders for each operation of ``alg``."""
    operations = getattr(alg, "operations", None)
    if not isinstance(operations, Mapping):
        raise TypeError("expected a uacalc.Algebra")
    return {name: op(name, operation.arity) for name, operation in operations.items()}
