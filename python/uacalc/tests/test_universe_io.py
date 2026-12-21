"""Persistence of non-default universe labels through the public Python API."""

import xml.etree.ElementTree as ET

import pytest

import uacalc as ua
from uacalc._universe import universes_equal


@pytest.mark.parametrize("labels", [
    (False, True),
    (101, -3),
    ("α\n<&?>", "β"),
    ((True, (None, 3.5)), (False, ("2", 2))),
])
def test_custom_universe_round_trip(tmp_path, labels):
    path = tmp_path / "custom.ua"
    alg = ua.Algebra(labels, {"swap": lambda x: labels[1 - labels.index(x)]}, name="swap")
    with pytest.warns(UserWarning, match="labels"):
        ua.save(alg, path)
    assert ET.parse(path).getroot().tag == "algebra"
    restored = ua.load(path)
    assert restored.name == "swap"
    assert universes_equal(restored.universe, labels)
    assert universes_equal((restored.eval("swap", labels[0]),), (labels[1],))
    wrapped = ua.Algebra.from_uacalc_lib(restored.small_algebra())
    assert universes_equal(wrapped.universe, labels)


def test_power_preserves_boolean_coordinates(tmp_path):
    path = tmp_path / "power.ua"
    power = ua.Algebra((False, True), {"id": lambda x: x}) ** 2
    with pytest.warns(UserWarning, match="labels"):
        power.save(path)
    restored = ua.load(path)
    assert universes_equal(restored.universe, power.universe)
    assert restored.eval("id", (True, False)) == (True, False)
    with pytest.raises(ValueError):
        restored.eval("id", (1, 0))


def test_default_universe_keeps_standard_xml(tmp_path):
    path = tmp_path / "default.ua"
    ua.Algebra((0, 1), {"id": lambda x: x}).save(path)
    assert b"uacalc-labels" not in path.read_bytes()
    assert ua.load(path).universe == (0, 1)


def test_unsupported_label_preserves_existing_file(tmp_path):
    path = tmp_path / "example.ua"
    path.write_bytes(b"existing")
    alg = ua.Algebra((b"x", b"y"), {"id": lambda x: x})
    with pytest.raises(TypeError, match="unsupported"):
        alg.save(path)
    assert path.read_bytes() == b"existing"


@pytest.mark.parametrize("payload", [b"1 [0]", b"1 [0,0]", b"2 [1,2]", b"1 [1,NaN]"])
def test_bad_metadata_rejected(tmp_path, payload):
    path = tmp_path / "bad.ua"
    ua.Algebra((0, 1), {"id": lambda x: x}).save(path)
    xml = path.read_bytes().replace(b"<algebra>", b"<?uacalc-labels " + payload + b"?>\n<algebra>")
    path.write_bytes(xml)
    with pytest.raises(ValueError):
        ua.load(path)
