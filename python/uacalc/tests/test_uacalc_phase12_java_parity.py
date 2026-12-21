"""Live Java/Jython parity for Phase 1 and Phase 2 ``uacalc`` APIs.

Java (``uacalc.jar`` via Jython) is the source of truth. Compares algebra I/O,
operation metadata, constructions, and homomorphism helpers against ``org.uacalc``.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from live_jython import missing_dependency, require_jython
import uacalc_lib

import uacalc as ua

REPO_ROOT = Path(__file__).resolve().parents[3]
ALGEBRAS = REPO_ROOT / "resources" / "algebras"
JYTHON_JAR = REPO_ROOT / "jars" / "uacalc.jar"

Operations = uacalc_lib.alg.Operations
is_homomorphism = uacalc_lib.alg.is_homomorphism
is_endomorphism = uacalc_lib.alg.is_endomorphism

OPERATION_PROPERTY_CHECKS = (
    "is_idempotent",
    "is_commutative",
    "is_associative",
    "is_total",
    "is_maltsev",
    "is_totally_symmetric",
)

_JAVA_ALG_TABLES_SNIPPET = r"""
def tables(alg):
    out = []
    for op in list(alg.operations()):
        arity = op.arity()
        size = alg.cardinality()
        vals = []
        if arity == 0:
            vals.append(int(op.intValueAt([])))
        else:
            def rec(prefix):
                if len(prefix) == arity:
                    vals.append(int(op.intValueAt(prefix)))
                    return
                for i in range(size):
                    rec(prefix + [i])
            rec([])
        out.append({"name": op.symbol().name(), "arity": arity, "table": vals})
    return out
"""

PARITY_FIXTURE_FILES = (
    "cyclic2.ua",
    "cyclic3.ua",
    "lat2.ua",
    "m3.ua",
    "n5.ua",
    "ba2.ua",
    "sym3.ua",
    "baker2.ua",
    "z3.ua",
    "lat2-01.ua",
)


def _run_jython(
    script: str,
    *,
    timeout: int = 120,
    extra_env: dict[str, str] | None = None,
) -> str:
    launcher = require_jython(JYTHON_JAR)
    env = os.environ.copy()
    env["CLASSPATH"] = str(JYTHON_JAR)
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run(
        [str(launcher), "-c", script],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Jython failed ({proc.returncode}):\n{proc.stderr}\n{proc.stdout}"
        )
    lines = [line for line in proc.stdout.splitlines() if line.startswith("JSON:")]
    assert lines, f"Jython produced no JSON payload:\n{proc.stdout}\n{proc.stderr}"
    return lines[-1][len("JSON:") :]


def _load(name: str) -> ua.Algebra:
    path = ALGEBRAS / name
    if not path.is_file():
        missing_dependency(f"missing algebra fixture {path}")
    return ua.load(path)


_JAVA_TOTALLY_SYMMETRIC_AIOOBE = "ArrayIndexOutOfBoundsException"


def _python_totally_symmetric_outcome(lib: Any) -> dict[str, Any]:
    try:
        return {"raises": False, "value": bool(Operations.is_totally_symmetric(lib))}
    except ValueError:
        return {"raises": True, "exception": "ValueError"}


def _assert_totally_symmetric_parity(
    java_outcome: dict[str, Any],
    py_outcome: dict[str, Any],
    *,
    context: tuple[Any, ...] = (),
) -> None:
    if java_outcome.get("raises"):
        assert py_outcome.get("raises"), (*context, java_outcome, py_outcome)
        assert java_outcome.get("exception") == _JAVA_TOTALLY_SYMMETRIC_AIOOBE, (
            *context,
            java_outcome,
        )
    else:
        assert not py_outcome.get("raises"), (*context, java_outcome, py_outcome)
        assert py_outcome.get("value") == java_outcome.get("value"), (
            *context,
            py_outcome,
            java_outcome,
        )


def _op_property_record(op: ua.Operation) -> dict[str, Any]:
    lib = op.to_uacalc_lib()
    out: dict[str, Any] = {}
    for name in OPERATION_PROPERTY_CHECKS:
        if name == "is_totally_symmetric":
            out[name] = _python_totally_symmetric_outcome(lib)
        else:
            out[name] = bool(getattr(Operations, name)(lib))
    return out


def _desc_from_java(payload: dict[str, Any]) -> str | None:
    if "desc" not in payload:
        return None
    desc = payload["desc"]
    if desc is None:
        return None
    return str(desc)


def _algebra_tables(alg: ua.Algebra) -> list[dict[str, Any]]:
    universe = alg.universe
    size = len(universe)
    index = {label: i for i, label in enumerate(universe)}
    tables: list[dict[str, Any]] = []
    for name, op in alg.operations.items():
        vals: list[int] = []
        if op.arity == 0:
            vals.append(index[op()])
        else:

            def rec(prefix: list[int], *, op=op) -> None:
                if len(prefix) == op.arity:
                    args = tuple(universe[i] for i in prefix)
                    vals.append(index[op(*args)])
                    return
                for i in range(size):
                    rec(prefix + [i])

            rec([])
        tables.append({"name": name, "arity": op.arity, "table": vals})
    return tables


def _sorted_ops(ops: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(ops, key=lambda rec: (rec["name"], rec["arity"]))


def _algebra_summary(alg: ua.Algebra) -> dict[str, Any]:
    raw = alg.small_algebra()
    return {
        "name": alg.name,
        "card": alg.cardinality(),
        "description": raw.description(),
        "is_idempotent": bool(raw.is_idempotent()),
        "ops": _algebra_tables(alg),
    }


_JAVA_OPERATION_PROPERTIES = r"""
from org.uacalc.io import AlgebraIO
from org.uacalc.alg.op import Operations
import json
import os
import sys

path = os.path.join("resources/algebras", os.environ["UACALC_PARITY_ALG"])
alg = AlgebraIO.readAlgebraFile(path)
out = {
    "is_idempotent": bool(alg.isIdempotent()),
    "ops": [],
}
def _java_totally_symmetric_outcome(op):
    try:
        return {"raises": False, "value": bool(Operations.isTotallySymmetric(op))}
    except:
        exc = sys.exc_info()[1]
        try:
            name = exc.getClass().getSimpleName()
        except:
            name = exc.__class__.__name__
        return {"raises": True, "exception": str(name)}

for op in list(alg.operations()):
    rec = {
        "name": op.symbol().name(),
        "arity": op.arity(),
        "is_idempotent": bool(Operations.isIdempotent(op)),
        "is_commutative": bool(Operations.isCommutative(op)),
        "is_associative": bool(Operations.isAssociative(op)),
        "is_total": bool(Operations.isTotal(op)),
        "is_maltsev": bool(Operations.isMaltsev(op)),
        "is_totally_symmetric": _java_totally_symmetric_outcome(op),
    }
    out["ops"].append(rec)
print("JSON:" + json.dumps(out))
"""


class TestOperationPropertiesJavaParity:
    @pytest.mark.parametrize("filename", PARITY_FIXTURE_FILES)
    def test_operation_properties_match_java(self, filename: str):
        expected = json.loads(
            _run_jython(
                _JAVA_OPERATION_PROPERTIES,
                extra_env={"UACALC_PARITY_ALG": filename},
            )
        )
        A = _load(filename)
        assert bool(A.small_algebra().is_idempotent()) == expected["is_idempotent"]
        assert len(A.operations) == len(expected["ops"])
        py_by_name = {
            name: _op_property_record(op) for name, op in A.operations.items()
        }
        for rec in expected["ops"]:
            name = rec["name"]
            assert name in py_by_name, (filename, name, py_by_name)
            assert A.op(name).arity == rec["arity"], (filename, name)
            got = py_by_name[name]
            for key in OPERATION_PROPERTY_CHECKS:
                if key == "is_totally_symmetric":
                    _assert_totally_symmetric_parity(
                        rec[key], got[key], context=(filename, name, key)
                    )
                else:
                    assert got[key] == rec[key], (filename, name, key, got[key], rec[key])


class TestUaXmlInteropJavaParity:
    _JAVA_READ_UA = (
        r"""
from org.uacalc.io import AlgebraIO
import json
import os

path = os.environ["UACALC_UA_PATH"]
alg = AlgebraIO.readAlgebraFile(path)
"""
        + _JAVA_ALG_TABLES_SNIPPET
        + r"""
print("JSON:" + json.dumps({
    "name": alg.name,
    "desc": alg.description,
    "card": alg.cardinality(),
    "ops": tables(alg),
}))
"""
    )

    _JAVA_WRITE_UA = r"""
from org.uacalc.io import AlgebraIO
import json
import os

path = os.environ["UACALC_UA_PATH"]
out_path = os.environ["UACALC_UA_OUT"]
alg = AlgebraIO.readAlgebraFile(path)
AlgebraIO.writeAlgebraFile(alg, out_path)
print("JSON:" + json.dumps({"written": out_path}))
"""

    def test_java_reads_custom_label_xml(self, tmp_path: Path):
        labels = ("a?>", "b<&")
        algebra = ua.Algebra(labels, {"swap": lambda x: labels[1 - labels.index(x)]})
        path = tmp_path / "labels.ua"
        with pytest.warns(UserWarning, match="labels"):
            ua.save(algebra, path)
        saved = json.loads(
            _run_jython(self._JAVA_READ_UA, extra_env={"UACALC_UA_PATH": str(path)})
        )
        assert saved["card"] == 2
        assert saved["ops"] == [{"name": "swap", "arity": 1, "table": [1, 0]}]

    @pytest.mark.parametrize("filename", PARITY_FIXTURE_FILES)
    def test_python_save_loads_in_java(self, filename: str, tmp_path: Path):
        fixture_rel = os.path.relpath(ALGEBRAS / filename, REPO_ROOT)
        fixture_java = json.loads(
            _run_jython(
                self._JAVA_READ_UA,
                extra_env={"UACALC_UA_PATH": fixture_rel},
            )
        )
        A = _load(filename)
        out = tmp_path / filename
        ua.save(A, out)
        rel = os.path.relpath(out, REPO_ROOT)
        java_saved = json.loads(
            _run_jython(
                self._JAVA_READ_UA,
                extra_env={"UACALC_UA_PATH": rel},
            )
        )
        got = _algebra_summary(ua.load(out))
        fixture_desc = _desc_from_java(fixture_java)
        java_desc = _desc_from_java(java_saved)
        assert got["card"] == fixture_java["card"] == java_saved["card"]
        assert got["name"] == fixture_java["name"] == java_saved["name"]
        assert got["description"] == fixture_desc == java_desc
        assert _sorted_ops(got["ops"]) == _sorted_ops(fixture_java["ops"])
        assert _sorted_ops(got["ops"]) == _sorted_ops(java_saved["ops"])

    @pytest.mark.parametrize(
        "filename",
        ("cyclic3.ua", "m3.ua", "n5.ua", "lat2-01.ua"),
    )
    def test_java_write_loads_in_python(self, filename: str, tmp_path: Path):
        fixture = ALGEBRAS / filename
        out = tmp_path / f"java_{filename}"
        rel_in = os.path.relpath(fixture, REPO_ROOT)
        rel_out = os.path.relpath(out, REPO_ROOT)
        _run_jython(
            self._JAVA_WRITE_UA,
            extra_env={"UACALC_UA_PATH": rel_in, "UACALC_UA_OUT": rel_out},
        )
        B = ua.load(out)
        java = json.loads(
            _run_jython(
                self._JAVA_READ_UA,
                extra_env={"UACALC_UA_PATH": rel_out},
            )
        )
        fixture_java = json.loads(
            _run_jython(
                self._JAVA_READ_UA,
                extra_env={"UACALC_UA_PATH": rel_in},
            )
        )
        got = _algebra_summary(B)
        assert got["card"] == java["card"] == fixture_java["card"]
        assert got["name"] == java["name"] == fixture_java["name"]
        assert got["description"] == _desc_from_java(java) == _desc_from_java(
            fixture_java
        )
        assert _sorted_ops(got["ops"]) == _sorted_ops(java["ops"])
        assert len(got["ops"]) == len(fixture_java["ops"])


_JAVA_CONSTRUCTIONS = (
    r"""
from org.uacalc.io import AlgebraIO
from org.uacalc.alg import ProductAlgebra, PowerAlgebra, QuotientAlgebra, Subalgebra
from org.uacalc.alg.conlat import BasicPartition
from java.util import ArrayList
import json
"""
    + _JAVA_ALG_TABLES_SNIPPET
    + r"""

def prod_universe(alg):
    labels = []
    for k in range(alg.cardinality()):
        tup = alg.getElement(k)
        labels.append([int(tup[i]) for i in range(len(tup))])
    return labels

c2 = AlgebraIO.readAlgebraFile("resources/algebras/cyclic2.ua")
c3 = AlgebraIO.readAlgebraFile("resources/algebras/cyclic3.ua")
n5 = AlgebraIO.readAlgebraFile("resources/algebras/n5.ua")
factors = ArrayList()
factors.add(c2)
factors.add(c3)
prod = ProductAlgebra(factors)
pow2 = PowerAlgebra(c3, 2)
quot_coarse = QuotientAlgebra(c3, BasicPartition.one(3))
quot_fine = QuotientAlgebra(c3, BasicPartition.zero(3))
sg = n5.sub().sg([0, 1])
sub = Subalgebra(n5, sg.getArray())

out = {
    "product": {
        "card": prod.cardinality(),
        "universe": prod_universe(prod),
        "ops": tables(prod),
    },
    "power": {
        "card": pow2.cardinality(),
        "universe": prod_universe(pow2),
        "ops": tables(pow2),
    },
    "quotient_coarse": {
        "card": quot_coarse.cardinality(),
        "ops": tables(quot_coarse),
    },
    "quotient_fine": {
        "card": quot_fine.cardinality(),
        "ops": tables(quot_fine),
    },
    "subalgebra": {
        "card": sub.cardinality(),
        "universe": [int(x) for x in list(sub.getSubuniverseArray())],
        "ops": tables(sub),
    },
}
print("JSON:" + json.dumps(out))
"""
)


_JAVA_CONSTRUCTION_CACHE: dict[str, Any] | None = None


def _java_construction_payload() -> dict[str, Any]:
    global _JAVA_CONSTRUCTION_CACHE
    if _JAVA_CONSTRUCTION_CACHE is None:
        _JAVA_CONSTRUCTION_CACHE = json.loads(
            _run_jython(_JAVA_CONSTRUCTIONS, timeout=90)
        )
    return _JAVA_CONSTRUCTION_CACHE


class TestConstructionsJavaParity:
    def test_product_matches_java(self):
        expected = _java_construction_payload()["product"]
        prod = ua.product(_load("cyclic2.ua"), _load("cyclic3.ua"))
        assert prod.cardinality() == expected["card"]
        assert [list(x) for x in prod.universe] == expected["universe"]
        assert _algebra_tables(prod) == expected["ops"]

    def test_power_matches_java(self):
        expected = _java_construction_payload()["power"]
        power = ua.power(_load("cyclic3.ua"), 2)
        assert power.cardinality() == expected["card"]
        assert [list(x) for x in power.universe] == expected["universe"]
        assert _algebra_tables(power) == expected["ops"]

    def test_quotient_coarse_matches_java(self):
        expected = _java_construction_payload()["quotient_coarse"]
        c3 = _load("cyclic3.ua")
        quot = ua.quotient(c3, [[0, 1, 2]])
        assert quot.cardinality() == expected["card"]
        assert _algebra_tables(quot) == expected["ops"]

    def test_quotient_fine_matches_java(self):
        expected = _java_construction_payload()["quotient_fine"]
        c3 = _load("cyclic3.ua")
        quot = ua.quotient(c3, [[0], [1], [2]])
        assert quot.cardinality() == expected["card"]
        assert list(quot.universe) == [0, 1, 2]
        assert _algebra_tables(quot) == expected["ops"]

    def test_subalgebra_matches_java(self):
        expected = _java_construction_payload()["subalgebra"]
        sub = ua.subalgebra(_load("n5.ua"), [0, 1])
        assert sub.cardinality() == expected["card"]
        assert list(sub.universe) == expected["universe"]
        assert _algebra_tables(sub) == expected["ops"]

    def test_reduct_matches_selection(self):
        lat = _load("lat2.ua")
        names = sorted(lat.operations)[:1]
        R = ua.reduct(lat, names)
        assert R.cardinality() == lat.cardinality()
        assert set(R.operations) == set(names)
        for x in lat.universe:
            for y in lat.universe:
                op = names[0]
                assert R.eval(op, x, y) == lat.eval(op, x, y)

    def test_operators_match_callables(self):
        c2, c3 = _load("cyclic2.ua"), _load("cyclic3.ua")
        assert (c2 * c3).universe == ua.product(c2, c3).universe
        assert (c3 ** 2).cardinality() == ua.power(c3, 2).cardinality()
        theta = [[0, 1, 2]]
        assert (c3 / theta).cardinality() == ua.quotient(c3, theta).cardinality()

    def test_labeled_product_universe(self):
        A = ua.Algebra(["a", "b"], {"f": lambda x, y: x}, name="A")
        B = ua.Algebra([False, True], {"f": lambda x, y: y}, name="B")
        P = ua.product(A, B)
        assert P.universe[0] == ("a", False)
        assert P.eval("f", ("a", False), ("b", False)) == ("a", False)

    def test_homomorphic_image_matches_projection(self):
        c2, c3 = _load("cyclic2.ua"), _load("cyclic3.ua")
        P = c2 * c3
        image = ua.homomorphic_image(P, lambda t: t[0])
        assert set(image.universe) == {0, 1}
        assert image.eval("+", 1, 1) == 0


_JAVA_HOMOMORPHISM = r"""
from org.uacalc.io import AlgebraIO
from org.uacalc.alg import Algebras
from org.uacalc.alg.op import Operations
import json

ba2 = AlgebraIO.readAlgebraFile("resources/algebras/ba2.ua")
lat = AlgebraIO.readAlgebraFile("resources/algebras/lat2.ua")

id_map = list(range(lat.cardinality()))
swap = [1, 0]
unary = None
for op in list(ba2.operations()):
    if op.arity() == 1:
        unary = op
        break
out = {
    "homomorphism_id": bool(Algebras.isHomomorphism(id_map, lat, lat)),
    "homomorphism_swap_to_proj": bool(Algebras.isHomomorphism(swap, lat, lat)),
    "endomorphism_unary": bool(Algebras.isEndomorphism(unary, ba2)),
}
print("JSON:" + json.dumps(out))
"""


_JAVA_TOTALLY_SYMMETRIC = r"""
from org.uacalc.alg.op import Operations
import json
import sys

def _java_totally_symmetric_outcome(op):
    try:
        return {"raises": False, "value": bool(Operations.isTotallySymmetric(op))}
    except:
        exc = sys.exc_info()[1]
        try:
            name = exc.getClass().getSimpleName()
        except:
            name = exc.__class__.__name__
        return {"raises": True, "exception": str(name)}

cases = [
    ("and3", 3, 2, [0, 0, 0, 0, 0, 0, 1, 1]),
    ("xor3", 3, 2, [0, 1, 1, 0, 1, 0, 0, 1]),
    ("zero", 0, 2, [1]),
    ("id", 1, 2, [0, 1]),
]
out = []
for name, arity, size, table in cases:
    op = Operations.makeIntOperation(name, arity, size, table)
    out.append({
        "name": name,
        "is_totally_symmetric": _java_totally_symmetric_outcome(op),
    })
print("JSON:" + json.dumps(out))
"""


class TestTotallySymmetricJavaParity:
    _CASES = (
        ("and3", 3, 2, [0, 0, 0, 0, 0, 0, 1, 1]),
        ("xor3", 3, 2, [0, 1, 1, 0, 1, 0, 0, 1]),
        ("zero", 0, 2, [1]),
        ("id", 1, 2, [0, 1]),
    )

    def test_matches_java_on_synthetic_operations(self):
        payload = {rec["name"]: rec for rec in json.loads(_run_jython(_JAVA_TOTALLY_SYMMETRIC))}
        for name, _arity, size, table in self._CASES:
            lib = Operations.make_int_operation(name, _arity, size, table)
            py_outcome = _python_totally_symmetric_outcome(lib)
            _assert_totally_symmetric_parity(
                payload[name]["is_totally_symmetric"],
                py_outcome,
                context=(name,),
            )


class TestDescriptionMetadataJavaParity:
    _JAVA_READ_UA = TestUaXmlInteropJavaParity._JAVA_READ_UA

    @staticmethod
    def _minimal_ua(alg_name: str, desc_block: str) -> str:
        return f"""<?xml version="1.0"?>
<algebra>
  <basicAlgebra>
    <algName>{alg_name}</algName>
    {desc_block}
    <cardinality>2</cardinality>
    <operations>
      <op>
        <opSymbol>
          <opName>f</opName>
          <arity>2</arity>
        </opSymbol>
        <opTable>
          <intArray>
            <row r="[0]">0,0</row>
            <row r="[1]">0,1</row>
          </intArray>
        </opTable>
      </op>
    </operations>
  </basicAlgebra>
</algebra>"""

    @pytest.mark.parametrize(
        ("alg_name", "desc_block", "expected_desc"),
        [
            ("nodesc", "", None),
            ("emptydesc", "<desc></desc>", ""),
            ("wsdesc", "<desc>   </desc>", ""),
            ("uni", "<desc>алгебра café</desc>", "алгебра café"),
            ("esc", "<desc>A &amp; B &lt;C&gt;</desc>", "A & B <C>"),
        ],
    )
    def test_read_algebra_file_matches_java(
        self, tmp_path: Path, alg_name: str, desc_block: str, expected_desc: str | None
    ):
        path = tmp_path / f"{alg_name}.ua"
        path.write_text(self._minimal_ua(alg_name, desc_block), encoding="utf-8")
        rel = os.path.relpath(path, REPO_ROOT)
        java = json.loads(
            _run_jython(
                self._JAVA_READ_UA,
                extra_env={"UACALC_UA_PATH": rel},
            )
        )
        py = ua.load(path).small_algebra().description()
        assert _desc_from_java(java) == expected_desc
        assert py == expected_desc


class TestHomomorphismJavaParity:
    def test_homomorphism_and_endomorphism_flags(self):
        payload = json.loads(_run_jython(_JAVA_HOMOMORPHISM, timeout=60))
        lat = _load("lat2.ua")
        ba2 = _load("ba2.ua")
        raw_lat = lat.small_algebra()
        raw_ba2 = ba2.small_algebra()
        n = lat.cardinality()
        id_map = list(range(n))
        swap = [1, 0]
        assert bool(is_homomorphism(id_map, raw_lat, raw_lat)) == payload[
            "homomorphism_id"
        ]
        assert bool(is_homomorphism(swap, raw_lat, raw_lat)) == payload[
            "homomorphism_swap_to_proj"
        ]
        unary = None
        for op_name in sorted(ba2.operations):
            op = ba2.op(op_name)
            if op.arity == 1:
                unary = op.to_uacalc_lib()
                break
        assert unary is not None
        assert bool(is_endomorphism(unary, raw_ba2)) == payload["endomorphism_unary"]


class TestCustomUniverseAlgebras:
    def test_string_labels_roundtrip_in_memory(self):
        labels = ("alpha", "beta", "gamma")
        A = ua.Algebra(
            labels,
            {
                "rot": ua.Operation.from_func(
                    "rot",
                    labels,
                    lambda x: labels[(labels.index(x) + 1) % 3],
                    arity=1,
                )
            },
            name="Str",
        )
        assert A.eval("rot", "alpha") == "beta"
        B = ua.Algebra(labels, [A.op("rot")], name="Str")
        assert _algebra_tables(A) == _algebra_tables(B)

    def test_one_element_algebra_operation_properties(self):
        u = (7,)
        op = ua.Operation.from_table("c", u, 7)
        lib = op.to_uacalc_lib()
        assert Operations.is_idempotent(lib)
        assert Operations.is_total(lib)
        assert not Operations.is_maltsev(lib)
        assert op.arity == 0
        with pytest.raises(ValueError):
            Operations.is_totally_symmetric(lib)
