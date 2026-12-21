"""Python-specific universe labels in an optional .ua XML processing instruction."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from uacalc._universe import validate_universe

_PREFIX = b"<?uacalc-labels "
_VERSION = b"1 "


def _check_label(value: Any) -> None:
    if type(value) is tuple:
        for item in value:
            _check_label(item)
    elif type(value) is float:
        if not math.isfinite(value):
            raise ValueError("universe labels must be finite for .ua serialization")
    elif value is not None and type(value) not in (bool, int, str):
        raise TypeError(f"unsupported .ua universe label type: {type(value).__name__}")


def encode_labels(universe: tuple[Any, ...]) -> bytes:
    _check_label(universe)
    # Escape XML delimiters even inside strings. Arrays unambiguously denote
    # tuples since list labels are unhashable.
    data = json.dumps(universe, ensure_ascii=True, allow_nan=False)
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return _PREFIX + _VERSION + data.encode("ascii") + b"?>\n"


def _as_tuple(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_as_tuple(item) for item in value)
    return value


def read_labels(path: Path, cardinality: int) -> tuple[Any, ...] | None:
    # Our writer puts the instruction immediately after the XML declaration.
    # Avoid reading a (potentially huge) single-line legacy file into memory.
    with path.open("rb") as source:
        if not source.readline(256).startswith(b"<?xml "):
            return None
        if source.read(len(_PREFIX)) != _PREFIX:
            return None
        payload = source.readline().rstrip()
    if not payload.startswith(_VERSION) or not payload.endswith(b"?>"):
        raise ValueError("unsupported or malformed .ua universe label metadata")
    data = json.loads(payload[len(_VERSION):-2])
    if not isinstance(data, list) or len(data) != cardinality:
        raise ValueError(".ua universe labels must match algebra cardinality")
    labels = _as_tuple(data)
    _check_label(labels)
    return validate_universe(labels)
