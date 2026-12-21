import pytest

import live_jython as live


def executable(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    path.chmod(0o755)
    return path


def test_override_precedes_path(tmp_path, monkeypatch):
    on_path = executable(tmp_path / live.launcher_names()[0])
    override = executable(tmp_path / "custom installation" / on_path.name)
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.delenv("JYTHON", raising=False)
    assert live.find_jython() == on_path
    monkeypatch.setenv("JYTHON", str(override))
    assert live.find_jython() == override
    monkeypatch.setenv("JYTHON", str(tmp_path / "missing"))
    assert live.find_jython() is None


@pytest.mark.parametrize("windows", [True, False])
def test_fallback(tmp_path, monkeypatch, windows):
    monkeypatch.delenv("JYTHON", raising=False)
    monkeypatch.setattr(live.shutil, "which", lambda name: None)
    monkeypatch.setattr(live.Path, "home", lambda: tmp_path)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    platform = "nt" if windows else "posix"
    if windows:
        expected = tmp_path / "Programs/Jython/bin/jython.exe"
    else:
        expected = tmp_path / "jython/bin/jython"
    assert live.find_jython(platform) is None
    executable(expected)
    assert live.find_jython(platform) == expected


@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize("missing", ["Jython", "jar"])
def test_missing_dependency(tmp_path, monkeypatch, strict, missing):
    monkeypatch.setenv("UACALC_STRICT_TESTS", "1" if strict else "0")
    launcher = None if missing == "Jython" else tmp_path / "jython"
    monkeypatch.setattr(live, "find_jython", lambda: launcher)
    with pytest.raises(pytest.fail.Exception if strict else pytest.skip.Exception, match=missing):
        live.require_jython(tmp_path / "uacalc.jar")
