"""Congruence and subalgebra lattice views, plus standalone lattice tools.

``A.con()`` and ``A.sub()`` return lightweight views over :mod:`uacalc_lib`.
Calling :meth:`ConLattice.lat` or :meth:`SubLattice.lat` produces a plain
lattice :class:`~uacalc.algebra.Algebra` with ``join`` and ``meet``, so every
function in this module works uniformly on congruence lattices, subalgebra
lattices, and arbitrary lattices.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import Any

from uacalc._bridge import get_lib, lib_call, translate_lib_exception
from uacalc._universe import label_index_map, require_in_universe
from uacalc.algebra import Algebra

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


def _call(func, /, *args, **kwargs):
    """Call a library entry point, translating native and org-shim limit errors."""
    try:
        return lib_call(func, *args, **kwargs)
    except MemoryError as exc:
        if type(exc) is MemoryError:
            raise
        translated = translate_lib_exception(MemoryError(str(exc)))
        if type(translated) is not MemoryError:
            raise translated from exc
        raise
    except TimeoutError as exc:
        if type(exc) is TimeoutError:
            raise
        translated = translate_lib_exception(TimeoutError(str(exc)))
        if type(translated) is not TimeoutError:
            raise translated from exc
        raise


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
        seen: set[Any] = set()
        for block in blocks:
            frozen = frozenset(block)
            if not frozen:
                raise ValueError("congruence blocks must be non-empty")
            overlap = seen.intersection(frozen)
            if overlap:
                raise ValueError(f"congruence blocks overlap at {next(iter(overlap))!r}")
            seen.update(frozen)
            normalized.append(frozen)
        if not normalized:
            raise ValueError("congruence must have at least one block")
        self._blocks = tuple(sorted(normalized, key=_block_sort_key))

    @property
    def blocks(self) -> tuple[frozenset[Any], ...]:
        return self._blocks

    def related(self, a: Any, b: Any) -> bool:
        """Return whether ``a`` and ``b`` lie in the same block."""
        for block in self._blocks:
            if a in block:
                return b in block
        return False

    def __iter__(self) -> Iterator[frozenset[Any]]:
        return iter(self._blocks)

    def __len__(self) -> int:
        return len(self._blocks)

    def __contains__(self, item: object) -> bool:
        if isinstance(item, frozenset):
            return item in self._blocks
        return any(item in block for block in self._blocks)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Congruence):
            return self._blocks == other._blocks
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self._blocks)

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
        return (a, b) in self._pairs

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

    def cardinality(self) -> int:
        return _call(self._lib_lattice().cardinality)

    def __len__(self) -> int:
        return self.cardinality()

    def universe(self) -> tuple[Any, ...]:
        if self._universe_cache is None:
            self._universe_cache = tuple(
                self._wrap_lib_element(elem) for elem in _call(self._lib_lattice().universe)
            )
        return self._universe_cache

    def zero(self) -> Any:
        return self._wrap_lib_element(_call(self._lib_lattice().zero))

    def one(self) -> Any:
        return self._wrap_lib_element(_call(self._lib_lattice().one))

    def __iter__(self) -> Iterator[Any]:
        return iter(self.universe())

    def __contains__(self, item: object) -> bool:
        try:
            wrapped = self._coerce_element(item)
        except (TypeError, ValueError):
            return False
        return wrapped in self.universe()

    def join(self, a: Any, b: Any) -> Any:
        return self._from_lat_label(join(self.lat(), self._lat_label(a), self._lat_label(b)))

    def meet(self, a: Any, b: Any) -> Any:
        return self._from_lat_label(meet(self.lat(), self._lat_label(a), self._lat_label(b)))

    def leq(self, a: Any, b: Any) -> bool:
        return leq(self.lat(), self._lat_label(a), self._lat_label(b))

    def join_irreducibles(self) -> tuple[Any, ...]:
        return self._map_lat_labels(join_irreducibles(self.lat()))

    def meet_irreducibles(self) -> tuple[Any, ...]:
        return self._map_lat_labels(meet_irreducibles(self.lat()))

    def atoms(self) -> tuple[Any, ...]:
        return self._map_lat_labels(atoms(self.lat()))

    def coatoms(self) -> tuple[Any, ...]:
        return self._map_lat_labels(coatoms(self.lat()))

    def is_distributive(self) -> bool:
        return is_distributive(self.lat())

    def is_modular(self) -> bool:
        return is_modular(self.lat())

    def lat(self) -> Algebra:
        """Return a plain lattice algebra with integer labels ``0 .. n-1``."""
        if self._lat_algebra is None:
            elements = self.universe()
            labels = tuple(range(len(elements)))
            self._lat_elements = elements
            self._lat_algebra = _lattice_algebra_from_view(self, labels)
        return self._lat_algebra

    def _map_lat_labels(self, labels: Sequence[Any]) -> tuple[Any, ...]:
        return tuple(self._from_lat_label(label) for label in labels)

    def _lat_label(self, element: Any) -> int:
        wrapped = self._coerce_element(element)
        elements = self._lat_elements if self._lat_elements is not None else self.universe()
        try:
            return elements.index(wrapped)
        except ValueError as exc:
            raise ValueError(f"{wrapped!r} is not an element of this lattice") from exc

    def _from_lat_label(self, label: Any) -> Any:
        self.lat()
        assert self._lat_elements is not None
        index = require_in_universe(
            label, index=label_index_map(self.lat().universe), what="lattice element"
        )
        return self._lat_elements[index]

    def _lib_lattice(self) -> Any:
        if self._lib is None:
            self._lib = self._make_lib_lattice()
        return self._lib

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

    def congruences(self) -> tuple[Congruence, ...]:
        return self.universe()  # type: ignore[return-value]

    def cg(self, a: Any, b: Any) -> Congruence:
        """Principal congruence generated by identifying labels ``a`` and ``b``."""
        i = _label_index(self._algebra, a, what="congruence generator")
        j = _label_index(self._algebra, b, what="congruence generator")
        return self._wrap_lib_element(_call(self._lib_lattice().cg, i, j))

    def tg(self, a: Any, b: Any) -> Tolerance:
        """Principal tolerance generated by the pair of labels ``(a, b)``."""
        i = _label_index(self._algebra, a, what="tolerance generator")
        j = _label_index(self._algebra, b, what="tolerance generator")
        raw = _call(self._lib_lattice().tg, i, j)
        return _tolerance_from_lib(self._algebra.universe, raw)

    def commutator(self, s: Any, t: Any) -> Congruence:
        """Commutator ``[S, T]`` of two congruences or tolerances."""
        rel_s = _as_lib_relation(self._algebra, s)
        rel_t = _as_lib_relation(self._algebra, t)
        raw = _call(self._lib_lattice().commutator, rel_s, rel_t)
        return self._wrap_lib_element(raw)

    def centralizes(self, s: Any, t: Any, delta: Any) -> bool:
        """Return whether ``S`` centralizes ``T`` modulo ``delta``."""
        rel_s = _as_lib_relation(self._algebra, s)
        rel_t = _as_lib_relation(self._algebra, t)
        part = _as_lib_partition(self._algebra, delta)
        return bool(_call(self._lib_lattice().centralizes, rel_s, rel_t, part))

    def is_congruence_distributive(self) -> bool:
        return self.is_distributive()

    def is_simple(self) -> bool:
        """Return whether the algebra is simple (``|Con(A)| = 2``)."""
        return self.cardinality() == 2

    def is_subdirectly_irreducible(self) -> bool:
        """Return whether ``Con(A)`` has a unique atom (a monolith)."""
        return len(self.atoms()) == 1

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

    def subuniverses(self) -> tuple[frozenset[Any], ...]:
        return self.universe()  # type: ignore[return-value]

    def sg(self, gens: Iterable[Any]) -> frozenset[Any]:
        """Subuniverse generated by ``gens`` (universe labels of ``A``)."""
        indices = [
            _label_index(self._algebra, g, what="subuniverse generator") for g in gens
        ]
        raw = _call(self._lib_lattice().sg, indices)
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


def as_lattice(obj: Any) -> Algebra:
    """Return a lattice :class:`~uacalc.algebra.Algebra` for ``obj``.

    Congruence and subalgebra views are converted with :meth:`~_LatticeView.lat`.
    An algebra that already has ``join`` and ``meet`` is returned unchanged.
    """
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


def join(lattice: Any, a: Any, b: Any) -> Any:
    """Join of two lattice elements."""
    view = _view(lattice)
    if view is not None:
        return view.join(a, b)
    lat_alg = as_lattice(lattice)
    join_op, _meet_op = _lattice_ops(lat_alg)
    return join_op(a, b)


def meet(lattice: Any, a: Any, b: Any) -> Any:
    """Meet of two lattice elements."""
    view = _view(lattice)
    if view is not None:
        return view.meet(a, b)
    lat_alg = as_lattice(lattice)
    _join_op, meet_op = _lattice_ops(lat_alg)
    return meet_op(a, b)


def leq(lattice: Any, a: Any, b: Any) -> bool:
    """Return whether ``a ≤ b`` in the lattice."""
    view = _view(lattice)
    if view is not None:
        return view.leq(a, b)
    return meet(lattice, a, b) == a


def join_irreducibles(lattice: Any) -> tuple[Any, ...]:
    """Join-irreducible elements (excluding the bottom)."""
    view = _view(lattice)
    if view is not None:
        return view.join_irreducibles()
    lat_alg = as_lattice(lattice)
    _checkpoint_force()
    elems = lat_alg.universe
    bot = _bottom(lat_alg)
    result: list[Any] = []
    for x in elems:
        if x == bot:
            continue
        lowers = [y for y in elems if y != x and leq(lat_alg, y, x)]
        if not lowers:
            result.append(x)
            continue
        join_of_lowers = lowers[0]
        for y in lowers[1:]:
            join_of_lowers = join(lat_alg, join_of_lowers, y)
        if join_of_lowers != x:
            result.append(x)
        _checkpoint()
    return tuple(result)


def meet_irreducibles(lattice: Any) -> tuple[Any, ...]:
    """Meet-irreducible elements (excluding the top)."""
    view = _view(lattice)
    if view is not None:
        return view.meet_irreducibles()
    lat_alg = as_lattice(lattice)
    _checkpoint_force()
    elems = lat_alg.universe
    top = _top(lat_alg)
    result: list[Any] = []
    for x in elems:
        if x == top:
            continue
        uppers = [y for y in elems if y != x and leq(lat_alg, x, y)]
        if not uppers:
            result.append(x)
            continue
        meet_of_uppers = uppers[0]
        for y in uppers[1:]:
            meet_of_uppers = meet(lat_alg, meet_of_uppers, y)
        if meet_of_uppers != x:
            result.append(x)
        _checkpoint()
    return tuple(result)


def atoms(lattice: Any) -> tuple[Any, ...]:
    """Atoms: elements that cover the bottom."""
    view = _view(lattice)
    if view is not None:
        return view.atoms()
    lat_alg = as_lattice(lattice)
    bot = _bottom(lat_alg)
    return tuple(x for x in lat_alg.universe if _covers(lat_alg, bot, x))


def coatoms(lattice: Any) -> tuple[Any, ...]:
    """Coatoms: elements covered by the top."""
    view = _view(lattice)
    if view is not None:
        return view.coatoms()
    lat_alg = as_lattice(lattice)
    top = _top(lat_alg)
    return tuple(x for x in lat_alg.universe if _covers(lat_alg, x, top))


def upper_covers(lattice: Any, element: Any) -> tuple[Any, ...]:
    """Elements that cover ``element``."""
    view = _view(lattice)
    if view is not None:
        label = view._lat_label(element)
        return tuple(view._from_lat_label(x) for x in upper_covers(view.lat(), label))
    lat_alg = as_lattice(lattice)
    _require_element(lat_alg, element)
    return tuple(x for x in lat_alg.universe if _covers(lat_alg, element, x))


def lower_covers(lattice: Any, element: Any) -> tuple[Any, ...]:
    """Elements covered by ``element``."""
    view = _view(lattice)
    if view is not None:
        label = view._lat_label(element)
        return tuple(view._from_lat_label(x) for x in lower_covers(view.lat(), label))
    lat_alg = as_lattice(lattice)
    _require_element(lat_alg, element)
    return tuple(x for x in lat_alg.universe if _covers(lat_alg, x, element))


def order(lattice: Any) -> tuple[tuple[Any, Any], ...]:
    """All pairs ``(a, b)`` with ``a ≤ b``."""
    view = _view(lattice)
    if view is not None:
        return tuple(
            (view._from_lat_label(a), view._from_lat_label(b))
            for a, b in order(view.lat())
        )
    lat_alg = as_lattice(lattice)
    elems = lat_alg.universe
    pairs: list[tuple[Any, Any]] = []
    for a in elems:
        for b in elems:
            if leq(lat_alg, a, b):
                pairs.append((a, b))
        _checkpoint()
    return tuple(pairs)


def covers(lattice: Any) -> tuple[tuple[Any, Any], ...]:
    """Covering pairs ``(a, b)`` where ``b`` covers ``a``."""
    view = _view(lattice)
    if view is not None:
        return tuple(
            (view._from_lat_label(a), view._from_lat_label(b))
            for a, b in covers(view.lat())
        )
    lat_alg = as_lattice(lattice)
    elems = lat_alg.universe
    pairs: list[tuple[Any, Any]] = []
    for a in elems:
        for b in elems:
            if _covers(lat_alg, a, b):
                pairs.append((a, b))
        _checkpoint()
    return tuple(pairs)


def hasse_edges(lattice: Any) -> tuple[tuple[Any, Any], ...]:
    """Hasse-diagram edges, as covering pairs ``(lower, upper)``."""
    return covers(lattice)


def is_distributive(lattice: Any) -> bool:
    """Return whether the lattice satisfies the distributive law."""
    lat_alg = as_lattice(lattice)
    _checkpoint_force()
    elems = lat_alg.universe
    for a in elems:
        for b in elems:
            for c in elems:
                left = meet(lat_alg, a, join(lat_alg, b, c))
                right = join(lat_alg, meet(lat_alg, a, b), meet(lat_alg, a, c))
                if left != right:
                    return False
            _checkpoint()
    return True


def is_modular(lattice: Any) -> bool:
    """Return whether the lattice satisfies the modular law."""
    lat_alg = as_lattice(lattice)
    _checkpoint_force()
    elems = lat_alg.universe
    for a in elems:
        for b in elems:
            for c in elems:
                if not leq(lat_alg, a, c):
                    continue
                left = join(lat_alg, a, meet(lat_alg, b, c))
                right = meet(lat_alg, join(lat_alg, a, b), c)
                if left != right:
                    return False
            _checkpoint()
    return True


def is_upper_semimodular(lattice: Any) -> bool:
    """Return whether the lattice is upper semimodular."""
    lat_alg = as_lattice(lattice)
    _checkpoint_force()
    elems = lat_alg.universe
    for a in elems:
        for b in elems:
            meet_ab = meet(lat_alg, a, b)
            if _covers(lat_alg, meet_ab, a) and not _covers(lat_alg, b, join(lat_alg, a, b)):
                return False
        _checkpoint()
    return True


def is_lower_semimodular(lattice: Any) -> bool:
    """Return whether the lattice is lower semimodular."""
    return is_upper_semimodular(dual(lattice))


def is_semimodular(lattice: Any) -> bool:
    """Alias for :func:`is_upper_semimodular`."""
    return is_upper_semimodular(lattice)


def dual(lattice: Any) -> Algebra:
    """Return the dual lattice, with ``join`` and ``meet`` swapped."""
    lat_alg = as_lattice(lattice)
    join_op, meet_op = _lattice_ops(lat_alg)
    universe = lat_alg.universe
    name = lat_alg.name
    dual_name = f"{name}^d" if name else None
    return Algebra(
        universe,
        {
            "join": _binary_table(universe, meet_op),
            "meet": _binary_table(universe, join_op),
        },
        name=dual_name,
    )


def from_covers(
    universe: Sequence[Any],
    upper_covers: Mapping[Any, Iterable[Any]] | Sequence[Iterable[Any]],
    *,
    name: str | None = None,
) -> Algebra:
    """Build a lattice algebra from a universe and upper covering relation."""
    labels = tuple(universe)
    index = label_index_map(labels)
    covers_by_index = _normalize_upper_covers(labels, index, upper_covers)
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
) -> Algebra:
    """Build a lattice from a poset given as covers or as comparable pairs.

    ``relation`` may be the same covering data accepted by :func:`from_covers`,
    or a sequence of pairs ``(a, b)`` meaning ``a ≤ b``.
    """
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
    return require_in_universe(label, index=label_index_map(algebra.universe), what=what)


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
    labels = set(universe)
    for block in cong.blocks:
        missing = [x for x in block if x not in labels]
        if missing:
            raise ValueError(f"congruence label {missing[0]!r} is not in the universe")
    covered = set().union(*cong.blocks) if cong.blocks else set()
    if covered != labels:
        raise ValueError("congruence blocks must partition the algebra universe")
    return cong


def _coerce_subuniverse(universe: Sequence[Any], item: object) -> frozenset[Any]:
    if isinstance(item, (str, bytes)) or not isinstance(item, Iterable):
        raise TypeError("expected a subuniverse as a set of labels")
    labels = frozenset(item)
    index = label_index_map(universe)
    for label in labels:
        require_in_universe(label, index=index, what="subuniverse element")
    return labels


def _as_lib_partition(algebra: Algebra, item: Any) -> Any:
    cong = _coerce_congruence(algebra.universe, item)
    return _partition_from_congruence(algebra.universe, cong)


def _as_lib_relation(algebra: Algebra, item: Any) -> Any:
    lib = get_lib()
    n = len(algebra.universe)
    index = label_index_map(algebra.universe)
    relation = lib.alg.BasicBinaryRelation(n)
    if isinstance(item, Tolerance):
        pairs = item.pairs
        for a, b in pairs:
            i = require_in_universe(a, index=index, what="relation element")
            j = require_in_universe(b, index=index, what="relation element")
            relation.add(i, j)
        return relation
    partition = _as_lib_partition(algebra, item)
    return partition.to_binary_relation()


def _partition_from_congruence(universe: Sequence[Any], cong: Congruence) -> Any:
    index = label_index_map(universe)
    n = len(universe)
    array = [0] * n
    seen = 0
    for block in cong.blocks:
        idxs = sorted(require_in_universe(x, index=index, what="congruence label") for x in block)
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


def _bottom(lattice: Algebra) -> Any:
    elems = lattice.universe
    candidate = elems[0]
    for x in elems[1:]:
        candidate = meet(lattice, candidate, x)
    return candidate


def _top(lattice: Algebra) -> Any:
    elems = lattice.universe
    candidate = elems[0]
    for x in elems[1:]:
        candidate = join(lattice, candidate, x)
    return candidate


def _covers(lattice: Algebra, lower: Any, upper: Any) -> bool:
    if lower == upper or not leq(lattice, lower, upper):
        return False
    for x in lattice.universe:
        if x != lower and x != upper and leq(lattice, lower, x) and leq(lattice, x, upper):
            return False
    return True


def _require_element(lattice: Algebra, element: Any) -> None:
    require_in_universe(
        element, index=label_index_map(lattice.universe), what="lattice element"
    )


def _binary_table(universe: Sequence[Any], op: Any) -> list[list[Any]]:
    return [[op(a, b) for b in universe] for a in universe]


def _lattice_algebra_from_view(view: _LatticeView, labels: tuple[int, ...]) -> Algebra:
    _checkpoint_force()
    elements = view.universe()
    n = len(labels)
    if len(elements) != n:
        raise ValueError("lattice universe size changed while converting to a lattice algebra")
    lib_lat = view._lib_lattice()
    raw_elems = list(_call(lib_lat.universe))
    join_fn, meet_fn = _lib_join_meet(view, lib_lat)
    join_tbl: list[list[int]] = []
    meet_tbl: list[list[int]] = []
    for i, left in enumerate(elements):
        join_row: list[int] = []
        meet_row: list[int] = []
        for j, right in enumerate(elements):
            joined = _lib_or_view_op(view, join_fn, raw_elems, i, j, left, right, join=True)
            met = _lib_or_view_op(view, meet_fn, raw_elems, i, j, left, right, join=False)
            join_row.append(elements.index(joined))
            meet_row.append(elements.index(met))
        join_tbl.append(join_row)
        meet_tbl.append(meet_row)
        _checkpoint()
    return Algebra(labels, {"join": join_tbl, "meet": meet_tbl}, name=_view_lattice_name(view))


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
        raw = _call(func, raw_elems[i], raw_elems[j])
        if raw is not None:
            wrapped = view._wrap_lib_element(raw)
            if wrapped in view.universe():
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
    return Algebra(labels, {"join": join_tbl, "meet": meet_tbl}, name=lat_name)


def _normalize_upper_covers(
    labels: tuple[Any, ...],
    index: dict[Any, int],
    upper_covers: Mapping[Any, Iterable[Any]] | Sequence[Iterable[Any]],
) -> list[list[int]]:
    if isinstance(upper_covers, Mapping):
        result: list[list[int]] = []
        for label in labels:
            raw = upper_covers.get(label, ())
            result.append(
                [
                    require_in_universe(c, index=index, what="upper cover")
                    for c in raw
                ]
            )
        return result
    if len(upper_covers) != len(labels):
        raise ValueError("upper_covers sequence must align with the universe")
    result = []
    for raw in upper_covers:
        result.append(
            [require_in_universe(c, index=index, what="upper cover") for c in raw]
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
    blocks = [
        block_a & block_b
        for block_a in left.blocks
        for block_b in right.blocks
        if block_a & block_b
    ]
    return Congruence(blocks)


def _join_congruences(left: Congruence, right: Congruence) -> Congruence:
    parent: dict[Any, Any] = {}

    def find(item: Any) -> Any:
        parent.setdefault(item, item)
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    def union(a: Any, b: Any) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    labels: list[Any] = []
    for cong in (left, right):
        for block in cong.blocks:
            items = list(block)
            labels.extend(items)
            root = items[0]
            for item in items[1:]:
                union(root, item)
    grouped: dict[Any, set[Any]] = {}
    for item in labels:
        grouped.setdefault(find(item), set()).add(item)
    return Congruence(grouped.values())


def _covers_from_leq_pairs(
    labels: tuple[Any, ...],
    pairs: Sequence[tuple[Any, Any]],
) -> dict[Any, list[Any]]:
    index = label_index_map(labels)
    leq_set: set[tuple[Any, Any]] = {(x, x) for x in labels}
    for a, b in pairs:
        require_in_universe(a, index=index, what="poset element")
        require_in_universe(b, index=index, what="poset element")
        leq_set.add((a, b))
    covers_map: dict[Any, list[Any]] = {x: [] for x in labels}
    for a in labels:
        for b in labels:
            if a == b or (a, b) not in leq_set:
                continue
            if any(
                x != a and x != b and (a, x) in leq_set and (x, b) in leq_set
                for x in labels
            ):
                continue
            covers_map[a].append(b)
    return covers_map
