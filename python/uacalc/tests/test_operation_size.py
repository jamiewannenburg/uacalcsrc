"""Dense integer universes for the public Operation factories."""

import pytest

from uacalc import Operation


@pytest.mark.parametrize(
    "factory, keyword, spec",
    [
        (Operation.from_func, "func", lambda x, y: (x - y) % 3),
        (Operation.from_table, "table", [[0, 2, 1], [1, 0, 2], [2, 1, 0]]),
        (Operation.from_dict, "mapping", {(x, y): (x - y) % 3 for x in range(3) for y in range(3)}),
    ],
)
def test_size_equivalent_to_range(factory, keyword, spec):
    expected = factory("minus", range(3), spec)
    for op in (
        factory("minus", size=3, **{keyword: spec}),
        factory("minus", universe=range(3), **{keyword: spec}),
    ):
        assert op.universe == (0, 1, 2)
        assert op.arity == 2
        for x in range(3):
            for y in range(3):
                assert op(x, y) == expected(x, y)
    with pytest.raises(TypeError, match="either universe or size"):
        factory("minus", range(3), spec, size=3)
    with pytest.raises(TypeError, match="either universe or size"):
        factory("minus", universe=range(3), size=3)
    with pytest.raises(TypeError, match="universe or size"):
        factory("minus", **{keyword: spec})


def test_size_nullary():
    assert Operation.from_table("zero", table=0, size=2, arity=0)() == 0
    assert Operation.from_func("zero", size=2, func=lambda: 0)() == 0
    assert Operation.from_dict("zero", size=2, mapping={(): 0})() == 0


@pytest.mark.parametrize("size", [True, False, 1.5, "2"])
def test_size_requires_integer(size):
    with pytest.raises(TypeError, match="size"):
        Operation.from_table("id", table=[0, 1], size=size)


@pytest.mark.parametrize("size", [0, -1])
def test_size_requires_positive(size):
    with pytest.raises(ValueError, match="size"):
        Operation.from_table("id", table=[0, 1], size=size)
