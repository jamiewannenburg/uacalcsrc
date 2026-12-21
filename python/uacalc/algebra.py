"""User-facing algebra wrapper for :mod:`uacalc`.

Guarded computations accept keyword-only ``timeout``, ``memory_mb``, and
``max_size``. Omit a limit to inherit it, or pass ``None`` to clear it for one call.
"""

from __future__ import annotations

import warnings
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from uacalc._bridge import lib_call
from uacalc.limits import _UNSET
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


def _freeze_label(value: Any) -> Any:
    """Convert list-shaped lib labels to hashable tuples."""
    if isinstance(value, list):
        return tuple(_freeze_label(item) for item in value)
    return value


def _lib_factor_algebras(raw: Any) -> list[Any] | None:
    """Return product/power factor algebras when the lib object exposes them."""
    if hasattr(raw, "factors"):
        factors = raw.factors()
        if factors:
            return list(factors)
    if hasattr(raw, "get_root") and hasattr(raw, "get_power"):
        root = raw.get_root()
        power = int(raw.get_power())
        if power > 0:
            return [root] * power
    return None


def _lib_universe_labels(raw: Any) -> tuple[Any, ...]:
    """Universe labels from a ``uacalc_lib`` algebra object.

    Product and power elements are Horner index tuples; those indices are
    mapped through the factor universes so custom and nested labels survive.
    Quotient representatives are parent indices and are mapped through the
    super-algebra universe.
    """
    factors = _lib_factor_algebras(raw)
    if (
        factors is not None
        and hasattr(raw, "get_element_tuple")
        and hasattr(raw, "cardinality")
    ):
        factor_universes = [_lib_universe_labels(factor) for factor in factors]
        labels: list[Any] = []
        for k in range(int(raw.cardinality())):
            idxs = raw.get_element_tuple(k)
            labels.append(
                tuple(
                    factor_universes[i][int(idxs[i])]
                    for i in range(len(factor_universes))
                )
            )
        return tuple(labels)

    if hasattr(raw, "get_universe"):
        raw_u = raw.get_universe()
        if raw_u is not None:
            return tuple(_freeze_label(item) for item in raw_u)

    if (
        hasattr(raw, "representatives")
        and hasattr(raw, "super_algebra")
        and not hasattr(raw, "get_universe")
    ):
        super_labels = _lib_universe_labels(raw.super_algebra())
        return tuple(super_labels[int(rep)] for rep in raw.representatives())

    if hasattr(raw, "get_universe_list"):
        listed = raw.get_universe_list()
        if listed is not None:
            return tuple(_freeze_label(item) for item in listed)
    n = int(raw.cardinality())
    if hasattr(raw, "get_element"):
        labels = [_freeze_label(raw.get_element(i)) for i in range(n)]
        try:
            return validate_universe(labels)
        except (TypeError, ValueError):
            return tuple(range(n))
    return tuple(range(n))


class Algebra:
    """A finitary algebra on a fixed universe.

    Equality is identity-based (the Python default). Two independently
    constructed algebras with the same tables are not ``==``.
    """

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
        """Algebra name, or ``None`` when unnamed."""
        if self._name is not None:
            return self._name
        raw_name = self._raw.name()
        return raw_name if raw_name else None

    @property
    def universe(self) -> tuple[Any, ...]:
        """Universe labels in UACalc index order."""
        return self._universe

    def cardinality(self) -> int:
        """Number of elements in the universe."""
        return self._raw.cardinality()

    def __len__(self) -> int:
        return self.cardinality()

    def __iter__(self):
        return iter(self._universe)

    def __getitem__(self, index: int) -> Any:
        return self._universe[index]

    @property
    def operations(self) -> dict[str, Operation]:
        """Copy of the operation map, keyed by operation name."""
        return dict(self._operations)

    def op(self, name: str) -> Operation:
        """Return the operation named ``name``."""
        try:
            return self._operations[name]
        except KeyError as exc:
            raise KeyError(f"no operation named {name!r}") from exc

    def eval(self, op_name: str, *args: Any) -> Any:
        """Evaluate operation ``op_name`` on universe labels ``args``."""
        return self.op(op_name)(*args)

    def small_algebra(self) -> Any:
        """Return the underlying :class:`uacalc_lib.alg.BasicAlgebra`."""
        return self._raw

    def con(self) -> Any:
        """Return the congruence lattice view of this algebra."""
        if getattr(self, "_con_view", None) is None:
            from uacalc.lat import ConLattice

            self._con_view = ConLattice(self)
        return self._con_view

    def sub(self) -> Any:
        """Return the subalgebra lattice view of this algebra."""
        if getattr(self, "_sub_view", None) is None:
            from uacalc.lat import SubLattice

            self._sub_view = SubLattice(self)
        return self._sub_view

    def lat(
        self, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Algebra:
        """Return this algebra as a lattice with ``join`` and ``meet``."""
        from uacalc.lat import as_lattice

        return as_lattice(
            self,
            timeout=timeout, memory_mb=memory_mb, max_size=max_size,
        )

    def term_ops(self) -> dict[str, Any]:
        """Symbolic term-operation builders for this algebra's signature."""
        from uacalc.terms import term_ops as _term_ops

        return _term_ops(self)

    def satisfies(self, equation: Any) -> bool:
        """Return whether ``equation`` (an :class:`~uacalc.terms.Eq` or string) holds."""
        from uacalc.terms import Eq

        eq = equation if isinstance(equation, Eq) else Eq.parse(equation)
        return eq.holds_in(self)

    @classmethod
    def from_uacalc_lib(cls, raw: Any, *, universe: Sequence[Any] | None = None) -> Algebra:
        raw_u = validate_universe(_lib_universe_labels(raw))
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
            if not hasattr(lib_op, "int_value_at"):
                raise TypeError(
                    "lib operation does not support int_value_at; "
                    "convert the algebra to BasicAlgebra before wrapping"
                )
            sym = lib_op.symbol()
            op_name = sym.name()
            if op_name in op_map:
                raise ValueError(f"duplicate operation name {op_name!r} from lib algebra")
            op_map[op_name] = Operation._from_lib(op_name, u, index, lib_op)

        raw_name = raw.name()
        name = raw_name if raw_name else None
        BasicAlgebra = _basic_algebra_type()
        if isinstance(raw, BasicAlgebra) and universe is None:
            labeled = raw
        else:
            labeled = BasicAlgebra(
                name if name is not None else "",
                list(u),
                [op.to_uacalc_lib() for op in op_map.values()],
            )
        return cls._assemble(
            u,
            op_map,
            name=name,
            raw=labeled,
        )

    @classmethod
    def load(cls, path: str | Path) -> Algebra:
        from uacalc._bridge import get_lib
        from uacalc._label_io import read_labels

        read = get_lib().io.read_algebra_file
        raw = lib_call(read, str(path))
        labels = read_labels(Path(path), raw.cardinality())
        if labels is not None:
            labeled = _basic_algebra_type()(raw.name(), list(labels), raw.operations())
            if raw.description() is not None:
                labeled.set_description(raw.description())
            raw = labeled
        return cls.from_uacalc_lib(raw)

    def save(self, path: str | Path) -> None:
        from uacalc._bridge import get_lib

        write_xml = get_lib().io.AlgebraWriter.write_algebra_xml_to_file
        if _is_default_int_universe(self._universe):
            lib_call(write_xml, self._raw, str(path))
            return

        from shutil import copyfileobj
        from tempfile import TemporaryDirectory

        from uacalc._label_io import encode_labels

        metadata = encode_labels(self._universe)
        warnings.warn(
            "Custom universe labels round-trip with uacalc.load but other .ua "
            "readers may only see integer indices.",
            UserWarning,
            stacklevel=2,
        )
        # Stream the native XML unchanged except for the extra instruction.
        with TemporaryDirectory() as directory:
            xml = Path(directory) / "algebra.ua"
            lib_call(write_xml, self._raw, str(xml))
            with xml.open("rb") as source, Path(path).open("wb") as dest:
                dest.write(source.readline())
                dest.write(metadata)
                copyfileobj(source, dest)

    def __repr__(self) -> str:
        n_ops = len(self._operations)
        label = self.name
        if label:
            return (
                f"Algebra({label!r}, |A|={len(self._universe)}, operations={n_ops})"
            )
        return f"Algebra(|A|={len(self._universe)}, operations={n_ops})"

    def __mul__(self, other: object) -> Algebra:
        """Direct product ``self * other``."""
        from uacalc.constructions import product

        if not isinstance(other, Algebra):
            return NotImplemented
        return product(self, other)

    def __pow__(self, n: object) -> Algebra:
        """Direct power ``self ** n`` for an integer ``n >= 1``."""
        from uacalc.constructions import power

        if isinstance(n, bool) or not isinstance(n, int):
            return NotImplemented
        return power(self, n)

    def __truediv__(self, congruence: object) -> Algebra:
        """Quotient ``self / congruence``."""
        from uacalc.constructions import quotient

        return quotient(self, congruence)

    def product(
        self, other: Algebra, *others: Algebra, name: str | None = None,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Algebra:
        """Direct product of this algebra with one or more similar algebras."""
        from uacalc.constructions import product

        return product(
            self, other, *others, name=name,
            timeout=timeout, memory_mb=memory_mb, max_size=max_size,
        )

    def power(
        self, n: int, name: str | None = None, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Algebra:
        """Direct power of this algebra."""
        from uacalc.constructions import power

        return power(
            self, n, name=name,
            timeout=timeout, memory_mb=memory_mb, max_size=max_size,
        )

    def quotient(
        self, congruence: Any, *, name: str | None = None,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Algebra:
        """Quotient of this algebra by a congruence."""
        from uacalc.constructions import quotient

        return quotient(
            self, congruence, name=name,
            timeout=timeout, memory_mb=memory_mb, max_size=max_size,
        )

    def subalgebra(
        self,
        generators: Any,
        *,
        closed: bool = False,
        name: str | None = None,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Algebra:
        """Subalgebra generated by ``generators``."""
        from uacalc.constructions import subalgebra

        return subalgebra(
            self, generators, closed=closed, name=name,
            timeout=timeout, memory_mb=memory_mb, max_size=max_size,
        )

    def reduct(self, ops: Any, *, name: str | None = None) -> Algebra:
        """Reduct of this algebra to the named operations ``ops``."""
        from uacalc.constructions import reduct

        return reduct(self, ops, name=name)

    def homomorphic_image(
        self, phi: Any, *, name: str | None = None,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Algebra:
        """Homomorphic image of this algebra under ``phi``."""
        from uacalc.constructions import homomorphic_image

        return homomorphic_image(
            self, phi, name=name,
            timeout=timeout, memory_mb=memory_mb, max_size=max_size,
        )

    def subdirect_product(
        self,
        other: Algebra,
        *others: Algebra,
        generators: Any,
        name: str | None = None,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Algebra:
        """Subdirect product generated by ``generators``."""
        from uacalc.constructions import subdirect_product

        return subdirect_product(
            self, other, *others, generators=generators, name=name,
            timeout=timeout, memory_mb=memory_mb, max_size=max_size,
        )

    def free_algebra(self, num_gens: int, **kwargs: Any) -> Any:
        """Free algebra on ``num_gens`` generators in the variety generated by this algebra."""
        from uacalc.free import free_algebra

        return free_algebra(self, num_gens, **kwargs)


def load(path: str | Path) -> Algebra:
    """Load an algebra from a ``.ua`` / XML algebra file."""
    return Algebra.load(path)


def save(algebra: Algebra, path: str | Path) -> None:
    """Write an algebra to a ``.ua`` / XML algebra file."""
    algebra.save(path)
