"""Java IntArray references belong to the array returned at lookup time."""

import pytest

from org.uacalc.util import IntArray


def test_replacement_detaches_both_accessors_together():
    owner = IntArray([1, 2])
    old = owner.getArray()
    alias = owner.toArray()
    owner.set(1, 7)
    owner.setIntArray([3, 4])

    assert list(old) == [1, 7]
    old[0] = 9
    assert list(alias) == [9, 7]
    assert owner.get(0) == 3
    owner.toArray()[1] = 8
    assert list(owner.getArray()) == [3, 8]
    assert list(old) == [9, 7]


def test_multiple_replacements_keep_distinct_lengths_and_contents():
    owner = IntArray([1, 2])
    first = owner.toArray()
    owner.setIntArray([3, 4, 5])
    second = owner.getArray()
    second[2] = 6
    owner.setIntArray([7])
    first[:] = [8, 9]
    second[0] = 10
    assert list(first) == [8, 9]
    assert list(second) == [10, 4, 6]
    assert list(owner.toArray()) == [7]
    assert owner.universeSize() == 2


def test_failed_replacement_preserves_live_reference():
    owner = IntArray([1, 2])
    view = owner.getArray()
    with pytest.raises(OverflowError):
        owner.setIntArray([2**40])
    view[0] = 3
    assert owner.get(0) == 3
