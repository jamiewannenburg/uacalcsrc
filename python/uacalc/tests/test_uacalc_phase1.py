"""Phase 1 tests: Algebra, Operation, and .ua I/O."""

from __future__ import annotations

import subprocess
import warnings
from pathlib import Path

import pytest

import uacalc as ua
from uacalc._horner import horner_argument_indices
from test_utils import build_java_command, parse_java_wrapper_stdout

pytest.importorskip("uacalc_lib")

REPO_ROOT = Path(__file__).resolve().parents[3]
ALGEBRAS = REPO_ROOT / "resources" / "algebras"


def _lib_table_to_nested(
    lib_op: object, size: int, arity: int
) -> list | int:
    if arity == 0:
        return lib_op.int_value_at([])
    flat = lib_op.get_table()
    if arity == 1:
        return [lib_op.value_at([i]) for i in range(size)]

    def build(depth: int, prefix: list[int]) -> list:
        if depth == arity:
            return lib_op.value_at(prefix)
        return [build(depth + 1, prefix + [j]) for j in range(size)]

    return [build(1, [i]) for i in range(size)]


def _assert_op_matches_lib(op: ua.Operation, lib_op: object) -> None:
    u = op.universe
    n, k = len(u), op.arity
    for idxs in horner_argument_indices(n, k):
        labels = tuple(u[i] for i in idxs)
        expected = lib_op.value_at(list(idxs))
        assert op(*labels) == expected, (labels, expected, op(*labels))


def _java_make_int_op(name: str, arity: int, size: int, table: list[int]) -> dict:
    cmd = build_java_command(
        "java_wrapper.src.alg.op.OperationsWrapper",
        [
            "makeIntOperationStr",
            "--name",
            name,
            "--arity",
            str(arity),
            "--setSize",
            str(size),
            "--valueTable",
            ",".join(str(x) for x in table),
        ],
    )
    result = subprocess.run(
        cmd, capture_output=True, text=True, timeout=60, cwd=REPO_ROOT
    )
    assert result.returncode == 0, result.stderr
    return parse_java_wrapper_stdout(result.stdout)["data"]


class TestOperationFactories:
    def test_from_func_labels(self):
        u = (0, 1, 2)
        op = ua.Operation.from_func("add", u, lambda x, y: (x + y) % 3)
        assert op.arity == 2
        assert op(1, 2) == 0
        assert op.universe == u

    def test_from_func_builtin_requires_arity(self):
        with pytest.raises(ValueError, match="infer arity"):
            ua.Operation.from_func("max", (0, 1), max)

    def test_from_func_builtin_with_arity(self):
        op = ua.Operation.from_func("max", (0, 1, 2), max, arity=2)
        assert op(0, 2) == 2

    def test_from_table_binary_nested(self):
        table = [[0, 1, 2], [1, 2, 0], [2, 0, 1]]
        op = ua.Operation.from_table("+", [0, 1, 2], table)
        assert op.arity == 2
        for a in range(3):
            for b in range(3):
                assert op(a, b) == (a + b) % 3

    def test_from_table_unary_flat(self):
        op = ua.Operation.from_table("neg", [0, 1, 2], [0, 2, 1])
        assert op.arity == 1
        assert op(1) == 2

    def test_from_table_nullary_scalar(self):
        op = ua.Operation.from_table("zero", [0, 1, 2], 0)
        assert op.arity == 0
        assert op() == 0

    def test_from_table_ternary(self):
        u = (0, 1)
        nested = [[[0, 1], [1, 0]], [[1, 0], [0, 1]]]
        op = ua.Operation.from_table("t", u, nested, arity=3)
        assert op(0, 1, 1) == 0

    def test_from_dict_complete(self):
        mapping = {
            (0, 0): 0,
            (0, 1): 1,
            (1, 0): 1,
            (1, 1): 0,
        }
        op = ua.Operation.from_dict("xor", [0, 1], mapping, arity=2)
        assert op(0, 1) == 1

    def test_from_dict_unary_label_keys(self):
        op = ua.Operation.from_dict("neg", [0, 1, 2], {0: 0, 1: 2, 2: 1})
        assert op(2) == 1

    def test_string_labels(self):
        labels = ("red", "green", "blue")
        op = ua.Operation.from_func(
            "idem",
            labels,
            lambda x: x,
            arity=1,
        )
        assert op("green") == "green"

    def test_tuple_labels(self):
        labels = ((0,), (1,), (0, 1))
        op = ua.Operation.from_table("proj", labels, list(labels))
        assert op((1,)) == (1,)


class TestOperationErrors:
    def test_duplicate_universe(self):
        with pytest.raises(ValueError, match="duplicate"):
            ua.Operation.from_table("f", [0, 0], [0, 0])

    def test_unhashable_universe(self):
        with pytest.raises(TypeError, match="hashable"):
            ua.Operation.from_table("f", [[1]], [[0]])

    def test_out_of_universe_result(self):
        with pytest.raises(ValueError, match="not in the universe"):
            ua.Operation.from_func("bad", [0, 1], lambda x: 9, arity=1)

    def test_ragged_table(self):
        with pytest.raises(ValueError, match="irregular|shape|does not match"):
            ua.Operation.from_table("f", [0, 1], [[0], [1, 0]], arity=2)

    def test_incomplete_dict(self):
        with pytest.raises(ValueError, match="must have|missing"):
            ua.Operation.from_dict("f", [0, 1], {(0, 0): 0}, arity=2)

    def test_missing_dict_entry(self):
        mapping = {(0, 0): 0, (0, 1): 1, (1, 0): 1}
        with pytest.raises(ValueError, match="must have 4 entries"):
            ua.Operation.from_dict("f", [0, 1], mapping, arity=2)

    def test_from_dict_rejects_int_keys_on_bool_universe(self):
        mapping = {
            (0, 0): False,
            (0, 1): False,
            (1, 0): False,
            (1, 1): True,
        }
        with pytest.raises(ValueError, match="not in the universe"):
            ua.Operation.from_dict("and", [False, True], mapping, arity=2)

    def test_from_dict_rejects_int_alias_on_mixed_bool_int_universe(self):
        # `1 == True`, so these int tuples must not fill a `[0, True]` table.
        mapping = {
            (0, 0): 0,
            (0, 1): True,
            (1, 0): 0,
            (1, 1): True,
        }
        with pytest.raises(ValueError, match="not in the universe"):
            ua.Operation.from_dict("f", [0, True], mapping, arity=2)

    def test_from_dict_accepts_strict_bool_and_mixed_keys(self):
        op = ua.Operation.from_dict(
            "and",
            [False, True],
            {
                (False, False): False,
                (False, True): False,
                (True, False): False,
                (True, True): True,
            },
            arity=2,
        )
        assert op(False, True) is False
        assert op(True, True) is True

        mixed = ua.Operation.from_dict(
            "f",
            [0, True],
            {
                (0, 0): 0,
                (0, True): True,
                (True, 0): 0,
                (True, True): True,
            },
            arity=2,
        )
        assert type(mixed(0, 0)) is int
        assert mixed(0, 0) == 0
        assert mixed(0, True) is True
        assert mixed(True, True) is True

    def test_empty_universe(self):
        with pytest.raises(ValueError, match="empty"):
            ua.Algebra([], {})

    def test_duplicate_operation_name_str_collision(self):
        with pytest.raises(ValueError, match="duplicate operation name"):
            ua.Algebra([0, 1], {1: [0, 1], "1": [1, 0]})

    def test_universe_bool_not_int(self):
        op = ua.Operation.from_table("f", [False, True], [False, True])
        with pytest.raises(ValueError, match="universe does not match"):
            ua.Algebra([0, 1], [op])


class TestAlgebra:
    def test_mixed_op_forms(self):
        A = ua.Algebra(
            [0, 1],
            {
                "xor": lambda x, y: x ^ y,
                "neg": [1, 0],
                "one": 1,
                "flip": {(0, 0): 1, (0, 1): 0, (1, 0): 0, (1, 1): 1},
            },
        )
        assert len(A) == 2
        assert A.eval("xor", 0, 1) == 1
        assert A.eval("neg", 0) == 1
        assert A.eval("one") == 1
        assert A.eval("flip", 0, 0) == 1

    def test_ops_sequence(self):
        u = [0, 1, 2]
        ops = [
            ua.Operation.from_table("a", u, [0, 1, 2]),
            ua.Operation.from_table("b", u, [[0, 1, 2], [1, 2, 0], [2, 0, 1]]),
        ]
        A = ua.Algebra(u, ops, name="seq")
        assert set(A.operations) == {"a", "b"}

    def test_empty_operations(self):
        A = ua.Algebra([0, 1], {}, name="empty")
        assert A.cardinality() == 2
        assert A.operations == {}

    def test_small_algebra_is_raw(self):
        A = ua.Algebra([0, 1], {"f": [0, 1]})
        raw = A.small_algebra()
        import uacalc_lib

        assert isinstance(raw, uacalc_lib.alg.BasicAlgebra)

    def test_from_uacalc_lib_rejects_reordered_universe(self):
        import uacalc_lib

        raw = uacalc_lib.io.read_algebra_file(str(ALGEBRAS / "cyclic3.ua"))
        with pytest.raises(ValueError, match="must match"):
            ua.Algebra.from_uacalc_lib(raw, universe=(2, 0, 1))

    def test_from_uacalc_lib_roundtrip(self):
        import uacalc_lib

        raw = uacalc_lib.io.read_algebra_file(str(ALGEBRAS / "cyclic3.ua"))
        A = ua.Algebra.from_uacalc_lib(raw)
        assert A.name == "C3"
        assert A.cardinality() == 3
        assert A.eval("+", 1, 2) == 0


class TestAlgebraIO:
    @pytest.mark.parametrize(
        "filename",
        ["cyclic3.ua", "m4.ua", "lyndon.ua"],
    )
    def test_load_resource_algebra(self, filename: str):
        path = ALGEBRAS / filename
        if not path.is_file():
            pytest.skip(f"missing {path}")
        A = ua.load(path)
        import uacalc_lib

        raw = uacalc_lib.io.read_algebra_file(str(path))
        assert A.cardinality() == raw.cardinality()
        assert len(A.operations) == len(raw.operations())

    def test_save_load_roundtrip(self, tmp_path: Path):
        path = ALGEBRAS / "cyclic3.ua"
        if not path.is_file():
            pytest.skip("missing cyclic3.ua")
        A = ua.load(path)
        out = tmp_path / "cyclic3_copy.ua"
        ua.save(A, out)
        B = ua.load(out)
        assert B.cardinality() == A.cardinality()
        assert set(B.operations) == set(A.operations)
        for x in A.universe:
            for y in A.universe:
                assert A.eval("+", x, y) == B.eval("+", x, y)

    def test_labeled_universe_in_memory(self):
        labels = ["z", "a", "m"]
        A = ua.Algebra(
            labels,
            {
                "f": ua.Operation.from_func(
                    "f",
                    labels,
                    lambda x, y: labels[(labels.index(x) + labels.index(y) + 1) % 3],
                )
            },
            name="perm",
        )
        assert A.eval("f", "a", "m") == "a"
        assert A.small_algebra().get_universe() == labels


class TestHornerOrder:
    def test_subtraction_mod_three(self):
        u = (0, 1, 2)
        op = ua.Operation.from_func("sub", u, lambda x, y: (x - y) % 3)
        assert op(0, 1) == 2
        assert op(1, 0) == 1

    def test_projections(self):
        u = (0, 1, 2)
        p1 = ua.Operation.from_func("p1", u, lambda x, y: x)
        p2 = ua.Operation.from_func("p2", u, lambda x, y: y)
        assert p1(0, 2) == 0
        assert p2(0, 2) == 2

    @pytest.mark.parametrize("filename", ["sym3.ua", "lyndon.ua", "baker2.ua", "baker2withtop.ua"])
    def test_rebuild_from_nested_table_matches_lib(self, filename: str):
        import uacalc_lib

        path = ALGEBRAS / filename
        if not path.is_file():
            pytest.skip(filename)
        raw = uacalc_lib.io.read_algebra_file(str(path))
        lib_ops = {o.symbol().name(): o for o in raw.operations()}
        rebuilt_ops = {}
        u = tuple(raw.get_universe())
        for name, lib_op in lib_ops.items():
            nested = _lib_table_to_nested(lib_op, len(u), lib_op.arity())
            rebuilt = ua.Operation.from_table(name, u, nested, arity=lib_op.arity())
            _assert_op_matches_lib(rebuilt, lib_op)
            rebuilt_ops[name] = rebuilt
        A = ua.Algebra(u, rebuilt_ops, name=raw.name())
        for name, lib_op in lib_ops.items():
            _assert_op_matches_lib(A.op(name), lib_op)

    @pytest.mark.parametrize("filename", ["sym3.ua", "lyndon.ua"])
    def test_save_load_preserves_non_commutative_eval(self, filename: str, tmp_path: Path):
        path = ALGEBRAS / filename
        if not path.is_file():
            pytest.skip(filename)
        import uacalc_lib

        raw = uacalc_lib.io.read_algebra_file(str(path))
        A = ua.load(path)
        out = tmp_path / f"{filename}.roundtrip.ua"
        ua.save(A, out)
        B = ua.load(out)
        raw2 = uacalc_lib.io.read_algebra_file(str(out))
        lib2 = {o.symbol().name(): o for o in raw2.operations()}
        for lib_op in raw.operations():
            name = lib_op.symbol().name()
            _assert_op_matches_lib(A.op(name), lib_op)
            _assert_op_matches_lib(B.op(name), lib_op)
            _assert_op_matches_lib(B.op(name), lib2[name])

    def test_tuple_universe_pair_labels(self):
        labels = [(0, 1), (1, 0)]
        const = ua.Operation.from_table("c", labels, labels[0])
        assert const() == (0, 1)
        unary = ua.Operation.from_table("id", labels, list(labels))
        assert unary((1, 0)) == (1, 0)
        flip = ua.Operation.from_func(
            "flip",
            labels,
            lambda x, y: y,
        )
        assert flip((0, 1), (1, 0)) == (1, 0)

    def test_tuple_universe_one_tuples(self):
        labels = ((0,), (1,))
        const = ua.Operation.from_table("c", labels, (0,))
        assert const() == (0,)
        unary = ua.Operation.from_dict("id", labels, {(0,): (0,), (1,): (1,)}, arity=1)
        assert unary((1,)) == (1,)


class TestJavaParity:
    def test_make_int_operation_matches_java(self):
        u = [0, 1, 2]
        op = ua.Operation.from_func("sub", u, lambda x, y: (x - y) % 3)
        lib = op.to_uacalc_lib()
        assert op(0, 1) == lib.int_value_at([0, 1]) == 2
        assert op(1, 0) == lib.int_value_at([1, 0]) == 1
        proj = ua.Operation.from_func("p2", u, lambda x, y: y)
        assert proj(0, 2) == 2
        assert proj(0, 2) == proj.to_uacalc_lib().int_value_at([0, 2])

    def test_loaded_cyclic3_matches_lib(self):
        path = ALGEBRAS / "cyclic3.ua"
        if not path.is_file():
            pytest.skip("missing cyclic3.ua")
        import uacalc_lib

        raw = uacalc_lib.io.read_algebra_file(str(path))
        A = ua.load(path)
        plus = A.op("+")
        lib_plus = raw.operations()[0]
        for a in range(3):
            for b in range(3):
                assert plus(a, b) == lib_plus.value_at([a, b])


class TestPublicSurface:
    def test_all_exports(self):
        for name in ("Algebra", "Operation", "load", "save"):
            assert name in ua.__all__
            assert hasattr(ua, name)