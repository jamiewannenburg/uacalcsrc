"""uacalc_lib Track B primitives: limit getters and BasicAlgebra + AbstractOperation."""

from __future__ import annotations

import pytest

import os
import subprocess
import sys

import uacalc_lib


def _repo_root() -> str:
    return os.path.abspath(
        os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, os.pardir)
    )


def _m4_subalgebra_lattice():
    path = os.path.join(_repo_root(), "resources", "algebras", "m4.ua")
    m4 = uacalc_lib.io.AlgebraReader.new_from_file(path).read_algebra_file()
    return m4.sub()


@pytest.fixture(autouse=True)
def _clean_limits():
    uacalc_lib.reset_all_limits()
    yield
    uacalc_lib.reset_all_limits()


def test_limit_getter_round_trip():
    assert uacalc_lib.get_memory_limit() is None
    assert uacalc_lib.get_element_limit() is None
    assert uacalc_lib.get_time_limit() is None

    uacalc_lib.set_memory_limit(1024)
    uacalc_lib.set_element_limit(99)
    uacalc_lib.set_time_limit(2.5)
    assert uacalc_lib.get_memory_limit() == 1024
    assert uacalc_lib.get_element_limit() == 99
    assert uacalc_lib.get_time_limit() == pytest.approx(2.5)

    uacalc_lib.set_memory_limit(None)
    uacalc_lib.set_element_limit(None)
    uacalc_lib.set_time_limit(None)
    assert uacalc_lib.get_memory_limit() is None
    assert uacalc_lib.get_element_limit() is None
    assert uacalc_lib.get_time_limit() is None


def test_nested_limit_save_restore():
    outer_mem = uacalc_lib.get_memory_limit()
    uacalc_lib.set_memory_limit(2048)
    saved_mem = uacalc_lib.get_memory_limit()
    uacalc_lib.set_memory_limit(64)
    assert uacalc_lib.get_memory_limit() == 64
    uacalc_lib.set_memory_limit(saved_mem)
    assert uacalc_lib.get_memory_limit() == 2048
    uacalc_lib.set_memory_limit(outer_mem)


def test_resource_limit_kind_memory_vs_element():
    LibOps = uacalc_lib.alg.Operations
    uacalc_lib.set_memory_limit(32)
    with pytest.raises(MemoryError, match="memory limit") as mem_exc:
        LibOps.make_int_operation("f", 2, 200, [0] * (200 * 200))
    assert uacalc_lib.resource_limit_kind(mem_exc.value) == "memory"
    assert isinstance(mem_exc.value, uacalc_lib.ResourceLimitError)
    assert mem_exc.value.limit_kind == "memory"

    script = """
import uacalc_lib
import os
root = os.environ["UACALC_REPO"]
path = os.path.join(root, "resources", "algebras", "m4.ua")
m4 = uacalc_lib.io.AlgebraReader.new_from_file(path).read_algebra_file()
sub = m4.sub()
uacalc_lib.set_element_limit(4)
try:
    sub.universe()
except uacalc_lib.ResourceLimitError as exc:
    assert exc.limit_kind == "element"
    assert uacalc_lib.resource_limit_kind(exc) == "element"
else:
    raise SystemExit("expected ResourceLimitError")
"""
    env = {**os.environ, "UACALC_REPO": _repo_root()}
    subprocess.run(
        [sys.executable, "-c", script],
        check=True,
        env=env,
        cwd=_repo_root(),
    )


def test_basic_algebra_with_abstract_operation_int_universe():
    AbstractOperation = uacalc_lib.alg.AbstractOperation
    BasicAlgebra = uacalc_lib.alg.BasicAlgebra

    def add_mod3(args):
        return (args[0] + args[1]) % 3

    op = AbstractOperation.from_int_value_at_function("plus", 2, 3, add_mod3)
    alg = BasicAlgebra("Z3", [0, 1, 2], [op])
    assert alg.cardinality() == 3
    ops = alg.operations()
    assert len(ops) == 1
    assert ops[0].int_value_at([1, 2]) == 0

    con = uacalc_lib.alg.CongruenceLattice(alg)
    assert con.cardinality() == 2

    sub = uacalc_lib.alg.SubalgebraLattice(alg)
    assert sub.cardinality() == 3


def test_basic_algebra_with_abstract_operation_value_universe():
    AbstractOperation = uacalc_lib.alg.AbstractOperation
    BasicAlgebra = uacalc_lib.alg.BasicAlgebra

    universe = ["a", "b", "c"]

    def rotate(args):
        i, j = args[0], args[1]
        order = universe.index(i)
        step = universe.index(j) + 1
        return universe[(order + step) % 3]

    op = AbstractOperation.from_value_at_function("rot", 2, universe, rotate)
    alg = BasicAlgebra("ABC", universe, [op])
    u = alg.universe()
    assert list(u) == universe
    assert alg.operations()[0].int_value_at([0, 1]) == universe.index(rotate(["a", "b"]))


def test_basic_algebra_rejects_permuted_value_universe():
    script = """
import uacalc_lib as u

def id2(args):
    return args[0]

op = u.alg.AbstractOperation.from_value_at_function("pi0", 2, ["a", "b", "c"], id2)
try:
    u.alg.BasicAlgebra("perm", ["c", "b", "a"], [op])
except ValueError as exc:
    assert "universe must match" in str(exc)
else:
    raise SystemExit("expected ValueError")
"""
    subprocess.run([sys.executable, "-c", script], check=True)