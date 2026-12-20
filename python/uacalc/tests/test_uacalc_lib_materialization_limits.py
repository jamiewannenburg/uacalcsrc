"""Regression tests for AbstractOperation materialization and resource limits."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time

import pytest

import uacalc_lib

_SCRIPT = r"""
import os
import sys
import threading
import time

import uacalc_lib as u

def _fail(msg):
    print(msg, file=sys.stderr)
    raise SystemExit(1)

mode = sys.argv[1]
u.reset_all_limits()

AbstractOperation = u.alg.AbstractOperation
BasicAlgebra = u.alg.BasicAlgebra
Operations = u.alg.Operations

if mode == "huge_table_memory":
    u.set_memory_limit(1024)
    try:
        op = AbstractOperation.from_int_value_at_function("h", 6, 1000, lambda args: 0)
        BasicAlgebra("big", list(range(1000)), [op])
    except MemoryError:
        pass
    else:
        _fail("expected MemoryError for huge table under low memory limit")
elif mode == "materialize_memory":
    calls = {"n": 0}
    def fill(args):
        calls["n"] += 1
        return (args[0] + args[1]) % 8
    u.set_memory_limit(64)
    op = AbstractOperation.from_int_value_at_function("f", 2, 8, fill)
    try:
        BasicAlgebra("Z8", list(range(8)), [op])
    except u.ResourceLimitError as exc:
        if exc.limit_kind != "memory":
            _fail(f"expected memory limit_kind, got {exc.limit_kind!r}")
    else:
        _fail("expected ResourceLimitError during materialization")
elif mode == "materialize_time":
    u.set_time_limit(0.05)

    def slow(args):
        time.sleep(0.02)
        return args[0]

    op = AbstractOperation.from_int_value_at_function("slow", 2, 4, slow)
    try:
        BasicAlgebra("Z4", [0, 1, 2, 3], [op])
    except TimeoutError:
        pass
    else:
        _fail("expected TimeoutError during slow materialization")
elif mode == "materialize_cancel":
    started = threading.Event()

    def slow(args):
        started.set()
        deadline = time.perf_counter() + 30.0
        while time.perf_counter() < deadline:
            u.poll_cancel()
            time.sleep(0.001)
        return 0

    op = AbstractOperation.from_int_value_at_function("block", 2, 4, slow)

    err = {"exc": None}

    def run():
        try:
            BasicAlgebra("Z4", [0, 1, 2, 3], [op])
        except BaseException as exc:
            err["exc"] = exc

    t = threading.Thread(target=run)
    t.start()
    if not started.wait(timeout=5.0):
        u.cancel()
        _fail("worker never started")
    time.sleep(0.05)
    u.cancel()
    t.join(timeout=10.0)
    exc = err["exc"]
    if isinstance(exc, KeyboardInterrupt):
        pass
    elif isinstance(exc, ValueError) and "interrupted" in str(exc).lower():
        pass
    else:
        _fail(f"expected KeyboardInterrupt, got {exc!r}")
elif mode == "fresh_time_deadline":
    u.set_time_limit(0.2)
    time.sleep(0.35)

    def add(args):
        return (args[0] + args[1]) % 3

    op = AbstractOperation.from_int_value_at_function("plus", 2, 3, add)
    alg = BasicAlgebra("Z3", [0, 1, 2], [op])
    if alg.cardinality() != 3:
        _fail("algebra construction failed after stale deadline sleep")
elif mode == "random_ops_resource_limit":
    u.set_memory_limit(256)
    sim = u.alg.SimilarityType([
        u.alg.OperationSymbol("f", 2),
        u.alg.OperationSymbol("g", 2),
    ])
    try:
        Operations.make_random_operations_with_seed(8, sim, 1)
    except u.ResourceLimitError as exc:
        if exc.limit_kind != "memory":
            _fail(f"expected memory, got {exc.limit_kind!r}")
        if exc.current is not None:
            _fail("expected current is None for string-path limit")
    else:
        _fail("expected ResourceLimitError from make_random_operations")
elif mode == "int_set_size_mismatch":
    calls = {"n": 0}

    def big(args):
        calls["n"] += 1
        return 0

    op = AbstractOperation.from_int_value_at_function("f", 3, 40, big)
    try:
        BasicAlgebra("X", [0, 1, 2], [op])
    except ValueError as exc:
        if "set size 40" not in str(exc) and "expected 3" not in str(exc):
            _fail(f"unexpected error: {exc}")
        if calls["n"] != 0:
            _fail(f"callback invoked {calls['n']} times before size check")
    else:
        _fail("expected ValueError for set_size mismatch")
else:
    _fail(f"unknown mode {mode!r}")
"""


def _run_native(mode: str) -> None:
    env = {**os.environ}
    repo = os.path.abspath(
        os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, os.pardir)
    )
    env["PYTHONPATH"] = os.pathsep.join(
        [os.path.join(repo, "python"), env.get("PYTHONPATH", "")]
    ).strip(os.pathsep)
    subprocess.run(
        [sys.executable, "-c", _SCRIPT, mode],
        check=True,
        env=env,
        cwd=repo,
    )


@pytest.fixture(autouse=True)
def _clean_limits():
    uacalc_lib.reset_all_limits()
    yield
    uacalc_lib.reset_all_limits()


def test_huge_table_raises_memory_error_not_abort():
    _run_native("huge_table_memory")


def test_materialize_honors_memory_limit():
    _run_native("materialize_memory")


def test_materialize_honors_time_limit():
    _run_native("materialize_time")


def test_materialize_honors_cancel():
    _run_native("materialize_cancel")


def test_basic_algebra_fresh_deadline_after_stale_time_limit():
    _run_native("fresh_time_deadline")


def test_make_random_operations_resource_limit_error():
    _run_native("random_ops_resource_limit")


def test_int_mode_set_size_mismatch_before_callbacks():
    _run_native("int_set_size_mismatch")