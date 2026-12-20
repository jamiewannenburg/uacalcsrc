"""
uacalc_lib - Rust extension module for UACalc.

This package contains the native Rust extension module and type stubs.
The actual implementation is provided by the Rust extension built by maturin.

During development (maturin develop), the native extension (.so/.pyd) will be
copied to this directory. The type stubs in __init__.pyi provide type information
for IDEs and type checkers.
"""

from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import sys
import sysconfig
from urllib.parse import unquote, urlparse

# For maturin's mixed rust/python pattern with PyO3:
# When we have an __init__.py, Python imports this file instead of the native extension.
# We need to explicitly load the native extension and expose its contents.

_package_dir = pathlib.Path(__file__).resolve().parent
_native_loaded = False


def _abi_tag() -> str:
    vi = sys.version_info
    return f"cp{vi.major}{vi.minor}"


def _is_site_packages_path(path: pathlib.Path) -> bool:
    lowered = {part.lower() for part in path.parts}
    return "site-packages" in lowered or "dist-packages" in lowered


def _find_repo_root(start: pathlib.Path) -> pathlib.Path | None:
    for directory in (start, *start.parents):
        if (directory / "pyproject.toml").is_file() and (directory / "uacalc_lib" / "Cargo.toml").is_file():
            return directory
    return None


def _path_from_file_url(url: str) -> pathlib.Path | None:
    parsed = urlparse(url)
    if parsed.scheme != "file":
        return None
    # Windows file URLs are file:///C:/... ; unquote handles encoding.
    raw = unquote(parsed.path)
    if len(raw) >= 3 and raw[0] == "/" and raw[2] == ":":
        raw = raw[1:]
    return pathlib.Path(raw)


def _normalize_editable_project_root(location: pathlib.Path) -> pathlib.Path | None:
    """Map a ``direct_url.json`` location to the uacalcsrc project root."""
    loc = location.resolve()
    if (loc / "pyproject.toml").is_file() and (loc / "uacalc_lib" / "Cargo.toml").is_file():
        return loc
    if loc.name == "uacalc_lib" and (loc.parent / "pyproject.toml").is_file():
        return loc.parent.resolve()
    parent = loc.parent
    if (parent / "pyproject.toml").is_file() and (parent / "uacalc_lib" / "Cargo.toml").is_file():
        return parent.resolve()
    return None


def editable_project_root() -> pathlib.Path | None:
    """Project root when this install is editable (``maturin develop`` / PEP 660)."""
    import importlib.metadata as im

    for dist_name in ("uacalc", "uacalc_lib"):
        try:
            dist = im.distribution(dist_name)
        except im.PackageNotFoundError:
            continue
        try:
            payload = json.loads(dist.read_text("direct_url.json"))
        except (FileNotFoundError, OSError, json.JSONDecodeError):
            continue
        if not payload.get("dir_info", {}).get("editable"):
            return None
        url = payload.get("url", "")
        location = _path_from_file_url(url)
        if location is None:
            continue
        root = _normalize_editable_project_root(location)
        if root is not None:
            return root
    return None


def checkout_native_dir(package_dir: pathlib.Path) -> pathlib.Path | None:
    """``<repo>/python/uacalc_lib`` when an editable install may load natives from the checkout."""
    if os.environ.get("UACALC_LIB_DEVELOP") == "1":
        forced = pathlib.Path(os.environ.get("UACALC_LIB_REPO", ".")).resolve() / "python" / "uacalc_lib"
        if forced.is_dir() and forced.resolve() != package_dir.resolve():
            return forced
    root = editable_project_root()
    if root is None:
        return None
    dev_native = root / "python" / "uacalc_lib"
    if not dev_native.is_dir():
        return None
    if dev_native.resolve() == package_dir.resolve():
        return None
    return dev_native


def _extension_name_suffixes() -> tuple[str, ...]:
    suffixes = sysconfig.get_config_var("EXTENSION_SUFFIXES")
    if suffixes:
        return tuple(suffixes)
    ext_suffix = sysconfig.get_config_var("EXT_SUFFIX")
    if ext_suffix:
        return (ext_suffix,)
    vi = sys.version_info
    if sys.platform == "win32":
        return (f".cp{vi.major}{vi.minor}-win_amd64.pyd", ".pyd")
    if sys.platform == "darwin":
        return (f".cp{vi.major}{vi.minor}-darwin.so", ".so")
    return (f".cp{vi.major}{vi.minor}-x86_64-linux-gnu.so", ".so")


def _glob_native_modules(root: pathlib.Path) -> list[pathlib.Path]:
    exact_suffixes = _extension_name_suffixes()
    seen: set[pathlib.Path] = set()
    found: list[pathlib.Path] = []

    def _add(path: pathlib.Path) -> None:
        key = path.resolve()
        if key in seen:
            return
        seen.add(key)
        found.append(path)

    for suffix in exact_suffixes:
        for path in root.glob(f"uacalc_lib{suffix}"):
            _add(path)
    tag = _abi_tag()
    for path in root.glob(f"uacalc_lib.{tag}-*"):
        if path.suffix in {".pyd", ".so", ".dylib"}:
            _add(path)
    # Last resort: untagged globs (wrong ABI may exist in old trees).
    for pattern in ("uacalc_lib.*.pyd", "uacalc_lib.*.so", "uacalc_lib.*.dylib"):
        for path in root.glob(pattern):
            _add(path)
    return found


def _abi_match_rank(path: pathlib.Path) -> int:
    name = path.name
    for suffix in _extension_name_suffixes():
        if name == f"uacalc_lib{suffix}":
            return 0
    tag = _abi_tag()
    # Wheel-style name: ``uacalc_lib.cp314-win_amd64.pyd`` (tag right after ``uacalc_lib.``).
    if name.startswith(f"uacalc_lib.{tag}-"):
        return 0
    return 1


def extension_candidates(package_dir: pathlib.Path | None = None) -> list[pathlib.Path]:
    """Return native extension paths to try, highest priority first.

    Ordering (first successful load wins):

    1. Exact ABI suffix for the running interpreter before other ``uacalc_lib.*`` globs.
    2. For **editable** installs only: the checkout ``python/uacalc_lib`` artifact
       over a co-located ``site-packages`` copy (stale Windows ``maturin develop``).
    3. Newer ``mtime`` within the same priority tier.

    Non-editable wheels never search outside ``package_dir``, even when the venv lives
    inside a source checkout (no stray checkout ``.pyd`` over the wheel binary).
    Set ``UACALC_LIB_DEVELOP=1`` to force the checkout directory when needed.
    """
    pkg = (package_dir or _package_dir).resolve()
    roots: list[tuple[pathlib.Path, int]] = [(pkg, 0)]
    dev = checkout_native_dir(pkg)
    if dev is not None:
        roots.append((dev, 1))

    seen: set[pathlib.Path] = set()
    matches: list[pathlib.Path] = []
    for root, _ in roots:
        for path in _glob_native_modules(root):
            key = path.resolve()
            if key in seen:
                continue
            seen.add(key)
            matches.append(path)

    def _location_priority(path: pathlib.Path) -> int:
        parent = path.resolve().parent
        if dev is not None and parent == dev.resolve():
            return 2
        if parent == pkg:
            return 1
        return 0

    def _sort_key(path: pathlib.Path) -> tuple[int, int, int, float]:
        return (
            _abi_match_rank(path),
            -_location_priority(path),
            -path.stat().st_mtime,
        )

    matches.sort(key=_sort_key)
    return matches


_stdlib_modules = frozenset({"importlib", "sys"})

for ext_file in extension_candidates():
    try:
        spec = importlib.util.spec_from_file_location("uacalc_lib", ext_file)
        if not (spec and spec.loader):
            continue
        _package = sys.modules[__name__]
        _held = sys.modules.pop(__name__, None)
        try:
            _native = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(_native)
            for name in dir(_native):
                if name in _stdlib_modules:
                    continue
                if not name.startswith("_") or name in (
                    "__file__",
                    "__name__",
                    "__package__",
                    "__doc__",
                ):
                    setattr(_package, name, getattr(_native, name))
            _native_loaded = True
            break
        finally:
            sys.modules[__name__] = _package
            if _held is not None and _held is not _package:
                pass  # keep the live package in sys.modules
    except Exception:
        continue

if _native_loaded:
    _pkg = sys.modules[__name__]
    for _leak in (
        "_native",
        "_temp_module",
        "_held",
        "_package",
        "_stdlib_modules",
        "importlib",
        "sys",
        "pathlib",
        "importlib.util",
    ):
        _pkg.__dict__.pop(_leak, None)

if not _native_loaded:
    try:
        _temp_module = sys.modules.pop(__name__, None)
        try:
            import importlib

            _native = importlib.import_module("uacalc_lib")
            if getattr(_native, "__file__", None) != __file__:
                sys.modules[__name__] = _native
                _native_loaded = True
        finally:
            if not _native_loaded and _temp_module is not None:
                sys.modules[__name__] = _temp_module
    except Exception:
        pass