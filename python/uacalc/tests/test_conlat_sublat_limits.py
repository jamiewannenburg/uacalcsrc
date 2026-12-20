"""Congruence/subalgebra lattice limits, recovery, and clean stdout."""

from __future__ import annotations

import io
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

import uacalc as ua
from uacalc.errors import LimitError, SizeLimitError, TimeLimitError

pytest.importorskip("uacalc_lib")

REPO_ROOT = Path(__file__).resolve().parents[3]
ALGEBRAS = REPO_ROOT / "resources" / "algebras"


def _load(name: str) -> ua.Algebra:
    path = ALGEBRAS / name
    if not path.is_file():
        pytest.skip(name)
    return ua.load(path)


def _capture(fn):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        result = fn()
    return result, stdout.getvalue(), stderr.getvalue()


class TestConSublatLimits:
    def test_con_universe_and_principals_respect_max_size(self):
        A = _load("lyndon.ua")
        con = A.con()
        with ua.limits(max_size=2):
            with pytest.raises(SizeLimitError):
                con.cardinality()
        assert con.cardinality() >= 10
        fresh = _load("lyndon.ua").con()
        with ua.limits(max_size=1):
            with pytest.raises(SizeLimitError):
                fresh.principals()
        assert fresh.principals()
        assert fresh.cardinality() >= 10

    def test_con_join_meet_irreducibles_and_cg_respect_timeout(self):
        A = _load("lyndon.ua")
        con = A.con()
        with ua.limits(timeout=0):
            with pytest.raises(TimeLimitError):
                con.cardinality()
        with ua.limits(timeout=0):
            with pytest.raises(TimeLimitError):
                ua.lat.join_irreducibles(con)
        with ua.limits(timeout=0):
            with pytest.raises(TimeLimitError):
                ua.lat.meet_irreducibles(con)
        with ua.limits(timeout=0):
            with pytest.raises(TimeLimitError):
                con.cg(A.universe[0], A.universe[1])
        assert ua.lat.join_irreducibles(con)
        assert ua.lat.meet_irreducibles(con)
        theta = con.cg(A.universe[0], A.universe[1])
        assert theta.related(A.universe[0], A.universe[1])

    def test_sub_universe_sg_and_irreducibles_respect_max_size(self):
        A = _load("m4.ua")
        sub = A.sub()
        with ua.limits(max_size=4):
            with pytest.raises(SizeLimitError):
                sub.cardinality()
        assert sub.cardinality() == 31
        fresh = _load("m4.ua").sub()
        with ua.limits(max_size=1):
            with pytest.raises(SizeLimitError):
                ua.lat.join_irreducibles(fresh)
        assert ua.lat.join_irreducibles(fresh)
        generated = sub.sg([0, 1])
        assert generated
        with ua.limits(timeout=0):
            with pytest.raises(TimeLimitError):
                A.sub().sg([0, 1])
        assert A.sub().sg([0, 1])

    def test_limit_error_does_not_poison_cached_views(self):
        A = _load("m4.ua")
        assert A.con() is A.con()
        assert A.sub() is A.sub()
        with ua.limits(max_size=1):
            with pytest.raises(LimitError):
                A.con().cardinality()
            with pytest.raises(LimitError):
                A.sub().cardinality()
        assert A.con().cardinality() >= 2
        assert A.sub().cardinality() == 31
        A.con().cg(0, 1)
        A.sub().sg([0])
        assert A.con().lat().cardinality() == A.con().cardinality()
        assert A.sub().lat().cardinality() == 31

    def test_lib_con_sub_enumerators_raise_typed_limits(self):
        import uacalc_lib

        lyndon = uacalc_lib.io.AlgebraReader.new_from_file(
            str(ALGEBRAS / "lyndon.ua")
        ).read_algebra_file()
        m4 = uacalc_lib.io.AlgebraReader.new_from_file(
            str(ALGEBRAS / "m4.ua")
        ).read_algebra_file()
        con = lyndon.con()
        sub = m4.sub()
        with ua.limits(timeout=0):
            with pytest.raises(TimeoutError, match="time limit"):
                con.join_irreducibles()
            with pytest.raises(TimeoutError, match="time limit"):
                con.meet_irreducibles()
            with pytest.raises(TimeoutError, match="time limit"):
                con.cg(0, 1)
            with pytest.raises(TimeoutError, match="time limit"):
                sub.join_irreducibles()
            with pytest.raises(TimeoutError, match="time limit"):
                sub.sg([0, 1])
        assert con.join_irreducibles()
        assert con.meet_irreducibles()
        assert sub.join_irreducibles()
        assert sub.cardinality() == 31


class TestCleanStdout:
    def test_con_sub_and_malcev_are_silent(self):
        A = _load("m3.ua")

        def work():
            con = A.con()
            sub = A.sub()
            return (
                con.cardinality(),
                tuple(con.principals()),
                ua.lat.join_irreducibles(con),
                ua.lat.meet_irreducibles(con),
                con.cg(0, 1),
                sub.cardinality(),
                sub.sg([0, 1]),
                ua.lat.join_irreducibles(sub),
                ua.malcev.malcev_term(A),
            )

        result, stdout, stderr = _capture(work)
        assert result[0] >= 2
        assert result[5] >= 2
        noise = (stdout + stderr).lower()
        for needle in (
            "projs size",
            "gens v length",
            "debug_closure",
            "failed to create basiclattice",
            "c = ",
            "msperapp",
            "warning:",
        ):
            assert needle not in noise
        assert stdout == ""
        assert stderr == ""

    def test_free_algebra_and_find_equation_are_silent(self, capsys):
        m3 = _load("m3.ua")
        c2 = _load("cyclic2.ua")
        c3 = _load("cyclic3.ua")
        ua.free_algebra(m3, 2)
        ua.find_equation_of_a_not_b(c2, c3, [0, 1, 2])
        captured = capsys.readouterr()
        combined = captured.out + captured.err
        for marker in (
            "gens v length",
            "projs size",
            "thin size",
            "pass:",
            "Constructing free algebra",
            "this works:",
        ):
            assert marker not in combined
        assert captured.out == ""


class TestLibPublicLatticeLimits:
    def test_con_public_methods_raise_typed_limits_not_panic(self):
        import uacalc_lib

        alg = _load("n5.ua")
        con = uacalc_lib.alg.CongruenceLattice(alg.small_algebra())
        with ua.limits(timeout=0):
            for call in (
                lambda: con.atoms(),
                lambda: con.join_irreducibles(),
                lambda: con.meet_irreducibles(),
                lambda: con.irredundant_meet_decomposition(),
                lambda: con.find_maximal_chain(),
                lambda: con.is_distributive(),
                lambda: con.permutability_level(),
                lambda: con.make_universe(),
                lambda: con.get_basic_lattice(),
                lambda: con.complements(con.zero()),
            ):
                with pytest.raises((uacalc_lib.ResourceLimitError, TimeoutError)):
                    call()
        assert len(con.atoms()) >= 1
        assert con.cardinality() == 5

    def test_sub_public_methods_raise_typed_limits_not_panic(self):
        import uacalc_lib

        alg = _load("m3.ua")
        sub = uacalc_lib.alg.SubalgebraLattice(alg.small_algebra())
        with ua.limits(timeout=0):
            with pytest.raises(TimeoutError, match="time limit"):
                sub.find_minimal_sized_generating_set()
            with pytest.raises(TimeoutError, match="time limit"):
                sub.join_irreducibles_po()
            with pytest.raises(TimeoutError, match="time limit"):
                sub.get_basic_lattice()
        gens = sub.find_minimal_sized_generating_set()
        assert gens.universe_size() >= 1
        assert sub.cardinality() == 20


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
