"""
Pytest configuration and shared fixtures for UACalc tests.

This module makes fixtures from test_utils available to all test files
in the tests directory and provides algebra loading utilities.
"""

import os
import sys
from pathlib import Path
from typing import Optional

import pytest
import uacalc_lib

_TOOLS = Path(__file__).resolve().parents[3] / "tools"
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))
from strict_testing import guard_skip, is_strict, pytest_configure as strict_pytest_configure  # noqa: E402

pytestmark = []


def pytest_configure(config):
    strict_pytest_configure(config)
    config.addinivalue_line("markers", "slow: long-running or Java comparison tests")
    _pytest_configure_env_check(config)


def pytest_sessionstart(session):
    """Clear thread-local resource limits at session start (leftover from prior runs)."""
    if hasattr(uacalc_lib, "reset_all_limits"):
        uacalc_lib.reset_all_limits()
    else:
        uacalc_lib.set_memory_limit(None)
        uacalc_lib.set_element_limit(None)
        uacalc_lib.set_time_limit(None)
        uacalc_lib.clear_cancel()


def _pytest_configure_env_check(config):
    # Fail fast when java_wrapper / uacalc_lib are missing (skip in CI that sets UACALC_SKIP_ENV_CHECK=1).
    if os.environ.get("UACALC_SKIP_ENV_CHECK") == "1":
        return
    from pathlib import Path

    tools = Path(__file__).resolve().parents[3] / "tools" / "check_test_env.py"
    if tools.is_file():
        import subprocess

        rc = subprocess.run(
            [sys.executable, str(tools)],
            cwd=tools.parents[1],
            env=os.environ.copy(),
        ).returncode
        if rc != 0:
            pytest.exit("Test environment preflight failed (see tools/check_test_env.py)", returncode=rc)


def _reset_operation_symbol_counters() -> None:
    reset = getattr(
        getattr(uacalc_lib.alg, "OperationSymbol", None),
        "reset_operation_symbol_counters",
        None,
    )
    if callable(reset):
        reset()


@pytest.fixture(autouse=True)
def reset_operation_symbol_counters():
    """Keep process-wide names such as ``b_0`` independent across tests."""
    _reset_operation_symbol_counters()
    yield
    _reset_operation_symbol_counters()


@pytest.fixture(autouse=True)
def reset_resource_limits():
    """Teardown thread-local limit state between tests that touch budgets."""
    if hasattr(uacalc_lib, "reset_all_limits"):
        uacalc_lib.reset_all_limits()
    else:
        uacalc_lib.clear_cancel()
        uacalc_lib.set_memory_limit(None)
        uacalc_lib.set_element_limit(None)
        uacalc_lib.set_time_limit(None)
    yield
    if hasattr(uacalc_lib, "reset_all_limits"):
        uacalc_lib.reset_all_limits()
    else:
        uacalc_lib.set_memory_limit(None)
        uacalc_lib.set_element_limit(None)
        uacalc_lib.set_time_limit(None)
        uacalc_lib.clear_cancel()

# Import all fixtures from test_utils to make them available
from test_utils import (
    test_config,
    test_harness, 
    memory_monitor,
    TestConfig,
    TestHarness,
    TestDataGenerator,
    JavaCliOutput,
    MemoryMonitor
)


def load_test_algebra(name: str, skip_if_missing: bool = True):
    """
    Load a test algebra from resources/algebras/
    
    Args:
        name: Algebra filename (with or without .ua extension)
        skip_if_missing: If True, skip test when algebra not found
        
    Returns:
        Loaded algebra object
        
    Raises:
        FileNotFoundError: If algebra not found and skip_if_missing=False
        unittest.SkipTest: If algebra not found and skip_if_missing=True
    """
    if not name.endswith('.ua'):
        name = f"{name}.ua"
    
    algebra_path = f"resources/algebras/{name}"
    
    if not os.path.exists(algebra_path):
        if skip_if_missing and not is_strict():
            import unittest
            raise unittest.SkipTest(f"Algebra file {algebra_path} not found")
        else:
            raise FileNotFoundError(f"Algebra file {algebra_path} not found")
    
    AlgebraReader = uacalc_lib.io.AlgebraReader
    reader = AlgebraReader.new_from_file(algebra_path)
    return reader.read_algebra_file()


@pytest.fixture
def cyclic2_algebra():
    """Fixture providing cyclic2 algebra."""
    if not os.path.exists("resources/algebras/cyclic2.ua"):
        guard_skip("cyclic2.ua not found")
    
    AlgebraReader = uacalc_lib.io.AlgebraReader
    reader = AlgebraReader.new_from_file("resources/algebras/cyclic2.ua")
    return reader.read_algebra_file()


@pytest.fixture
def cyclic3_algebra():
    """Fixture providing cyclic3 algebra."""
    if not os.path.exists("resources/algebras/cyclic3.ua"):
        guard_skip("cyclic3.ua not found")
    
    AlgebraReader = uacalc_lib.io.AlgebraReader
    reader = AlgebraReader.new_from_file("resources/algebras/cyclic3.ua")
    return reader.read_algebra_file()


@pytest.fixture(params=["cyclic2", "cyclic3", "n5"])
def test_algebra(request):
    """Parameterized fixture for multiple algebras."""
    algebra_name = request.param
    algebra_path = f"resources/algebras/{algebra_name}.ua"
    
    if not os.path.exists(algebra_path):
        guard_skip(f"{algebra_name}.ua not found")
    
    AlgebraReader = uacalc_lib.io.AlgebraReader
    reader = AlgebraReader.new_from_file(algebra_path)
    return reader.read_algebra_file()


@pytest.fixture
def algebra_loader():
    """Fixture providing algebra loading function."""
    def load_algebra(name: str):
        """Load algebra by name."""
        return load_test_algebra(name, skip_if_missing=False)
    return load_algebra


# Re-export fixtures so they're available to all test files
__all__ = [
    'test_config',
    'test_harness',
    'memory_monitor',
    'TestConfig',
    'TestHarness', 
    'TestDataGenerator',
    'JavaCliOutput',
    'MemoryMonitor',
    'load_test_algebra',
    'cyclic2_algebra',
    'cyclic3_algebra',
    'test_algebra',
    'algebra_loader'
]
