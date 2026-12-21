"""Launcher discovery for live Java comparisons."""
import os
import shutil
from pathlib import Path

import pytest
from strict_testing import is_strict


def launcher_names(platform=os.name):
    return ("jython.exe", "jython.bat", "jython.cmd") if platform == "nt" else ("jython",)


def find_jython(platform=os.name) -> Path | None:
    override = os.environ.get("JYTHON")
    if override:
        # An explicit launcher must never silently select another installation.
        found = shutil.which(os.path.expanduser(override))
        return Path(found).absolute() if found else None

    found = shutil.which("jython")
    if found:
        return Path(found).absolute()

    home = Path.home()
    roots = [home / "jython", home / "jython2.7.4", home / "jython2.7.3"]
    if os.environ.get("LOCALAPPDATA"):
        roots.append(Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Jython")
    names = launcher_names(platform)
    for root in roots:
        for name in names:
            candidate = root / "bin" / name
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return candidate.absolute()
    return None


def missing_dependency(reason):
    if is_strict():
        pytest.fail(reason, pytrace=False)
    pytest.skip(reason)


def require_jython(jar: Path) -> Path:
    launcher = find_jython()
    if launcher is None:
        missing_dependency(f"Jython unavailable (JYTHON={os.getenv('JYTHON')!r}, check PATH)")
    if not jar.is_file():
        missing_dependency(f"Missing UACalc jar: {jar}")
    return launcher
