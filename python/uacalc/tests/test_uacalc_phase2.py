"""Phase 2 tests: constructions, operators, and UACalc/lib parity."""

from __future__ import annotations

from pathlib import Path

import pytest

import uacalc as ua
pytest.importorskip("uacalc_lib")

REPO_ROOT = Path(__file__).resolve().parents[3]
ALGEBRAS = REPO_ROOT / "resources" / "algebras"


def _c3() -> ua.Algebra:
    return ua.Algebra(
        [0, 1, 2],
        {"+": lambda x, y: (x + y) % 3},
        name="C3",
    )


def _c2() -> ua.Algebra:
    return ua.Algebra(
        [0, 1],
        {"+": lambda x, y: (x + y) % 2},
        name="C2",
    )


def _sub_mod3() -> ua.Algebra:
    return ua.Algebra(
        [0, 1, 2],
        {"sub": lambda x, y: (x - y) % 3},
        name="Z3sub",
    )


def _projections() -> ua.Algebra:
    return ua.Algebra(
        [0, 1, 2],
        {
            "p1": lambda x, y: x,
            "p2": lambda x, y: y,
        },
        name="Proj",
    )


def _load(name: str) -> ua.Algebra:
    path = ALGEBRAS / name
    if not path.is_file():
        pytest.skip(f"missing {path}")
    return ua.load(path)


class TestPublicSurface:
    def test_exports(self):
        for name in (
            "product",
            "power",
            "quotient",
            "subalgebra",
            "reduct",
            "subdirect_product",
            "homomorphic_image",
        ):
            assert name in ua.__all__
            assert hasattr(ua, name)

    def test_operators_delegate(self):
        A, B = _c2(), _c3()
        assert (A * B).cardinality() == ua.product(A, B).cardinality()
        assert (A ** 2).cardinality() == ua.power(A, 2).cardinality()
        theta = [[0], [1], [2]]
        assert (B / theta).cardinality() == ua.quotient(B, theta).cardinality()
        assert A.product(B).universe == ua.product(A, B).universe
        assert A.power(2).universe == ua.power(A, 2).universe
        assert B.quotient(theta).universe == ua.quotient(B, theta).universe
        diag = A.subdirect_product(A, generators=[(0, 0), (1, 1)])
        assert set(diag.universe) == {(0, 0), (1, 1)}


class TestProduct:
    def test_c2_times_c3_cardinality_and_labels(self):
        P = ua.product(_c2(), _c3())
        assert P.cardinality() == 6
        assert P.universe == (
            (0, 0),
            (1, 0),
            (0, 1),
            (1, 1),
            (0, 2),
            (1, 2),
        )
        assert P.eval("+", (1, 2), (1, 2)) == (0, 1)

    def test_operator_matches_function(self):
        A, B = _c2(), _c3()
        assert (A * B).universe == ua.product(A, B).universe
        for x in (A * B).universe:
            for y in (A * B).universe:
                assert (A * B).eval("+", x, y) == ua.product(A, B).eval("+", x, y)

    def test_three_factors_flat_tuples(self):
        P = ua.product(_c2(), _c2(), _c2())
        assert P.cardinality() == 8
        assert all(isinstance(x, tuple) and len(x) == 3 for x in P.universe)
        assert P.universe[1] == (1, 0, 0)

    def test_nested_binary_product_nests_tuples(self):
        P = (_c2() * _c3()) * _c2()
        assert P.universe[0] == ((0, 0), 0)

    def test_string_and_tuple_labels(self):
        A = ua.Algebra(["a", "b"], {"f": lambda x, y: x}, name="A")
        B = ua.Algebra([("x",), ("y",)], {"f": lambda x, y: y}, name="B")
        P = A * B
        assert P.universe[0] == ("a", ("x",))
        assert P.eval("f", ("a", ("x",)), ("b", ("y",))) == ("a", ("y",))

    def test_incompatible_similarity_types(self):
        A = _c3()
        B = ua.Algebra([0, 1], {"meet": lambda x, y: min(x, y)})
        with pytest.raises(ValueError, match="similarity"):
            ua.product(A, B)

    def test_requires_two_algebras(self):
        with pytest.raises(ValueError, match="at least two"):
            ua.product(_c2())

    def test_operation_order_does_not_matter(self):
        A = ua.Algebra([0, 1], {"p1": lambda x, y: x, "p2": lambda x, y: y})
        B = ua.Algebra([0, 1], {"p2": lambda x, y: y, "p1": lambda x, y: x})
        P = A * B
        assert P.eval("p1", (1, 0), (0, 1)) == (1, 0)
        assert P.eval("p2", (1, 0), (0, 1)) == (0, 1)

    def test_noncommutative_subtraction_product(self):
        A = _sub_mod3()
        P = A * A
        assert P.eval("sub", (0, 1), (1, 0)) == (2, 1)
        assert P.eval("sub", (1, 0), (0, 1)) == (1, 2)

    def test_projection_product(self):
        A = _projections()
        P = A * A
        assert P.eval("p1", (0, 2), (2, 0)) == (0, 2)
        assert P.eval("p2", (0, 2), (2, 0)) == (2, 0)

    def test_sym3_product_matches_lib(self):
        import uacalc_lib

        S = _load("sym3.ua")
        P = S * S
        raw = uacalc_lib.alg.ProductAlgebra(
            "Sym3xSym3", [S.small_algebra(), S.small_algebra()]
        )
        plus = raw.to_basic_algebra().operations()[0]
        for i, x in enumerate(P.universe):
            for j, y in enumerate(P.universe):
                k = plus.int_value_at([i, j])
                assert P.eval("p", x, y) == P.universe[k]

    def test_matches_loaded_factor_tables(self):
        A = _load("cyclic2.ua")
        B = _load("cyclic3.ua")
        P = ua.product(A, B)
        op_name = next(iter(A.operations))
        for a1 in A.universe:
            for b1 in B.universe:
                for a2 in A.universe:
                    for b2 in B.universe:
                        left = P.eval(op_name, (a1, b1), (a2, b2))
                        right = (A.eval(op_name, a1, a2), B.eval(op_name, b1, b2))
                        assert left == right


class TestPower:
    def test_c3_squared(self):
        P = ua.power(_c3(), 2)
        assert P.cardinality() == 9
        assert P.universe[1] == (1, 0)
        assert P.eval("+", (1, 2), (2, 2)) == (0, 1)
        assert (_c3() ** 2).universe == P.universe

    def test_power_one_uses_1_tuples(self):
        P = ua.power(_c2(), 1)
        assert P.universe == ((0,), (1,))
        assert P.eval("+", (1,), (1,)) == (0,)

    @pytest.mark.parametrize("n", [0, -1, -3])
    def test_non_positive_power_rejected(self, n):
        with pytest.raises(ValueError, match="positive"):
            ua.power(_c2(), n)
        with pytest.raises(ValueError, match="positive"):
            _ = _c2() ** n

    def test_bool_power_rejected(self):
        with pytest.raises(TypeError, match="int"):
            ua.power(_c2(), True)

    def test_sym3_power_noncommutative(self):
        S = _load("sym3.ua")
        P = S ** 2
        x, y = (1, 3), (3, 1)
        assert P.eval("p", x, y) != P.eval("p", y, x)


class TestQuotient:
    def test_trivial_congruence_is_isomorphic(self):
        A = _c3()
        Q = A / [[0], [1], [2]]
        assert Q.universe == (0, 1, 2)
        assert Q.eval("+", 1, 2) == 0

    def test_full_congruence_is_trivial_algebra(self):
        Q = ua.quotient(_c3(), [[0, 1, 2]])
        assert Q.cardinality() == 1
        assert Q.universe == (0,)
        assert Q.eval("+", 0, 0) == 0

    def test_c2_times_c2_kernel_projection(self):
        P = _c2() * _c2()
        # Kernel of projection onto the first coordinate: blocks {(0,0),(0,1)} and {(1,0),(1,1)}
        theta = [[(0, 0), (0, 1)], [(1, 0), (1, 1)]]
        Q = P / theta
        assert Q.cardinality() == 2
        assert Q.eval("+", Q.universe[0], Q.universe[1]) == Q.universe[1]

    def test_non_congruence_rejected(self):
        with pytest.raises(ValueError, match="not a congruence"):
            ua.quotient(_c3(), [[0, 1], [2]])

    def test_incomplete_blocks_rejected(self):
        with pytest.raises(ValueError, match="cover|missing"):
            ua.quotient(_c3(), [[0, 1]])

    def test_string_partition(self):
        Q = ua.quotient(_c3(), "|0,1,2|")
        assert Q.cardinality() == 1

    def test_mapping_blocks(self):
        Q = ua.quotient(_c3(), {0: "a", 1: "a", 2: "a"})
        assert Q.cardinality() == 1

    def test_unhashable_block_id_rejected(self):
        with pytest.raises(TypeError, match="hashable"):
            ua.quotient(_c3(), {0: [0], 1: [0], 2: [0]})

    def test_custom_labels(self):
        A = ua.Algebra(["z", "a", "m"], {"id": lambda x: x}, name="L")
        Q = ua.quotient(A, [["z", "a"], ["m"]])
        assert set(Q.universe) <= {"z", "a", "m"}
        assert Q.cardinality() == 2

    def test_nested_product_quotient(self):
        P = _c2() * _c3()
        theta = [list(P.universe)]
        Q = P / theta
        assert Q.cardinality() == 1
        assert Q.universe[0] in P.universe

    def test_matches_lib_quotient(self):
        import uacalc_lib

        A = _c3()
        part = uacalc_lib.alg.Partition.one(3)
        Q = ua.quotient(A, part)
        raw = uacalc_lib.alg.QuotientAlgebra("Q", A.small_algebra(), part)
        assert Q.cardinality() == raw.cardinality()
        assert Q.eval("+", 0, 0) == 0

    def test_invalid_lib_partition_rejected_quickly(self):
        import uacalc_lib

        bad = uacalc_lib.alg.Partition([0, -2, -1])
        with pytest.raises(ValueError, match="invalid partition|cycle|parent"):
            ua.quotient(_c3(), bad)


class TestSubalgebra:
    def test_generated_zero_in_c3(self):
        S = ua.subalgebra(_c3(), [0])
        assert S.universe == (0,)
        assert S.eval("+", 0, 0) == 0
        assert _c3().subalgebra([0]).universe == S.universe

    def test_generator_one_generates_c3(self):
        S = ua.subalgebra(_c3(), 1)
        assert S.universe == (0, 1, 2)

    def test_closed_subuniverse(self):
        S = ua.subalgebra(_c3(), [0], closed=True)
        assert S.universe == (0,)

    def test_closed_rejects_non_closed(self):
        with pytest.raises(ValueError, match="not a closed subuniverse"):
            ua.subalgebra(_c3(), [1], closed=True)

    def test_empty_generation_without_constants(self):
        with pytest.raises(ValueError, match="empty"):
            ua.subalgebra(_c3(), [])

    def test_constants_generate_from_empty(self):
        A = ua.Algebra([0, 1, 2], {"zero": 0, "succ": [1, 2, 0]})
        S = ua.subalgebra(A, [])
        assert S.universe == (0, 1, 2)

    def test_custom_labels(self):
        A = ua.Algebra(["z", "a", "m"], {"zero": "z", "id": lambda x: x})
        S = ua.subalgebra(A, ["z"], closed=True)
        assert S.universe == ("z",)

    def test_subalgebra_of_product(self):
        P = _c2() * _c2()
        S = ua.subalgebra(P, [(0, 0), (1, 1)])
        assert set(S.universe) == {(0, 0), (1, 1)}
        assert S.eval("+", (1, 1), (1, 1)) == (0, 0)

    def test_matches_lib_subalgebra(self):
        import uacalc_lib

        A = _c3()
        S = ua.subalgebra(A, [0], closed=True)
        raw = uacalc_lib.alg.Subalgebra("S", A.small_algebra(), [0])
        assert S.cardinality() == raw.cardinality()
        assert list(S.universe) == raw.get_universe()


class TestReduct:
    def test_keep_named_ops(self):
        A = _projections()
        R = ua.reduct(A, ["p1"])
        assert set(R.operations) == {"p1"}
        assert R.universe == A.universe
        assert R.eval("p1", 0, 2) == 0
        with pytest.raises(KeyError):
            R.op("p2")

    def test_single_name_string(self):
        R = ua.reduct(_projections(), "p2")
        assert set(R.operations) == {"p2"}

    def test_unknown_name(self):
        with pytest.raises(KeyError, match="no operation"):
            ua.reduct(_c3(), ["missing"])

    def test_rejects_operation_from_another_algebra(self):
        A = _projections()
        B = ua.Algebra([0, 1], {"p1": lambda x, y: y, "p2": lambda x, y: x})
        with pytest.raises(ValueError, match="does not belong"):
            ua.reduct(A, B.op("p1"))

    def test_empty_reduct(self):
        R = ua.reduct(_c3(), [])
        assert R.operations == {}
        assert R.cardinality() == 3

    def test_method_delegates(self):
        A = _projections()
        assert A.reduct(["p1"]).operations.keys() == ua.reduct(A, ["p1"]).operations.keys()


class TestSubdirectAndHomomorphicImage:
    def test_diagonal_subdirect_product(self):
        A = _c2()
        S = ua.subdirect_product(A, A, generators=[(0, 0), (1, 1)])
        assert set(S.universe) == {(0, 0), (1, 1)}

    def test_not_subdirect_rejected(self):
        A = _c2()
        with pytest.raises(ValueError, match="subdirect"):
            ua.subdirect_product(A, A, generators=[(0, 0)])

    def test_homomorphic_image_projection(self):
        P = _c2() * _c3()
        image = ua.homomorphic_image(P, lambda t: t[0])
        assert set(image.universe) == {0, 1}
        # C2 addition on the image
        assert image.eval("+", 1, 1) == 0

    def test_homomorphic_image_mapping(self):
        A = _c3()
        image = ua.homomorphic_image(A, {0: "e", 1: "e", 2: "e"})
        assert image.cardinality() == 1
        assert image.universe == ("e",)

    def test_non_homomorphism_rejected(self):
        A = _c3()
        with pytest.raises(ValueError, match="congruence"):
            ua.homomorphic_image(A, lambda x: 0 if x < 2 else 1)


class TestFromLibAndEquality:
    def test_from_product_lib_uses_horner_tuples(self):
        import uacalc_lib

        A, B = _c2(), _c3()
        raw = uacalc_lib.alg.ProductAlgebra(
            "P", [A.small_algebra(), B.small_algebra()]
        )
        wrapped = ua.Algebra.from_uacalc_lib(raw)
        assert wrapped.universe[1] == (1, 0)
        assert wrapped.eval("+", (1, 0), (0, 1)) == (1, 1)
        assert isinstance(wrapped.small_algebra(), uacalc_lib.alg.BasicAlgebra)
        assert ua.product(wrapped, A).cardinality() == 12
        assert ua.quotient(wrapped, [list(wrapped.universe)]).cardinality() == 1

    def test_from_lib_freezes_list_labels(self):
        import uacalc_lib

        raw = uacalc_lib.alg.ProductAlgebra(
            "P", [_c2().small_algebra(), _c2().small_algebra()]
        )
        wrapped = ua.Algebra.from_uacalc_lib(raw)
        assert all(isinstance(x, tuple) for x in wrapped.universe)
        hash(wrapped.universe[0])

    def test_from_labeled_product_lib_keeps_factor_labels(self):
        import uacalc_lib

        A = ua.Algebra(["a", "b"], {"f": lambda x, y: x}, name="A")
        B = ua.Algebra(["x", "y", "z"], {"f": lambda x, y: y}, name="B")
        raw = uacalc_lib.alg.ProductAlgebra(
            "P", [A.small_algebra(), B.small_algebra()]
        )
        wrapped = ua.Algebra.from_uacalc_lib(raw)
        assert wrapped.universe == (
            ("a", "x"),
            ("b", "x"),
            ("a", "y"),
            ("b", "y"),
            ("a", "z"),
            ("b", "z"),
        )
        assert wrapped.eval("f", ("a", "x"), ("b", "z")) == ("a", "z")

    def test_from_labeled_power_lib_keeps_root_labels(self):
        import uacalc_lib

        A = ua.Algebra(["a", "b"], {"f": lambda x, y: x}, name="A")
        raw = uacalc_lib.alg.PowerAlgebra(A.small_algebra(), 2)
        wrapped = ua.Algebra.from_uacalc_lib(raw)
        assert wrapped.universe == (
            ("a", "a"),
            ("b", "a"),
            ("a", "b"),
            ("b", "b"),
        )
        assert wrapped.eval("f", ("a", "b"), ("b", "a")) == ("a", "b")

    def test_from_nested_product_lib_keeps_nested_tuples(self):
        import uacalc_lib

        inner = ua.product(_c2(), _c3())
        raw = uacalc_lib.alg.ProductAlgebra(
            "N", [inner.small_algebra(), _c2().small_algebra()]
        )
        wrapped = ua.Algebra.from_uacalc_lib(raw)
        assert wrapped.universe[0] == ((0, 0), 0)
        assert wrapped.universe[1] == ((1, 0), 0)
        assert wrapped.eval("+", ((1, 2), 1), ((1, 2), 1)) == ((0, 1), 0)

    def test_from_labeled_quotient_lib_keeps_parent_labels(self):
        import uacalc_lib

        A = ua.Algebra(["z", "a", "m"], {"id": lambda x: x}, name="L")
        part = uacalc_lib.alg.Partition([-2, 0, -1])
        raw = uacalc_lib.alg.QuotientAlgebra("Q", A.small_algebra(), part)
        wrapped = ua.Algebra.from_uacalc_lib(raw)
        assert wrapped.universe == ("z", "m")
        assert wrapped.eval("id", "m") == "m"

    def test_identity_equality(self):
        A = _c3()
        B = _c3()
        assert A == A
        assert A != B
        assert A.op("+") == A.op("+")
        assert A.op("+") != B.op("+")


class TestJavaLibParity:
    def test_product_tables_match_lib(self):
        import uacalc_lib

        A, B = _load("cyclic2.ua"), _load("cyclic3.ua")
        P = A * B
        raw = uacalc_lib.alg.ProductAlgebra(
            "", [A.small_algebra(), B.small_algebra()]
        )
        lib_op = raw.to_basic_algebra().operations()[0]
        name = next(iter(A.operations))
        for i in range(P.cardinality()):
            for j in range(P.cardinality()):
                k = lib_op.int_value_at([i, j])
                assert P.eval(name, P.universe[i], P.universe[j]) == P.universe[k]

    def test_power_tables_match_lib(self):
        import uacalc_lib

        A = _sub_mod3()
        P = A ** 2
        raw = uacalc_lib.alg.PowerAlgebra(A.small_algebra(), 2)
        lib_op = raw.to_basic_algebra().operations()[0]
        for i in range(P.cardinality()):
            for j in range(P.cardinality()):
                k = lib_op.int_value_at([i, j])
                assert P.eval("sub", P.universe[i], P.universe[j]) == P.universe[k]

    def test_sym3_tables_match_loaded_lib(self):
        S = _load("sym3.ua")
        P = ua.product(S, S)
        for x in S.universe:
            for y in S.universe:
                for u in S.universe:
                    for v in S.universe:
                        assert P.eval("p", (x, u), (y, v)) == (
                            S.eval("p", x, y),
                            S.eval("p", u, v),
                        )
