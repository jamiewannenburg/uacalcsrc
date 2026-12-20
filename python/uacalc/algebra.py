"""User-facing algebra wrapper for :mod:`uacalc`."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from uacalc._bridge import lib_call
from uacalc._universe import label_index_map, validate_universe
from uacalc.operation import Operation

_BASIC_ALGEBRA: Any = None


def _basic_algebra_type():
    global _BASIC_ALGEBRA
    if _BASIC_ALGEBRA is None:
        from uacalc._bridge import get_lib

        _BASIC_ALGEBRA = get_lib().alg.BasicAlgebra
    return _BASIC_ALGEBRA


def _coerce_operation(
    name: str,
    spec: Any,
    universe: tuple[Any, ...],
    *,
    index: dict[Any, int] | None = None,
) -> Operation:
    if isinstance(spec, Operation):
        if spec.universe != universe:
            raise ValueError(
                f"operation {name!r} universe does not match algebra universe"
            )
        if spec.name != name:
            raise ValueError(
                f"operation name {spec.name!r} does not match dict key {name!r}"
            )
        return spec
    if callable(spec):
        return Operation.from_func(name, universe, spec, index=index)
    if isinstance(spec, Mapping):
        return Operation.from_dict(name, universe, spec, index=index)
    return Operation.from_table(name, universe, spec, index=index)


class Algebra:
    """A finitary algebra on a fixed universe."""

    __slots__ = ("_name", "_universe", "_operations", "_raw")

    def __init__(
        self,
        universe: Sequence[Any],
        ops: Mapping[str, Any] | Sequence[Operation],
        *,
        name: str | None = None,
    ) -> None:
        self._universe = validate_universe(universe)
        self._name = name
        shared_index = label_index_map(self._universe)

        op_map: dict[str, Operation] = {}
        if isinstance(ops, Mapping):
            for op_name, spec in ops.items():
                op_map[str(op_name)] = _coerce_operation(
                    str(op_name), spec, self._universe, index=shared_index
                )
        else:
            for item in ops:
                if not isinstance(item, Operation):
                    raise TypeError("ops sequence entries must be Operation instances")
                if item.universe != self._universe:
                    raise ValueError(
                        f"operation {item.name!r} universe does not match algebra universe"
                    )
                if item.name in op_map:
                    raise ValueError(f"duplicate operation name {item.name!r}")
                op_map[item.name] = item

        self._operations = op_map
        BasicAlgebra = _basic_algebra_type()
        lib_ops = [op.to_uacalc_lib() for op in self._operations.values()]
        alg_name = name if name is not None else ""
        self._raw = BasicAlgebra(alg_name, list(self._universe), lib_ops)

    @property
    def name(self) -> str | None:
        if self._name is not None:
            return self._name
        raw_name = self._raw.name()
        return raw_name if raw_name else None

    @property
    def universe(self) -> tuple[Any, ...]:
        return self._universe

    def cardinality(self) -> int:
        return self._raw.cardinality()

    def __len__(self) -> int:
        return self.cardinality()

    @property
    def operations(self) -> dict[str, Operation]:
        return dict(self._operations)

    def op(self, name: str) -> Operation:
        try:
            return self._operations[name]
        except KeyError as exc:
            raise KeyError(f"no operation named {name!r}") from exc

    def eval(self, op_name: str, *args: Any) -> Any:
        return self.op(op_name)(*args)

    def small_algebra(self) -> Any:
        """Return the underlying :class:`uacalc_lib.alg.BasicAlgebra`."""
        return self._raw

    @classmethod
    def from_uacalc_lib(cls, raw: Any, *, universe: Sequence[Any] | None = None) -> Algebra:
        raw_u = tuple(raw.get_universe())
        if universe is None:
            u = raw_u
        else:
            u = validate_universe(universe)
            if u != raw_u:
                raise ValueError(
                    "universe must match the lib algebra universe (same labels and order)"
                )
        index = label_index_map(u)
        op_map: dict[str, Operation] = {}
        for lib_op in raw.operations():
            sym = lib_op.symbol()
            op_name = sym.name()
            if op_name in op_map:
                raise ValueError(f"duplicate operation name {op_name!r} from lib algebra")
            op_map[op_name] = Operation._from_lib(op_name, u, index, lib_op)

        alg = cls.__new__(cls)
        alg._universe = u
        raw_name = raw.name()
        alg._name = raw_name if raw_name else None
        alg._operations = op_map
        alg._raw = raw
        return alg

    @classmethod
    def load(cls, path: str | Path) -> Algebra:
        from uacalc._bridge import get_lib

        read = get_lib().io.read_algebra_file
        raw = lib_call(read, str(path))
        return cls.from_uacalc_lib(raw)

    def save(self, path: str | Path) -> None:
        from uacalc._bridge import get_lib

        write_xml = get_lib().io.AlgebraWriter.write_algebra_xml_to_file
        lib_call(write_xml, self._raw, str(path))

    def __repr__(self) -> str:
        n_ops = len(self._operations)
        label = self.name
        if label:
            return (
                f"Algebra({label!r}, |A|={len(self._universe)}, operations={n_ops})"
            )
        return f"Algebra(|A|={len(self._universe)}, operations={n_ops})"


def load(path: str | Path) -> Algebra:
    """Load an algebra from a ``.ua`` / XML algebra file."""
    return Algebra.load(path)


def save(algebra: Algebra, path: str | Path) -> None:
    """Write an algebra to a ``.ua`` / XML algebra file."""
    algebra.save(path)