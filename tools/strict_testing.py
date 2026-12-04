"""Strict CI policy for guard skips vs allowed environment/slow/platform skips."""

from __future__ import annotations

from typing import Optional

import pytest

from strict_skip_policy import (  # noqa: E402
    ALLOWED_SKIP_PREFIXES,
    is_allowed_skip_reason,
    is_guard_skip_reason,
    is_strict,
)

__all__ = [
    "ALLOWED_SKIP_PREFIXES",
    "is_strict",
    "is_allowed_skip_reason",
    "is_guard_skip_reason",
    "guard_skip",
    "guard_import_skip",
    "pytest_configure",
    "_skip_reason",
    "StrictSkipPlugin",
]

# Pytest prefixes the user reason in skip longrepr tuples.
_SKIPPED_PREFIX = "Skipped: "


def guard_skip(reason: str) -> None:
    if is_strict() and is_guard_skip_reason(reason):
        pytest.fail(f"Strict CI (UACALC_STRICT_TESTS): disallowed skip: {reason}")
    pytest.skip(reason)


def guard_import_skip(module_name: str, exc: Optional[BaseException] = None) -> None:
    msg = f"{module_name} not available"
    if exc is not None:
        msg = f"{msg}: {exc}"
    if is_strict():
        raise ImportError(msg) from exc
    pytest.skip(msg, allow_module_level=True)


def _skip_reason(report) -> Optional[str]:
    """Return the skip *reason* only, never a traceback or str(longrepr).

    Pytest records a skipped test as longrepr = (path, lineno, message),
    where message is typically "Skipped: <reason>". Returns None when a
    clean reason cannot be extracted, so callers must not treat a dumped
    exception repr as a skip reason.
    """
    longrepr = report.longrepr
    if isinstance(longrepr, tuple) and len(longrepr) >= 3:
        text = str(longrepr[2]).strip()
    elif isinstance(longrepr, str):
        text = longrepr.strip()
        # A multi-line string is almost certainly a dumped traceback, not a reason.
        if "\n" in text:
            return None
    else:
        return None
    if text.startswith(_SKIPPED_PREFIX):
        text = text[len(_SKIPPED_PREFIX) :].strip()
    return text


class StrictSkipPlugin:
    """Fail disallowed guard skips in strict mode; leave expected xfails alone."""

    def __init__(self) -> None:
        self._converted = 0

    @pytest.hookimpl(hookwrapper=True, tryfirst=True)
    def pytest_runtest_makereport(self, item, call):
        outcome = yield
        report = outcome.get_result()
        if not is_strict() or call.when != "call":
            return
        # Expected failures are never guard skips, even if the traceback
        # happens to contain a guard substring such as "missing".
        if getattr(report, "wasxfail", None):
            return
        if not report.skipped:
            return
        reason = _skip_reason(report)
        if reason is None:
            return
        if is_guard_skip_reason(reason):
            report.outcome = "failed"
            if hasattr(report, "wasxfail"):
                del report.wasxfail
            report.longrepr = f"Strict CI: guard skip at runtime: {reason}"
            self._converted += 1

    @pytest.hookimpl(tryfirst=True)
    def pytest_sessionfinish(self, session, exitstatus):
        # Safety net: a converted skip must fail the process. Clearing
        # wasxfail is the main fix; this catches a leftover 0 exit status.
        if self._converted and exitstatus in (0, pytest.ExitCode.OK):
            session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_configure(config) -> None:
    if is_strict() and not config.pluginmanager.has_plugin("uacalc_strict_skip"):
        config.pluginmanager.register(StrictSkipPlugin(), "uacalc_strict_skip")
