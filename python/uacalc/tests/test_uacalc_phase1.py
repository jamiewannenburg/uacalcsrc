"""Phase 1 tests: Algebra, Operation, and .ua I/O."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

import pytest

import uacalc as ua
from test_utils import build_java_command, parse_java_wrapper_stdout

pytest.importorskip("uacalc_lib")

REPO_ROOT = Path(__file__).resolve().parents[3]
ALGEBRAS = REPO_ROOT / "resources" / "algebras"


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
        with pytest.raises(ValueError, match="must have"):
            ua.Operation.from_dict("f", [0, 1], {(0, 0): 0})

    def test_missing_dict_entry(self):
        full = {(a, b): 0 for a in (0, 1) for b in (0, 1)}
        del full[(1, 1)]
        with pytest.raises(ValueError, match="must have 4 entries"):
            ua.Operation.from_dict("f", [0, 1], full, arity=2)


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


class TestJavaParity:
    def test_make_int_operation_matches_java(self):
        table = [[0, 1, 2], [1, 2, 0], [2, 0, 1]]
        op = ua.Operation.from_table("f", [0, 1, 2], table, arity=2)
        flat = [0, 1, 2, 1, 2, 0, 2, 0, 1]
        lib = op.to_uacalc_lib()
        java = _java_make_int_op("f", 2, 3, flat)
        assert lib.arity() == java["arity"]
        assert lib.get_set_size() == java["setSize"]
        assert lib.get_table() == flat
        assert op(2, 1) == lib.int_value_at([2, 1])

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