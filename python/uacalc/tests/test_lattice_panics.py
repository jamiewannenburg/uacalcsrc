"""Distinguish native lattice failures from resource exhaustion."""

import pytest

import uacalc as ua


class PanicException(BaseException):
    """Stand-in for PyO3's BaseException without triggering a Rust panic."""


def _fail(exc):
    raise exc


@pytest.mark.parametrize("message", [
    "index out of bounds",
    "invalid memory limit configuration",
    "called Result::unwrap() on an Err value: PoisonError",
    "failed to build congruence lattice universe: Interrupted",
    'failed to build subalgebra lattice universe: Message("invalid input")',
])
def test_active_budgets_do_not_mask_panics(message):
    panic = PanicException(message)
    view = ua.lat.from_covers([0, 1], [[1], []]).con()
    assert view.cardinality() == 2
    with ua.limits(timeout=60, memory_mb=1024, max_size=100):
        with pytest.raises(PanicException) as caught:
            view._lib_call(_fail, panic)
    assert caught.value is panic
    assert view._lib is None
    assert view.cardinality() == 2


@pytest.mark.parametrize(("message", "error"), [
    ("memory limit exceeded", ua.MemoryLimitError),
    ("element limit exceeded", ua.SizeLimitError),
    ("time limit exceeded", ua.TimeLimitError),
    ("failed to build congruence lattice universe: Memory { used: 3, limit: 2 }", ua.MemoryLimitError),
    ("failed to build congruence lattice universe: ElementLimit { count: 3, limit: 2 }", ua.SizeLimitError),
    ("failed to build congruence lattice universe: TimeLimit", ua.TimeLimitError),
])
def test_explicit_resource_panics_preserve_cause(message, error):
    panic = PanicException(message)
    with pytest.raises(error) as caught:
        ua.lat._call(_fail, panic)
    assert caught.value.__cause__ is panic
