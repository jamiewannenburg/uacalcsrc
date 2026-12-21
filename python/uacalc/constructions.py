"""Universal-algebra constructions for :mod:`uacalc`.

Functional constructors live here. :class:`~uacalc.algebra.Algebra` operators
and convenience methods delegate to these functions so there is a single
implementation of each construction.

Universe labels follow UACalc indexing:

* products and powers use tuples in Horner index order (the first coordinate
  varies fastest), matching Java ``ProductAlgebra.getElement``;
* quotients use the parent labels of congruence-block representatives, in
  representative-index order;
* subalgebras keep parent labels, ordered by parent index.

``Algebra`` and ``Operation`` use identity equality (the Python default).
Compare universes and operation tables when structural equality is needed.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from uacalc._bridge import get_lib, lib_call
from uacalc._universe import (
    label_in_index,
    label_index_map,
    require_in_universe,
    universes_equal,
    validate_universe,
)
from uacalc.algebra import Algebra
from uacalc.errors import SizeLimitError
from uacalc.limits import _UNSET, call_limits
from uacalc.operation import Operation

__all__ = [
    "homomorphic_image",
    "power",
    "product",
    "quotient",
    "reduct",
    "subalgebra",
    "subdirect_product",
]

_I32_MAX = (1 << 31) - 1


def _require_algebra(obj: Any, *, what: str = "algebra") -> Algebra:
    if not isinstance(obj, Algebra):
        raise TypeError(f"{what} must be an Algebra, got {type(obj).__name__}")
    return obj


def _enforce_construction_limits(cardinality: int) -> None:
    """Honor the active element/time budgets for a constructed algebra."""
    lib = get_lib()
    lib_call(lib.checkpoint_force)
    limit = lib.get_element_limit()
    if limit is not None and cardinality > int(limit):
        raise SizeLimitError(
            f"element limit exceeded: kept {cardinality} elements, limit {limit}",
            kind="element",
            current=cardinality,
            limit=limit,
        )


def _guard_table_sizes(cardinality: int, arities: Iterable[int], *, what: str) -> None:
    """Reject constructions whose operation tables cannot fit UACalc i32 tables."""
    if cardinality < 0:
        raise SizeLimitError(f"{what} has unknown cardinality")
    for arity in arities:
        table_len = 1 if arity <= 0 else cardinality**arity
        if table_len > _I32_MAX:
            raise SizeLimitError(
                f"{what} operation table length {table_len} exceeds the UACalc "
                f"integer size limit"
            )


def _check_similar(algebras: Sequence[Algebra]) -> tuple[str, ...]:
    if not algebras:
        raise ValueError("need at least one algebra")
    names = tuple(algebras[0].operations)
    expected = {name: op.arity for name, op in algebras[0].operations.items()}
    for i, alg in enumerate(algebras[1:], start=1):
        got = {name: op.arity for name, op in alg.operations.items()}
        if got != expected:
            raise ValueError(
                "algebras have incompatible similarity types: "
                f"factor 0 has {sorted(expected.items())!r}, "
                f"factor {i} has {sorted(got.items())!r}"
            )
    return names


def _basic_algebra_type() -> Any:
    return get_lib().alg.BasicAlgebra


def _aligned_basic(algebra: Algebra, names: Sequence[str]) -> Any:
    """Return a BasicAlgebra whose operations follow ``names`` order."""
    raw = algebra.small_algebra()
    current = [op.symbol().name() for op in raw.operations()]
    if current == list(names):
        return raw
    by_name = {op.symbol().name(): op for op in raw.operations()}
    try:
        ordered = [by_name[name] for name in names]
    except KeyError as exc:
        raise ValueError(f"algebra is missing operation {exc.args[0]!r}") from exc
    BasicAlgebra = _basic_algebra_type()
    return BasicAlgebra(raw.name(), list(algebra.universe), ordered)


def _algebra_from_basic(
    basic: Any,
    universe: Sequence[Any],
    *,
    name: str | None,
) -> Algebra:
    """Wrap a table-backed BasicAlgebra with user-facing universe labels."""
    u = validate_universe(universe)
    card = int(lib_call(basic.cardinality))
    _enforce_construction_limits(card)
    if card != len(u):
        raise ValueError(
            f"universe length {len(u)} does not match algebra cardinality "
            f"{card}"
        )
    index = label_index_map(u)
    op_map: dict[str, Operation] = {}
    for lib_op in lib_call(basic.operations):
        if not hasattr(lib_op, "int_value_at"):
            raise TypeError(
                f"lib operation {lib_op!r} does not support int_value_at; "
                "convert the algebra to BasicAlgebra before wrapping"
            )
        op_name = lib_op.symbol().name()
        if op_name in op_map:
            raise ValueError(f"duplicate operation name {op_name!r} from lib algebra")
        op_map[op_name] = Operation._from_lib(op_name, u, index, lib_op)

    raw_name = name
    if raw_name is None:
        lib_name = lib_call(basic.name) if hasattr(basic, "name") else ""
        raw_name = lib_name if lib_name else None

    BasicAlgebra = _basic_algebra_type()
    labeled = BasicAlgebra(
        raw_name if raw_name is not None else "",
        list(u),
        [op.to_uacalc_lib() for op in op_map.values()],
    )
    return Algebra._assemble(u, op_map, name=raw_name, raw=labeled)


def _default_product_name(algebras: Sequence[Algebra], name: str | None) -> str | None:
    if name is not None:
        return name
    labels = [alg.name for alg in algebras]
    if all(labels):
        return " x ".join(str(label) for label in labels)
    return None


def _horner_tuple_universe(
    factors: Sequence[Algebra],
    element_tuple: Callable[[int], Sequence[int]],
    cardinality: int,
) -> tuple[tuple[Any, ...], ...]:
    labels: list[tuple[Any, ...]] = []
    for k in range(cardinality):
        idxs = element_tuple(k)
        labels.append(tuple(factors[i].universe[int(idxs[i])] for i in range(len(factors))))
    return tuple(labels)


def product(
    *algebras: Algebra,
    name: str | None = None,
    timeout: Any = _UNSET,
    memory_mb: Any = _UNSET,
    max_size: Any = _UNSET,
) -> Algebra:
    """Direct product of two or more similar algebras.

    Elements are tuples of factor labels in UACalc Horner index order.

    ``timeout``, ``memory_mb``, and ``max_size`` apply cooperative limits to this
    call only. Omit a parameter to inherit the current thread limit. Pass
    ``None`` to clear that dimension for this call.
    """
    if len(algebras) < 2:
        raise ValueError("product requires at least two algebras")
    factors = tuple(_require_algebra(alg, what="product factor") for alg in algebras)
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        # Reading operations can materialize deferred free algebras.
        names = _check_similar(factors)
        lib = get_lib()
        sizes = [alg.cardinality() for alg in factors]
        card = lib_call(lib.alg.ProductAlgebra.calc_card, sizes)
        if card < 0:
            raise SizeLimitError(
                "product cardinality exceeds the UACalc integer size limit"
            )
        _enforce_construction_limits(card)
        _guard_table_sizes(
            card,
            (op.arity for op in factors[0].operations.values()),
            what="product",
        )
        aligned = [_aligned_basic(alg, names) for alg in factors]
        prod_name = _default_product_name(factors, name) or ""
        raw = lib_call(lib.alg.ProductAlgebra, prod_name, aligned)
        basic = lib_call(raw.to_basic_algebra)
        universe = _horner_tuple_universe(
            factors,
            lambda k: lib_call(raw.get_element_tuple, k),
            lib_call(raw.cardinality),
        )
        return _algebra_from_basic(basic, universe, name=name if name is not None else (prod_name or None))


def power(
    algebra: Algebra,
    n: int,
    name: str | None = None,
    *,
    timeout: Any = _UNSET,
    memory_mb: Any = _UNSET,
    max_size: Any = _UNSET,
) -> Algebra:
    """Direct power ``algebra ** n`` for an integer ``n >= 1``.

    Elements are ``n``-tuples of labels in UACalc Horner index order.

    ``timeout``, ``memory_mb``, and ``max_size`` apply cooperative limits to this
    call only. Omit a parameter to inherit the current thread limit. Pass
    ``None`` to clear that dimension for this call.
    """
    alg = _require_algebra(algebra)
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError(f"power must be an int, got {type(n).__name__}")
    if n <= 0:
        raise ValueError(f"power must be a positive integer, got {n}")
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        lib = get_lib()
        card = lib_call(lib.alg.ProductAlgebra.calc_card, [alg.cardinality()] * n)
        if card < 0:
            raise SizeLimitError(
                "power cardinality exceeds the UACalc integer size limit"
            )
        _enforce_construction_limits(card)
        _guard_table_sizes(
            card,
            (op.arity for op in alg.operations.values()),
            what="power",
        )
        power_name = name
        if power_name is None and alg.name:
            power_name = f"{alg.name}^{n}"
        raw = lib_call(
            lib.alg.PowerAlgebra.new_with_name,
            power_name or "",
            alg.small_algebra(),
            n,
        )
        basic = lib_call(raw.to_basic_algebra)
        universe = _horner_tuple_universe(
            (alg,) * n,
            lambda k: lib_call(raw.get_element_tuple, k),
            lib_call(raw.cardinality),
        )
        return _algebra_from_basic(basic, universe, name=power_name)


def _is_lib_partition(obj: Any) -> bool:
    return (
        hasattr(obj, "universe_size")
        and hasattr(obj, "representatives")
        and hasattr(obj, "get_blocks")
        and not isinstance(obj, (str, bytes, Algebra))
    )


def _partition_from_blocks(blocks: Sequence[Sequence[int]], size: int) -> Any:
    arr = [-1] * size
    seen = [False] * size
    for block in blocks:
        if not block:
            raise ValueError("congruence blocks must be non-empty")
        members = sorted({int(i) for i in block})
        if len(members) != len(block):
            raise ValueError("congruence block contains duplicate indices")
        for i in members:
            if i < 0 or i >= size:
                raise ValueError(f"congruence index {i} is out of range for |A|={size}")
            if seen[i]:
                raise ValueError(f"congruence index {i} appears in more than one block")
            seen[i] = True
        rep = members[0]
        arr[rep] = -len(members)
        for i in members[1:]:
            arr[i] = rep
    if not all(seen):
        missing = [i for i, flag in enumerate(seen) if not flag]
        raise ValueError(f"congruence does not cover the universe; missing indices {missing}")
    Partition = get_lib().alg.Partition
    return lib_call(Partition, arr)


def _safe_blocks_from_array(array: Sequence[int], size: int) -> list[list[int]]:
    """Return partition blocks from a UACalc parent array, rejecting invalid arrays."""
    if len(array) != size:
        raise ValueError(
            f"partition universe size {len(array)} does not match |A|={size}"
        )
    roots: list[int] = []
    for start in range(size):
        seen: set[int] = set()
        i = start
        while True:
            if i < 0 or i >= size:
                raise ValueError(f"invalid partition parent index {i}")
            if i in seen:
                raise ValueError("invalid partition: parent array contains a cycle")
            seen.add(i)
            parent = int(array[i])
            if parent < 0:
                roots.append(i)
                break
            i = parent
    buckets: dict[int, list[int]] = {}
    for i, root in enumerate(roots):
        buckets.setdefault(root, []).append(i)
    return [buckets[root] for root in sorted(buckets)]


def _normalize_lib_partition(partition: Any, size: int) -> Any:
    try:
        array = list(partition.to_array())
    except Exception as exc:
        raise ValueError("invalid uacalc_lib Partition") from exc
    blocks = _safe_blocks_from_array(array, size)
    return _partition_from_blocks(blocks, size)


def _blocks_key(partition: Any) -> tuple[tuple[int, ...], ...]:
    blocks = [tuple(sorted(int(x) for x in block)) for block in partition.get_blocks()]
    return tuple(sorted(blocks))


def _partition_from_congruence(algebra: Algebra, congruence: Any) -> Any:
    size = algebra.cardinality()
    index = label_index_map(algebra.universe)
    Partition = get_lib().alg.Partition

    if isinstance(congruence, str):
        part = lib_call(Partition.from_string_with_length, congruence, size)
        if int(part.universe_size()) != size:
            raise ValueError(
                f"partition universe size {part.universe_size()} does not match |A|={size}"
            )
        return part

    if _is_lib_partition(congruence):
        if int(congruence.universe_size()) != size:
            raise ValueError(
                f"partition universe size {congruence.universe_size()} does not match |A|={size}"
            )
        return _normalize_lib_partition(congruence, size)

    if isinstance(congruence, Mapping):
        buckets: dict[Any, list[int]] = {}
        if len(congruence) != size:
            raise ValueError("congruence mapping must assign a block id to every element")
        for label, block_id in congruence.items():
            idx = require_in_universe(label, index=index, what="congruence label")
            try:
                hash(block_id)
            except TypeError as exc:
                raise TypeError(
                    f"congruence block id must be hashable, got {type(block_id).__name__}"
                ) from exc
            buckets.setdefault(block_id, []).append(idx)
        return _partition_from_blocks(list(buckets.values()), size)

    if isinstance(congruence, (str, bytes)) or not isinstance(congruence, Iterable):
        raise TypeError(
            "congruence must be a sequence of blocks, a mapping, a UACalc "
            "partition string, or a uacalc_lib Partition"
        )

    blocks: list[list[int]] = []
    for block in congruence:
        if isinstance(block, (str, bytes)) or not isinstance(block, Iterable):
            raise TypeError("each congruence block must be an iterable of universe labels")
        members = [
            require_in_universe(label, index=index, what="congruence label")
            for label in block
        ]
        blocks.append(members)
    return _partition_from_blocks(blocks, size)


def _assert_congruence(algebra: Algebra, partition: Any) -> None:
    CongruenceLattice = get_lib().alg.CongruenceLattice
    con = lib_call(CongruenceLattice, algebra.small_algebra())
    generated = lib_call(con.cg_partition, partition)
    if _blocks_key(generated) != _blocks_key(partition):
        raise ValueError("partition is not a congruence of the algebra")


def quotient(
    algebra: Algebra,
    congruence: Any,
    *,
    name: str | None = None,
    timeout: Any = _UNSET,
    memory_mb: Any = _UNSET,
    max_size: Any = _UNSET,
) -> Algebra:
    """Quotient of ``algebra`` by a congruence.

    ``congruence`` may be a sequence of blocks of labels, a mapping from labels
    to block ids, a UACalc partition string, or a ``uacalc_lib`` ``Partition``.
    Quotient elements are the parent labels of the block representatives.

    ``timeout``, ``memory_mb``, and ``max_size`` apply cooperative limits to this
    call only. Omit a parameter to inherit the current thread limit. Pass
    ``None`` to clear that dimension for this call.
    """
    alg = _require_algebra(algebra)
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        partition = _partition_from_congruence(alg, congruence)
        _assert_congruence(alg, partition)
        lib = get_lib()
        quot_name = name if name is not None else (alg.name or "")
        raw = lib_call(lib.alg.QuotientAlgebra, quot_name, alg.small_algebra(), partition)
        basic = lib_call(raw.to_basic_algebra)
        labels = tuple(alg.universe[int(rep)] for rep in lib_call(raw.representatives))
        return _algebra_from_basic(basic, labels, name=name if name is not None else alg.name)


def _as_label_sequence(algebra: Algebra, items: Any, *, what: str) -> list[Any]:
    if items is None:
        raise TypeError(f"{what} must be provided")
    index = label_index_map(algebra.universe)
    try:
        hash(items)
        hashable = True
    except TypeError:
        hashable = False
    if hashable and label_in_index(items, index):
        return [items]
    if isinstance(items, (str, bytes)) or not isinstance(items, Iterable):
        raise TypeError(f"{what} must be a universe label or an iterable of labels")
    return list(items)


def _subuniverse_indices(
    algebra: Algebra,
    generators: Any,
    *,
    closed: bool,
) -> list[int]:
    labels = _as_label_sequence(algebra, generators, what="generators")
    index = label_index_map(algebra.universe)
    gen_idx = [
        require_in_universe(label, index=index, what="generator") for label in labels
    ]
    # Unique, preserve no order requirement; Sg / Subalgebra sort internally.
    uniq = sorted(set(gen_idx))
    lib = get_lib()
    lattice = lib_call(lib.alg.SubalgebraLattice, algebra.small_algebra())
    generated = [int(i) for i in lib_call(lattice.sg, uniq).elements()]
    if closed:
        if not uniq:
            raise ValueError("subuniverse must not be empty")
        if generated != uniq:
            raise ValueError("generators are not a closed subuniverse")
        return uniq
    if not generated:
        raise ValueError(
            "generated subuniverse is empty; provide generators or constants"
        )
    return generated


def subalgebra(
    algebra: Algebra,
    generators: Any,
    *,
    closed: bool = False,
    name: str | None = None,
    timeout: Any = _UNSET,
    memory_mb: Any = _UNSET,
    max_size: Any = _UNSET,
) -> Algebra:
    """Subalgebra generated by ``generators``.

    By default ``generators`` is closed under the operations of ``algebra``.
    Pass ``closed=True`` when ``generators`` is already a subuniverse.
    Elements keep the parent labels, ordered by parent index.

    ``timeout``, ``memory_mb``, and ``max_size`` apply cooperative limits to this
    call only. Omit a parameter to inherit the current thread limit. Pass
    ``None`` to clear that dimension for this call.
    """
    alg = _require_algebra(algebra)
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        indices = _subuniverse_indices(alg, generators, closed=closed)
        lib = get_lib()
        sub_name = name if name is not None else (alg.name or "")
        raw = lib_call(lib.alg.Subalgebra, sub_name, alg.small_algebra(), indices)
        basic = lib_call(raw.to_basic_algebra)
        labels = tuple(alg.universe[int(i)] for i in lib_call(raw.get_subuniverse_array))
        return _algebra_from_basic(basic, labels, name=name if name is not None else alg.name)


def _operation_belongs_to(algebra: Algebra, op: Operation) -> bool:
    if op.name not in algebra.operations:
        return False
    expected = algebra.op(op.name)
    if op is expected:
        return True
    if op.arity != expected.arity or not universes_equal(op.universe, algebra.universe):
        return False
    from uacalc._horner import horner_argument_indices

    for idxs in horner_argument_indices(len(algebra.universe), op.arity):
        args = tuple(algebra.universe[i] for i in idxs)
        if op(*args) != expected(*args):
            return False
    return True


def _operation_names(algebra: Algebra, ops: Any) -> list[str]:
    if isinstance(ops, str):
        return [ops]
    if isinstance(ops, Operation):
        if ops.name not in algebra.operations:
            raise KeyError(f"no operation named {ops.name!r}")
        if not _operation_belongs_to(algebra, ops):
            raise ValueError(
                f"operation {ops.name!r} does not belong to this algebra"
            )
        return [ops.name]
    if isinstance(ops, (bytes,)) or not isinstance(ops, Iterable):
        raise TypeError("ops must be an operation name or an iterable of names")
    names: list[str] = []
    seen: set[str] = set()
    for item in ops:
        if isinstance(item, Operation):
            if item.name not in algebra.operations:
                raise KeyError(f"no operation named {item.name!r}")
            if not _operation_belongs_to(algebra, item):
                raise ValueError(
                    f"operation {item.name!r} does not belong to this algebra"
                )
            op_name = item.name
        else:
            op_name = str(item)
        if op_name in seen:
            raise ValueError(f"duplicate reduct operation name {op_name!r}")
        seen.add(op_name)
        names.append(op_name)
    return names


def reduct(algebra: Algebra, ops: Any, *, name: str | None = None) -> Algebra:
    """Reduct of ``algebra`` to the named operations.

    Phase 2 selects existing operations by name. Term-defined reducts belong
    to the later term layer. The universe is unchanged.
    """
    alg = _require_algebra(algebra)
    names = _operation_names(alg, ops)
    selected: list[Operation] = []
    for op_name in names:
        selected.append(alg.op(op_name))
    reduct_name = name if name is not None else alg.name
    return Algebra(alg.universe, selected, name=reduct_name)


def _as_product_tuple(label: Any, n_factors: int) -> tuple[Any, ...]:
    if not isinstance(label, tuple) or len(label) != n_factors:
        raise ValueError(
            f"subdirect generator {label!r} must be a tuple of length {n_factors}"
        )
    return label


def subdirect_product(
    *algebras: Algebra,
    generators: Any,
    name: str | None = None,
    timeout: Any = _UNSET,
    memory_mb: Any = _UNSET,
    max_size: Any = _UNSET,
) -> Algebra:
    """Subdirect product: a subalgebra of the direct product that projects onto each factor.

    ``timeout``, ``memory_mb``, and ``max_size`` apply cooperative limits to this
    call only. Omit a parameter to inherit the current thread limit. Pass
    ``None`` to clear that dimension for this call.
    """
    if len(algebras) < 2:
        raise ValueError("subdirect_product requires at least two algebras")
    factors = tuple(_require_algebra(alg, what="subdirect factor") for alg in algebras)
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        prod = product(*factors, name=name)
        gens = _as_label_sequence(prod, generators, what="generators")
        tuples = [_as_product_tuple(g, len(factors)) for g in gens]
        sub = subalgebra(prod, tuples, name=name)
        for i, factor in enumerate(factors):
            projected = {elem[i] for elem in sub.universe}
            missing = [label for label in factor.universe if label not in projected]
            if missing:
                raise ValueError(
                    f"subalgebra is not subdirect: projection {i} misses {missing!r}"
                )
        return sub


def _resolve_phi(algebra: Algebra, phi: Any) -> Callable[[Any], Any]:
    if callable(phi):
        return phi
    if isinstance(phi, Mapping):
        def lookup(label: Any) -> Any:
            try:
                return phi[label]
            except KeyError as exc:
                raise ValueError(f"homomorphism is undefined at {label!r}") from exc

        missing = [label for label in algebra.universe if label not in phi]
        if missing:
            raise ValueError(f"homomorphism is undefined at {missing[0]!r}")
        return lookup
    raise TypeError("phi must be a callable or a mapping on the universe")


def homomorphic_image(
    algebra: Algebra,
    phi: Any,
    *,
    name: str | None = None,
    timeout: Any = _UNSET,
    memory_mb: Any = _UNSET,
    max_size: Any = _UNSET,
) -> Algebra:
    """Image of ``algebra`` under a homomorphism ``phi``.

    ``phi`` is a callable or mapping on universe labels. The kernel must be a
    congruence; image labels are the values of ``phi`` on block representatives.

    ``timeout``, ``memory_mb``, and ``max_size`` apply cooperative limits to this
    call only. Omit a parameter to inherit the current thread limit. Pass
    ``None`` to clear that dimension for this call.
    """
    alg = _require_algebra(algebra)
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        fun = _resolve_phi(alg, phi)
        buckets: dict[Any, list[Any]] = {}
        for label in alg.universe:
            try:
                image = fun(label)
                hash(image)
            except TypeError as exc:
                raise TypeError(
                    f"homomorphism image of {label!r} must be hashable"
                ) from exc
            buckets.setdefault(image, []).append(label)

        kernel = quotient(alg, list(buckets.values()))
        relabel = {
            rep: fun(rep)
            for rep in kernel.universe
        }
        new_universe = tuple(relabel[rep] for rep in kernel.universe)
        # Rebuild operations on image labels.
        op_map: dict[str, Operation] = {}
        for op_name, op in kernel.operations.items():
            def make_fun(operation: Operation = op) -> Callable[..., Any]:
                def induced(*args: Any) -> Any:
                    pre = []
                    inv = {relabel[rep]: rep for rep in kernel.universe}
                    for arg in args:
                        if arg not in inv:
                            raise ValueError(f"{arg!r} is not in the image universe")
                        pre.append(inv[arg])
                    return relabel[operation(*pre)]

                return induced

            op_map[op_name] = Operation.from_func(
                op_name, new_universe, make_fun(), arity=op.arity
            )
        image_name = name if name is not None else alg.name
        _enforce_construction_limits(len(new_universe))
        return Algebra(new_universe, list(op_map.values()), name=image_name)
