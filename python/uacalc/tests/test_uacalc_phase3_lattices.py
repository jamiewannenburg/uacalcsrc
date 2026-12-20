"""Phase 3 tests: congruence/subalgebra views, .lat(), and ua.lat.*."""

from __future__ import annotations

from pathlib import Path

import pytest

import uacalc as ua
from uacalc.lat import Congruence

pytest.importorskip("uacalc_lib")

REPO_ROOT = Path(__file__).resolve().parents[3]
ALGEBRAS = REPO_ROOT / "resources" / "algebras"

SAMPLE_FILES = ("m3.ua", "n5.ua", "cyclic3.ua", "sym3.ua", "baker2.ua", "lyndon.ua")


def _load(name: str) -> ua.Algebra:
    path = ALGEBRAS / name
    if not path.is_file():
        pytest.skip(name)
    return ua.load(path)


@pytest.fixture(scope="module")
def samples() -> dict[str, ua.Algebra]:
    return {name: _load(name) for name in SAMPLE_FILES}


class TestPackageSurface:
    def test_lat_module_exported(self):
        assert ua.lat is not None
        assert "lat" in ua.__all__
        assert hasattr(ua.lat, "is_distributive")
        assert hasattr(ua.lat, "from_covers")

    def test_algebra_has_con_sub_lat(self):
        A = _load("cyclic3.ua")
        assert callable(A.con)
        assert callable(A.sub)
        assert callable(A.lat)


class TestSampleAlgebras:
    @pytest.mark.parametrize("filename", SAMPLE_FILES)
    def test_con_and_sub_basics(self, filename: str, samples: dict[str, ua.Algebra]):
        A = samples[filename]
        con = A.con()
        sub = A.sub()
        assert con.cardinality() >= 1
        assert sub.cardinality() >= 1
        assert con.zero() in con
        assert con.one() in con
        assert sub.zero() in sub
        assert sub.one() in sub
        assert len(tuple(con)) == con.cardinality()
        assert len(tuple(sub)) == sub.cardinality()
        assert set(con.congruences()) == set(con.universe())
        assert set(sub.subuniverses()) == set(sub.universe())
        assert con.zero() == con.meet(con.zero(), con.one())
        assert con.one() == con.join(con.zero(), con.one())
        assert sub.leq(sub.zero(), sub.one())

    @pytest.mark.parametrize("filename", SAMPLE_FILES)
    def test_lat_conversion_is_join_meet_algebra(
        self, filename: str, samples: dict[str, ua.Algebra]
    ):
        A = samples[filename]
        for view in (A.con(), A.sub()):
            L = view.lat()
            assert isinstance(L, ua.Algebra)
            assert L.op("join").arity == 2
            assert L.op("meet").arity == 2
            assert L.cardinality() == view.cardinality()
            assert ua.lat.join(L, L.universe[0], L.universe[0]) == L.universe[0]
            assert ua.lat.is_modular(view) in (True, False)
            assert ua.lat.is_distributive(view.lat()) == ua.lat.is_distributive(view)

    @pytest.mark.parametrize("filename", SAMPLE_FILES)
    def test_view_irreducibles_match_lat(
        self, filename: str, samples: dict[str, ua.Algebra]
    ):
        A = samples[filename]
        con = A.con()
        universe = con.universe()
        mapped = tuple(universe[i] for i in ua.lat.atoms(con.lat()))
        assert set(ua.lat.atoms(con)) == set(mapped)
        mapped_c = tuple(universe[i] for i in ua.lat.coatoms(con.lat()))
        assert set(ua.lat.coatoms(con)) == set(mapped_c)


class TestClassicLattices:
    def test_m3_modular_not_distributive(self):
        M3 = _load("m3.ua")
        assert ua.lat.is_distributive(M3) is False
        assert ua.lat.is_modular(M3) is True
        assert ua.lat.is_semimodular(M3) is True
        assert set(ua.lat.atoms(M3)) == {1, 2, 3}
        assert set(ua.lat.coatoms(M3)) == {1, 2, 3}
        assert ua.lat.join(M3, 1, 2) == 4
        assert ua.lat.meet(M3, 1, 2) == 0
        assert ua.lat.leq(M3, 1, 4) is True
        assert ua.lat.leq(M3, 1, 2) is False
        assert M3.lat() is M3

    def test_n5_not_modular(self):
        N5 = _load("n5.ua")
        assert ua.lat.is_modular(N5) is False
        assert ua.lat.is_distributive(N5) is False
        assert ua.lat.is_upper_semimodular(N5) is False
        dual = ua.lat.dual(N5)
        assert dual.op("join")(1, 2) == N5.op("meet")(1, 2)
        assert ua.lat.is_modular(dual) is False

    def test_m3_covers_and_hasse(self):
        M3 = _load("m3.ua")
        assert set(ua.lat.upper_covers(M3, 0)) == {1, 2, 3}
        assert set(ua.lat.lower_covers(M3, 4)) == {1, 2, 3}
        edges = set(ua.lat.hasse_edges(M3))
        assert edges == set(ua.lat.covers(M3))
        assert (0, 1) in edges
        assert (1, 4) in edges
        assert (0, 4) not in edges
        assert (0, 4) in ua.lat.order(M3)


class TestCongruenceView:
    def test_cyclic3_is_simple(self):
        A = _load("cyclic3.ua")
        con = A.con()
        assert con.cardinality() == 2
        assert con.is_simple() is True
        assert con.is_subdirectly_irreducible() is True
        assert con.is_congruence_distributive() is True
        theta = con.cg(0, 1)
        assert theta == con.one()
        assert con.cg(0, 0) == con.zero()

    def test_custom_labels_cg(self):
        A = ua.Algebra(
            ["a", "b", "c"],
            {"+": lambda x, y: x},
            name="left",
        )
        theta = A.con().cg("a", "b")
        labels = {label for block in theta.blocks for label in block}
        assert labels == {"a", "b", "c"}
        joined = next(block for block in theta.blocks if "a" in block)
        assert joined == frozenset({"a", "b"})
        assert frozenset({"c"}) in theta.blocks
        with pytest.raises(ValueError, match="not in the universe"):
            A.con().cg("a", "z")

    def test_commutator_and_centralizes(self):
        A = _load("cyclic3.ua")
        con = A.con()
        assert con.commutator(con.zero(), con.one()) == con.zero()
        assert con.centralizes(con.zero(), con.one(), con.zero()) is True
        tol = con.tg(0, 1)
        assert tol.related(0, 1)
        with pytest.raises(ValueError, match="not in the universe"):
            tol.related("missing", 0)
        with pytest.raises(TypeError, match="Tolerance"):
            con.join(tol, con.zero())

    def test_n5_congruence_lattice(self):
        A = _load("n5.ua")
        con = A.con()
        assert con.cardinality() == 5
        assert con.is_simple() is False
        L = con.lat()
        assert ua.lat.is_distributive(L) is True
        assert set(ua.lat.join_irreducibles(con)) <= set(con.universe())
        assert set(ua.lat.meet_irreducibles(con)) <= set(con.universe())


class TestConLatticeExtendedApi:
    def test_principals_and_cg_pairs_string_labels(self):
        A = ua.Algebra(
            ["a", "b", "c"],
            {"+": lambda x, y: x},
            name="left",
        )
        con = A.con()
        principals = con.principals()
        assert principals
        assert all(isinstance(p, Congruence) for p in principals)
        theta = con.cg("a", "b")
        pair = con.cg_pairs(theta)
        assert pair is not None
        assert set(pair) <= {"a", "b", "c"}

    def test_principals_rejects_mixed_bool_int_universe(self):
        A = ua.Algebra([False, True], {"f": lambda x, y: x})
        con = A.con()
        with pytest.raises(ValueError, match="not in the universe"):
            con.cg(0, 1)
        principals = con.principals()
        assert len(principals) >= 1

    def test_monolith_and_perm_level_on_simple_algebra(self):
        A = _load("cyclic3.ua")
        con = A.con()
        mono = con.monolith()
        assert mono is not None
        assert con.is_subdirectly_irreducible() is True
        assert isinstance(con.permutability_level(), int)
        assert con.permutability_level() >= 0

    def test_monolith_none_when_not_subdirectly_irreducible(self):
        c2 = _load("cyclic2.ua")
        P = ua.product(c2, c2)
        con = P.con()
        assert len(ua.lat.atoms(con)) > 1
        assert con.is_subdirectly_irreducible() is False
        assert con.monolith() is None

    def test_cg_pairs_none_for_non_principal_congruence(self):
        A = _load("lyndon.ua")
        con = A.con()
        assert con.cg_pairs(con.zero()) is None
        principal_set = set(con.principals())
        jis = ua.lat.join_irreducibles(con)
        assert len(jis) >= 2
        theta = None
        for i, left in enumerate(jis):
            for right in jis[i + 1 :]:
                if con.leq(left, right) or con.leq(right, left):
                    continue
                joined = con.join(left, right)
                if joined not in principal_set:
                    theta = joined
                    break
            if theta is not None:
                break
        assert theta is not None
        assert con.cg_pairs(theta) is None

    def test_one_element_algebra_con_api(self):
        one = ua.Algebra([0], {"c": 0})
        con = one.con()
        assert con.cardinality() == 1
        assert con.principals() == ()
        assert con.monolith() is None
        assert con.cg_pairs(con.zero()) is None
        assert isinstance(con.permutability_level(), int)

    def test_principals_memory_limit_without_poisoning_view(self):
        A = _load("sym3.ua")
        con = A.con()
        with ua.limits(memory_mb=0):
            with pytest.raises(ua.MemoryLimitError):
                tuple(con.principals())
        assert con.cardinality() >= 2
        assert con.zero() == con.meet(con.zero(), con.one())


class TestSubalgebraView:
    def test_cyclic3_subuniverses(self):
        A = _load("cyclic3.ua")
        sub = A.sub()
        generated = sub.sg([1])
        assert generated == frozenset({0, 1, 2})
        assert sub.sg([]) == sub.zero()
        assert sub.one() == frozenset({0, 1, 2})

    def test_custom_labels_sg(self):
        A = ua.Algebra(
            ["a", "b", "c"],
            {"c0": "a"},
            name="pointed",
        )
        sub = A.sub()
        generated = sub.sg(["b"])
        assert "b" in generated
        assert generated <= frozenset({"a", "b", "c"})
        assert all(label in A.universe for label in generated)
        assert sub.sg(["a"]) == frozenset({"a"})
        with pytest.raises(ValueError, match="not in the universe"):
            sub.sg(["z"])

    def test_m3_sub_has_atoms_and_irreducibles(self):
        A = _load("m3.ua")
        sub = A.sub()
        assert sub.cardinality() == 20
        assert ua.lat.atoms(sub)
        assert ua.lat.coatoms(sub)
        assert ua.lat.join_irreducibles(sub)
        assert ua.lat.meet_irreducibles(sub)
        for atom in ua.lat.atoms(sub):
            assert sub.leq(sub.zero(), atom)
            assert atom != sub.zero()


class TestLatticeConstructors:
    def test_from_covers_chain_with_string_labels(self):
        L = ua.lat.from_covers(["x", "y", "z"], [["y"], ["z"], []], name="chain")
        assert L.universe == ("x", "y", "z")
        assert ua.lat.join(L, "x", "z") == "z"
        assert ua.lat.meet(L, "x", "z") == "x"
        assert ua.lat.atoms(L) == ("y",)
        assert ua.lat.coatoms(L) == ("y",)
        assert ua.lat.is_distributive(L) is True

    def test_from_covers_mapping_builds_m3(self):
        L = ua.lat.from_covers(
            [0, 1, 2, 3, 4],
            {0: [1, 2, 3], 1: [4], 2: [4], 3: [4], 4: []},
            name="M3",
        )
        assert ua.lat.is_distributive(L) is False
        assert ua.lat.is_modular(L) is True
        assert set(ua.lat.atoms(L)) == {1, 2, 3}

    def test_from_poset_leq_pairs(self):
        L = ua.lat.from_poset([0, 1, 2], [(0, 1), (1, 2), (0, 2)])
        assert ua.lat.leq(L, 0, 2) is True
        assert ua.lat.upper_covers(L, 0) == (1,)

    def test_from_covers_rejects_cycle(self):
        with pytest.raises(ValueError, match="lattice|partial order"):
            ua.lat.from_covers([0, 1, 2], [[1], [2], [0]])

    def test_ua_lat_join_on_congruence_view(self):
        A = _load("cyclic3.ua")
        con = A.con()
        assert ua.lat.join(con, con.zero(), con.one()) == con.one()
        assert set(ua.lat.atoms(con)) == {
            con.universe()[i] for i in ua.lat.atoms(con.lat())
        }
        assert A.con() is A.con()

    def test_dual_swaps_join_and_meet(self):
        M3 = _load("m3.ua")
        D = ua.lat.dual(M3)
        assert D.op("join")(1, 2) == M3.op("meet")(1, 2)
        assert D.op("meet")(1, 2) == M3.op("join")(1, 2)
        assert ua.lat.is_modular(D) is True


class TestLimits:
    def test_sub_cardinality_respects_max_size(self):
        A = _load("m4.ua")
        with ua.limits(max_size=4):
            with pytest.raises(ua.SizeLimitError):
                A.sub().cardinality()
        assert A.sub().cardinality() == 31

    def test_lat_conversion_respects_max_size(self):
        A = _load("m4.ua")
        with ua.limits(max_size=4):
            with pytest.raises(ua.SizeLimitError):
                A.sub().lat()

    def test_limits_still_translate_after_org_import(self):
        import org.uacalc.alg.sublat  # noqa: F401

        A = _load("m4.ua")
        with ua.limits(max_size=4):
            with pytest.raises(ua.SizeLimitError):
                A.sub().cardinality()
        assert A.sub().lat().cardinality() == 31

    def test_python_lattice_check_honors_timeout(self):
        M3 = _load("m3.ua")
        with ua.limits(timeout=0):
            with pytest.raises(ua.TimeLimitError):
                ua.lat.is_modular(M3)


class TestCongruenceType:
    def test_congruence_rejects_overlapping_blocks(self):
        with pytest.raises(ValueError, match="overlap"):
            Congruence([{"a", "b"}, {"b"}])


class TestPhase2AndFreeAlgebra:
    def test_product_con_and_sub(self):
        A = ua.Algebra([0, 1], {"f": lambda x, y: x}, name="A")
        B = ua.Algebra([0, 1], {"f": lambda x, y: y}, name="B")
        P = ua.product(A, B)
        assert P.con().cardinality() >= 2
        assert P.sub().cardinality() >= 1
        assert P.con() is P.con()

    def test_tuple_labeled_product_cg(self):
        A = ua.Algebra(["a", "b"], {"f": lambda x, y: x}, name="A")
        B = ua.Algebra([("x",), ("y",)], {"f": lambda x, y: y}, name="B")
        P = ua.product(A, B)
        left = ("a", ("x",))
        right = ("b", ("y",))
        theta = P.con().cg(left, right)
        assert theta.related(left, right) or theta == P.con().one()
        generated = P.sub().sg([left])
        assert left in generated
        assert all(label in P.universe for label in generated)

    def test_free_algebra_con_and_sub(self):
        A = _load("cyclic2.ua")
        F = ua.free_algebra(A, 1)
        assert F.con().cardinality() >= 1
        assert F.sub().cardinality() >= 1
        F.con().zero()
        F.sub().one()


class TestStrictLabels:
    def test_int_universe_rejects_bool_generators(self):
        A = ua.Algebra([0, 1], {"f": lambda x, y: x})
        with pytest.raises(ValueError, match="not in the universe"):
            A.con().cg(True, False)
        with pytest.raises(ValueError, match="not in the universe"):
            A.sub().sg([True])
        with pytest.raises(ValueError, match="not in the universe"):
            A.con().tg(True, False)

    def test_bool_universe_rejects_int_generators(self):
        A = ua.Algebra([False, True], {"f": lambda x, y: x})
        with pytest.raises(ValueError, match="not in the universe"):
            A.con().cg(0, 1)
        with pytest.raises(ValueError, match="not in the universe"):
            A.sub().sg([0])

    def test_congruence_equality_is_type_strict(self):
        assert Congruence([{True}, {False}]) != Congruence([{1}, {0}])

    def test_lattice_join_rejects_bool_on_int_chain(self):
        chain = ua.lat.from_covers([0, 1, 2], [[1], [2], []])
        with pytest.raises(ValueError, match="not in the universe"):
            ua.lat.join(chain, True, 2)

    def test_related_rejects_unknown_labels(self):
        A = _load("cyclic3.ua")
        with pytest.raises(ValueError, match="not in the universe"):
            A.con().zero().related(0, 9)

    def test_tolerance_related_is_type_strict(self):
        A = ua.Algebra([0, 1], {"f": lambda x, y: x})
        tol = A.con().tg(0, 1)
        assert tol.related(0, 1) is True
        with pytest.raises(ValueError, match="not in the universe"):
            tol.related(True, False)
        with pytest.raises(ValueError, match="not in the universe"):
            tol.related(0, 9)

    def test_tuple_labels_and_trivial_algebra(self):
        A = ua.Algebra([("a",), ("b",)], {"f": lambda x, y: x})
        theta = A.con().cg(("a",), ("b",))
        assert theta.related(("a",), ("b",))
        one = ua.Algebra([0], {"c": 0})
        assert one.con().cardinality() == 1
        assert one.sub().cardinality() >= 1
        assert ua.lat.congruence_representatives(one) == (0,)


class TestMemoryLimitLeaks:
    def test_sub_lat_memory_limit_after_cardinality(self):
        A = _load("m4.ua")
        A.sub().cardinality()
        with ua.limits(memory_mb=0):
            with pytest.raises((ua.MemoryLimitError, ua.SizeLimitError, ua.TimeLimitError)):
                A.sub().lat()

    def test_lat_join_on_sub_memory_limit(self):
        A = _load("m4.ua")
        sub = A.sub()
        with ua.limits(memory_mb=0):
            try:
                ua.lat.join(sub, sub.zero(), sub.one())
            except (ua.MemoryLimitError, ua.SizeLimitError, ua.TimeLimitError):
                return
            except BaseException as exc:
                raise AssertionError(
                    f"limit failure leaked {type(exc).__name__}: {exc}"
                ) from exc

    def test_con_commutator_memory_limit_cold(self):
        A = _load("m4.ua")
        con = A.con()
        with ua.limits(memory_mb=0):
            with pytest.raises((ua.MemoryLimitError, ua.SizeLimitError, ua.TimeLimitError)):
                con.commutator(con.zero(), con.one())

    def test_con_lat_memory_limit_after_cardinality(self):
        A = _load("m4.ua")
        A.con().cardinality()
        with ua.limits(memory_mb=0):
            with pytest.raises((ua.MemoryLimitError, ua.SizeLimitError, ua.TimeLimitError)):
                A.con().lat()

    def test_dual_memory_limit(self):
        M3 = _load("m3.ua")
        with ua.limits(memory_mb=0):
            with pytest.raises((ua.MemoryLimitError, ua.SizeLimitError, ua.TimeLimitError)):
                ua.lat.dual(M3)

    def test_sub_view_recovers_after_panic_poison(self):
        A = _load("m4.ua")
        assert A.sub().cardinality() == 31
        with ua.limits(memory_mb=0):
            with pytest.raises((ua.MemoryLimitError, ua.SizeLimitError, ua.TimeLimitError)):
                A.sub().lat()
        assert A.sub().cardinality() == 31
        A.sub().zero()
        A.sub().sg([0])
        assert A.sub().lat().cardinality() == 31
