"""User-facing algebra wrapper for :mod:`uacalc`."""

from __future__ import annotations

import warnings
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from uacalc._bridge import lib_call
from uacalc._universe import label_index_map, universes_equal, validate_universe
from uacalc.operation import Operation

__all__ = ["Algebra", "load", "save"]

_BASIC_ALGEBRA: Any = None


def _basic_algebra_type():
    global _BASIC_ALGEBRA
    if _BASIC_ALGEBRA is None:
        from uacalc._bridge import get_lib

        _BASIC_ALGEBRA = get_lib().alg.BasicAlgebra
    return _BASIC_ALGEBRA


def _is_default_int_universe(universe: tuple[Any, ...]) -> bool:
    return all(type(x) is int and x == i for i, x in enumerate(universe))


class Algebra:
    """A finitary algebra on a fixed universe."""

    __slots__ = ("_name", "_universe", "_operations", "_raw", "_con_view", "_sub_view")

    @classmethod
    def _assemble(
        cls,
        universe: tuple[Any, ...],
        op_map: dict[str, Operation],
        *,
        name: str | None,
        raw: Any | None = None,
    ) -> Algebra:
        alg = cls.__new__(cls)
        alg._universe = universe
        alg._name = name
        alg._operations = op_map
        alg._con_view = None
        alg._sub_view = None
        if raw is None:
            BasicAlgebra = _basic_algebra_type()
            lib_ops = [op.to_uacalc_lib() for op in op_map.values()]
            alg_name = name if name is not None else ""
            alg._raw = BasicAlgebra(alg_name, list(universe), lib_ops)
        else:
            alg._raw = raw
        return alg

    def __init__(
        self,
        universe: Sequence[Any],
        ops: Mapping[str, Any] | Sequence[Operation],
        *,
        name: str | None = None,
    ) -> None:
        u = validate_universe(universe)
        shared_index = label_index_map(u)

        op_map: dict[str, Operation] = {}
        name_slots: set[str] = set()
        if isinstance(ops, Mapping):
            for op_name, spec in ops.items():
                str_name = str(op_name)
                if str_name in name_slots:
                    raise ValueError(f"duplicate operation name {str_name!r}")
                name_slots.add(str_name)
                op_map[str_name] = Operation._from_spec(
                    str_name, u, spec, index=shared_index
                )
        else:
            for item in ops:
                if not isinstance(item, Operation):
                    raise TypeError("ops sequence entries must be Operation instances")
                if not universes_equal(item.universe, u):
                    raise ValueError(
                        f"operation {item.name!r} universe does not match algebra universe"
                    )
                if item.name in op_map:
                    raise ValueError(f"duplicate operation name {item.name!r}")
                op_map[item.name] = item

        assembled = Algebra._assemble(u, op_map, name=name)
        self._universe = assembled._universe
        self._name = assembled._name
        self._operations = assembled._operations
        self._raw = assembled._raw
        self._con_view = None
        self._sub_view = None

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

    def con(self) -> Any:
        """Return the congruence lattice view of this algebra."""
        if self._con_view is None:
            from uacalc.lat import ConLattice

            self._con_view = ConLattice(self)
        return self._con_view

    def sub(self) -> Any:
        """Return the subalgebra lattice view of this algebra."""
        if self._sub_view is None:
            from uacalc.lat import SubLattice

            self._sub_view = SubLattice(self)
        return self._sub_view

    def lat(self) -> Algebra:
        """Return this algebra as a lattice with ``join`` and ``meet``."""
        from uacalc.lat import as_lattice

        return as_lattice(self)

    @classmethod
    def from_uacalc_lib(cls, raw: Any, *, universe: Sequence[Any] | None = None) -> Algebra:
        raw_u = tuple(raw.get_universe())
        if universe is None:
            u = raw_u
        else:
            u = validate_universe(universe)
            if not universes_equal(u, raw_u):
                raise ValueError(
                    "universe must match the lib algebra universe (same labels, order, and types)"
                )
        index = label_index_map(u)
        op_map: dict[str, Operation] = {}
        for lib_op in raw.operations():
            sym = lib_op.symbol()
            op_name = sym.name()
            if op_name in op_map:
                raise ValueError(f"duplicate operation name {op_name!r} from lib algebra")
            op_map[op_name] = Operation._from_lib(op_name, u, index, lib_op)

        raw_name = raw.name()
        return cls._assemble(
            u,
            op_map,
            name=raw_name if raw_name else None,
            raw=raw,
        )

    @classmethod
    def load(cls, path: str | Path) -> Algebra:
        from uacalc._bridge import get_lib

        read = get_lib().io.read_algebra_file
        raw = lib_call(read, str(path))
        return cls.from_uacalc_lib(raw)

    def save(self, path: str | Path) -> None:
        from uacalc._bridge import get_lib

        if not _is_default_int_universe(self._universe):
            warnings.warn(
                "Saving algebras whose universe is not 0,..,n-1 may not round-trip "
                "through .ua files on all UACalc readers; universe labels are written "
                "when supported, but prefer integer default universes for portable files.",
                UserWarning,
                stacklevel=2,
            )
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