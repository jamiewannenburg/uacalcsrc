"""User-facing operation wrappers for :mod:`uacalc`."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from uacalc._universe import label_index_map, require_in_universe, validate_universe

_OPERATIONS: Any = None
_INT_OPERATION: Any = None


def _lib_alg():
    from uacalc._bridge import get_lib

    alg = get_lib().alg
    global _OPERATIONS, _INT_OPERATION
    if _OPERATIONS is None:
        _OPERATIONS = alg.Operations
        _INT_OPERATION = alg.IntOperation
    return _OPERATIONS, _INT_OPERATION


def _iter_index_tuples(size: int, arity: int) -> list[tuple[int, ...]]:
    if arity == 0:
        return [()]
    out: list[tuple[int, ...]] = []

    def rec(prefix: list[int], depth: int) -> None:
        if depth == arity:
            out.append(tuple(prefix))
            return
        for i in range(size):
            prefix.append(i)
            rec(prefix, depth + 1)
            prefix.pop()

    rec([], 0)
    return out


def _infer_callable_arity(func: Callable[..., Any]) -> int | None:
    try:
        sig = inspect.signature(func)
    except (TypeError, ValueError):
        return None
    if any(
        p.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
        for p in sig.parameters.values()
    ):
        return None
    return len(sig.parameters)


def _sequence_depth(table: Any) -> int | None:
    if not isinstance(table, Sequence) or isinstance(table, (str, bytes)):
        return 0
    if len(table) == 0:
        return 1
    child_depths = {_sequence_depth(row) for row in table}
    if None in child_depths or len(child_depths) != 1:
        return None
    d = next(iter(child_depths))
    return 1 + (d or 0)


def _nested_shape(table: Sequence[Any]) -> tuple[int, ...] | None:
    if not isinstance(table, Sequence) or isinstance(table, (str, bytes)):
        return ()
    if len(table) == 0:
        return (0,)
    first = table[0]
    if not isinstance(first, Sequence) or isinstance(first, (str, bytes)):
        return (len(table),)
    inner = _nested_shape(first)
    if inner is None:
        return None
    for row in table:
        if not isinstance(row, Sequence) or isinstance(row, (str, bytes)):
            return None
        row_shape = _nested_shape(row)
        if row_shape != inner:
            return None
    return (len(table),) + inner


def _flatten_nested_table(table: Any, *, size: int, arity: int) -> list[int]:
    expected_shape = (size,) * arity
    if arity == 0:
        if isinstance(table, Sequence) and not isinstance(table, (str, bytes)):
            raise ValueError("nullary operation table must be a scalar constant, not a sequence")
        return [table]  # type: ignore[list-item]

    if arity == 1:
        if len(table) != size:
            raise ValueError(
                f"unary operation table must be a flat sequence of length {size}, got {len(table)}"
            )
        return list(table)

    flat_len = size**arity
    if (
        isinstance(table, Sequence)
        and not isinstance(table, (str, bytes))
        and len(table) == flat_len
        and all(not isinstance(row, Sequence) or isinstance(row, (str, bytes)) for row in table)
    ):
        return list(table)

    shape = _nested_shape(table)
    if shape is None:
        raise ValueError("operation table has an irregular nested shape")

    if shape != expected_shape:
        raise ValueError(
            f"operation table shape {shape} does not match universe size {size} and arity {arity}"
        )

    flat: list[int] = []

    def rec(node: Any, depth: int) -> None:
        if depth == arity:
            flat.append(node)  # type: ignore[arg-type]
            return
        for child in node:
            rec(child, depth + 1)

    for row in table:
        rec(row, 1)
    return flat


def _infer_table_arity(table: Any, size: int, *, arity: int | None) -> int:
    if arity is not None:
        if isinstance(table, Sequence) and not isinstance(table, (str, bytes)):
            if arity == 0:
                raise ValueError("nullary operation table must be a scalar constant, not a sequence")
            flat_len = size**arity
            if arity == 1 and len(table) == size:
                return 1
            if len(table) == flat_len and all(
                not isinstance(row, Sequence) or isinstance(row, (str, bytes))
                for row in table
            ):
                return arity
        return arity
    if not isinstance(table, Sequence) or isinstance(table, (str, bytes)):
        if isinstance(table, (str, bytes)):
            return 0
        return 0
    if len(table) == size:
        rows_look_binary = all(
            isinstance(row, Sequence)
            and not isinstance(row, (str, bytes))
            and len(row) == size
            for row in table
        )
        if not rows_look_binary:
            return 1
    depth = _sequence_depth(table)
    if depth is None or depth < 1:
        raise ValueError("cannot infer arity from operation table; pass arity= explicitly")
    inferred = depth
    shape = _nested_shape(table)
    if shape is not None and len(shape) != inferred:
        raise ValueError("cannot infer arity from operation table; pass arity= explicitly")
    return inferred


def _normalize_dict_key(key: Any, arity: int) -> tuple[Any, ...]:
    if arity == 0:
        raise ValueError("nullary operation cannot use a dict mapping")
    if arity == 1:
        if isinstance(key, tuple):
            if len(key) != 1:
                raise ValueError("unary dict keys must be universe labels or 1-tuples of labels")
            return key
        return (key,)
    if not isinstance(key, tuple):
        raise ValueError(f"arity {arity} dict keys must be tuples of universe labels")
    if len(key) != arity:
        raise ValueError(f"dict key {key!r} has length {len(key)}, expected arity {arity}")
    return key


class Operation:
    """A named finitary operation on a fixed universe."""

    __slots__ = ("_name", "_universe", "_index", "_arity", "_lib_op")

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

    @staticmethod
    def from_func(
        name: str,
        universe: Sequence[Any],
        func: Callable[..., Any],
        *,
        arity: int | None = None,
        index: dict[Any, int] | None = None,
    ) -> Operation:
        u = validate_universe(universe)
        if index is None:
            index = label_index_map(u)
        elif tuple(index.keys()) != u:
            raise ValueError("index does not match universe")
        n = len(u)
        resolved_arity = arity if arity is not None else _infer_callable_arity(func)
        if resolved_arity is None:
            raise ValueError(
                f"cannot infer arity for operation {name!r}; pass arity= explicitly"
            )

        table: list[int] = []
        for idx_tuple in _iter_index_tuples(n, resolved_arity):
            labels = tuple(u[i] for i in idx_tuple)
            try:
                result = func(*labels) if resolved_arity else func()
            except TypeError as exc:
                raise ValueError(
                    f"callable for operation {name!r} failed with universe labels {labels!r}"
                ) from exc
            table.append(require_in_universe(result, index=index, what="operation result"))

        return Operation._from_int_table(name, u, index, resolved_arity, table)

    @staticmethod
    def from_table(
        name: str,
        universe: Sequence[Any],
        table: Any,
        *,
        arity: int | None = None,
        index: dict[Any, int] | None = None,
    ) -> Operation:
        u = validate_universe(universe)
        if index is None:
            index = label_index_map(u)
        elif tuple(index.keys()) != u:
            raise ValueError("index does not match universe")
        n = len(u)
        resolved = _infer_table_arity(table, n, arity=arity)
        values = _flatten_nested_table(table, size=n, arity=resolved)
        int_table: list[int] = []
        for v in values:
            int_table.append(require_in_universe(v, index=index, what="operation table entry"))
        return Operation._from_int_table(name, u, index, resolved, int_table)

    @staticmethod
    def from_dict(
        name: str,
        universe: Sequence[Any],
        mapping: Mapping[Any, Any],
        *,
        arity: int | None = None,
        index: dict[Any, int] | None = None,
    ) -> Operation:
        u = validate_universe(universe)
        if index is None:
            index = label_index_map(u)
        elif tuple(index.keys()) != u:
            raise ValueError("index does not match universe")
        n = len(u)
        if not mapping:
            raise ValueError(f"operation {name!r} dict mapping is empty")
        if arity is None:
            sample = next(iter(mapping))
            if isinstance(sample, tuple):
                arity = len(sample)
            else:
                arity = 1

        norm: dict[tuple[Any, ...], Any] = {}
        for key, value in mapping.items():
            k = _normalize_dict_key(key, arity)
            norm[k] = value

        expected = n**arity
        if len(norm) != expected:
            raise ValueError(
                f"operation {name!r} dict must have {expected} entries "
                f"for arity {arity} on |A|={n}, got {len(norm)}"
            )

        table: list[int] = []
        for idx_tuple in _iter_index_tuples(n, arity):
            labels = tuple(u[i] for i in idx_tuple)
            if labels not in norm:
                raise ValueError(f"operation {name!r} dict missing entry for {labels!r}")
            table.append(
                require_in_universe(norm[labels], index=index, what="operation dict value")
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
        ops, _ = _lib_alg()
        n = len(universe)
        expected_len = n**arity if arity else 1
        if len(table) != expected_len:
            raise ValueError(
                f"internal table length {len(table)} != {expected_len} for arity {arity}"
            )
        lib_op = ops.make_int_operation(name, arity, n, table)
        return cls(name, universe, index, arity, lib_op)

    @classmethod
    def _from_lib(
        cls,
        name: str,
        universe: tuple[Any, ...],
        index: dict[Any, int],
        lib_op: Any,
    ) -> Operation:
        return cls(name, universe, index, lib_op.arity(), lib_op)