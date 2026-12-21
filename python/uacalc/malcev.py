"""Flat Mal'cev / Pixley / Day term finders, mirroring ``org.uacalc.alg.Malcev``.

Functions accept a :class:`~uacalc.algebra.Algebra` and return
:class:`~uacalc.terms.Term` objects (or lists of them). Missing terms are
``None``, matching Java. Universe arguments and witnesses use algebra labels.

Guarded computations accept keyword-only ``timeout``, ``memory_mb``, and
``max_size``. Omit a limit to inherit it, or pass ``None`` to clear it for one call.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from uacalc._bridge import algebra_parts, get_lib, lib_call
from uacalc.limits import _UNSET, call_limits
from uacalc._universe import label_index_map, require_in_universe
from uacalc.terms import Term

__all__ = [
    "congruence_modular_variety",
    "cp_idempotent",
    "cube_term_blocker_idempotent",
    "cyclic_term_idempotent",
    "day_quadruple",
    "difference_term",
    "find_day_quadruple_in_square",
    "fixed_k_edge_idempotent",
    "fixed_k_edge_term",
    "fixed_k_perm_idempotent",
    "fixed_k_qwnu",
    "gumm_level_path",
    "gumm_terms",
    "hagemann_mitschke_level_path",
    "hagemann_mitschke_terms",
    "is_congruence_dist_idempotent",
    "is_congruence_modular_idempotent",
    "join_term",
    "jonsson_level",
    "jonsson_level_aux",
    "jonsson_level_path",
    "jonsson_terms",
    "local_distributivity_level",
    "majority_term",
    "malcev_term",
    "markovic_mckenzie_siggers_taylor_term",
    "minority_term",
    "nu_term",
    "nu_term_idempotent",
    "nu_term_idempotent_bad",
    "omitted_ideal_idempotent",
    "perm_level_idempotent",
    "pixley_term",
    "primality_terms",
    "sd_idempotent",
    "sd_meet_idempotent",
    "sd_meet_terms",
    "sd_path",
    "sd_terms",
    "sdmeet_terms",
    "semilattice_term",
    "type_set_idempotent",
    "types_in_sof_a_i_robust_decompdempotent",
    "types_in_sof_a_idempotent",
    "types_in_sof_a_strictly_simple_idempotent",
    "weak_3_edge_term",
    "weak_majority_term",
    "weak_nu_term",
    "wnu_term",
]


def _lib_alg():
    return get_lib().alg


def _algebra_parts(alg: Any) -> tuple[Any, tuple[Any, ...], dict[Any, int]]:
    raw, labels = algebra_parts(alg)
    return raw, labels, label_index_map(labels)


def _wrap_term(raw: Any) -> Term | None:
    if raw is None:
        return None
    return Term._from_lib(raw)


def _wrap_terms(raw: Any) -> list[Term] | None:
    if raw is None:
        return None
    return [Term._from_lib(item) for item in raw]


def _label(universe: tuple[Any, ...], index: Any) -> Any:
    idx = int(index)
    if idx < 0 or idx >= len(universe):
        raise ValueError(f"element index {idx} is out of range for |A|={len(universe)}")
    return universe[idx]


def _labels(universe: tuple[Any, ...], indices: Sequence[Any] | None) -> list[Any] | None:
    if indices is None:
        return None
    return [_label(universe, i) for i in indices]


def _index(alg_index: dict[Any, int], value: Any, *, what: str) -> int:
    return require_in_universe(value, index=alg_index, what=what)


def _int_row(row: Any) -> list[int]:
    if hasattr(row, "to_array"):
        return [int(x) for x in row.to_array()]
    return [int(x) for x in row]


def _int_rows(rows: Sequence[Any]) -> list[list[int]]:
    return [_int_row(row) for row in rows]


def _call_term(name: str, alg: Any, *args: Any) -> Term | None:
    raw, _, _ = _algebra_parts(alg)
    fn = getattr(_lib_alg(), name)
    return _wrap_term(lib_call(fn, raw, *args))


def _call_terms(name: str, alg: Any, *args: Any) -> list[Term] | None:
    raw, _, _ = _algebra_parts(alg)
    fn = getattr(_lib_alg(), name)
    return _wrap_terms(lib_call(fn, raw, *args))


def _call_plain(name: str, alg: Any, *args: Any) -> Any:
    raw, _, _ = _algebra_parts(alg)
    fn = getattr(_lib_alg(), name)
    return lib_call(fn, raw, *args)


def malcev_term(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Term | None:
    """A Mal'cev term for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_term("malcev_term", alg)


def majority_term(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Term | None:
    """A majority term for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_term("majority_term", alg)


def minority_term(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Term | None:
    """A minority term for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_term("minority_term", alg)


def pixley_term(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Term | None:
    """A Pixley term for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_term("pixley_term", alg)


def nu_term(
    alg: Any, arity: int, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Term | None:
    """A near-unanimity term of the given arity, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_term("nu_term", alg, arity)


def wnu_term(
    alg: Any, arity: int, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Term | None:
    """A weak near-unanimity term of the given arity, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_term("weak_nu_term", alg, arity)


def weak_nu_term(
    alg: Any, arity: int, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Term | None:
    """Alias of :func:`wnu_term` (Java ``weakNUTerm``)."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return wnu_term(alg, arity)


def weak_majority_term(
    alg: Any, is_idempotent: bool = False, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Term | None:
    """A weak majority term for ``alg``, or ``None``.

    Java ``weakMajorityTerm(alg)`` searches as if the algebra were not
    idempotent. Pass ``is_idempotent=True`` to use the faster idempotent
    search (Java ``weakMajorityTerm(alg, true)``).
    """
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_term("weak_majority_term", alg, bool(is_idempotent))


def semilattice_term(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Term | None:
    """A semilattice term for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_term("semilattice_term", alg)


def difference_term(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Term | None:
    """A difference term for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_term("difference_term", alg)


def jonsson_terms(
    alg: Any, alvin_variant: bool = False, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[Term] | None:
    """Jónsson terms for ``alg``, or ``None``.

    Pass ``alvin_variant=True`` for Java ``jonssonTerms(alg, true)``.
    """
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        if alvin_variant:
            return _call_terms("jonsson_terms", alg, True)
        return _call_terms("jonsson_terms", alg)


def hagemann_mitschke_terms(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[Term] | None:
    """Hagemann–Mitschke terms for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_terms("hagemann_mitschke_terms", alg)


def gumm_terms(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[Term] | None:
    """Gumm terms for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_terms("gumm_terms", alg)


def join_term(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Term | None:
    """A Kearnes–Kiss join term for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_term("join_term", alg)


def sd_meet_terms(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[Term] | None:
    """SD-meet terms for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_terms("sd_meet_terms", alg)


def sdmeet_terms(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[Term] | None:
    """Alias of :func:`sd_meet_terms` (Java ``sdmeetTerms``)."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return sd_meet_terms(alg)


def sd_terms(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[Term] | None:
    """Semidistributive terms for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_terms("sd_terms", alg)


def markovic_mckenzie_siggers_taylor_term(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Term | None:
    """A Marković–McKenzie–Siggers–Taylor term for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_term("markovic_mckenzie_siggers_taylor_term", alg)


def weak_3_edge_term(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Term | None:
    """A weak 3-edge term for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_term("weak_3_edge_term", alg)


def primality_terms(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[Term] | None:
    """Primality terms for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_terms("primality_terms", alg)


def fixed_k_edge_term(
    alg: Any, k: int, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> Term | None:
    """A k-edge term for ``alg``, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _call_term("fixed_k_edge_term", alg, k)


def nu_term_idempotent(
    alg: Any, arity: int, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Whether ``alg`` has a near-unanimity term of the given arity (idempotent search)."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return bool(_call_plain("nu_term_idempotent", alg, arity))


def nu_term_idempotent_bad(
    alg: Any, arity: int, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Java ``nuTermIdempotentBad``: alternate idempotent near-unanimity search."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return bool(_call_plain("nu_term_idempotent_bad", alg, arity))


def is_congruence_dist_idempotent(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Whether the idempotent algebra ``alg`` generates a congruence-distributive variety."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return bool(_call_plain("is_congruence_dist_idempotent", alg))


def is_congruence_modular_idempotent(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Whether the idempotent algebra ``alg`` generates a congruence-modular variety."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return bool(_call_plain("is_congruence_modular_idempotent", alg))


def congruence_modular_variety(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Whether ``alg`` generates a congruence-modular variety."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return bool(_call_plain("congruence_modular_variety", alg))


def cyclic_term_idempotent(
    alg: Any, arity: int, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Whether the idempotent algebra ``alg`` has a cyclic term of the given arity."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return bool(_call_plain("cyclic_term_idempotent", alg, arity))


def fixed_k_qwnu(
    alg: Any, arity: int, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Whether ``alg`` has a fixed-arity quasi weak near-unanimity term."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return bool(_call_plain("fixed_k_qwnu", alg, arity))


def fixed_k_edge_idempotent(
    alg: Any, level: int, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Whether the idempotent algebra ``alg`` has a k-edge term at ``level``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return bool(_call_plain("fixed_k_edge_idempotent", alg, level))


def fixed_k_perm_idempotent(
    alg: Any, level: int, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Whether the idempotent algebra ``alg`` has a k-permutation term at ``level``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return bool(_call_plain("fixed_k_perm_idempotent", alg, level))


def jonsson_level(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> int:
    """Jónsson level of ``alg`` (Java ``jonssonLevel``)."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return int(_call_plain("jonsson_level", alg))


def perm_level_idempotent(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> int:
    """Permutation level of the idempotent algebra ``alg``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return int(_call_plain("perm_level_idempotent", alg))


def local_distributivity_level(
    *args: Any,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> int:
    """Local distributivity level.

    ``local_distributivity_level(alg)`` is Java
    ``Malcev.localDistributivityLevel(SmallAlgebra)``.
    ``local_distributivity_level(a, b, c, alg)`` is the triple overload.
    ``None`` is a legal universe label, so dispatch is by argument count.
    """
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        if len(args) == 1:
            raw, _, _ = _algebra_parts(args[0])
            return int(lib_call(_lib_alg().local_distributivity_level_alg, raw))
        if len(args) == 4:
            a, b, c, alg = args
            raw, _, index = _algebra_parts(alg)
            ia = _index(index, a, what="a")
            ib = _index(index, b, what="b")
            ic = _index(index, c, what="c")
            return int(lib_call(_lib_alg().local_distributivity_level, ia, ib, ic, raw))
        raise TypeError(
            "local_distributivity_level() expects (alg) or (a, b, c, alg), "
            f"got {len(args)} arguments"
        )


def day_quadruple(
    a: Any, b: Any, c: Any, d: Any, alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> bool:
    """Whether labels ``a, b, c, d`` form a Day quadruple in ``alg``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        raw, _, index = _algebra_parts(alg)
        ia = _index(index, a, what="a")
        ib = _index(index, b, what="b")
        ic = _index(index, c, what="c")
        id_ = _index(index, d, what="d")
        return bool(lib_call(_lib_alg().day_quadruple, ia, ib, ic, id_, raw))


def find_day_quadruple_in_square(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> tuple[Any, Any, Any, Any] | None:
    """A Day quadruple ``(x0, x1, y0, y1)`` of universe labels, or ``None``.

    Java ``Malcev.findDayQuadrupleInSquare`` returns those four coordinates as
    element indices. This wrapper maps each index through ``alg.universe``.
    """
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        raw, universe, _ = _algebra_parts(alg)
        found = lib_call(_lib_alg().find_day_quadruple_in_square, raw)
        if found is None:
            return None
        labels = _labels(universe, found)
        assert labels is not None
        if len(labels) != 4:
            raise ValueError(f"Day quadruple should have 4 entries, got {labels!r}")
        return (labels[0], labels[1], labels[2], labels[3])


def sd_meet_idempotent(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> tuple[Any, Any] | None:
    """An SD-meet witness pair of universe labels, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        raw, universe, _ = _algebra_parts(alg)
        found = lib_call(_lib_alg().sd_meet_idempotent, raw)
        labels = _labels(universe, found)
        if labels is None:
            return None
        if len(labels) != 2:
            raise ValueError(f"SD-meet witness should have 2 entries, got {labels!r}")
        return (labels[0], labels[1])


def sd_idempotent(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[Any] | None:
    """An SD witness of universe labels, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        raw, universe, _ = _algebra_parts(alg)
        return _labels(universe, lib_call(_lib_alg().sd_idempotent, raw))


def cp_idempotent(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[Any] | None:
    """A CP witness of universe labels, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        raw, universe, _ = _algebra_parts(alg)
        return _labels(universe, lib_call(_lib_alg().cp_idempotent, raw))


def cube_term_blocker_idempotent(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> tuple[list[Any], list[Any]] | None:
    """A cube-term blocker as two lists of universe labels, or ``None``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        raw, universe, _ = _algebra_parts(alg)
        found = lib_call(_lib_alg().cube_term_blocker_idempotent, raw)
        if found is None:
            return None
        if len(found) != 2:
            raise ValueError("cube term blocker should contain two sets")
        left = _labels(universe, found[0])
        right = _labels(universe, found[1])
        assert left is not None and right is not None
        return (left, right)


def type_set_idempotent(
    alg: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[list[int]]:
    """Tame-congruence type sets of the idempotent algebra ``alg``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        raw, _, _ = _algebra_parts(alg)
        rows = lib_call(_lib_alg().type_set_idempotent, raw)
        return [[int(x) for x in row] for row in rows]


def _types_call(name: str, alg: Any, types_found: Sequence[int] | None) -> list[int]:
    raw, _, _ = _algebra_parts(alg)
    fn: Callable[..., Any] = getattr(_lib_alg(), name)
    found = None if types_found is None else [int(x) for x in types_found]
    return [int(x) for x in lib_call(fn, raw, found)]


def types_in_sof_a_idempotent(
    alg: Any, types_found: Sequence[int] | None = None, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[int]:
    """Types occurring in subalgebras of factors of ``alg``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _types_call("types_in_sof_a_idempotent", alg, types_found)


def types_in_sof_a_strictly_simple_idempotent(
    alg: Any, types_found: Sequence[int] | None = None, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[int]:
    """Types occurring in strictly simple subalgebras of factors of ``alg``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _types_call("types_in_sof_a_strictly_simple_idempotent", alg, types_found)


def types_in_sof_a_i_robust_decompdempotent(
    alg: Any, types_found: Sequence[int] | None = None, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[int]:
    """Types from the robust decomposition search (Java spelling preserved)."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return _types_call("types_in_sof_a_i_robust_decompdempotent", alg, types_found)


def omitted_ideal_idempotent(
    alg: Any, types_found: Sequence[int] | None = None, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> set[int]:
    """Omitted types for the idempotent algebra ``alg``."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        raw, _, _ = _algebra_parts(alg)
        if types_found is None:
            result = lib_call(_lib_alg().omitted_ideal_idempotent, raw)
        else:
            result = lib_call(
                _lib_alg().omitted_ideal_idempotent, raw, [int(x) for x in types_found]
            )
        return {int(x) for x in result}


def sd_path(
    subalg: Sequence[Any],
    g0: Any,
    g2: Any, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[tuple[int, ...]] | None:
    """Shortest path from ``g0`` to ``g2`` in an SD subalgebra (Java ``sdPath``).

    ``subalg``, ``g0``, and ``g2`` are free-algebra coordinate rows, not
    universe labels: each row is a sequence of ints or an ``IntArray``, matching
    Java ``Malcev.sdPath``. The return value is a list of integer tuples.
    """
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        path = lib_call(_lib_alg().sd_path, _int_rows(subalg), _int_row(g0), _int_row(g2))
        if path is None:
            return None
        return [tuple(int(x) for x in (row.to_array() if hasattr(row, "to_array") else row)) for row in path]


def jonsson_level_path(
    middle_zero: Sequence[Sequence[int]],
    g0: Sequence[int],
    g2: Sequence[int],
    alvin_variant: bool, *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[list[int]] | None:
    """Jónsson-level path on free-algebra coordinate rows (Java ``jonssonLevelPath``)."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        path = lib_call(
            _lib_alg().jonsson_level_path,
            [list(row) for row in middle_zero],
            list(g0),
            list(g2),
            alvin_variant,
        )
        if path is None:
            return None
        return [list(row) for row in path]


def gumm_level_path(
    middle_zero: Sequence[Sequence[int]],
    first_one: Sequence[Sequence[int]],
    g0: Sequence[int],
    g2: Sequence[int], *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[list[int]] | None:
    """Gumm-level path on free-algebra coordinate rows (Java ``gummLevelPath``)."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        path = lib_call(
            _lib_alg().gumm_level_path,
            [list(row) for row in middle_zero],
            [list(row) for row in first_one],
            list(g0),
            list(g2),
        )
        if path is None:
            return None
        return [list(row) for row in path]


def hagemann_mitschke_level_path(
    sub: Sequence[Sequence[int]],
    g0: Sequence[int],
    g2: Sequence[int], *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> list[list[int]] | None:
    """Hagemann–Mitschke level path on coordinate rows (Java ``hagemannMitschkeLevelPath``)."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        path = lib_call(
            _lib_alg().hagemann_mitschke_level_path,
            [list(row) for row in sub],
            list(g0),
            list(g2),
        )
        if path is None:
            return None
        return [list(row) for row in path]


def jonsson_level_aux(
    middle_zero: Sequence[Sequence[int]],
    g0: Sequence[int],
    g2: Sequence[int], *,
    timeout: Any = _UNSET, memory_mb: Any = _UNSET, max_size: Any = _UNSET,
) -> int:
    """Auxiliary Jónsson-level computation on coordinate rows."""
    with call_limits(timeout=timeout, memory_mb=memory_mb, max_size=max_size):
        return int(
            lib_call(
                _lib_alg().jonsson_level_aux,
                [list(row) for row in middle_zero],
                list(g0),
                list(g2),
            )
        )
