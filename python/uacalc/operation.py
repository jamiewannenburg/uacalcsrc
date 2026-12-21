"""User-facing operation wrappers for :mod:`uacalc`."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from uacalc._horner import (
    build_horner_int_table,
    horner_argument_indices,
    user_row_major_to_horner_int_table,
    validate_arity,
)
from uacalc._universe import (
    label_in_index,
    label_index_map,
    require_in_universe,
    universe_key,
    universes_equal,
    validate_universe,
)

__all__ = ["Operation"]

_OPERATIONS: Any = None
_MISSING: Any = object()


def _lib_operations():
    global _OPERATIONS
    if _OPERATIONS is None:
        from uacalc._bridge import get_lib

        _OPERATIONS = get_lib().alg.Operations
    return _OPERATIONS


def _is_text_sequence(obj: Any) -> bool:
    return isinstance(obj, (str, bytes))


def _is_sequence(obj: Any) -> bool:
    return isinstance(obj, Sequence) and not _is_text_sequence(obj)


def _is_universe_label(node: Any, index: dict[Any, int]) -> bool:
    if _is_text_sequence(node):
        return label_in_index(node, index)
    try:
        hash(node)
    except TypeError:
        return False
    return label_in_index(node, index)


def _factory_inputs(
    universe: Any,
    spec: Any,
    size: int | None,
    index: dict[Any, int] | None,
) -> tuple[tuple[Any, ...], dict[Any, int], Any]:
    if size is not None:
        if universe is not _MISSING:
            raise TypeError("provide either universe or size, not both")
        if isinstance(size, bool) or not isinstance(size, int):
            raise TypeError("size must be an int")
        if size <= 0:
            raise ValueError("size must be positive")
        universe = range(size)
    if universe is _MISSING:
        raise TypeError("provide universe or size")
    if spec is _MISSING:
        raise TypeError("missing operation specification")
    u = validate_universe(universe)
    expected = label_index_map(u)
    if index is None:
        return u, expected, spec
    if index != expected:
        raise ValueError("index does not match universe")
    return u, index, spec


def _infer_callable_arity(func: Callable[..., Any]) -> int | None:
    try:
        sig = inspect.signature(func)
    except (TypeError, ValueError):
        return None
    count = 0
    for p in sig.parameters.values():
        if p.kind in (
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
            inspect.Parameter.KEYWORD_ONLY,
        ):
            return None
        if p.kind in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        ):
            if p.default is inspect.Parameter.empty:
                count += 1
    return count


def _nested_shape(table: Sequence[Any], *, index: dict[Any, int]) -> tuple[int, ...] | None:
    if _is_universe_label(table, index):
        return ()
    if not _is_sequence(table):
        return ()
    if len(table) == 0:
        return (0,)
    first = table[0]
    if not _is_sequence(first) or _is_universe_label(first, index):
        return (len(table),)
    inner = _nested_shape(first, index=index)
    if inner is None:
        return None
    for row in table:
        if not _is_sequence(row):
            return None
        row_shape = _nested_shape(row, index=index)
        if row_shape != inner:
            return None
    return (len(table),) + inner


def _flatten_user_row_major(
    table: Any,
    *,
    size: int,
    arity: int,
    index: dict[Any, int],
) -> list[Any]:
    validate_arity(arity)
    if arity == 0:
        if _is_sequence(table) and not _is_universe_label(table, index):
            raise ValueError("nullary operation table must be a scalar constant, not a sequence")
        return [table]

    if arity == 1:
        if not _is_sequence(table):
            raise ValueError(f"unary operation table must be a sequence of length {size}")
        if len(table) != size:
            raise ValueError(
                f"unary operation table must be a flat sequence of length {size}, got {len(table)}"
            )
        for entry in table:
            if not _is_universe_label(entry, index):
                raise ValueError(
                    "operation table entry is not a universe label "
                    f"or has unexpected nested shape near {entry!r}"
                )
        return list(table)

    flat_len = size**arity
    if _is_sequence(table) and len(table) == flat_len:
        if all(_is_universe_label(entry, index) for entry in table):
            return list(table)

    shape = _nested_shape(table, index=index)
    if shape is None:
        raise ValueError("operation table has an irregular nested shape")
    expected_shape = (size,) * arity
    if shape != expected_shape:
        raise ValueError(
            f"operation table shape {shape} does not match universe size {size} and arity {arity}"
        )

    out: list[Any] = []

    def rec(node: Any, depth: int) -> None:
        if depth == arity:
            if not _is_universe_label(node, index):
                raise ValueError(
                    f"operation table leaf {node!r} is not a universe label"
                )
            out.append(node)
            return
        if _is_universe_label(node, index):
            raise ValueError(
                f"unexpected universe label {node!r} where a nested row was expected"
            )
        if not _is_sequence(node):
            raise ValueError("operation table has an irregular nested shape")
        for child in node:
            rec(child, depth + 1)

    for row in table:
        rec(row, 1)
    return out


def _infer_table_arity(table: Any, size: int, *, arity: int | None, index: dict[Any, int]) -> int:
    if arity is not None:
        validate_arity(arity)
        return arity
    if _is_universe_label(table, index):
        return 0
    if not _is_sequence(table):
        return 0
    if len(table) == size:
        if all(_is_universe_label(row, index) for row in table):
            return 1
        rows_look_binary = all(
            _is_sequence(row)
            and not _is_universe_label(row, index)
            and len(row) == size
            for row in table
        )
        if not rows_look_binary:
            return 1
    shape = _nested_shape(table, index=index)
    if shape is None:
        raise ValueError("cannot infer arity from operation table; pass arity= explicitly")
    if len(shape) < 1:
        raise ValueError("cannot infer arity from operation table; pass arity= explicitly")
    return len(shape)


def _infer_dict_arity(mapping: Mapping[Any, Any], *, index: dict[Any, int]) -> int:
    if () in mapping:
        return 0
    sample = next(iter(mapping))
    if _is_universe_label(sample, index):
        return 1
    if isinstance(sample, tuple):
        if len(sample) == 0:
            return 0
        if all(_is_universe_label(part, index) for part in sample):
            lengths = {
                len(k) if isinstance(k, tuple) else 1 for k in mapping
            }
            if len(lengths) != 1:
                raise ValueError("dict keys have inconsistent tuple lengths; pass arity=")
            return next(iter(lengths))
    raise ValueError("cannot infer arity from dict keys; pass arity= explicitly")


def _normalize_dict_key(
    key: Any,
    arity: int,
    *,
    index: dict[Any, int],
) -> tuple[Any, ...]:
    validate_arity(arity)
    if arity == 0:
        if key == () or key is None:
            return ()
        raise ValueError("nullary dict must use () as its sole key")
    if _is_universe_label(key, index):
        if arity != 1:
            raise ValueError(f"dict key {key!r} is a universe label, expected arity {arity}")
        return (key,)
    if arity == 1 and isinstance(key, tuple) and len(key) == 1:
        if not _is_universe_label(key[0], index):
            raise ValueError(f"dict key {key!r} is not in the universe")
        return key
    if not isinstance(key, tuple):
        raise ValueError(f"arity {arity} dict keys must be tuples of universe labels")
    if len(key) != arity:
        raise ValueError(f"dict key {key!r} has length {len(key)}, expected arity {arity}")
    # Membership is type-strict: `(0, 0)` is not `(False, False)`.
    for part in key:
        if not _is_universe_label(part, index):
            raise ValueError(f"dict key {key!r} is not in the universe")
    return key


def _labels_to_horner_int_table(
    label_values_user_order: Sequence[Any],
    *,
    size: int,
    arity: int,
    index: dict[Any, int],
) -> list[int]:
    int_user = [
        require_in_universe(v, index=index, what="operation table entry")
        for v in label_values_user_order
    ]
    return user_row_major_to_horner_int_table(int_user, size=size, arity=arity)


class Operation:
    """A named finitary operation on a fixed universe.

    Equality is identity-based (the Python default).
    """

    __slots__ = ("_name", "_universe", "_index", "_arity", "_lib_op")

    @classmethod
    def _construct(
        cls,
        name: str,
        universe: tuple[Any, ...],
        index: dict[Any, int],
        arity: int,
        lib_op: Any,
    ) -> Operation:
        return cls(name, universe, index, arity, lib_op)

    def __init__(
        self,
        name: str,
        universe: tuple[Any, ...],
        index: dict[Any, int],
        arity: int,
        lib_op: Any,
    ) -> None:
        self._name = name
        self._universe = universe
        self._index = index
        self._arity = arity
        self._lib_op = lib_op

    @property
    def name(self) -> str:
        return self._name

    @property
    def arity(self) -> int:
        return self._arity

    @property
    def universe(self) -> tuple[Any, ...]:
        return self._universe

    @property
    def set_size(self) -> int:
        return len(self._universe)

    def to_uacalc_lib(self) -> Any:
        return self._lib_op

    def __call__(self, *args: Any) -> Any:
        if len(args) != self._arity:
            raise TypeError(
                f"operation {self._name!r} expects {self._arity} arguments, got {len(args)}"
            )
        indices = [
            require_in_universe(arg, index=self._index, what="argument")
            for arg in args
        ]
        out_index = self._lib_op.int_value_at(indices)
        return self._universe[out_index]

    def __repr__(self) -> str:
        return f"Operation({self._name!r}, arity={self._arity}, |A|={len(self._universe)})"

    @classmethod
    def _from_spec(
        cls,
        name: str,
        universe: tuple[Any, ...],
        spec: Any,
        *,
        index: dict[Any, int],
    ) -> Operation:
        if isinstance(spec, Operation):
            if not universes_equal(spec.universe, universe):
                raise ValueError(
                    f"operation {name!r} universe does not match algebra universe"
                )
            if spec.name != name:
                raise ValueError(
                    f"operation name {spec.name!r} does not match dict key {name!r}"
                )
            return spec
        if callable(spec):
            return cls.from_func(name, universe, spec, _index=index)
        if isinstance(spec, Mapping):
            return cls.from_dict(name, universe, spec, _index=index)
        return cls.from_table(name, universe, spec, _index=index)

    @staticmethod
    def from_func(
        name: str,
        universe: Sequence[Any] = _MISSING,
        func: Callable[..., Any] = _MISSING,
        *,
        size: int | None = None,
        arity: int | None = None,
        _index: dict[Any, int] | None = None,
    ) -> Operation:
        """Build an operation from a callable on universe labels."""
        u, index, func = _factory_inputs(universe, func, size, _index)
        n = len(u)
        resolved_arity = arity if arity is not None else _infer_callable_arity(func)
        if resolved_arity is None:
            raise ValueError(
                f"cannot infer arity for operation {name!r}; pass arity= explicitly"
            )
        validate_arity(resolved_arity)

        def fill(idx_tuple: tuple[int, ...]) -> int:
            labels = tuple(u[i] for i in idx_tuple)
            try:
                result = func(*labels) if resolved_arity else func()
            except TypeError as exc:
                msg = str(exc).lower()
                if "positional" in msg or "argument" in msg or "required" in msg:
                    raise ValueError(
                        f"callable for operation {name!r} failed with universe labels "
                        f"{labels!r}: {exc}"
                    ) from exc
                raise
            return require_in_universe(result, index=index, what="operation result")

        table = build_horner_int_table(n, resolved_arity, fill)
        return Operation._from_int_table(name, u, index, resolved_arity, table)

    @staticmethod
    def from_table(
        name: str,
        universe: Sequence[Any] = _MISSING,
        table: Any = _MISSING,
        *,
        size: int | None = None,
        arity: int | None = None,
        _index: dict[Any, int] | None = None,
    ) -> Operation:
        """Build an operation from a UACalc-style table of universe labels."""
        u, index, table = _factory_inputs(universe, table, size, _index)
        n = len(u)
        resolved = _infer_table_arity(table, n, arity=arity, index=index)
        values = _flatten_user_row_major(table, size=n, arity=resolved, index=index)
        int_table = _labels_to_horner_int_table(
            values, size=n, arity=resolved, index=index
        )
        return Operation._from_int_table(name, u, index, resolved, int_table)

    @staticmethod
    def from_dict(
        name: str,
        universe: Sequence[Any] = _MISSING,
        mapping: Mapping[Any, Any] = _MISSING,
        *,
        size: int | None = None,
        arity: int | None = None,
        _index: dict[Any, int] | None = None,
    ) -> Operation:
        """Build an operation from a mapping of argument-label tuples to labels."""
        u, index, mapping = _factory_inputs(universe, mapping, size, _index)
        n = len(u)
        if not mapping:
            raise ValueError(f"operation {name!r} dict mapping is empty")
        if arity is None:
            arity = _infer_dict_arity(mapping, index=index)
        validate_arity(arity)

        # universe_key keeps bool and int argument tuples distinct.
        # Raw tuples compare equal: `(False, False) == (0, 0)`.
        norm: dict[Any, Any] = {}
        for key, value in mapping.items():
            k = _normalize_dict_key(key, arity, index=index)
            strict = universe_key(k)
            if strict in norm:
                raise ValueError(f"duplicate dict key {k!r}")
            norm[strict] = value

        expected = n**arity
        if len(norm) != expected:
            raise ValueError(
                f"operation {name!r} dict must have {expected} entries "
                f"for arity {arity} on |A|={n}, got {len(norm)}"
            )

        table: list[int] = []
        for idx_tuple in horner_argument_indices(n, arity):
            lookup: tuple[Any, ...] = () if arity == 0 else tuple(u[i] for i in idx_tuple)
            strict = universe_key(lookup)
            if strict not in norm:
                raise ValueError(f"operation {name!r} dict missing entry for {lookup!r}")
            table.append(
                require_in_universe(norm[strict], index=index, what="operation dict value")
            )
        return Operation._from_int_table(name, u, index, arity, table)

    @classmethod
    def _from_int_table(
        cls,
        name: str,
        universe: tuple[Any, ...],
        index: dict[Any, int],
        arity: int,
        table: list[int],
    ) -> Operation:
        ops = _lib_operations()
        n = len(universe)
        expected_len = n**arity if arity else 1
        if len(table) != expected_len:
            raise ValueError(
                f"internal table length {len(table)} != {expected_len} for arity {arity}"
            )
        lib_op = ops.make_int_operation(name, arity, n, table)
        return cls._construct(name, universe, index, arity, lib_op)

    @classmethod
    def _from_lib(
        cls,
        name: str,
        universe: tuple[Any, ...],
        index: dict[Any, int],
        lib_op: Any,
    ) -> Operation:
        return cls._construct(name, universe, index, lib_op.arity(), lib_op)