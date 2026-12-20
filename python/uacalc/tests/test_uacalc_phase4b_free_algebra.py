"""Phase 4B tests: ua.free_algebra, FreeAlgebra metadata, and ua.limits."""

from __future__ import annotations

from pathlib import Path

import pytest

import uacalc as ua
import uacalc_lib

pytest.importorskip("uacalc_lib")

REPO_ROOT = Path(__file__).resolve().parents[3]
ALGEBRAS = REPO_ROOT / "resources" / "algebras"

# Known UACalc / uacalc_lib cardinalities for default FreeAlgebra(alg, n).
_KNOWN_CARDS = {
    ("cyclic2.ua", 2): 4,
    ("cyclic2.ua", 3): 8,
    ("cyclic3.ua", 2): 9,
    ("m3.ua", 2): 4,
    ("m3.ua", 3): 28,
    ("n5.ua", 2): 4,
    ("baker2.ua", 2): 3,
    ("lyndon.ua", 1): 2,
}


def _load(name: str) -> ua.Algebra:
    path = ALGEBRAS / name
    if not path.is_file():
        pytest.skip(f"missing {path}")
    return ua.load(path)


def _lib_free(algebra: ua.Algebra, num_gens: int):
    return uacalc_lib.alg.FreeAlgebra(algebra.small_algebra(), num_gens)


def _lib_labels(raw) -> tuple:
    labels = []
    for element in raw.get_universe_list():
        if hasattr(element, "to_array"):
            labels.append(tuple(int(coord) for coord in element.to_array()))
        else:
            labels.append(tuple(element))
    return tuple(labels)


@pytest.fixture(autouse=True)
def _reset_limits():
    uacalc_lib.reset_all_limits()
    try:
        yield
    finally:
        uacalc_lib.reset_all_limits()


class TestPublicSurface:
    def test_exports(self):
        for name in ("free_algebra", "FreeAlgebra", "find_equation_of_a_not_b"):
            assert name in ua.__all__
            assert hasattr(ua, name)

    def test_method_delegates(self):
        A = _load("cyclic2.ua")
        assert A.free_algebra(2).cardinality() == ua.free_algebra(A, 2).cardinality()


class TestConstructionAndParity:
    @pytest.mark.parametrize(
        ("filename", "num_gens"),
        list(_KNOWN_CARDS),
    )
    def test_cardinality_matches_lib_and_known_value(self, filename, num_gens):
        A = _load(filename)
        F = ua.free_algebra(A, num_gens)
        raw = _lib_free(A, num_gens)
        assert isinstance(F, ua.FreeAlgebra)
        assert isinstance(F, ua.Algebra)
        assert F.cardinality() == raw.cardinality() == _KNOWN_CARDS[(filename, num_gens)]
        assert len(F) == F.cardinality()
        assert F.universe == _lib_labels(raw)
        assert tuple(str(term) for term in F.terms()) == tuple(
            str(term) for term in raw.get_terms()
        )
        assert all(isinstance(term, ua.Term) for term in F.terms())
        assert F.generators == tuple(
            tuple(int(c) for c in gen.to_array())
            if hasattr(gen, "to_array")
            else tuple(gen)
            for gen in raw.generators()
        )

    @pytest.mark.parametrize("filename", ["cyclic2.ua", "cyclic3.ua", "m3.ua", "n5.ua"])
    def test_operation_tables_match_lib(self, filename):
        A = _load(filename)
        F = ua.free_algebra(A, 2)
        raw = _lib_free(A, 2)
        basic = raw.to_basic_algebra()
        lib_ops = {op.symbol().name(): op for op in basic.operations()}
        assert set(F.operations) == set(lib_ops)
        for name, lib_op in lib_ops.items():
            for i, x in enumerate(F.universe):
                for j, y in enumerate(F.universe):
                    if lib_op.arity() == 2:
                        k = lib_op.int_value_at([i, j])
                        assert F.eval(name, x, y) == F.universe[k]
                    elif lib_op.arity() == 1:
                        k = lib_op.int_value_at([i])
                        assert F.eval(name, x) == F.universe[k]

    def test_terms_round_trip(self):
        F = ua.free_algebra(_load("cyclic2.ua"), 2)
        for element, term in zip(F.universe, F.terms(), strict=True):
            assert F.term_of(element) == term
            assert F.element_of_term(term) == element
        assert tuple(str(var) for var in F.variables()) == ("x", "y")
        assert set(F.id_terms()) <= set(F.terms())
        assert F.element_of_term("x") == F.generators[0]


class TestTermOfLabelTypes:
    def test_bool_coordinates_do_not_match_int_universe(self):
        F = ua.free_algebra(_load("cyclic2.ua"), 2)
        element = F.universe[0]
        assert F.term_of(element) == F.terms()[0]
        bool_coords = tuple(bool(coord) for coord in element)
        assert bool_coords == element
        with pytest.raises(ValueError, match="not an element"):
            F.term_of(bool_coords)
        with pytest.raises(ValueError, match="not an element"):
            F.term_of(list(bool_coords))

    def test_bool_base_labels_are_preserved_on_free_algebra(self):
        base = ua.Algebra([False, True], {"neg": [True, False]}, name="B2")
        F = ua.free_algebra(base, 2)
        element = F.universe[0]
        assert all(type(coord) is bool for coord in element)
        assert F.term_of(element) == F.terms()[0]
        with pytest.raises(ValueError, match="not an element"):
            F.term_of(tuple(int(coord) for coord in element))
        np = pytest.importorskip("numpy")
        numpy_base = ua.Algebra(
            [np.False_, np.True_], {"neg": [np.True_, np.False_]}, name="NB2"
        )
        numpy_free = ua.free_algebra(numpy_base, 1)
        numpy_element = numpy_free.universe[0]
        assert numpy_free.term_of(numpy_element) == numpy_free.terms()[0]
        with pytest.raises(ValueError, match="not an element"):
            numpy_free.term_of(tuple(int(coord) for coord in numpy_element))

    def test_numpy_bool_coordinates_are_rejected(self):
        np = pytest.importorskip("numpy")
        F = ua.free_algebra(_load("cyclic2.ua"), 2)
        element = F.universe[0]
        numpy_coords = tuple(np.bool_(coord) for coord in element)
        with pytest.raises(ValueError, match="not an element"):
            F.term_of(numpy_coords)

    def test_intenum_coordinates_follow_universe_key(self):
        from enum import IntEnum

        class Bit(IntEnum):
            F = 0
            T = 1

        F = ua.free_algebra(_load("cyclic2.ua"), 2)
        element = F.universe[0]
        enum_coords = tuple(Bit(coord) for coord in element)
        assert F.term_of(enum_coords) == F.term_of(element)

    def test_none_and_mixed_base_labels_round_trip(self):
        base = ua.Algebra([None, 0, "a"], {"id": [None, 0, "a"]}, name="Mixed")
        F = ua.free_algebra(base, 1)
        assert F.universe == ((None, 0, "a"),)
        assert F.generators == ((None, 0, "a"),)
        assert str(F.term_of((None, 0, "a"))) == "x"
        assert F.term_of(F.universe[0]) == F.terms()[0]
        with pytest.raises(ValueError, match="not an element"):
            F.term_of((False,))
        with pytest.raises(ValueError, match="not an element"):
            F.term_of(("missing",))

    def test_nested_product_coordinates_reject_bool_confusion(self):
        C2 = ua.Algebra([0, 1], {"xor": lambda x, y: x ^ y}, name="C2")
        F = ua.free_algebra(C2 * C2, 1)
        element = F.universe[0]
        assert F.term_of(element) == F.terms()[0]
        nested_bools = tuple(
            tuple(bool(coord) for coord in part) if isinstance(part, tuple) else bool(part)
            for part in element
        )
        assert nested_bools == element
        with pytest.raises(ValueError, match="not an element"):
            F.term_of(nested_bools)


class TestCustomLabelsAndConstructions:
    def test_custom_labeled_algebra(self):
        A = ua.Algebra(
            ["zero", "one"],
            {"+": lambda x, y: "zero" if x == y else "one"},
            name="C2lab",
        )
        F = ua.free_algebra(A, 2)
        raw = _lib_free(A, 2)
        assert F.cardinality() == raw.cardinality() == 4
        assert F.universe == _lib_labels(raw)
        assert F.generators[0] == ("zero", "zero", "one", "one")
        assert all(isinstance(label, tuple) for label in F.universe)
        assert F.eval("+", F.generators[0], F.generators[1]) in F.universe

        labels = ["bot", "a", "b", "c", "top"]
        m3 = _load("m3.ua")
        ops = {}
        for op_name, op in m3.operations.items():
            ops[op_name] = [
                [
                    labels[m3.universe.index(op(m3.universe[i], m3.universe[j]))]
                    for j in range(5)
                ]
                for i in range(5)
            ]
        labeled = ua.Algebra(labels, ops, name="m3lab")
        thin = ua.free_algebra(labeled, 2, thin_generators=True)
        assert thin.generators[0][0] in labeled.universe
        decomposed = ua.free_algebra(labeled, 2, decompose=True)
        assert decomposed.cardinality() == 4
        assert all(
            isinstance(coord, int) for element in decomposed.universe for coord in element
        )
        assert decomposed.universe[0] != ("bot", "a")

    def test_first_class_algebra_operators(self):
        F = ua.free_algebra(_load("cyclic2.ua"), 2)
        assert (F * F).cardinality() == 16
        theta = [[element] for element in F.universe]
        assert (F / theta).cardinality() == F.cardinality()
        assert F[0] == F.universe[0]
        assert list(F) == list(F.universe)

    def test_optional_constructor_flags(self):
        m3 = _load("m3.ua")
        default = ua.free_algebra(m3, 2)
        thin = ua.free_algebra(m3, 2, thin_generators=True)
        decomposed = ua.free_algebra(m3, 2, decompose=True)
        named = ua.free_algebra(m3, 2, name="F2m3")
        assert thin.cardinality() == default.cardinality()
        assert decomposed.cardinality() == default.cardinality()
        assert named.name == "F2m3"
        assert thin.name == "Free(2, m3)"
        deferred = ua.free_algebra(m3, 2, make_universe=False)
        assert deferred.generators
        assert tuple(str(var) for var in deferred.variables()) == ("x", "y")
        assert deferred.cardinality() == default.cardinality()
        assert deferred.universe == default.universe
        assert deferred.terms() == default.terms()
        assert (deferred * deferred).cardinality() == default.cardinality() ** 2

    def test_find_equation_c2_not_c3(self):
        c2 = _load("cyclic2.ua")
        c3 = _load("cyclic3.ua")
        eq = ua.find_equation_of_a_not_b(c2, c3, [0, 1, 2])
        assert eq is not None
        assert isinstance(eq, ua.Eq)
        assert str(eq.lhs) == "+(x,x)"
        assert str(eq.rhs) == "+(y,y)"
        assert c2.satisfies(eq) is True
        assert c3.satisfies(eq) is False

    def test_find_equation_c3_not_c2(self):
        c2 = _load("cyclic2.ua")
        c3 = _load("cyclic3.ua")
        eq = ua.find_equation_of_a_not_b(c3, c2, [0, 1])
        assert eq is not None
        assert isinstance(eq, ua.Eq)
        assert str(eq.lhs) == "+(x,+(x,x))"
        assert str(eq.rhs) == "+(y,+(y,y))"
        assert c3.satisfies(eq) is True
        assert c2.satisfies(eq) is False

    def test_n1_and_trivial_algebras(self):
        c2 = _load("cyclic2.ua")
        f1 = ua.free_algebra(c2, 1)
        assert f1.cardinality() == 2
        assert tuple(str(var) for var in f1.variables()) == ("x",)

        one = ua.Algebra([0], {}, name="One")
        f_one = ua.free_algebra(one, 2)
        assert f_one.cardinality() == 1

        empty = ua.Algebra([0, 1], {}, name="EmptySig")
        f_empty = ua.free_algebra(empty, 2)
        assert f_empty.cardinality() == 2
        assert len(f_empty.generators) == 2

    def test_relations_build_presented_algebra(self):
        c2 = _load("cyclic2.ua")
        plus = c2.term_ops()["+"]
        x, y = ua.vars("x y")
        eq = ua.Eq(plus(x, x), plus(y, y))
        presented = ua.free_algebra(c2, 2, relations=[eq])
        presented_str = ua.free_algebra(
            _load("n5.ua"), 2, relations=["join(x,y) = join(y,x)"]
        )
        collapsed = ua.free_algebra(c2, 2, relations=["x=y"])
        assert presented.cardinality() >= 1
        assert presented.cardinality() <= ua.free_algebra(c2, 2).cardinality()
        assert presented_str.cardinality() >= 1
        assert collapsed.cardinality() == 2


class TestLimits:
    def test_max_size_raises_and_larger_limit_succeeds(self):
        m3 = _load("m3.ua")
        with ua.limits(max_size=5):
            with pytest.raises(ua.SizeLimitError, match="element limit") as err:
                ua.free_algebra(m3, 3)
        assert isinstance(err.value, MemoryError)
        assert err.value.kind == "element"
        F = ua.free_algebra(m3, 3)
        assert F.cardinality() == 28
        with ua.limits(max_size=10_000):
            assert ua.free_algebra(m3, 3).cardinality() == 28

    def test_timeout_raises_time_limit_error(self):
        m3 = _load("m3.ua")
        with ua.limits(timeout=0):
            with pytest.raises(ua.TimeLimitError, match="time limit") as err:
                ua.free_algebra(m3, 2)
        assert isinstance(err.value, TimeoutError)
        assert ua.free_algebra(m3, 2).cardinality() == 4

    def test_per_call_max_size_kwarg(self):
        m3 = _load("m3.ua")
        with pytest.raises(ua.SizeLimitError, match="element limit"):
            ua.free_algebra(m3, 3, max_size=5)
        assert ua.free_algebra(m3, 3, max_size=10_000).cardinality() == 28

    def test_decompose_limits_raise_clean_errors(self):
        m3 = _load("m3.ua")
        with ua.limits(timeout=0):
            with pytest.raises(ua.TimeLimitError, match="time limit"):
                ua.free_algebra(m3, 2, decompose=True)
        with ua.limits(memory_mb=0):
            with pytest.raises(ua.MemoryLimitError, match="memory limit"):
                ua.free_algebra(m3, 2, decompose=True)
        with ua.limits(max_size=1):
            with pytest.raises(ua.SizeLimitError, match="element limit"):
                ua.free_algebra(m3, 2, decompose=True)
        assert ua.free_algebra(m3, 2, decompose=True).cardinality() == 4
        with pytest.raises(ua.TimeLimitError, match="time limit"):
            ua.free_algebra(m3, 2, decompose=True, timeout=0)
        with pytest.raises(ua.MemoryLimitError, match="memory limit"):
            ua.free_algebra(m3, 2, decompose=True, memory_mb=0)
        with pytest.raises(ua.SizeLimitError, match="element limit"):
            ua.free_algebra(m3, 2, decompose=True, max_size=1)

    def test_deferred_per_call_max_size_is_honored(self):
        m3 = _load("m3.ua")
        deferred = ua.free_algebra(m3, 3, make_universe=False, max_size=5)
        with pytest.raises(ua.SizeLimitError, match="element limit"):
            deferred.cardinality()
        unlimited = ua.free_algebra(m3, 3, make_universe=False)
        assert unlimited.cardinality() == 28
        deferred_large = ua.free_algebra(m3, 3, make_universe=False, max_size=10000)
        with ua.limits(max_size=5):
            assert deferred_large.cardinality() == 28
        deferred_none = ua.free_algebra(m3, 3, make_universe=False, max_size=None)
        with ua.limits(max_size=5):
            assert deferred_none.cardinality() == 28

    def test_find_equation_limits_raise_clean_errors(self):
        c2 = _load("cyclic2.ua")
        c3 = _load("cyclic3.ua")
        with ua.limits(timeout=0):
            with pytest.raises(ua.TimeLimitError, match="time limit"):
                ua.find_equation_of_a_not_b(c2, c3, [0, 1, 2])
        with ua.limits(memory_mb=0):
            with pytest.raises(ua.MemoryLimitError, match="memory limit"):
                ua.find_equation_of_a_not_b(c2, c3, [0, 1, 2])
        with ua.limits(max_size=1):
            with pytest.raises(ua.SizeLimitError, match="element limit"):
                ua.find_equation_of_a_not_b(c2, c3, [0, 1, 2])
        with pytest.raises(ua.TimeLimitError, match="time limit"):
            ua.find_equation_of_a_not_b(c2, c3, [0, 1, 2], timeout=0)

    def test_generator_power_overflow_is_size_limit(self):
        c2 = _load("cyclic2.ua")
        with pytest.raises(ua.SizeLimitError, match="element limit|size limit"):
            ua.free_algebra(c2, 31)

    def test_lib_free_algebra_maps_limit_errors(self):
        m3 = _load("m3.ua")
        uacalc_lib.set_element_limit(5)
        try:
            with pytest.raises(uacalc_lib.ResourceLimitError, match="element limit"):
                uacalc_lib.alg.FreeAlgebra(m3.small_algebra(), 3)
        finally:
            uacalc_lib.set_element_limit(None)
        uacalc_lib.set_time_limit(0)
        try:
            with pytest.raises(TimeoutError, match="time limit"):
                uacalc_lib.alg.FreeAlgebra(m3.small_algebra(), 2)
        finally:
            uacalc_lib.set_time_limit(None)


class TestValidation:
    def test_non_positive_num_gens(self):
        A = _load("cyclic2.ua")
        for n in (0, -1, -3):
            with pytest.raises(ValueError, match="positive"):
                ua.free_algebra(A, n)

    def test_non_int_num_gens(self):
        A = _load("cyclic2.ua")
        for n in (1.5, True, "2", None):
            with pytest.raises(TypeError, match="num_gens"):
                ua.free_algebra(A, n)

    def test_invalid_algebra_type(self):
        with pytest.raises(TypeError, match="Algebra"):
            ua.free_algebra("cyclic2", 2)
        with pytest.raises(TypeError, match="Algebra"):
            ua.free_algebra(None, 2)

    def test_invalid_flags(self):
        A = _load("cyclic2.ua")
        with pytest.raises(TypeError, match="make_universe"):
            ua.free_algebra(A, 2, make_universe=1)
        with pytest.raises(TypeError, match="name"):
            ua.free_algebra(A, 2, name=3)

    def test_free_algebra_constructor_rejected(self):
        with pytest.raises(TypeError, match="ua.free_algebra"):
            ua.FreeAlgebra([0, 1], {"n": [1, 0]})
