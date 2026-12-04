"""Tests for StrictSkipPlugin (tools/strict_testing.py)."""

from __future__ import annotations

from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent

pytest_plugins = ["pytester"]


def _enable_plugin(pytester: pytest.Pytester) -> None:
    pytester.makeconftest(
        f"""
import sys
sys.path.insert(0, {str(TOOLS)!r})
from strict_testing import pytest_configure  # noqa: F401
"""
    )


def test_xfail_with_missing_in_traceback_stays_xfail(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An xfail is not rewritten just because the traceback contains 'missing'."""
    monkeypatch.setenv("UACALC_STRICT_TESTS", "1")
    _enable_plugin(pytester)
    pytester.makepyfile(
        """
import pytest

@pytest.mark.xfail(reason="Known Java bug: stub returns 0")
def test_java_stub():
    raise AssertionError("variable_interp_missing_var: value is missing and not found")
"""
    )
    result = pytester.runpytest("-q", "--tb=short")
    result.assert_outcomes(xfailed=1)
    assert result.ret in (0, getattr(pytest.ExitCode, "OK", 0))


def test_disallowed_skip_fails_with_exit_code_1(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("UACALC_STRICT_TESTS", "1")
    _enable_plugin(pytester)
    pytester.makepyfile(
        """
import pytest

def test_missing_lib():
    pytest.skip("uacalc_lib not available")
"""
    )
    result = pytester.runpytest("-q", "--tb=short")
    result.assert_outcomes(failed=1)
    assert int(result.ret) == int(getattr(pytest.ExitCode, "TESTS_FAILED", 1))
    result.stdout.fnmatch_lines(
        ["*Strict CI: guard skip at runtime: *uacalc_lib not available*"]
    )


def test_environment_skip_passes(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("UACALC_STRICT_TESTS", "1")
    _enable_plugin(pytester)
    pytester.makepyfile(
        """
import pytest

def test_env():
    pytest.skip("Environment: jython not installed")
"""
    )
    result = pytester.runpytest("-q", "--tb=short")
    result.assert_outcomes(skipped=1)
    assert result.ret in (0, getattr(pytest.ExitCode, "OK", 0))
