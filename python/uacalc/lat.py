"""Congruence and subalgebra lattice views, plus standalone lattice tools.

``A.con()`` and ``A.sub()`` return lightweight views over :mod:`uacalc_lib`.
Calling :meth:`ConLattice.lat` or :meth:`SubLattice.lat` produces a plain
lattice :class:`~uacalc.algebra.Algebra` with ``join`` and ``meet``, so every
function in this module works uniformly on congruence lattices, subalgebra
lattices, and arbitrary lattices.

Guarded computations accept keyword-only ``timeout``, ``memory_mb``, and
``max_size``. Omit a limit to inherit it, or pass ``None`` to clear it for one call.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from functools import reduce
from typing import Any

from uacalc._bridge import get_lib, translate_lib_exception
from uacalc.limits import _UNSET, call_limits
from uacalc.algebra import Algebra
from uacalc.errors import LimitError, MemoryLimitError, SizeLimitError, TimeLimitError

__all__ = [
    "Congruence",
    "CongruenceLattice",
    "ConLattice",
    "SubalgebraLattice",
    "SubLattice",
    "Tolerance",
    "as_lattice",
    "atoms",
    "coatoms",
    "congruence_representatives",
    "covers",
    "dual",
    "from_covers",
    "from_poset",
    "hasse_edges",
    "is_distributive",
    "is_lower_semimodular",
    "is_modular",
    "is_semimodular",
    "is_upper_semimodular",
    "join",
    "join_irreducibles",
    "leq",
    "lower_covers",
    "meet",
    "meet_irreducibles",
    "order",
    "upper_covers",
]


def _checkpoint() -> None:
    from uacalc.limits import checkpoint

    checkpoint()


def _checkpoint_force() -> None:
    _call(get_lib().checkpoint_force)


_LIMIT_PHRASES = (
    "memory limit",
    "time limit",
    "size limit",
    "element limit",
    "failed to build congruence lattice universe",
    "failed to build subalgebra lattice universe",
)


def _limit_error_from_message(msg: str, *, current: Any = None, limit: Any = None) -> LimitError | None:
    lower = msg.lower()
    if "memory limit" in lower:
        return MemoryLimitError(msg, kind="memory", current=current, limit=limit)
    if "element limit" in lower or "size limit" in lower:
        return SizeLimitError(msg, kind="element", current=current, limit=limit)
    if "time limit" in lower:
        return TimeLimitError(msg, kind="time", current=current, limit=limit)
    if "failed to build congruence lattice universe" in lower or "failed to build subalgebra lattice universe" in lower:
        if "memory" in lower:
            return MemoryLimitError(msg, kind="memory", current=current, limit=limit)
        if "time" in lower:
            return TimeLimitError(msg, kind="time", current=current, limit=limit)
        return SizeLimitError(msg, kind="element", current=current, limit=limit)
    return None


def _caused_by_panic(exc: BaseException) -> bool:
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        if type(current).__name__ == "PanicException":
            return True
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return "PoisonError" in str(exc)


def _translate_phase3_exception(exc: BaseException) -> BaseException:
    if isinstance(exc, LimitError):
        return exc
    translated = translate_lib_exception(exc)
    if translated is not exc:
        return translated
    msg = str(exc)
    mapped = _limit_error_from_message(
        msg,
        current=getattr(exc, "current", None),
        limit=getattr(exc, "limit", None),
    )
    name = type(exc).__name__
    if name == "PanicException" or name == "ResourceLimitError":
        if mapped is not None:
            return mapped
        lower = msg.lower()
        if any(phrase in lower for phrase in _LIMIT_PHRASES):
            return SizeLimitError(msg, kind="element")
        if name == "PanicException":
            limit_err = _limit_error_from_active_limits(msg)
            if limit_err is not None:
                return limit_err
    if mapped is not None and (
        isinstance(exc, (MemoryError, TimeoutError, ValueError))
        or name in {"OutOfMemoryError", "PanicException", "ResourceLimitError"}
    ):
        return mapped
    return exc


def _limit_error_from_active_limits(msg: str) -> LimitError | None:
    """Map a PanicException to a limit error when a budget is currently set."""
    lib = get_lib()
    memory = lib.get_memory_limit()
    if memory is not None:
        return MemoryLimitError(msg, kind="memory", limit=memory)
    elements = lib.get_element_limit()
    if elements is not None:
        return SizeLimitError(msg, kind="element", limit=elements)
    timeout = lib.get_time_limit()
    if timeout is not None:
        return TimeLimitError(msg, kind="time", limit=timeout)
    return None


def _call(func, /, *args, **kwargs):
    """Call a library or constructor, translating limit failures for Phase 3."""
    try:
        return func(*args, **kwargs)
    except LimitError:
        raise
    except BaseException as exc:
        if isinstance(exc, (KeyboardInterrupt, SystemExit, GeneratorExit)):
            raise
        translated = _translate_phase3_exception(exc)
        if translated is not exc:
            raise translated from exc
        raise


def _is_bool_like(value: Any) -> bool:
    if type(value) is bool:
        return True
    module = getattr(type(value), "__module__", "")
    return type(value).__name__ in {"bool", "bool_", "bool8"} and str(module).startswith("numpy")


def _label_key(value: Any) -> tuple[Any, Any]:
    if isinstance(value, tuple):
        return (type(value), tuple(_label_key(x) for x in value))
    if _is_bool_like(value):
        return (bool, bool(value))
    return (type(value), value)


def _labels_equal(left: Any, right: Any) -> bool:
    return _label_key(left) == _label_key(right)


def _strict_index_map(universe: Sequence[Any]) -> dict[tuple[Any, Any], int]:
    return {_label_key(label): i for i, label in enumerate(universe)}


def _require_strict_label(value: Any, universe: Sequence[Any], *, what: str) -> int:
    try:
        key = _label_key(value)
        hash(key)
    except TypeError as exc:
        raise ValueError(f"{what} must be a hashable universe label") from exc
    try:
        return _strict_index_map(universe)[key]
    except KeyError as exc:
        raise ValueError(f"{what} {value!r} is not in the universe") from exc


def _strict_contains(container: Iterable[Any], item: Any) -> bool:
    key = _label_key(item)
    return any(_label_key(value) == key for value in container)


def _strict_keyset(values: Iterable[Any]) -> set[tuple[Any, Any]]:
    return {_label_key(value) for value in values}


def _element_key(element: Any) -> Any:
    if isinstance(element, Congruence):
        return (
            "cong",
            tuple(
                tuple(sorted((_label_key(x) for x in block), key=repr))
                for block in element.blocks
            ),
        )
    if isinstance(element, frozenset):
        return ("set", tuple(sorted((_label_key(x) for x in element), key=repr)))
    return _label_key(element)


def _elements_equal(left: Any, right: Any) -> bool:
    return _element_key(left) == _element_key(right)


def _index_of_element(elements: Sequence[Any], target: Any) -> int:
    key = _element_key(target)
    for i, element in enumerate(elements):
        if _element_key(element) == key:
            return i
    raise ValueError(f"{target!r} is not an element of this lattice")


# ---------------------------------------------------------------------------
# Public element types
# ---------------------------------------------------------------------------


class Congruence:
    """A congruence (equivalence relation) on an algebra universe.

    Blocks are stored as a tuple of :class:`frozenset` objects whose elements
    are the parent algebra's universe labels.
    """

    __slots__ = ("_blocks",)

    def __init__(self, blocks: Iterable[Iterable[Any]]) -> None:
        normalized: list[frozenset[Any]] = []
        seen: set[tuple[Any, Any]] = set()
        for block in blocks:
            frozen = frozenset(block)
            if not frozen:
                raise ValueError("congruence blocks must be non-empty")
            keys = _strict_keyset(frozen)
            overlap = seen.intersection(keys)
            if overlap:
                raise ValueError(f"congruence blocks overlap at {next(iter(overlap))[1]!r}")
            seen.update(keys)
            normalized.append(frozen)
        if not normalized:
            raise ValueError("congruence must have at least one block")
        self._blocks = tuple(sorted(normalized, key=_block_sort_key))

    @property
    def blocks(self) -> tuple[frozenset[Any], ...]:
        return self._blocks

    def related(self, a: Any, b: Any) -> bool:
        """Return whether ``a`` and ``b`` lie in the same block."""
        labels = [item for block in self._blocks for item in block]
        if not _strict_contains(labels, a):
            raise ValueError(f"{a!r} is not in the universe")
        if not _strict_contains(labels, b):
            raise ValueError(f"{b!r} is not in the universe")
        for block in self._blocks:
            if _strict_contains(block, a):
                return _strict_contains(block, b)
        return False

    def __iter__(self) -> Iterator[frozenset[Any]]:
        return iter(self._blocks)

    def __len__(self) -> int:
        return len(self._blocks)

    def __contains__(self, item: object) -> bool:
        if isinstance(item, frozenset):
            return any(_strict_keyset(item) == _strict_keyset(block) for block in self._blocks)
        return any(_strict_contains(block, item) for block in self._blocks)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Congruence):
            return _element_key(self) == _element_key(other)
        return NotImplemented

    def __hash__(self) -> int:
        return hash(_element_key(self))

    def __repr__(self) -> str:
        inner = "|".join(
            ",".join(repr(x) for x in sorted(block, key=_label_sort_key))
            for block in self._blocks
        )
        return f"Congruence(|{inner}|)"


class Tolerance:
    """A tolerance (reflexive symmetric relation) with universe labels."""

    __slots__ = ("_pairs", "_universe")

    def __init__(self, universe: Sequence[Any], pairs: Iterable[tuple[Any, Any]]) -> None:
        self._universe = tuple(universe)
        normalized: set[tuple[Any, Any]] = set()
        for a, b in pairs:
            normalized.add((a, b))
            normalized.add((b, a))
        for x in self._universe:
            normalized.add((x, x))
        self._pairs = frozenset(normalized)

    @property
    def universe(self) -> tuple[Any, ...]:
        return self._universe

    @property
    def pairs(self) -> frozenset[tuple[Any, Any]]:
        return self._pairs

    def related(self, a: Any, b: Any) -> bool:
        _require_strict_label(a, self._universe, what="tolerance element")
        _require_strict_label(b, self._universe, what="tolerance element")
        key_a = _label_key(a)
        key_b = _label_key(b)
        return any(
            _label_key(x) == key_a and _label_key(y) == key_b for x, y in self._pairs
        )

    def __contains__(self, item: object) -> bool:
        return item in self._pairs

    def __iter__(self) -> Iterator[tuple[Any, Any]]:
        return iter(sorted(self._pairs, key=lambda p: (_label_sort_key(p[0]), _label_sort_key(p[1]))))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Tolerance):
            return self._pairs == other._pairs and self._universe == other._universe
        return NotImplemented

    def __hash__(self) -> int:
        return hash((self._universe, self._pairs))

    def __repr__(self) -> str:
        return f"Tolerance(|A|={len(self._universe)}, pairs={len(self._pairs)})"


# ---------------------------------------------------------------------------
# Lattice views
# ---------------------------------------------------------------------------


class _LatticeView:
    """Shared lattice-view behaviour that delegates algorithms to :meth:`lat`."""

    __slots__ = ("_algebra", "_lat_algebra", "_lat_elements", "_lib", "_universe_cache")

    def __init__(self, algebra: Algebra) -> None:
        if not isinstance(algebra, Algebra):
            raise TypeError("lattice views require a uacalc.Algebra")
        self._algebra = algebra
        self._lat_algebra: Algebra | None = None
        self._lat_elements: tuple[Any, ...] | None = None
        self._lib: Any | None = None
        self._universe_cache: tuple[Any, ...] | None = None

    @property
    def algebra(self) -> Algebra:
        return self._algebra

    def cardinality(
        self, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> int:
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            return self._lib_call(self._lib_lattice().cardinality)

    def __len__(self) -> int:
        return self.cardinality()

    def universe(
        self, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> tuple[Any, ...]:
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            if self._universe_cache is None:
                self._universe_cache = tuple(
                    self._wrap_lib_element(elem) for elem in self._lib_call(self._lib_lattice().universe)
                )
            return self._universe_cache

    def zero(
        self, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Any:
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            return self._wrap_lib_element(self._lib_call(self._lib_lattice().zero))

    def one(
        self, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Any:
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            return self._wrap_lib_element(self._lib_call(self._lib_lattice().one))

    def __iter__(self) -> Iterator[Any]:
        return iter(self.universe())

    def __contains__(self, item: object) -> bool:
        try:
            wrapped = self._coerce_element(item)
        except (TypeError, ValueError):
            return False
        return any(_elements_equal(wrapped, element) for element in self.universe())

    def join(
        self, a: Any, b: Any, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Any:
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            return self._element_join(self._coerce_element(a), self._coerce_element(b))

    def meet(
        self, a: Any, b: Any, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Any:
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            return self._element_meet(self._coerce_element(a), self._coerce_element(b))

    def leq(
        self, a: Any, b: Any, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> bool:
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            left = self._coerce_element(a)
            return _elements_equal(self.meet(left, b), left)

    def lat(
        self, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Algebra:
        """Return a plain lattice algebra with integer labels ``0 .. n-1``."""
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            if self._lat_algebra is None:
                try:
                    elements = self.universe()
                    labels = tuple(range(len(elements)))
                    self._lat_elements = elements
                    self._lat_algebra = _lattice_algebra_from_view(self, labels)
                except BaseException:
                    self._invalidate_caches()
                    raise
            return self._lat_algebra

    def _map_lat_labels(self, labels: Sequence[Any]) -> tuple[Any, ...]:
        return tuple(self._from_lat_label(label) for label in labels)

    def _lat_label(self, element: Any) -> int:
        wrapped = self._coerce_element(element)
        elements = self._lat_elements if self._lat_elements is not None else self.universe()
        return _index_of_element(elements, wrapped)

    def _from_lat_label(self, label: Any) -> Any:
        lattice = self._lat_algebra or self.lat()
        assert self._lat_elements is not None
        index = _require_strict_label(
            label, lattice.universe, what="lattice element"
        )
        return self._lat_elements[index]

    def _lib_lattice(self) -> Any:
        if self._lib is None:
            self._lib = self._make_lib_lattice()
        return self._lib

    def _invalidate_caches(self) -> None:
        self._lib = None
        self._lat_algebra = None
        self._lat_elements = None
        self._universe_cache = None

    def _lib_call(self, func, /, *args, **kwargs):
        try:
            return _call(func, *args, **kwargs)
        except BaseException as exc:
            if _caused_by_panic(exc) or isinstance(exc, LimitError):
                self._invalidate_caches()
            raise

    def _make_lib_lattice(self) -> Any:
        raise NotImplementedError

    def _wrap_lib_element(self, elem: Any) -> Any:
        raise NotImplementedError

    def _coerce_element(self, item: object) -> Any:
        raise NotImplementedError

    def _element_join(self, a: Any, b: Any) -> Any:
        raise NotImplementedError

    def _element_meet(self, a: Any, b: Any) -> Any:
        raise NotImplementedError

    def __repr__(self) -> str:
        name = self._algebra.name
        kind = type(self).__name__
        if name:
            return f"{kind}({name!r})"
        return f"{kind}(|A|={len(self._algebra.universe)})"


class ConLattice(_LatticeView):
    """Lightweight view of the congruence lattice of an algebra."""

    __slots__ = ()

    def _make_lib_lattice(self) -> Any:
        return _call(self._algebra.small_algebra().con)

    def congruences(
        self, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> tuple[Congruence, ...]:
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            return self.universe()  # type: ignore[return-value]

    def cg(
        self, a: Any, b: Any, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Congruence:
        """Principal congruence generated by identifying labels ``a`` and ``b``."""
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            i = _label_index(self._algebra, a, what="congruence generator")
            j = _label_index(self._algebra, b, what="congruence generator")
            return self._wrap_lib_element(self._lib_call(self._lib_lattice().cg, i, j))

    def tg(
        self, a: Any, b: Any, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Tolerance:
        """Principal tolerance generated by the pair of labels ``(a, b)``."""
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            i = _label_index(self._algebra, a, what="tolerance generator")
            j = _label_index(self._algebra, b, what="tolerance generator")
            raw = self._lib_call(self._lib_lattice().tg, i, j)
            return _tolerance_from_lib(self._algebra.universe, raw)

    def commutator(
        self, s: Any, t: Any, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Congruence:
        """Commutator ``[S, T]`` of two congruences or tolerances."""
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            rel_s = _as_lib_relation(self._algebra, s)
            rel_t = _as_lib_relation(self._algebra, t)
            raw = self._lib_call(self._lib_lattice().commutator, rel_s, rel_t)
            return self._wrap_lib_element(raw)

    def centralizes(
        self, s: Any, t: Any, delta: Any, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> bool:
        """Return whether ``S`` centralizes ``T`` modulo ``delta``."""
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            rel_s = _as_lib_relation(self._algebra, s)
            rel_t = _as_lib_relation(self._algebra, t)
            part = _as_lib_partition(self._algebra, delta)
            return bool(self._lib_call(self._lib_lattice().centralizes, rel_s, rel_t, part))

    def is_congruence_distributive(
        self, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> bool:
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            return is_distributive(self)

    def is_simple(
        self, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> bool:
        """Return whether the algebra is simple (``|Con(A)| = 2``)."""
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            return self.cardinality() == 2

    def is_subdirectly_irreducible(
        self, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> bool:
        """Return whether ``Con(A)`` has a unique atom (a monolith)."""
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            return self.monolith() is not None

    def monolith(
        self, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> Congruence | None:
        """Return the unique atom of ``Con(A)`` if the algebra is subdirectly irreducible."""
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            atom_list = atoms(self)
            if len(atom_list) == 1:
                return atom_list[0]
            return None

    def principals(
        self, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> tuple[Congruence, ...]:
        """Distinct principal congruences, sorted by rank (Java ``principals()``)."""
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            raw = self._lib_call(self._lib_lattice().principals)
            return tuple(self._wrap_lib_element(part) for part in raw)

    def cg_pairs(
        self, theta: Any, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> tuple[Any, Any] | None:
        """Return labels ``(a, b)`` with ``Cg(a, b) = theta``, if one exists."""
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            part = _as_lib_partition(self._algebra, theta)
            pair = self._lib_call(self._lib_lattice().generating_pair, part)
            if pair is None:
                return None
            universe = self._algebra.universe
            if hasattr(pair, "get"):
                i, j = int(pair.get(0)), int(pair.get(1))
            else:
                i, j = int(pair[0]), int(pair[1])
            return (universe[i], universe[j])

    def permutability_level(
        self, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> int:
        """Congruence-permutability level (Java ``CongruenceLattice``)."""
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            return int(self._lib_call(self._lib_lattice().permutability_level))

    def _wrap_lib_element(self, elem: Any) -> Congruence:
        return _congruence_from_partition(self._algebra.universe, elem)

    def _coerce_element(self, item: object) -> Congruence:
        return _coerce_congruence(self._algebra.universe, item)

    def _element_join(self, a: Congruence, b: Congruence) -> Congruence:
        return _join_congruences(a, b)

    def _element_meet(self, a: Congruence, b: Congruence) -> Congruence:
        return _meet_congruences(a, b)


class SubLattice(_LatticeView):
    """Lightweight view of the subalgebra lattice of an algebra."""

    __slots__ = ()

    def _make_lib_lattice(self) -> Any:
        return _call(self._algebra.small_algebra().sub)

    def subuniverses(
        self, *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> tuple[frozenset[Any], ...]:
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            return self.universe()  # type: ignore[return-value]

    def sg(
        self, gens: Iterable[Any], *,
        timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
    ) -> frozenset[Any]:
        """Subuniverse generated by ``gens`` (universe labels of ``A``)."""
        with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
            indices = [
                _label_index(self._algebra, g, what="subuniverse generator") for g in gens
            ]
            raw = self._lib_call(self._lib_lattice().sg, indices)
            return _subuniverse_from_basic_set(self._algebra.universe, raw)

    def _wrap_lib_element(self, elem: Any) -> frozenset[Any]:
        return _subuniverse_from_basic_set(self._algebra.universe, elem)

    def _coerce_element(self, item: object) -> frozenset[Any]:
        return _coerce_subuniverse(self._algebra.universe, item)

    def _element_join(self, a: frozenset[Any], b: frozenset[Any]) -> frozenset[Any]:
        return self.sg(a | b)

    def _element_meet(self, a: frozenset[Any], b: frozenset[Any]) -> frozenset[Any]:
        return a & b


CongruenceLattice = ConLattice
SubalgebraLattice = SubLattice


# ---------------------------------------------------------------------------
# Standalone lattice tools
# ---------------------------------------------------------------------------


def as_lattice(
    obj: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Algebra:
    """Return a lattice :class:`~uacalc.algebra.Algebra` for ``obj``.

    Congruence and subalgebra views are converted with :meth:`~_LatticeView.lat`.
    An algebra that already has ``join`` and ``meet`` is returned unchanged.
    """
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        if isinstance(obj, Algebra):
            _lattice_ops(obj)
            return obj
        lat_method = getattr(obj, "lat", None)
        if callable(lat_method):
            converted = lat_method()
            if isinstance(converted, Algebra):
                _lattice_ops(converted)
                return converted
        raise TypeError(
            "expected a lattice Algebra, ConLattice, or SubLattice, "
            f"got {type(obj).__name__}"
        )


def _view(lattice: Any) -> _LatticeView | None:
    return lattice if isinstance(lattice, _LatticeView) else None


def join(
    lattice: Any, a: Any, b: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Any:
    """Join of two lattice elements."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        view = _view(lattice)
        if view is not None:
            return view.join(a, b)
        lat_alg = as_lattice(lattice)
        ia = _require_strict_label(a, lat_alg.universe, what="lattice element")
        ib = _require_strict_label(b, lat_alg.universe, what="lattice element")
        join_op, _meet_op = _lattice_ops(lat_alg)
        return join_op(lat_alg.universe[ia], lat_alg.universe[ib])


def meet(
    lattice: Any, a: Any, b: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Any:
    """Meet of two lattice elements."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        view = _view(lattice)
        if view is not None:
            return view.meet(a, b)
        lat_alg = as_lattice(lattice)
        ia = _require_strict_label(a, lat_alg.universe, what="lattice element")
        ib = _require_strict_label(b, lat_alg.universe, what="lattice element")
        _join_op, meet_op = _lattice_ops(lat_alg)
        return meet_op(lat_alg.universe[ia], lat_alg.universe[ib])


def leq(
    lattice: Any, a: Any, b: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Return whether ``a ≤ b`` in the lattice."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        view = _view(lattice)
        if view is not None:
            return view.leq(a, b)
        return meet(lattice, a, b) == a


def join_irreducibles(
    lattice: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> tuple[Any, ...]:
    """Join-irreducible elements (excluding the bottom)."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        view = _view(lattice)
        if view is not None:
            return tuple(view._from_lat_label(x) for x in join_irreducibles(view.lat()))
        lat_alg = as_lattice(lattice)
        join_op, meet_op = _lattice_ops(lat_alg)
        _checkpoint_force()
        elems = lat_alg.universe
        bot = reduce(meet_op, lat_alg.universe)
        result: list[Any] = []
        for x in elems:
            if x == bot:
                continue
            lowers = [y for y in elems if y != x and meet_op(y, x) == y]
            if not lowers:
                result.append(x)
                continue
            join_of_lowers = lowers[0]
            for y in lowers[1:]:
                join_of_lowers = join_op(join_of_lowers, y)
            if join_of_lowers != x:
                result.append(x)
            _checkpoint()
        return tuple(result)


def meet_irreducibles(
    lattice: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> tuple[Any, ...]:
    """Meet-irreducible elements (excluding the top)."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        view = _view(lattice)
        if view is not None:
            return tuple(view._from_lat_label(x) for x in meet_irreducibles(view.lat()))
        lat_alg = as_lattice(lattice)
        join_op, meet_op = _lattice_ops(lat_alg)
        _checkpoint_force()
        elems = lat_alg.universe
        top = reduce(join_op, lat_alg.universe)
        result: list[Any] = []
        for x in elems:
            if x == top:
                continue
            uppers = [y for y in elems if y != x and meet_op(x, y) == x]
            if not uppers:
                result.append(x)
                continue
            meet_of_uppers = uppers[0]
            for y in uppers[1:]:
                meet_of_uppers = meet_op(meet_of_uppers, y)
            if meet_of_uppers != x:
                result.append(x)
            _checkpoint()
        return tuple(result)


def atoms(
    lattice: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> tuple[Any, ...]:
    """Atoms: elements that cover the bottom."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        view = _view(lattice)
        if view is not None:
            return tuple(view._from_lat_label(x) for x in atoms(view.lat()))
        lat_alg = as_lattice(lattice)
        _, meet_op = _lattice_ops(lat_alg)
        bot = reduce(meet_op, lat_alg.universe)
        return tuple(x for x in lat_alg.universe if _covers(lat_alg, meet_op, bot, x))


def coatoms(
    lattice: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> tuple[Any, ...]:
    """Coatoms: elements covered by the top."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        view = _view(lattice)
        if view is not None:
            return tuple(view._from_lat_label(x) for x in coatoms(view.lat()))
        lat_alg = as_lattice(lattice)
        join_op, meet_op = _lattice_ops(lat_alg)
        top = reduce(join_op, lat_alg.universe)
        return tuple(x for x in lat_alg.universe if _covers(lat_alg, meet_op, x, top))


def upper_covers(
    lattice: Any, element: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> tuple[Any, ...]:
    """Elements that cover ``element``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        view = _view(lattice)
        if view is not None:
            label = view._lat_label(element)
            return tuple(view._from_lat_label(x) for x in upper_covers(view.lat(), label))
        lat_alg = as_lattice(lattice)
        _, meet_op = _lattice_ops(lat_alg)
        _require_element(lat_alg, element)
        return tuple(x for x in lat_alg.universe if _covers(lat_alg, meet_op, element, x))


def lower_covers(
    lattice: Any, element: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> tuple[Any, ...]:
    """Elements covered by ``element``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        view = _view(lattice)
        if view is not None:
            label = view._lat_label(element)
            return tuple(view._from_lat_label(x) for x in lower_covers(view.lat(), label))
        lat_alg = as_lattice(lattice)
        _, meet_op = _lattice_ops(lat_alg)
        _require_element(lat_alg, element)
        return tuple(x for x in lat_alg.universe if _covers(lat_alg, meet_op, x, element))


def order(
    lattice: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> tuple[tuple[Any, Any], ...]:
    """All pairs ``(a, b)`` with ``a ≤ b``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        view = _view(lattice)
        if view is not None:
            return tuple(
                (view._from_lat_label(a), view._from_lat_label(b))
                for a, b in order(view.lat())
            )
        lat_alg = as_lattice(lattice)
        _, meet_op = _lattice_ops(lat_alg)
        elems = lat_alg.universe
        pairs: list[tuple[Any, Any]] = []
        for a in elems:
            for b in elems:
                if meet_op(a, b) == a:
                    pairs.append((a, b))
            _checkpoint()
        return tuple(pairs)


def covers(
    lattice: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> tuple[tuple[Any, Any], ...]:
    """Covering pairs ``(a, b)`` where ``b`` covers ``a``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        view = _view(lattice)
        if view is not None:
            return tuple(
                (view._from_lat_label(a), view._from_lat_label(b))
                for a, b in covers(view.lat())
            )
        lat_alg = as_lattice(lattice)
        _, meet_op = _lattice_ops(lat_alg)
        elems = lat_alg.universe
        pairs: list[tuple[Any, Any]] = []
        for a in elems:
            for b in elems:
                if _covers(lat_alg, meet_op, a, b):
                    pairs.append((a, b))
            _checkpoint()
        return tuple(pairs)


def hasse_edges(
    lattice: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> tuple[tuple[Any, Any], ...]:
    """Hasse-diagram edges, as covering pairs ``(lower, upper)``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return covers(lattice)


def is_distributive(
    lattice: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Return whether the lattice satisfies the distributive law."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        lat_alg = as_lattice(lattice)
        join_op, meet_op = _lattice_ops(lat_alg)
        _checkpoint_force()
        elems = lat_alg.universe
        for a in elems:
            for b in elems:
                for c in elems:
                    left = meet_op(a, join_op(b, c))
                    right = join_op(meet_op(a, b), meet_op(a, c))
                    if left != right:
                        return False
                _checkpoint()
        return True


def is_modular(
    lattice: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Return whether the lattice satisfies the modular law."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        lat_alg = as_lattice(lattice)
        join_op, meet_op = _lattice_ops(lat_alg)
        _checkpoint_force()
        elems = lat_alg.universe
        for a in elems:
            for b in elems:
                for c in elems:
                    if meet_op(a, c) != a:
                        continue
                    left = join_op(a, meet_op(b, c))
                    right = meet_op(join_op(a, b), c)
                    if left != right:
                        return False
                _checkpoint()
        return True


def is_upper_semimodular(
    lattice: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Return whether the lattice is upper semimodular."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        lat_alg = as_lattice(lattice)
        join_op, meet_op = _lattice_ops(lat_alg)
        _checkpoint_force()
        elems = lat_alg.universe
        for a in elems:
            for b in elems:
                meet_ab = meet_op(a, b)
                if _covers(lat_alg, meet_op, meet_ab, a) and not _covers(
                    lat_alg, meet_op, b, join_op(a, b)
                ):
                    return False
            _checkpoint()
        return True


def is_lower_semimodular(
    lattice: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Return whether the lattice is lower semimodular."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return is_upper_semimodular(dual(lattice))


def is_semimodular(
    lattice: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Alias for :func:`is_upper_semimodular`."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return is_upper_semimodular(lattice)


def dual(
    lattice: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Algebra:
    """Return the dual lattice, with ``join`` and ``meet`` swapped."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        lat_alg = as_lattice(lattice)
        join_op, meet_op = _lattice_ops(lat_alg)
        universe = lat_alg.universe
        name = lat_alg.name
        dual_name = f"{name}^d" if name else None
        return _call(
            Algebra,
            universe,
            {
                "join": _binary_table(universe, meet_op),
                "meet": _binary_table(universe, join_op),
            },
            name=dual_name,
        )


def congruence_representatives(
    algebra: Algebra,
    congruence: Any | None = None, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> tuple[Any, ...]:
    """Return one representative label from each block of a congruence.

    If ``congruence`` is omitted, the zero congruence of ``algebra`` is used,
    so the result is the algebra universe in block order.
    """
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        if not isinstance(algebra, Algebra):
            raise TypeError("congruence_representatives requires a uacalc.Algebra")
        con = algebra.con()
        theta = con.zero() if congruence is None else con._coerce_element(congruence)
        reps: list[Any] = []
        for block in theta.blocks:
            for label in algebra.universe:
                if _strict_contains(block, label):
                    reps.append(label)
                    break
        return tuple(reps)


def from_covers(
    universe: Sequence[Any],
    upper_covers: Mapping[Any, Iterable[Any]] | Sequence[Iterable[Any]],
    *,
    name: str | None = None,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Algebra:
    """Build a lattice algebra from a universe and upper covering relation."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        labels = tuple(universe)
        covers_by_index = _normalize_upper_covers(labels, upper_covers)
        lib = get_lib()
        ordered = _call(
            lib.lat.OrderedSet,
            list(range(len(labels))),
            covers_by_index,
            name=name,
        )
        basic = _call(lib.lat.BasicLattice.new_from_poset, name or "lattice", ordered)
        lattice = _algebra_from_basic_lattice(basic, labels, name=name)
        _require_lattice_algebra(lattice)
        return lattice


def from_poset(
    universe: Sequence[Any],
    relation: Mapping[Any, Iterable[Any]] | Sequence[Any],
    *,
    name: str | None = None,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Algebra:
    """Build a lattice from a poset given as covers or as comparable pairs.

    ``relation`` may be the same covering data accepted by :func:`from_covers`,
    or a sequence of pairs ``(a, b)`` meaning ``a ≤ b``.
    """
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        if _looks_like_pairs(relation):
            covers_map = _covers_from_leq_pairs(tuple(universe), relation)  # type: ignore[arg-type]
            return from_covers(universe, covers_map, name=name)
        return from_covers(universe, relation, name=name)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _label_sort_key(value: Any) -> tuple[int, str]:
    return (0, repr(value))


def _block_sort_key(block: frozenset[Any]) -> tuple[Any, ...]:
    return tuple(sorted((_label_sort_key(x) for x in block)))


def _label_index(algebra: Algebra, label: Any, *, what: str) -> int:
    return _require_strict_label(label, algebra.universe, what=what)


def _congruence_from_partition(universe: Sequence[Any], partition: Any) -> Congruence:
    blocks = []
    for block in partition.get_blocks():
        blocks.append(frozenset(universe[i] for i in block))
    return Congruence(blocks)


def _subuniverse_from_basic_set(universe: Sequence[Any], basic_set: Any) -> frozenset[Any]:
    indices = basic_set.to_array() if hasattr(basic_set, "to_array") else list(basic_set)
    return frozenset(universe[i] for i in indices)


def _tolerance_from_lib(universe: Sequence[Any], relation: Any) -> Tolerance:
    pairs = [(universe[i], universe[j]) for i, j in relation.get_pairs()]
    return Tolerance(universe, pairs)


def _coerce_congruence(universe: Sequence[Any], item: object) -> Congruence:
    if isinstance(item, Congruence):
        cong = item
    elif isinstance(item, Tolerance):
        raise TypeError("expected a Congruence or an iterable of blocks, got a Tolerance")
    elif isinstance(item, Iterable) and not isinstance(item, (str, bytes)):
        cong = Congruence(item)  # type: ignore[arg-type]
    else:
        raise TypeError("expected a Congruence or an iterable of blocks")
    universe_keys = _strict_keyset(universe)
    covered: set[tuple[Any, Any]] = set()
    for block in cong.blocks:
        for label in block:
            key = _label_key(label)
            if key not in universe_keys:
                raise ValueError(f"congruence label {label!r} is not in the universe")
            covered.add(key)
    if covered != universe_keys:
        raise ValueError("congruence blocks must partition the algebra universe")
    return cong


def _coerce_subuniverse(universe: Sequence[Any], item: object) -> frozenset[Any]:
    if isinstance(item, (str, bytes)) or not isinstance(item, Iterable):
        raise TypeError("expected a subuniverse as a set of labels")
    labels = frozenset(item)
    for label in labels:
        _require_strict_label(label, universe, what="subuniverse element")
    return labels


def _as_lib_partition(algebra: Algebra, item: Any) -> Any:
    cong = _coerce_congruence(algebra.universe, item)
    return _partition_from_congruence(algebra.universe, cong)


def _as_lib_relation(algebra: Algebra, item: Any) -> Any:
    lib = get_lib()
    n = len(algebra.universe)
    relation = lib.alg.BasicBinaryRelation(n)
    if isinstance(item, Tolerance):
        pairs = item.pairs
        for a, b in pairs:
            i = _require_strict_label(a, algebra.universe, what="relation element")
            j = _require_strict_label(b, algebra.universe, what="relation element")
            relation.add(i, j)
        return relation
    partition = _as_lib_partition(algebra, item)
    return partition.to_binary_relation()


def _partition_from_congruence(universe: Sequence[Any], cong: Congruence) -> Any:
    n = len(universe)
    array = [0] * n
    seen = 0
    for block in cong.blocks:
        idxs = sorted(
            _require_strict_label(x, universe, what="congruence label") for x in block
        )
        if not idxs:
            raise ValueError("congruence blocks must be non-empty")
        root = idxs[0]
        array[root] = -len(idxs)
        for i in idxs[1:]:
            array[i] = root
        seen += len(idxs)
    if seen != n:
        raise ValueError("congruence blocks must partition the algebra universe")
    return _call(get_lib().alg.Partition, array)


def _lattice_ops(algebra: Algebra) -> tuple[Any, Any]:
    join_op = _find_op(algebra, "join")
    meet_op = _find_op(algebra, "meet")
    if join_op is None or meet_op is None:
        raise ValueError(
            "lattice algebra must have binary operations named 'join' and 'meet'"
        )
    if join_op.arity != 2 or meet_op.arity != 2:
        raise ValueError("lattice join and meet must be binary")
    return join_op, meet_op


def _find_op(algebra: Algebra, name: str) -> Any:
    ops = algebra.operations
    if name in ops:
        return ops[name]
    lowered = {key.lower(): value for key, value in ops.items()}
    return lowered.get(name.lower())


def _covers(lattice: Algebra, meet_op: Any, lower: Any, upper: Any) -> bool:
    if _labels_equal(lower, upper) or meet_op(lower, upper) != lower:
        return False
    for x in lattice.universe:
        if (
            not _labels_equal(x, lower)
            and not _labels_equal(x, upper)
            and meet_op(lower, x) == lower
            and meet_op(x, upper) == x
        ):
            return False
    return True


def _require_element(lattice: Algebra, element: Any) -> None:
    _require_strict_label(element, lattice.universe, what="lattice element")


def _binary_table(universe: Sequence[Any], op: Any) -> list[list[Any]]:
    return [[op(a, b) for b in universe] for a in universe]


def _lattice_algebra_from_view(view: _LatticeView, labels: tuple[int, ...]) -> Algebra:
    _checkpoint_force()
    elements = view.universe()
    n = len(labels)
    if len(elements) != n:
        raise ValueError("lattice universe size changed while converting to a lattice algebra")
    lib_lat = view._lib_lattice()
    raw_elems = list(view._lib_call(lib_lat.universe))
    join_fn, meet_fn = _lib_join_meet(view, lib_lat)
    join_tbl: list[list[int]] = []
    meet_tbl: list[list[int]] = []
    for i, left in enumerate(elements):
        join_row: list[int] = []
        meet_row: list[int] = []
        for j, right in enumerate(elements):
            joined = _lib_or_view_op(view, join_fn, raw_elems, i, j, left, right, join=True)
            met = _lib_or_view_op(view, meet_fn, raw_elems, i, j, left, right, join=False)
            join_row.append(_index_of_element(elements, joined))
            meet_row.append(_index_of_element(elements, met))
        join_tbl.append(join_row)
        meet_tbl.append(meet_row)
        _checkpoint()
    return _call(
        Algebra, labels, {"join": join_tbl, "meet": meet_tbl}, name=_view_lattice_name(view)
    )


def _lib_join_meet(view: _LatticeView, lib_lat: Any) -> tuple[Any, Any]:
    if isinstance(view, ConLattice):
        return getattr(lib_lat, "lattice_join", None), getattr(lib_lat, "lattice_meet", None)
    return getattr(lib_lat, "join", None), getattr(lib_lat, "meet", None)


def _lib_or_view_op(
    view: _LatticeView,
    func: Any,
    raw_elems: Sequence[Any],
    i: int,
    j: int,
    left: Any,
    right: Any,
    *,
    join: bool,
) -> Any:
    if callable(func) and i < len(raw_elems) and j < len(raw_elems):
        raw = view._lib_call(func, raw_elems[i], raw_elems[j])
        if raw is not None:
            wrapped = view._wrap_lib_element(raw)
            if any(_elements_equal(wrapped, element) for element in view.universe()):
                return wrapped
    if join:
        return view._element_join(left, right)
    return view._element_meet(left, right)


def _view_lattice_name(view: _LatticeView) -> str | None:
    base = view._algebra.name
    prefix = "Con" if isinstance(view, ConLattice) else "Sub"
    if base:
        return f"{prefix}({base})"
    return prefix


def _require_lattice_algebra(lattice: Algebra) -> None:
    join_op, meet_op = _lattice_ops(lattice)
    universe = lattice.universe
    labels = set(universe)
    for x in universe:
        if join_op(x, x) != x or meet_op(x, x) != x:
            raise ValueError("covering relation does not define a lattice")
        _checkpoint()
    for a in universe:
        for b in universe:
            joined = join_op(a, b)
            met = meet_op(a, b)
            if joined not in labels or met not in labels:
                raise ValueError("covering relation does not define a lattice")
            if meet_op(a, joined) != a or join_op(a, met) != a:
                raise ValueError("covering relation does not define a lattice")
            if a != b and meet_op(a, b) == a and meet_op(b, a) == b:
                raise ValueError("covering relation is not a partial order")
        _checkpoint()


def _algebra_from_basic_lattice(
    basic: Any,
    universe: Sequence[Any],
    *,
    name: str | None,
) -> Algebra:
    labels = tuple(universe)
    raw = _call(basic.as_indexed_algebra)
    indexed = Algebra.from_uacalc_lib(raw)
    n = len(labels)
    if n != indexed.cardinality():
        raise ValueError("lattice universe size does not match the constructed lattice")
    join_op = indexed.op("join")
    meet_op = indexed.op("meet")
    join_tbl = [[labels[join_op(i, j)] for j in range(n)] for i in range(n)]
    meet_tbl = [[labels[meet_op(i, j)] for j in range(n)] for i in range(n)]
    lat_name = name if name is not None else (indexed.name or None)
    return _call(Algebra, labels, {"join": join_tbl, "meet": meet_tbl}, name=lat_name)


def _normalize_upper_covers(
    labels: tuple[Any, ...],
    upper_covers: Mapping[Any, Iterable[Any]] | Sequence[Iterable[Any]],
) -> list[list[int]]:
    if isinstance(upper_covers, Mapping):
        keyed = {_label_key(key): value for key, value in upper_covers.items()}
        result: list[list[int]] = []
        for label in labels:
            raw = keyed.get(_label_key(label), ())
            result.append(
                [_require_strict_label(c, labels, what="upper cover") for c in raw]
            )
        return result
    if len(upper_covers) != len(labels):
        raise ValueError("upper_covers sequence must align with the universe")
    result = []
    for raw in upper_covers:
        result.append(
            [_require_strict_label(c, labels, what="upper cover") for c in raw]
        )
    return result


def _looks_like_pairs(relation: Any) -> bool:
    if isinstance(relation, Mapping) or isinstance(relation, (str, bytes)):
        return False
    if not isinstance(relation, Sequence) or not relation:
        return False
    first = relation[0]
    return isinstance(first, tuple) and len(first) == 2


def _meet_congruences(left: Congruence, right: Congruence) -> Congruence:
    blocks = []
    for block_a in left.blocks:
        keys_a = _strict_keyset(block_a)
        for block_b in right.blocks:
            keys_b = _strict_keyset(block_b)
            shared = keys_a.intersection(keys_b)
            if shared:
                blocks.append(frozenset(x for x in block_a if _label_key(x) in shared))
    return Congruence(blocks)


def _join_congruences(left: Congruence, right: Congruence) -> Congruence:
    parent: dict[tuple[Any, Any], tuple[Any, Any]] = {}
    originals: dict[tuple[Any, Any], Any] = {}

    def find(item: tuple[Any, Any]) -> tuple[Any, Any]:
        parent.setdefault(item, item)
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    def union(a: tuple[Any, Any], b: tuple[Any, Any]) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    labels: list[Any] = []
    for cong in (left, right):
        for block in cong.blocks:
            items = list(block)
            labels.extend(items)
            root = _label_key(items[0])
            originals[root] = items[0]
            for item in items:
                key = _label_key(item)
                originals[key] = item
                union(root, key)
    grouped: dict[tuple[Any, Any], set[Any]] = {}
    for item in labels:
        grouped.setdefault(find(_label_key(item)), set()).add(item)
    return Congruence(grouped.values())


def _covers_from_leq_pairs(
    labels: tuple[Any, ...],
    pairs: Sequence[tuple[Any, Any]],
) -> dict[Any, list[Any]]:
    leq_set: set[tuple[tuple[Any, Any], tuple[Any, Any]]] = {
        (_label_key(x), _label_key(x)) for x in labels
    }
    for a, b in pairs:
        _require_strict_label(a, labels, what="poset element")
        _require_strict_label(b, labels, what="poset element")
        leq_set.add((_label_key(a), _label_key(b)))
    covers_map: dict[Any, list[Any]] = {x: [] for x in labels}
    for a in labels:
        for b in labels:
            if _labels_equal(a, b) or (_label_key(a), _label_key(b)) not in leq_set:
                continue
            if any(
                not _labels_equal(x, a)
                and not _labels_equal(x, b)
                and (_label_key(a), _label_key(x)) in leq_set
                and (_label_key(x), _label_key(b)) in leq_set
                for x in labels
            ):
                continue
            covers_map[a].append(b)
    return covers_map
