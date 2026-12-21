"""Regression tests for public per-call resource budgets."""

import inspect
from unittest.mock import patch

import pytest

import uacalc as ua

lib = pytest.importorskip("uacalc_lib")


@pytest.fixture
def lattice():
    return ua.Algebra([0, 1], {"meet": lambda x, y: min(x, y), "join": lambda x, y: max(x, y)})


def test_public_guarded_signatures():
    functions = [getattr(ua.malcev, name) for name in ua.malcev.__all__]
    functions.extend(
        func for name, func in inspect.getmembers(ua.lat, inspect.isfunction)
        if name in ua.lat.__all__
    )
    for view in (ua.lat.ConLattice, ua.lat.SubLattice):
        functions.extend(
            func for name, func in inspect.getmembers(view, inspect.isfunction)
            if not name.startswith("_")
        )
    methods = (
        "product", "power", "subalgebra", "quotient", "homomorphic_image",
        "subdirect_product", "lat",
    )
    functions.extend(getattr(ua.Algebra, name) for name in methods)
    for func in functions:
        params = inspect.signature(func).parameters
        for kw in ("timeout", "memory_mb", "max_size"):
            assert params[kw].kind == inspect.Parameter.KEYWORD_ONLY, func


def test_method_overrides_restore_outer_limits(lattice):
    with ua.limits(max_size=1, timeout=30, memory_mb=10):
        assert lattice.power(2, max_size=None).cardinality() == 4
        assert lib.get_element_limit() == 1
        with pytest.raises(ua.SizeLimitError):
            lattice.product(lattice, timeout=None, memory_mb=None)
        assert lib.get_time_limit() == 30
        assert lib.get_memory_limit() == 10 * 1024**2
        assert lib.get_element_limit() == 1


def test_lattice_view_limit_and_retry(lattice):
    view = lattice.sub()
    with pytest.raises(ua.SizeLimitError):
        view.cardinality(max_size=1)
    assert view.cardinality(max_size=100) == 4


def test_standalone_lattice_override(lattice):
    with ua.limits(timeout=0):
        assert ua.lat.is_distributive(lattice, timeout=None)
        with pytest.raises(ua.TimeLimitError):
            ua.lat.is_distributive(lattice)


def test_distributivity_does_not_reenter_limits_per_tuple(lattice):
    larger = ua.Algebra(range(4), {"meet": lambda x, y: min(x, y), "join": lambda x, y: max(x, y)})
    with patch.object(ua.lat, "call_limits", wraps=ua.lat.call_limits) as scoped:
        assert ua.lat.is_distributive(lattice)
        entries = scoped.call_count
        scoped.reset_mock()
        assert ua.lat.is_distributive(larger)
        assert scoped.call_count == entries


def test_malcev_limit_and_retry(lattice):
    with ua.limits(memory_mb=0):
        with pytest.raises(ua.MemoryLimitError):
            ua.malcev.majority_term(lattice, timeout=10)
        assert isinstance(ua.malcev.majority_term(lattice, memory_mb=None), ua.Term)
        assert lib.get_memory_limit() == 0
    with pytest.raises(ua.MemoryLimitError):
        ua.malcev.jonsson_terms(lattice, memory_mb=0)
