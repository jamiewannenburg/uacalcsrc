"""Algebra file I/O for :mod:`uacalc`."""

from __future__ import annotations

from pathlib import Path

from uacalc.algebra import Algebra

__all__ = ["load", "save"]


def load(path: str | Path) -> Algebra:
    """Load an algebra from a ``.ua`` / XML algebra file."""
    return Algebra.load(path)


def save(algebra: Algebra, path: str | Path) -> None:
    """Write an algebra to a ``.ua`` / XML algebra file."""
    algebra.save(path)