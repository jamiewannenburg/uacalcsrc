"""Boolean label collisions at the public API boundary."""

import pytest

import uacalc as ua

pytest.importorskip("uacalc_lib")


@pytest.mark.parametrize("flag", [False, True])
def test_tuple_cannot_impersonate_bool(flag):
    identity = ua.Algebra([flag, 2], {"id": lambda x: x}).op("id")
    for outsider in [(bool, flag), (True, flag), int(flag)]:
        with pytest.raises(ValueError, match="not in the universe"):
            identity(outsider)


@pytest.mark.parametrize("flag", [False, True])
def test_tuple_and_bool_can_coexist(flag):
    marker = (bool, flag)
    identity = ua.Algebra([flag, marker], {"id": lambda x: x}).op("id")
    assert identity(flag) is flag
    assert identity(marker) == marker


@pytest.mark.parametrize("labels", [(True, 0), (0, True), (False, 1), (1, False)])
def test_distinct_bool_and_int_survive_native_operations_and_views(labels):
    algebra = ua.Algebra(labels, {"id": lambda x: x})
    term = ua.Term("id(x)")
    sub = algebra.sub().universe()
    zero = algebra.con().zero()
    for label in labels:
        result = term.eval(algebra, x=label)
        assert type(result) is type(label)
        assert result == label
        assert frozenset([label]) in sub
        assert zero.related(label, label)
    assert not zero.related(*labels)


@pytest.mark.parametrize("nested", [False, True])
def test_product_checks_boolean_coordinates_recursively(nested):
    base = ua.Algebra([0, True], {"id": lambda x: x})
    product = base ** 2
    valid, invalid = (0, True), (0, 1)
    if nested:
        product = product * base
        valid, invalid = (valid, True), (invalid, True)
    assert product.op("id")(valid) == valid
    with pytest.raises(ValueError, match="not in the universe"):
        product.op("id")(invalid)
    with pytest.raises(ValueError, match="not in the universe"):
        ua.Term("id(x)").eval(product, x=invalid)
    with pytest.raises(ValueError, match="not in the universe"):
        product.con().cg(valid, invalid)


def test_user_tuple_labels_must_match_operation_universe():
    identity = ua.Operation.from_func("id", [(0, True)], lambda x: x)
    with pytest.raises(ValueError, match="universe"):
        ua.Algebra([(0, 1)], [identity])
