"""Lattice limit errors, library stdout hygiene, and construction limit kwargs."""

from __future__ import annotations

from pathlib import Path

import pytest

import uacalc as ua
import uacalc_lib
from uacalc._bridge import lib_call

pytest.importorskip("uacalc_lib")

REPO_ROOT = Path(__file__).resolve().parents[3]
ALGEBRAS = REPO_ROOT / "resources" / "algebras"

# Java/master sizes: Con, join-irreducibles, atoms, Sub.
_LATTICE_SIZES = {
    "cyclic2.ua": (2, 1, 1, 3),
    "cyclic3.ua": (2, 1, 1, 3),
    "m3.ua": (2, 1, 1, 20),
    "n5.ua": (5, 3, 1, 23),
    "baker2.ua": (2, 1, 1, 4),
}

_RAW_LIMIT_ERRORS = (
    uacalc_lib.ResourceLimitError,
    TimeoutError,
    KeyboardInterrupt,
)


def _load(name: str) -> ua.Algebra:
    path = ALGEBRAS / name
    if not path.is_file():
        pytest.skip(f"missing {path}")
    return ua.load(path)


def _con(algebra: ua.Algebra):
    return uacalc_lib.alg.CongruenceLattice(algebra.small_algebra())


def _sub(algebra: ua.Algebra):
    return uacalc_lib.alg.SubalgebraLattice(algebra.small_algebra())


def _assert_no_panic(exc: BaseException) -> None:
    assert "PanicException" not in type(exc).__name__
    assert isinstance(exc, _RAW_LIMIT_ERRORS)


def _call_or_limit(fn) -> None:
    try:
        fn()
    except BaseException as exc:
        _assert_no_panic(exc)


class TestLatticeParity:
    @pytest.mark.parametrize("filename, expected", sorted(_LATTICE_SIZES.items()))
    def test_con_ji_atoms_sub_match_master(self, filename, expected):
        alg = _load(filename)
        con_n, ji_n, atoms_n, sub_n = expected
        con = _con(alg)
        sub = _sub(alg)
        assert len(con.universe()) == con_n
        assert len(con.join_irreducibles()) == ji_n
        assert len(con.atoms()) == atoms_n
        assert len(sub.universe()) == sub_n


class TestCongruenceLatticeLimits:
    @pytest.mark.parametrize(
        "setup",
        [
            lambda: ua.limits(max_size=0),
            lambda: ua.limits(memory_mb=0),
        ],
    )
    @pytest.mark.parametrize(
        "call",
        [
            lambda con: con.atoms(),
            lambda con: con.irredundant_meet_decomposition(),
            lambda con: con.join_irreducibles(),
            lambda con: con.meet_irreducibles(),
            lambda con: con.complements(con.zero()),
            lambda con: con.find_maximal_chain(),
            lambda con: con.is_distributive(),
            lambda con: con.permutability_level(),
            lambda con: con.upper_covers_map(),
            lambda con: con.make_universe(),
            lambda con: con.find_join_irred(con.zero(), con.one()),
            lambda con: con.find_meet_irred(con.zero(), con.one()),
            lambda con: con.join_irreducible(con.one()),
            lambda con: con.meet_irreducible(con.zero()),
            lambda con: con.join_prime(con.one()),
            lambda con: con.get_basic_lattice(),
        ],
    )
    def test_public_methods_raise_limit_errors_not_panic(self, setup, call):
        alg = _load("n5.ua")
        with setup():
            con = _con(alg)
            with pytest.raises(BaseException) as err:
                call(con)
        _assert_no_panic(err.value)

    def test_timeout_zero_never_panics(self):
        alg = _load("n5.ua")
        calls = [
            lambda con: con.atoms(),
            lambda con: con.irredundant_meet_decomposition(),
            lambda con: con.universe(),
            lambda con: con.make_universe(),
            lambda con: con.permutability_level(),
            lambda con: con.get_basic_lattice(),
        ]
        with ua.limits(timeout=0):
            for call in calls:
                _call_or_limit(lambda call=call: call(_con(alg)))

    def test_lib_call_translates_atoms_limit(self):
        alg = _load("n5.ua")
        with ua.limits(max_size=0):
            with pytest.raises(ua.SizeLimitError, match="element limit"):
                lib_call(_con(alg).atoms)

    def test_atoms_succeed_after_limits_cleared(self):
        alg = _load("n5.ua")
        with ua.limits(max_size=0):
            with pytest.raises(uacalc_lib.ResourceLimitError, match="element limit"):
                _con(alg).atoms()
        assert len(_con(alg).atoms()) == 1


class TestSubalgebraLatticeLimits:
    @pytest.mark.parametrize(
        "setup",
        [
            lambda: ua.limits(max_size=0),
            lambda: ua.limits(memory_mb=0),
        ],
    )
    @pytest.mark.parametrize(
        "call",
        [
            lambda sub: sub.find_minimal_sized_generating_set(),
            lambda sub: sub.join_irreducibles_po(),
            lambda sub: sub.get_basic_lattice(),
        ],
    )
    def test_public_methods_raise_limit_errors_not_panic(self, setup, call):
        alg = _load("m3.ua")
        with setup():
            sub = _sub(alg)
            with pytest.raises(BaseException) as err:
                call(sub)
        _assert_no_panic(err.value)

    def test_timeout_zero_never_panics(self):
        alg = _load("m3.ua")
        with ua.limits(timeout=0):
            _call_or_limit(lambda: _sub(alg).join(_sub(alg).zero(), _sub(alg).one()))
            _call_or_limit(lambda: _sub(alg).make_sg([0]))
            _call_or_limit(lambda: _sub(alg).find_minimal_sized_generating_set())
            _call_or_limit(lambda: _sub(alg).get_basic_lattice())

    def test_join_succeeds_after_limits_cleared(self):
        alg = _load("m3.ua")
        with ua.limits(timeout=0):
            with pytest.raises(TimeoutError, match="time limit"):
                _sub(alg).join(_sub(alg).zero(), _sub(alg).one())
        joined = _sub(alg).join(_sub(alg).zero(), _sub(alg).one())
        assert joined.universe_size() == alg.cardinality()


class TestLibraryStdout:
    def test_free_algebra_and_find_equation_are_silent(self, capsys):
        m3 = _load("m3.ua")
        c2 = _load("cyclic2.ua")
        c3 = _load("cyclic3.ua")
        ua.free_algebra(m3, 2)
        ua.find_equation_of_a_not_b(c2, c3, [0, 1, 2])
        captured = capsys.readouterr()
        assert captured.out == ""
        noisy = (
            "gens v length",
            "projs size",
            "thin size",
            "pass:",
            "Constructing free algebra",
        )
        combined = captured.out + captured.err
        for marker in noisy:
            assert marker not in combined


class TestConstructionLimitKwargs:
    def test_subalgebra_per_call_timeout(self):
        m3 = _load("m3.ua")
        with pytest.raises(ua.TimeLimitError, match="time limit"):
            ua.subalgebra(m3, list(m3.universe), timeout=0)
        assert ua.subalgebra(m3, list(m3.universe), timeout=30).cardinality() == 5

    def test_product_and_power_accept_limit_kwargs(self):
        c2, c3 = _load("cyclic2.ua"), _load("cyclic3.ua")
        with pytest.raises(ua.SizeLimitError, match="element limit"):
            ua.product(c2, c3, max_size=0)
        assert ua.product(c2, c3, max_size=10_000).cardinality() == 6
        assert ua.power(c2, 2, timeout=30).cardinality() == 4

    def test_quotient_and_homomorphic_image_kwargs(self):
        c3 = _load("cyclic3.ua")
        theta = [[0, 1, 2]]
        with pytest.raises(ua.SizeLimitError, match="element limit"):
            ua.quotient(c3, theta, max_size=0)
        assert ua.quotient(c3, theta, max_size=10_000).cardinality() == 1
        image = ua.homomorphic_image(c3, lambda x: 0, timeout=30)
        assert image.cardinality() == 1

    def test_subdirect_product_kwargs(self):
        c2 = _load("cyclic2.ua")
        diag = ua.subdirect_product(
            c2, c2, generators=[(0, 0), (1, 1)], max_size=10_000
        )
        assert set(diag.universe) == {(0, 0), (1, 1)}

    def test_per_call_override_beats_enclosing_limits(self):
        c2, c3 = _load("cyclic2.ua"), _load("cyclic3.ua")
        m3 = _load("m3.ua")
        with ua.limits(max_size=0):
            with pytest.raises(ua.SizeLimitError, match="element limit"):
                ua.product(c2, c3)
            assert ua.product(c2, c3, max_size=None).cardinality() == 6
        with ua.limits(max_size=10_000):
            with pytest.raises(ua.SizeLimitError, match="element limit"):
                ua.product(c2, c3, max_size=0)
        with ua.limits(timeout=0):
            with pytest.raises(ua.TimeLimitError, match="time limit"):
                ua.subalgebra(m3, list(m3.universe))
            assert ua.subalgebra(m3, list(m3.universe), timeout=None).cardinality() == 5

    def test_timeout_kwarg_and_enclosing_timeout(self):
        c2, c3 = _load("cyclic2.ua"), _load("cyclic3.ua")
        with pytest.raises(ua.TimeLimitError, match="time limit"):
            ua.product(c2, c3, timeout=0)
        with ua.limits(timeout=0):
            with pytest.raises(ua.TimeLimitError, match="time limit"):
                ua.quotient(c3, [[0, 1, 2]])
            assert ua.product(c2, c3, timeout=None).cardinality() == 6
