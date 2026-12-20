"""Shared universe validation and label/index maps (private)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any


def universe_key(value: Any) -> Any:
    """Return a dict/set key that does not conflate ``bool`` with ``int``.

    Python treats ``True == 1`` and ``False == 0``, and hashes them equally.
    Integer labels stay as plain ints so the common ``0, …, n-1`` universe
    remains a cheap lookup. Booleans are stored as ``(bool, value)``.
    """
    if type(value) is bool:
        return (bool, value)
    return value


def validate_universe(universe: Sequence[Any]) -> tuple[Any, ...]:
    """Return a tuple of distinct hashable universe labels."""
    if not isinstance(universe, Sequence) or isinstance(universe, (str, bytes)):
        raise TypeError("universe must be a sequence of labels (not str/bytes)")

    labels: list[Any] = []
    seen: set[Any] = set()
    for item in universe:
        if isinstance(item, (list, dict)):
            raise TypeError(f"universe labels must be hashable, got {type(item).__name__}")
        try:
            hash(item)
        except TypeError as exc:
            raise TypeError(
                f"universe labels must be hashable, got {type(item).__name__}"
            ) from exc
        key = universe_key(item)
        if key in seen:
            raise ValueError(f"duplicate universe element: {item!r}")
        seen.add(key)
        labels.append(item)
    if not labels:
        raise ValueError("universe must not be empty")
    ints = {item for item in labels if type(item) is int}
    for item in labels:
        if type(item) is bool and int(item) in ints:
            raise ValueError(
                f"universe cannot mix bool {item!r} with equal int {int(item)!r}"
            )
    return tuple(labels)


def label_index_map(universe: Sequence[Any]) -> dict[Any, int]:
    """Map each universe label to its dense index in universe order."""
    u = validate_universe(universe)
    return {universe_key(label): i for i, label in enumerate(u)}


def universes_equal(
    left: Sequence[Any],
    right: Sequence[Any],
) -> bool:
    """Exact universe equality including label types (``bool`` is not ``int``)."""
    if len(left) != len(right):
        return False
    return all(
        type(a) is type(b) and a == b for a, b in zip(left, right, strict=True)
    )


def label_in_index(value: Any, index: dict[Any, int]) -> bool:
    """Return whether ``value`` is a key of a :func:`label_index_map`."""
    try:
        return universe_key(value) in index
    except TypeError:
        return False


def require_in_universe(
    value: Any,
    *,
    index: dict[Any, int],
    what: str,
) -> int:
    """Return the index for ``value`` or raise ``ValueError``."""
    try:
        return index[universe_key(value)]
    except TypeError as exc:
        raise ValueError(f"{what} must be a hashable universe label") from exc
    except KeyError as exc:
        raise ValueError(f"{what} {value!r} is not in the universe") from exc