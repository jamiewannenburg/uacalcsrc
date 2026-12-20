"""Horner table order helpers (UACalc/Java semantics)."""

from __future__ import annotations

import itertools
from collections.abc import Callable, Iterator, Sequence
from typing import Any

_HORNER: Any = None


def _horner_mod():
    global _HORNER
    if _HORNER is None:
        from uacalc._bridge import get_lib

        _HORNER = get_lib().util.Horner
    return _HORNER


def validate_arity(arity: int) -> int:
    if not isinstance(arity, int):
        raise TypeError("arity must be an int")
    if arity < 0:
        raise ValueError(f"arity must be non-negative, got {arity}")
    return arity


def horner_argument_indices(size: int, arity: int) -> Iterator[tuple[int, ...]]:
    """Yield argument index tuples in UACalc Horner order (first arg varies fastest)."""
    validate_arity(arity)
    if arity == 0:
        yield ()
        return
    H = _horner_mod()
    for i in range(size**arity):
        decoded = H.horner_inv_same_size(i, size, arity)
        yield tuple(int(x) for x in decoded)


def user_row_major_to_horner_int_table(
    values_in_user_order: Sequence[int],
    *,
    size: int,
    arity: int,
) -> list[int]:
    """Convert row-major (last arg fastest) int table to Horner storage order."""
    if arity <= 1:
        return list(values_in_user_order)
    H = _horner_mod()
    return list(H.left_right_reverse(list(values_in_user_order), size, arity))


def build_horner_int_table(
    size: int,
    arity: int,
    fill: Callable[[tuple[int, ...]], int],
) -> list[int]:
    """Build an operation table indexed in Horner order."""
    validate_arity(arity)
    if arity == 0:
        return [fill(())]
    table: list[int] = []
    for idx_tuple in horner_argument_indices(size, arity):
        table.append(fill(idx_tuple))
    return table