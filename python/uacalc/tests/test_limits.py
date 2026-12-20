"""Phase 4A tests: ua.limits context manager and limit exception translation."""

from __future__ import annotations

import importlib
import inspect
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import ModuleType

import pytest

import uacalc as ua
import uacalc_lib
from uacalc._bridge import lib_call, translate_lib_exception
from uacalc.errors import LimitError, MemoryLimitError, SizeLimitError, TimeLimitError

REPO_ROOT = Path(__file__).resolve().parents[3]
M4_PATH = REPO_ROOT / "resources" / "algebras" / "m4.ua"
LYNDON_PATH = REPO_ROOT / "resources" / "algebras" / "lyndon.ua"

# 600^2 * 4 bytes = 1_440_000 > 1 MiB charged by alloc_i32_table.
_OVER_1MIB_N = 600


def _over_1mib_table() -> list[int]:
    return [0] * (_OVER_1MIB_N * _OVER_1MIB_N)


def _m4_lib():
    return uacalc_lib.io.AlgebraReader.new_from_file(str(M4_PATH)).read_algebra_file()


def _lyndon_lib():
    return uacalc_lib.io.AlgebraReader.new_from_file(str(LYNDON_PATH)).read_algebra_file()


def _current_limits():
    return (
        uacalc_lib.get_memory_limit(),
        uacalc_lib.get_element_limit(),
        uacalc_lib.get_time_limit(),
    )


def _run_isolated(script: str) -> None:
    """Run native uacalc_lib checks without org.uacalc method wrappers."""
    env = {**os.environ, "UACALC_REPO": str(REPO_ROOT)}
    proc = subprocess.run(
        [sys.executable, "-c", script],
        check=False,
        capture_output=True,
        text=True,
        env=env,
        cwd=str(REPO_ROOT),
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout


@pytest.fixture(autouse=True)
def _chdir_repo_root():
    previous = os.getcwd()
    os.chdir(REPO_ROOT)
    try:
        yield
    finally:
        os.chdir(previous)


class TestPackageSurface:
    def test_limits_exported(self):
        assert ua.limits is not None
        assert "limits" in ua.__all__
        assert callable(ua.limits)
        assert isinstance(ua.limits, ModuleType)

    def test_import_limits_module(self):
        module = importlib.import_module("uacalc.limits")
        assert isinstance(module, ModuleType)
        assert module is ua.limits
        assert callable(module.limits)
        assert callable(module.cancel)
        assert callable(module.clear_cancel)
        assert callable(module.checkpoint)

    def test_limits_module_all_does_not_leak_helpers(self):
        exported = set(ua.limits.__all__)
        assert exported == {"Limits", "cancel", "checkpoint", "clear_cancel", "limits"}
        namespace: dict = {}
        exec("from uacalc.limits import *", namespace)
        leaked = {
            name
            for name in namespace
            if name not in exported and name != "__builtins__"
        }
        assert leaked == set()
        assert "get_lib" not in namespace
        assert "lib_call" not in namespace

    def test_limits_signature_uses_readable_unset_default(self):
        signature = str(inspect.signature(ua.limits))
        assert "UNSET" in signature
        assert "object object at" not in signature

    def test_limit_errors_exported(self):
        assert ua.MemoryLimitError is MemoryLimitError
        assert ua.SizeLimitError is SizeLimitError
        assert ua.TimeLimitError is TimeLimitError
        assert ua.LimitError is LimitError


class TestExceptionHierarchy:
    def test_memory_and_size_are_memory_error(self):
        mem = MemoryLimitError("memory limit exceeded", current=10, limit=4)
        size = SizeLimitError("element limit exceeded", current=8, limit=4)
        assert isinstance(mem, MemoryError)
        assert isinstance(mem, LimitError)
        assert isinstance(mem, ua.UACalcError)
        assert isinstance(size, MemoryError)
        assert mem.kind == "memory"
        assert mem.current == 10
        assert mem.limit == 4
        assert size.kind == "element"

    def test_time_is_timeout_error(self):
        err = TimeLimitError("time limit exceeded")
        assert isinstance(err, TimeoutError)
        assert isinstance(err, LimitError)
        assert err.kind == "time"


class TestArgumentValidation:
    @pytest.mark.parametrize(
        "kwargs",
        [
            {"timeout": -1},
            {"timeout": float("nan")},
            {"timeout": float("inf")},
            {"timeout": 1e20},
            {"timeout": 2**63},
            {"timeout": float(2**63)},
            {"timeout": 10**400},
            {"memory_mb": -1},
            {"memory_mb": (1 << 64)},
            {"max_size": -1},
        ],
    )
    def test_negative_or_nonfinite_rejected(self, kwargs):
        with pytest.raises(ValueError):
            ua.limits(**kwargs)

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"timeout": True},
            {"timeout": "1"},
            {"memory_mb": 1.5},
            {"memory_mb": True},
            {"max_size": 2.0},
            {"max_size": "4"},
        ],
    )
    def test_invalid_types_rejected(self, kwargs):
        with pytest.raises(TypeError):
            ua.limits(**kwargs)

    def test_zero_limits_are_allowed(self):
        with ua.limits(timeout=0, memory_mb=0, max_size=0):
            assert uacalc_lib.get_time_limit() == 0
            assert uacalc_lib.get_memory_limit() == 0
            assert uacalc_lib.get_element_limit() == 0

    def test_invalid_construct_does_not_change_limits(self):
        uacalc_lib.set_memory_limit(2048)
        with pytest.raises(ValueError):
            ua.limits(memory_mb=1, timeout=1e20)
        assert uacalc_lib.get_memory_limit() == 2048


class TestContextManager:
    def test_works_without_context_manager(self):
        assert _current_limits() == (None, None, None)
        op = uacalc_lib.alg.Operations.make_int_operation("and", 2, 2, [0, 0, 0, 1])
        assert op is not None
        sub = _m4_lib().sub()
        assert sub.cardinality() == 31

    def test_sets_and_restores_on_normal_exit(self):
        uacalc_lib.set_memory_limit(4096)
        uacalc_lib.set_element_limit(50)
        uacalc_lib.set_time_limit(9.0)
        before = _current_limits()
        with ua.limits(timeout=1.5, memory_mb=2, max_size=12):
            assert uacalc_lib.get_memory_limit() == 2 * 1024 * 1024
            assert uacalc_lib.get_element_limit() == 12
            assert uacalc_lib.get_time_limit() == pytest.approx(1.5)
        assert _current_limits()[0] == before[0]
        assert _current_limits()[1] == before[1]
        assert _current_limits()[2] == pytest.approx(before[2])

    def test_restores_on_exception_exit(self):
        uacalc_lib.set_element_limit(77)
        with pytest.raises(RuntimeError, match="boom"):
            with ua.limits(max_size=3, memory_mb=1):
                assert uacalc_lib.get_element_limit() == 3
                raise RuntimeError("boom")
        assert uacalc_lib.get_element_limit() == 77
        assert uacalc_lib.get_memory_limit() is None

    def test_omitted_parameters_inherit(self):
        with ua.limits(memory_mb=3, max_size=20, timeout=4.0):
            with ua.limits(timeout=1.0):
                assert uacalc_lib.get_memory_limit() == 3 * 1024 * 1024
                assert uacalc_lib.get_element_limit() == 20
                assert uacalc_lib.get_time_limit() == pytest.approx(1.0)
            assert uacalc_lib.get_memory_limit() == 3 * 1024 * 1024
            assert uacalc_lib.get_element_limit() == 20
            assert uacalc_lib.get_time_limit() == pytest.approx(4.0)
        assert _current_limits() == (None, None, None)

    def test_nested_override_and_restore(self):
        with ua.limits(memory_mb=4, max_size=30):
            with ua.limits(memory_mb=1, max_size=5, timeout=2.0):
                assert uacalc_lib.get_memory_limit() == 1 * 1024 * 1024
                assert uacalc_lib.get_element_limit() == 5
                assert uacalc_lib.get_time_limit() == pytest.approx(2.0)
            assert uacalc_lib.get_memory_limit() == 4 * 1024 * 1024
            assert uacalc_lib.get_element_limit() == 30
            assert uacalc_lib.get_time_limit() is None

    def test_explicit_none_clears_one_dimension(self):
        with ua.limits(memory_mb=2, max_size=9, timeout=3.0):
            with ua.limits(memory_mb=None):
                assert uacalc_lib.get_memory_limit() is None
                assert uacalc_lib.get_element_limit() == 9
                assert uacalc_lib.get_time_limit() == pytest.approx(3.0)
            assert uacalc_lib.get_memory_limit() == 2 * 1024 * 1024

    def test_nested_exception_restores_outer_then_original(self):
        uacalc_lib.set_element_limit(40)
        with ua.limits(max_size=15):
            with pytest.raises(ValueError, match="inner"):
                with ua.limits(max_size=2):
                    raise ValueError("inner")
            assert uacalc_lib.get_element_limit() == 15
        assert uacalc_lib.get_element_limit() == 40

    def test_failed_enter_restores_previous_limits(self, monkeypatch: pytest.MonkeyPatch):
        uacalc_lib.set_memory_limit(4096)
        uacalc_lib.set_element_limit(11)

        def boom(_limit=None):
            raise KeyboardInterrupt("stop during enter")

        monkeypatch.setattr(uacalc_lib, "set_element_limit", boom)
        with pytest.raises(KeyboardInterrupt, match="stop during enter"):
            with ua.limits(memory_mb=1, max_size=3):
                raise AssertionError("body should not run")
        monkeypatch.undo()
        assert uacalc_lib.get_memory_limit() == 4096
        assert uacalc_lib.get_element_limit() == 11

    def test_limits_are_thread_local(self):
        seen: dict = {}

        def worker() -> None:
            seen["before"] = _current_limits()
            with ua.limits(max_size=3, memory_mb=1):
                seen["inside"] = (
                    uacalc_lib.get_memory_limit(),
                    uacalc_lib.get_element_limit(),
                )
            seen["after"] = _current_limits()

        with ua.limits(max_size=9):
            thread = threading.Thread(target=worker)
            thread.start()
            thread.join(timeout=10.0)
            assert not thread.is_alive()
            assert uacalc_lib.get_element_limit() == 9
        assert seen["before"] == (None, None, None)
        assert seen["inside"] == (1 * 1024 * 1024, 3)
        assert seen["after"] == (None, None, None)
        assert _current_limits() == (None, None, None)


class TestLibEnforcement:
    def test_memory_limit_raises_memory_limit_error(self):
        table = _over_1mib_table()
        with ua.limits(memory_mb=1):
            with pytest.raises(MemoryLimitError, match="memory limit") as err:
                lib_call(
                    uacalc_lib.alg.Operations.make_int_operation,
                    "f",
                    2,
                    _OVER_1MIB_N,
                    table,
                )
        caught = err.value
        assert isinstance(caught, MemoryError)
        assert isinstance(caught, LimitError)
        assert caught.kind == "memory"
        assert caught.limit == 1 * 1024 * 1024
        assert caught.current is not None
        assert caught.current > caught.limit
        op = uacalc_lib.alg.Operations.make_int_operation("ok", 2, 2, [0, 1, 1, 0])
        assert op is not None

    def test_size_limit_raises_size_limit_error(self):
        _run_isolated(
            """
import os
import uacalc as ua
import uacalc_lib
from uacalc._bridge import lib_call
from uacalc.errors import LimitError, SizeLimitError

path = os.path.join(os.environ["UACALC_REPO"], "resources", "algebras", "m4.ua")
sub = uacalc_lib.io.AlgebraReader.new_from_file(path).read_algebra_file().sub()
with ua.limits(max_size=4):
    try:
        lib_call(sub.universe)
    except SizeLimitError as exc:
        assert isinstance(exc, MemoryError)
        assert isinstance(exc, LimitError)
        assert exc.kind == "element"
        assert exc.limit == 4
        assert exc.current is not None
    else:
        raise SystemExit("expected SizeLimitError")
assert len(sub.universe()) == 31
"""
        )

    def test_org_wrapped_universe_keeps_out_of_memory_error(self):
        from org.uacalc._exceptions import OutOfMemoryError
        import org.uacalc.alg.sublat  # noqa: F401

        sub = _m4_lib().sub()
        with ua.limits(max_size=4):
            with pytest.raises(OutOfMemoryError, match="element limit") as err:
                sub.universe()
            translated = translate_lib_exception(err.value)
            assert translated is err.value
            with pytest.raises(OutOfMemoryError, match="element limit"):
                lib_call(sub.universe)

    def test_time_limit_raises_time_limit_error(self):
        lyndon = _lyndon_lib()
        finder = uacalc_lib.alg.TypeFinder(lyndon)
        finder.init()
        with ua.limits(timeout=0):
            with pytest.raises(TimeLimitError, match="time limit") as err:
                lib_call(finder.find_type_set)
        caught = err.value
        assert isinstance(caught, TimeoutError)
        assert caught.kind == "time"
        types = finder.find_type_set()
        assert len(types) >= 1

    def test_cancel_raises_keyboard_interrupt(self):
        closer = _heavy_closer()
        uacalc_lib.clear_cancel()
        ua.limits.cancel()
        with ua.limits(timeout=30, max_size=10_000):
            with pytest.raises(KeyboardInterrupt, match="computation interrupted"):
                lib_call(closer.sg_close_power)
        ua.limits.clear_cancel()
        translated = translate_lib_exception(KeyboardInterrupt("computation interrupted"))
        assert type(translated) is KeyboardInterrupt

    def test_checkpoint_translates_time_limit(self):
        with ua.limits(timeout=0):
            with pytest.raises(TimeLimitError, match="time limit"):
                for _ in range(256):
                    ua.limits.checkpoint()

    def test_cancel_from_other_thread(self):
        uacalc_lib.clear_cancel()
        started = threading.Event()
        outcome: dict = {"exc": None, "after": None}

        def run() -> None:
            started.set()
            try:
                with ua.limits(timeout=30):
                    while True:
                        worker = _heavy_closer()
                        worker.set_suppress_output(True)
                        worker.sg_close_power()
            except KeyboardInterrupt as exc:
                outcome["exc"] = exc
            finally:
                outcome["after"] = _current_limits()

        thread = threading.Thread(target=run, name="limits-cancel")
        thread.start()
        assert started.wait(timeout=30.0)
        time.sleep(0.15)
        ua.limits.cancel()
        thread.join(timeout=10.0)
        assert not thread.is_alive()
        assert isinstance(outcome["exc"], KeyboardInterrupt)
        assert outcome["after"] == (None, None, None)
        ua.limits.clear_cancel()
        assert _current_limits() == (None, None, None)


class TestTranslation:
    def test_resource_limit_error_preserves_metadata(self):
        uacalc_lib.set_memory_limit(32)
        with pytest.raises(uacalc_lib.ResourceLimitError) as raw:
            uacalc_lib.alg.Operations.make_int_operation("f", 2, 200, [0] * (200 * 200))
        translated = translate_lib_exception(raw.value)
        assert type(translated) is MemoryLimitError
        assert translated.kind == raw.value.limit_kind == "memory"
        assert translated.current == raw.value.current
        assert translated.limit == raw.value.limit
        assert isinstance(translated, MemoryError)

    def test_element_resource_limit_error_maps_to_size(self):
        _run_isolated(
            """
import os
import uacalc_lib
from uacalc._bridge import translate_lib_exception
from uacalc.errors import SizeLimitError

path = os.path.join(os.environ["UACALC_REPO"], "resources", "algebras", "m4.ua")
sub = uacalc_lib.io.AlgebraReader.new_from_file(path).read_algebra_file().sub()
uacalc_lib.set_element_limit(4)
try:
    sub.universe()
except uacalc_lib.ResourceLimitError as raw:
    translated = translate_lib_exception(raw)
    assert type(translated) is SizeLimitError
    assert translated.kind == "element"
    assert translated.current == raw.current
    assert translated.limit == raw.limit == 4
else:
    raise SystemExit("expected ResourceLimitError")
"""
        )

    def test_unrelated_exceptions_are_not_translated(self):
        from org.uacalc._exceptions import OutOfMemoryError

        for exc in (
            KeyError("memory limit"),
            FileNotFoundError("element limit.ua"),
            RuntimeError("time limit exceeded"),
            MemoryError("cannot allocate memory"),
            TimeoutError("socket timed out"),
            ValueError("bad equation"),
            OutOfMemoryError("memory limit exceeded: used 1, limit 0"),
            OutOfMemoryError("element limit exceeded: kept 5, limit 4"),
        ):
            assert translate_lib_exception(exc) is exc

    def test_lib_call_does_not_swallow_runtime_error(self):
        def boom() -> None:
            raise RuntimeError("memory limit exceeded")

        with pytest.raises(RuntimeError, match="memory limit exceeded"):
            lib_call(boom)

    def test_already_translated_errors_pass_through(self):
        original = MemoryLimitError("memory limit exceeded", current=1, limit=0)
        assert translate_lib_exception(original) is original


class TestOrgUacalcCompatibility:
    def test_org_operations_still_raise_out_of_memory(self):
        from org.uacalc._exceptions import OutOfMemoryError
        from org.uacalc.alg.op import Operations

        table = _over_1mib_table()
        with ua.limits(memory_mb=1):
            with pytest.raises(OutOfMemoryError):
                Operations.makeIntOperation("g", 2, _OVER_1MIB_N, table)

    def test_org_closer_cancel_still_returns_none(self):
        from org.uacalc.alg import BigProductAlgebra, Closer
        from org.uacalc.io import AlgebraIO
        from org.uacalc.util import IntArray

        algebra = AlgebraIO.readAlgebraFile(str(M4_PATH))
        product = BigProductAlgebra(algebra, 5)
        generators = [
            IntArray([0, 0, 1, 0, 0]),
            IntArray([1, 1, 0, 1, 0]),
            IntArray([2, 1, 2, 0, 1]),
        ]
        closer = Closer(product, generators)
        uacalc_lib.clear_cancel()
        uacalc_lib.cancel()
        with ua.limits(max_size=10_000):
            assert closer.sgClosePower() is None
        uacalc_lib.clear_cancel()
        assert closer.sgClosePower() is not None


def _heavy_closer():
    m4 = _m4_lib()
    product = uacalc_lib.alg.BigProductAlgebra.new_power(m4, 5)
    generators = [
        uacalc_lib.util.IntArray.from_array(list(g))
        for g in ((0, 0, 1, 0, 0), (1, 1, 0, 1, 0), (2, 1, 2, 0, 1))
    ]
    closer = uacalc_lib.alg.Closer(product, generators)
    closer.set_suppress_output(True)
    return closer
