"""Per-computation budgets must include Python preflight and nested native work."""

import time

import pytest

import uacalc as ua


@pytest.fixture
def chain():
    return ua.Algebra([0, 1], {"meet": lambda x, y: min(x, y), "join": lambda x, y: max(x, y)})


@pytest.mark.parametrize("square", [lambda a: a * a, lambda a: a ** 2], ids=["product", "power"])
def test_idle_time_between_constructions_does_not_consume_timeout(chain, square):
    with ua.limits(timeout=0.2):
        assert square(chain).cardinality() == 4
        time.sleep(0.25)
        assert square(chain).cardinality() == 4


def test_failed_closure_does_not_charge_next_construction(chain):
    with ua.limits(max_size=4):
        with pytest.raises(ua.SizeLimitError):
            ua.free_algebra(chain, 3)
        assert (chain ** 2).cardinality() == 4


def test_nested_construction_shares_outer_deadline(chain):
    def image(label):
        time.sleep(0.25)
        # An independent deadline here would allow this power to finish.
        chain ** 2
        pytest.fail("nested construction restarted the expired outer budget")

    with pytest.raises(ua.TimeLimitError):
        ua.homomorphic_image(chain, image, timeout=0.2)
    assert (chain ** 2).cardinality() == 4


def test_nested_timeout_cannot_erase_outer_deadline(chain):
    def image(label):
        assert chain.power(2, timeout=None).cardinality() == 4
        time.sleep(0.25)
        return label

    with pytest.raises(ua.TimeLimitError):
        ua.homomorphic_image(chain, image, timeout=0.2)


def test_nested_timeout_can_shorten_budget_without_poisoning_outer_call(chain):
    def image(label):
        with pytest.raises(ua.TimeLimitError):
            chain.power(2, timeout=0)
        assert chain.power(2).cardinality() == 4
        return label

    assert ua.homomorphic_image(chain, image, timeout=10).cardinality() == 2
