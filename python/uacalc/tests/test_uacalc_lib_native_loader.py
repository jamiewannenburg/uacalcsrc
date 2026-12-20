"""Tests for :mod:`uacalc_lib` native-extension candidate selection."""

from __future__ import annotations

import importlib.util
import pathlib
import time

import pytest

_REPO_UACALC_LIB = pathlib.Path(__file__).resolve().parents[2] / "uacalc_lib"


def _loader_module():
    """Load the checkout ``python/uacalc_lib/__init__.py`` (not site-packages)."""
    init_path = _REPO_UACALC_LIB / "__init__.py"
    spec = importlib.util.spec_from_file_location(
        "uacalc_lib_native_loader_under_test",
        init_path,
        submodule_search_locations=[str(_REPO_UACALC_LIB)],
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def lib_loader():
    return _loader_module()


def _touch(path: pathlib.Path, *, mtime: float | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    if mtime is not None:
        path.touch()
        import os

        os.utime(path, (mtime, mtime))


class TestExtensionCandidates:
    def test_wheel_in_repo_checkout_does_not_use_checkout_native(
        self,
        lib_loader,
        tmp_path: pathlib.Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        repo = tmp_path / "uacalcsrc"
        dev = repo / "python" / "uacalc_lib"
        site = tmp_path / ".venv" / "Lib" / "site-packages" / "uacalc_lib"
        site.mkdir(parents=True)
        suffix = lib_loader._extension_name_suffixes()[0]
        wheel_pyd = site / f"uacalc_lib{suffix}"
        stray_pyd = dev / f"uacalc_lib{suffix}"
        now = time.time()
        _touch(wheel_pyd, mtime=now)
        _touch(stray_pyd, mtime=now + 1000)

        monkeypatch.setattr(lib_loader, "editable_project_root", lambda: None)
        monkeypatch.delenv("UACALC_LIB_DEVELOP", raising=False)

        candidates = lib_loader.extension_candidates(site)
        paths = [p.resolve() for p in candidates]
        assert wheel_pyd.resolve() in paths
        assert stray_pyd.resolve() not in paths
        assert paths[0] == wheel_pyd.resolve()

    def test_editable_prefers_checkout_binary_over_stale_site_packages(
        self,
        lib_loader,
        tmp_path: pathlib.Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        repo = tmp_path / "uacalcsrc"
        repo.mkdir()
        (repo / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        (repo / "uacalc_lib").mkdir(parents=True)
        (repo / "uacalc_lib" / "Cargo.toml").write_text("[package]\n", encoding="utf-8")
        dev = repo / "python" / "uacalc_lib"
        site = tmp_path / ".venv" / "Lib" / "site-packages" / "uacalc_lib"
        site.mkdir(parents=True)
        suffix = lib_loader._extension_name_suffixes()[0]
        stale = site / f"uacalc_lib{suffix}"
        fresh = dev / f"uacalc_lib{suffix}"
        base = time.time()
        _touch(stale, mtime=base + 5000)
        _touch(fresh, mtime=base)

        monkeypatch.setattr(lib_loader, "editable_project_root", lambda: repo)
        monkeypatch.delenv("UACALC_LIB_DEVELOP", raising=False)

        candidates = lib_loader.extension_candidates(site)
        assert candidates
        assert candidates[0].resolve() == fresh.resolve()

    def test_abi_tag_matching_orders_current_interpreter_first(
        self,
        lib_loader,
        tmp_path: pathlib.Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        pkg = tmp_path / "uacalc_lib"
        pkg.mkdir()
        primary_suffix = lib_loader._extension_name_suffixes()[0]
        right = pkg / f"uacalc_lib{primary_suffix}"
        tag = lib_loader._abi_tag()
        wrong_tag = "cp311" if tag != "cp311" else "cp310"
        wrong = pkg / f"uacalc_lib.{wrong_tag}-legacy.pyd"
        base = time.time()
        _touch(wrong, mtime=base + 100)
        _touch(right, mtime=base)

        monkeypatch.setattr(lib_loader, "editable_project_root", lambda: None)
        monkeypatch.delenv("UACALC_LIB_DEVELOP", raising=False)

        candidates = lib_loader.extension_candidates(pkg)
        assert lib_loader._abi_match_rank(candidates[0]) == 0
        assert candidates[0].resolve() == right.resolve()
        assert lib_loader._abi_match_rank(candidates[-1]) == 1 or len(candidates) == 1

    def test_editable_via_pth_uses_package_dir_only(
        self,
        lib_loader,
        tmp_path: pathlib.Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        repo = tmp_path / "uacalcsrc"
        repo.mkdir()
        (repo / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        (repo / "uacalc_lib").mkdir(parents=True)
        (repo / "uacalc_lib" / "Cargo.toml").write_text("[package]\n", encoding="utf-8")
        dev = repo / "python" / "uacalc_lib"
        suffix = lib_loader._extension_name_suffixes()[0]
        native = dev / f"uacalc_lib{suffix}"
        _touch(native)

        monkeypatch.setattr(lib_loader, "editable_project_root", lambda: repo)
        monkeypatch.delenv("UACALC_LIB_DEVELOP", raising=False)

        candidates = lib_loader.extension_candidates(dev)
        assert [p.resolve() for p in candidates] == [native.resolve()]