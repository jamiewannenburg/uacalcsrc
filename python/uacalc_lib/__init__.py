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
import pathlib
import sys

# For maturin's mixed rust/python pattern with PyO3:
# When we have an __init__.py, Python imports this file instead of the native extension.
# We need to explicitly load the native extension and expose its contents.

_package_dir = pathlib.Path(__file__).resolve().parent
_native_was_loaded = False


def _abi_tag() -> str:
    vi = sys.version_info
    return f"cp{vi.major}{vi.minor}"


def _path_from_file_url(url: str) -> pathlib.Path | None:
    from urllib.parse import urlparse
    from urllib.request import url2pathname

    parsed = urlparse(url)
    if parsed.scheme != "file":
        return None
    return pathlib.Path(url2pathname(parsed.path))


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


def _editable_project_root() -> pathlib.Path | None:
    """Project root when this install is editable (``maturin develop`` / PEP 660)."""
    import json

    import importlib.metadata as im

    for dist_name in ("uacalc", "uacalc_lib"):
        try:
            dist = im.distribution(dist_name)
        except im.PackageNotFoundError:
            continue
        raw = dist.read_text("direct_url.json")
        if not raw:
            continue
        try:
            payload = json.loads(raw)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        dir_info = payload.get("dir_info")
        if not isinstance(dir_info, dict) or not dir_info.get("editable"):
            continue
        url = payload.get("url", "")
        location = _path_from_file_url(url)
        if location is None:
            continue
        root = _normalize_editable_project_root(location)
        if root is not None:
            return root
    return None


def _checkout_native_dir(package_dir: pathlib.Path) -> pathlib.Path | None:
    """``<repo>/python/uacalc_lib`` when an editable install may load natives from the checkout."""
    import os

    if os.environ.get("UACALC_LIB_DEVELOP") == "1":
        forced = pathlib.Path(os.environ.get("UACALC_LIB_REPO", ".")).resolve() / "python" / "uacalc_lib"
        if forced.is_dir() and forced.resolve() != package_dir.resolve():
            return forced
    root = _editable_project_root()
    if root is None:
        return None
    dev_native = root / "python" / "uacalc_lib"
    if not dev_native.is_dir():
        return None
    if dev_native.resolve() == package_dir.resolve():
        return None
    return dev_native


def _extension_name_suffixes() -> tuple[str, ...]:
    import sysconfig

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
    for pattern in ("uacalc_lib.*.pyd", "uacalc_lib.*.so", "uacalc_lib.*.dylib"):
        for path in root.glob(pattern):
            _add(path)
    return found


def _abi_match_rank(path: pathlib.Path) -> int:
    """Lower is better: 0 = ``EXTENSION_SUFFIXES``, 1 = ``uacalc_lib.{tag}-*``, 2 = fallback glob."""
    name = path.name
    for suffix in _extension_name_suffixes():
        if name == f"uacalc_lib{suffix}":
            return 0
    tag = _abi_tag()
    if name.startswith(f"uacalc_lib.{tag}-"):
        return 1
    return 2


def _extension_candidates(package_dir: pathlib.Path | None = None) -> list[pathlib.Path]:
    """Return native extension paths to try, highest priority first.

    Ordering (first successful load wins):

    1. Exact ``EXTENSION_SUFFIXES`` match, then ``uacalc_lib.{abi}-*``, then other globs.
    2. For **editable** installs only: checkout ``python/uacalc_lib`` over co-located
       ``site-packages`` (stale Windows ``maturin develop``).
    3. Newer ``mtime`` within the same tier.

    Non-editable wheels search only ``package_dir``, even when the venv is inside a checkout.
    Set ``UACALC_LIB_DEVELOP=1`` to force the checkout directory.
    """
    pkg = (package_dir or _package_dir).resolve()
    dev = _checkout_native_dir(pkg)
    roots: list[pathlib.Path] = [pkg]
    if dev is not None:
        roots.append(dev)

    seen: set[pathlib.Path] = set()
    matches: list[pathlib.Path] = []
    for root in roots:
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

    def _sort_key(path: pathlib.Path) -> tuple[int, int, float]:
        return (
            _abi_match_rank(path),
            -_location_priority(path),
            -path.stat().st_mtime,
        )

    matches.sort(key=_sort_key)
    return matches


_loader_globals = frozenset(
    {
        "_abi_tag",
        "_path_from_file_url",
        "_normalize_editable_project_root",
        "_editable_project_root",
        "_checkout_native_dir",
        "_extension_name_suffixes",
        "_glob_native_modules",
        "_abi_match_rank",
        "_extension_candidates",
        "_bind_native_extension",
        "_package_dir",
        "_native_was_loaded",
        "_loader_globals",
        "_stdlib_modules",
        "_native",
        "_temp_module",
        "_held",
        "_package",
        "importlib",
        "sys",
        "pathlib",
        "importlib.util",
    }
)

_stdlib_modules = frozenset({"importlib", "sys"})


def _bind_native_extension() -> None:
    global _native_was_loaded

    for ext_file in _extension_candidates():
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
                _native_was_loaded = True
                break
            finally:
                sys.modules[__name__] = _package
        except Exception:
            continue

    if not _native_was_loaded:
        try:
            _temp_module = sys.modules.pop(__name__, None)
            try:
                import importlib as _importlib_mod

                _native = _importlib_mod.import_module("uacalc_lib")
                if getattr(_native, "__file__", None) != __file__:
                    sys.modules[__name__] = _native
                    _native_was_loaded = True
                    return
            finally:
                if not _native_was_loaded and _temp_module is not None:
                    sys.modules[__name__] = _temp_module
        except Exception:
            pass

    if _native_was_loaded:
        pkg = sys.modules[__name__]
        for leak in _loader_globals:
            pkg.__dict__.pop(leak, None)


# Loading this file under an alias to inspect candidate selection must never
# rebind the active package to a second copy of the native extension.
if __name__ == "uacalc_lib":
    _bind_native_extension()
