"""Live Java/Jython parity for the public ``uacalc`` API (Phases 1, 2, 4B, 5).

Java (``uacalc.jar`` via Jython) is the source of truth. Each comparison
runs the same algebra through ``import uacalc`` and through
``org.uacalc`` in a Jython subprocess.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

import uacalc as ua

pytest.importorskip("uacalc_lib")

REPO_ROOT = Path(__file__).resolve().parents[3]
ALGEBRAS = REPO_ROOT / "resources" / "algebras"
JYTHON = Path.home() / "jython" / "bin" / "jython"
JYTHON_JAR = REPO_ROOT / "jars" / "uacalc.jar"

# Algebras whose 2-generated free algebra stays small enough for F(2)^k searches.
SMALL_MALCEV = (
    "cyclic2.ua",
    "cyclic3.ua",
    "lat2.ua",
    "lat2-01.ua",
    "m3.ua",
    "n5.ua",
    "baker2.ua",
    "baker2withtop.ua",
    "ba2.ua",
    "z3.ua",
)
# Larger |A| or |F(2)|: compare the cheapest Mal'cev finders only.
LARGE_MALCEV = (
    "m4.ua",
    "lyndon.ua",
    "sym3.ua",
    "diffi.ua",
    "hajilarov.ua",
    "polin.ua",
)
EXPENSIVE_MALCEV = (
    "cyclic2.ua",
    "lat2.ua",
    "baker2.ua",
)

CHEAP_TERM_FINDERS = (
    "malcev_term",
    "majority_term",
    "minority_term",
    "pixley_term",
    "difference_term",
    "semilattice_term",
)
MEDIUM_TERM_FINDERS = (
    "weak_majority_term",
    "nu_term_3",
    "wnu_term_3",
)
LIST_FINDERS = (
    "jonsson_terms",
    "jonsson_terms_alvin",
    "gumm_terms",
    "hagemann_mitschke_terms",
    "sd_meet_terms",
    "sd_terms",
)
BOOL_FINDERS = ("congruence_modular_variety",)
EXPENSIVE_FINDERS = ("primality_terms", "mmst", "weak_3_edge")


def _jython_available() -> bool:
    return JYTHON.is_file() and JYTHON_JAR.is_file()


def _require_jython() -> None:
    if not _jython_available():
        pytest.skip("Jython or jars/uacalc.jar not available")


def _run_jython(script: str, *, timeout: int = 120) -> str:
    _require_jython()
    env = os.environ.copy()
    env["CLASSPATH"] = str(JYTHON_JAR)
    proc = subprocess.run(
        [str(JYTHON), "-c", script],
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
        pytest.fail(f"missing algebra fixture {path}")
    return ua.load(path)


def _term_str(term: ua.Term | None) -> str | None:
    if term is None:
        return None
    return str(term).replace(" ", "")


def _terms_str(terms: list[ua.Term] | None) -> list[str] | None:
    if terms is None:
        return None
    return [_term_str(t) or "" for t in terms]


def _python_malcev_record(name: str) -> dict[str, Any]:
    A = _load(name)
    rec: dict[str, Any] = {
        "card": A.cardinality(),
        "malcev_term": _term_str(ua.malcev.malcev_term(A)),
        "majority_term": _term_str(ua.malcev.majority_term(A)),
        "minority_term": _term_str(ua.malcev.minority_term(A)),
        "pixley_term": _term_str(ua.malcev.pixley_term(A)),
        "difference_term": _term_str(ua.malcev.difference_term(A)),
        "semilattice_term": _term_str(ua.malcev.semilattice_term(A)),
        "congruence_modular_variety": bool(ua.malcev.congruence_modular_variety(A)),
        "local_distributivity_level_alg": int(ua.malcev.local_distributivity_level(A)),
    }
    if name in SMALL_MALCEV:
        rec.update(
            {
                "join_term": _term_str(ua.malcev.join_term(A)),
                "weak_majority_term": _term_str(ua.malcev.weak_majority_term(A)),
                "weak_majority_term_true": _term_str(
                    ua.malcev.weak_majority_term(A, True)
                ),
                "weak_majority_term_false": _term_str(
                    ua.malcev.weak_majority_term(A, False)
                ),
                "jonsson_terms": _terms_str(ua.malcev.jonsson_terms(A)),
                "jonsson_terms_alvin": _terms_str(
                    ua.malcev.jonsson_terms(A, alvin_variant=True)
                ),
                "gumm_terms": _terms_str(ua.malcev.gumm_terms(A)),
                "hagemann_mitschke_terms": _terms_str(
                    ua.malcev.hagemann_mitschke_terms(A)
                ),
                "sd_meet_terms": _terms_str(ua.malcev.sd_meet_terms(A)),
                "sd_terms": _terms_str(ua.malcev.sd_terms(A)),
                "nu_term_3": _term_str(ua.malcev.nu_term(A, 3)),
                "wnu_term_3": _term_str(ua.malcev.wnu_term(A, 3)),
                "jonsson_level": int(ua.malcev.jonsson_level(A)),
            }
        )
    if name in EXPENSIVE_MALCEV:
        rec.update(
            {
                "primality_terms": _terms_str(ua.malcev.primality_terms(A)),
                "mmst": _term_str(ua.malcev.markovic_mckenzie_siggers_taylor_term(A)),
                "weak_3_edge": _term_str(ua.malcev.weak_3_edge_term(A)),
            }
        )
    return rec


_JAVA_MALCEV_SCRIPT = r"""
from org.uacalc.io import AlgebraIO
from org.uacalc.alg import Malcev
from org.uacalc.ui.tm import ProgressReport
import json
import os

name = os.environ["UACALC_PARITY_ALG"]
small = os.environ.get("UACALC_PARITY_SMALL") == "1"
expensive = os.environ.get("UACALC_PARITY_EXPENSIVE") == "1"
path = os.path.join("resources/algebras", name)
alg = AlgebraIO.readAlgebraFile(path)
report = ProgressReport()

def ts(t):
    if t is None:
        return None
    return str(t).replace(" ", "")

def tslist(lst):
    if lst is None:
        return None
    return [ts(t) for t in list(lst)]

def join_term_record(alg):
    # Java joinTerm NPEs when no MMST/Taylor term exists.
    try:
        return {"term": ts(Malcev.joinTerm(alg)), "npe": False}
    except Exception as e:
        msg = str(e)
        if "NullPointerException" in msg or e.__class__.__name__ == "NullPointerException":
            return {"term": None, "npe": True}
        raise

rec = {
    "card": alg.cardinality(),
    "malcev_term": ts(Malcev.malcevTerm(alg)),
}
if small or os.environ.get("UACALC_PARITY_CHEAP") == "1":
    rec["majority_term"] = ts(Malcev.majorityTerm(alg))
    rec["minority_term"] = ts(Malcev.minorityTerm(alg))
    rec["pixley_term"] = ts(Malcev.pixleyTerm(alg))
    rec["difference_term"] = ts(Malcev.differenceTerm(alg))
    rec["semilattice_term"] = ts(Malcev.semilatticeTerm(alg))
    rec["congruence_modular_variety"] = bool(Malcev.congruenceModularVariety(alg))
    rec["local_distributivity_level_alg"] = int(Malcev.localDistributivityLevel(alg))
if small:
    rec["join_term"] = join_term_record(alg)
    rec["weak_majority_term"] = ts(Malcev.weakMajorityTerm(alg))
    rec["weak_majority_term_true"] = ts(Malcev.weakMajorityTerm(alg, True))
    rec["weak_majority_term_false"] = ts(Malcev.weakMajorityTerm(alg, False))
    rec["jonsson_terms"] = tslist(Malcev.jonssonTerms(alg))
    rec["jonsson_terms_alvin"] = tslist(Malcev.jonssonTerms(alg, True))
    rec["gumm_terms"] = tslist(Malcev.gummTerms(alg, report))
    rec["hagemann_mitschke_terms"] = tslist(Malcev.hagemannMitschkeTerms(alg))
    rec["sd_meet_terms"] = tslist(Malcev.sdmeetTerms(alg))
    rec["sd_terms"] = tslist(Malcev.sdTerms(alg, report))
    rec["nu_term_3"] = ts(Malcev.nuTerm(alg, 3))
    rec["wnu_term_3"] = ts(Malcev.weakNUTerm(alg, 3))
    rec["jonsson_level"] = int(Malcev.jonssonLevel(alg))
if expensive:
    rec["primality_terms"] = tslist(Malcev.primalityTerms(alg, report))
    rec["mmst"] = ts(Malcev.markovicMcKenzieSiggersTaylorTerm(alg))
    rec["weak_3_edge"] = ts(Malcev.weak3EdgeTerm(alg, report))
print("JSON:" + json.dumps(rec))
"""

_JAVA_MALCEV_CACHE: dict[str, dict[str, Any]] = {}


def _java_malcev_record(filename: str) -> dict[str, Any]:
    cached = _JAVA_MALCEV_CACHE.get(filename)
    if cached is not None:
        return cached
    env_small = "1" if filename in SMALL_MALCEV else "0"
    env_exp = "1" if filename in EXPENSIVE_MALCEV else "0"
    _require_jython()
    env = os.environ.copy()
    env["CLASSPATH"] = str(JYTHON_JAR)
    env["UACALC_PARITY_ALG"] = filename
    env["UACALC_PARITY_SMALL"] = env_small
    env["UACALC_PARITY_EXPENSIVE"] = env_exp
    env["UACALC_PARITY_CHEAP"] = "1" if filename in LARGE_MALCEV and filename != "sym3.ua" else "0"
    proc = subprocess.run(
        [str(JYTHON), "-c", _JAVA_MALCEV_SCRIPT],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Jython failed ({proc.returncode}) for {filename}:\n{proc.stderr}\n{proc.stdout}"
        )
    lines = [line for line in proc.stdout.splitlines() if line.startswith("JSON:")]
    assert lines, f"Jython produced no JSON payload for {filename}:\n{proc.stdout}\n{proc.stderr}"
    rec = json.loads(lines[-1][len("JSON:") :])
    _JAVA_MALCEV_CACHE[filename] = rec
    return rec


class TestMalcevJavaParity:
    @pytest.mark.parametrize("filename", SMALL_MALCEV)
    def test_small_algebra_finders_match_java(self, filename):
        expected = _java_malcev_record(filename)
        got = _python_malcev_record(filename)
        assert got["card"] == expected["card"]
        keys = (
            CHEAP_TERM_FINDERS
            + MEDIUM_TERM_FINDERS
            + LIST_FINDERS
            + BOOL_FINDERS
            + (
                "jonsson_level",
                "local_distributivity_level_alg",
                "weak_majority_term_true",
                "weak_majority_term_false",
            )
        )
        for key in keys:
            assert got[key] == expected[key], (filename, key, got[key], expected[key])
        join = expected["join_term"]
        if join["npe"]:
            assert ua.malcev.join_term(_load(filename)) is None
        else:
            assert got["join_term"] == join["term"]

    @pytest.mark.parametrize("filename", LARGE_MALCEV)
    def test_large_algebra_cheap_finders_match_java(self, filename):
        expected = _java_malcev_record(filename)
        A = _load(filename)
        assert A.cardinality() == expected["card"]
        assert _term_str(ua.malcev.malcev_term(A)) == expected["malcev_term"]
        if filename == "sym3.ua":
            return
        for key, fn in (
            ("majority_term", ua.malcev.majority_term),
            ("minority_term", ua.malcev.minority_term),
            ("pixley_term", ua.malcev.pixley_term),
            ("difference_term", ua.malcev.difference_term),
            ("semilattice_term", ua.malcev.semilattice_term),
        ):
            assert _term_str(fn(A)) == expected[key], (filename, key)
        assert bool(ua.malcev.congruence_modular_variety(A)) == expected[
            "congruence_modular_variety"
        ]
        assert int(ua.malcev.local_distributivity_level(A)) == expected[
            "local_distributivity_level_alg"
        ]

    @pytest.mark.parametrize("filename", EXPENSIVE_MALCEV)
    def test_expensive_finders_match_java(self, filename):
        expected = _java_malcev_record(filename)
        got = _python_malcev_record(filename)
        for key in EXPENSIVE_FINDERS:
            assert got[key] == expected[key], (filename, key, got[key], expected[key])

    def test_gumm_terms_on_groups_match_java(self):
        for filename in ("cyclic2.ua", "cyclic3.ua"):
            expected = _java_malcev_record(filename)
            assert _terms_str(ua.malcev.gumm_terms(_load(filename))) == expected["gumm_terms"]


_JAVA_CONSTRUCTION_SCRIPT = r"""
from org.uacalc.io import AlgebraIO
from org.uacalc.alg import ProductAlgebra, PowerAlgebra, QuotientAlgebra, Subalgebra
from org.uacalc.alg.conlat import BasicPartition
import json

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

c2 = AlgebraIO.readAlgebraFile("resources/algebras/cyclic2.ua")
c3 = AlgebraIO.readAlgebraFile("resources/algebras/cyclic3.ua")
n5 = AlgebraIO.readAlgebraFile("resources/algebras/n5.ua")
from java.util import ArrayList
factors = ArrayList()
factors.add(c2)
factors.add(c3)
prod = ProductAlgebra(factors)
pow2 = PowerAlgebra(c3, 2)
quot = QuotientAlgebra(c3, BasicPartition.one(3))
sg = n5.sub().sg([0, 1])
sub = Subalgebra(n5, sg.getArray())

def prod_universe(alg):
    labels = []
    for k in range(alg.cardinality()):
        tup = alg.getElement(k)
        labels.append([int(tup[i]) for i in range(len(tup))])
    return labels

out = {
    "product_card": prod.cardinality(),
    "product_universe": prod_universe(prod),
    "product_ops": tables(prod),
    "power_card": pow2.cardinality(),
    "power_universe": prod_universe(pow2),
    "power_ops": tables(pow2),
    "quotient_card": quot.cardinality(),
    "quotient_ops": tables(quot),
    "sub_card": sub.cardinality(),
    "sub_universe": [int(x) for x in list(sub.getSubuniverseArray())],
    "sub_ops": tables(sub),
}
print("JSON:" + json.dumps(out))
"""


def _python_op_tables(alg: ua.Algebra) -> list[dict[str, Any]]:
    tables = []
    universe = alg.universe
    size = len(universe)
    index = {label: i for i, label in enumerate(universe)}
    for name, op in alg.operations.items():
        vals: list[int] = []
        if op.arity == 0:
            vals.append(index[op()])
        else:
            def rec(prefix: list[int]) -> None:
                if len(prefix) == op.arity:
                    args = tuple(universe[i] for i in prefix)
                    vals.append(index[op(*args)])
                    return
                for i in range(size):
                    rec(prefix + [i])

            rec([])
        tables.append({"name": name, "arity": op.arity, "table": vals})
    return tables


class TestConstructionJavaParity:
    def test_product_power_quotient_subalgebra_match_java(self):
        payload = json.loads(_run_jython(_JAVA_CONSTRUCTION_SCRIPT, timeout=60))
        c2 = _load("cyclic2.ua")
        c3 = _load("cyclic3.ua")
        n5 = _load("n5.ua")

        prod = ua.product(c2, c3)
        assert prod.cardinality() == payload["product_card"]
        assert [list(x) for x in prod.universe] == payload["product_universe"]
        assert _python_op_tables(prod) == payload["product_ops"]

        power = ua.power(c3, 2)
        assert power.cardinality() == payload["power_card"]
        assert [list(x) for x in power.universe] == payload["power_universe"]
        assert _python_op_tables(power) == payload["power_ops"]

        quot = ua.quotient(c3, [[0, 1, 2]])
        assert quot.cardinality() == payload["quotient_card"]
        assert _python_op_tables(quot) == payload["quotient_ops"]

        sub = ua.subalgebra(n5, [0, 1])
        assert sub.cardinality() == payload["sub_card"]
        assert list(sub.universe) == payload["sub_universe"]
        assert _python_op_tables(sub) == payload["sub_ops"]


_JAVA_TERM_SCRIPT = r"""
from org.uacalc.io import AlgebraIO
from org.uacalc.terms import Terms, Variable, NonVariableTerm
from org.uacalc.eq import Equation
from java.util import HashMap, ArrayList
import json

n5 = AlgebraIO.readAlgebraFile("resources/algebras/n5.ua")
c3 = AlgebraIO.readAlgebraFile("resources/algebras/cyclic3.ua")
parsed = Terms.stringToTerm("f(x, y)")
join = Terms.stringToTerm("join(x,y)")
plus_sym = c3.operations().get(0).symbol()
plus_children = ArrayList()
plus_children.add(Variable.x)
plus_children.add(Variable.y)
plus = NonVariableTerm(plus_sym, plus_children)
plus_yx_children = ArrayList()
plus_yx_children.add(Variable.y)
plus_yx_children.add(Variable.x)
plus_yx = NonVariableTerm(plus_sym, plus_yx_children)
join_comm = Equation(Terms.stringToTerm("join(x,y)"), Terms.stringToTerm("join(y,x)"))
plus_id = Equation(plus, plus_yx)
plus_bad = Equation(plus, Variable.x)

evals = []
for a in range(n5.cardinality()):
    for b in range(n5.cardinality()):
        env = HashMap()
        env.put(Variable.x, a)
        env.put(Variable.y, b)
        evals.append(int(join.intEval(n5, env)))

c3_evals = []
for a in range(c3.cardinality()):
    for b in range(c3.cardinality()):
        env = HashMap()
        env.put(Variable.x, a)
        env.put(Variable.y, b)
        c3_evals.append(int(plus.intEval(c3, env)))

fail = plus_bad.findFailureMap(c3)
fail_map = None
if fail is not None:
    fail_map = {str(k): int(fail.get(k)) for k in list(fail.keySet())}

out = {
    "parsed": str(parsed).replace(" ", ""),
    "n5_join_evals": evals,
    "c3_plus_evals": c3_evals,
    "n5_join_comm": join_comm.findFailure(n5) is None,
    "c3_plus_id": plus_id.findFailure(c3) is None,
    "c3_plus_bad_holds": plus_bad.findFailure(c3) is None,
    "c3_plus_bad_witness": fail_map,
}
print("JSON:" + json.dumps(out))
"""


class TestTermEqJavaParity:
    def test_parse_eval_satisfies_match_java(self):
        payload = json.loads(_run_jython(_JAVA_TERM_SCRIPT, timeout=60))
        n5 = _load("n5.ua")
        c3 = _load("cyclic3.ua")
        assert str(ua.parse_term("f(x, y)")) == payload["parsed"]

        join = ua.parse_term("join(x,y)")
        evals = []
        for a in n5.universe:
            for b in n5.universe:
                evals.append(join.eval(n5, x=a, y=b))
        assert evals == payload["n5_join_evals"]

        x, y = ua.vars("x y")
        plus = c3.term_ops()["+"](x, y)
        c3_evals = []
        for a in c3.universe:
            for b in c3.universe:
                c3_evals.append(plus.eval(c3, x=a, y=b))
        assert c3_evals == payload["c3_plus_evals"]

        assert n5.satisfies("join(x,y) = join(y,x)") is payload["n5_join_comm"]
        plus_id = ua.Eq(plus, c3.term_ops()["+"](y, x))
        assert plus_id.holds_in(c3) is payload["c3_plus_id"]
        bad = ua.Eq(plus, x)
        assert bad.holds_in(c3) is payload["c3_plus_bad_holds"]
        witness = bad.find_counterexample(c3)
        java_witness = payload["c3_plus_bad_witness"]
        if java_witness is None:
            assert witness is None
        else:
            assert witness is not None
            assert {name: int(witness[name]) for name in witness} == {
                str(k): int(v) for k, v in java_witness.items()
            }


class TestUniverseBoolInt:
    def test_bool_arguments_rejected_on_int_universe(self):
        A = ua.Algebra([0, 1], {"neg": [1, 0], "xor": lambda x, y: x ^ y})
        with pytest.raises(ValueError, match="not in the universe"):
            A.eval("xor", True, False)
        with pytest.raises(ValueError, match="not in the universe"):
            A.op("neg")(True)
        x, y = ua.vars("x y")
        term = A.term_ops()["xor"](x, y)
        with pytest.raises(ValueError, match="not in the universe"):
            term.eval(A, x=True, y=False)
        assert A.eval("xor", 1, 0) == 1
        assert term.eval(A, x=1, y=0) == 1

    def test_bool_universe_keeps_bool_labels(self):
        A = ua.Algebra([False, True], {"neg": [True, False]})
        assert A.eval("neg", False) is True
        assert A.eval("neg", True) is False
        with pytest.raises(ValueError, match="not in the universe"):
            A.eval("neg", 0)
        with pytest.raises(ValueError, match="not in the universe"):
            A.eval("neg", 1)

    def test_mixed_bool_and_int_labels_are_distinct(self):
        A = ua.Algebra([2, True], {"id": [2, True]})
        assert A.eval("id", 2) == 2
        assert A.eval("id", True) is True
        with pytest.raises(ValueError, match="not in the universe"):
            A.eval("id", 1)
        with pytest.raises(ValueError, match="not in the universe"):
            A.eval("id", False)
        with pytest.raises(ValueError, match="mix bool"):
            ua.Algebra([0, True], {"id": [0, True]})

    def test_colliding_bool_and_int_labels_rejected(self):
        with pytest.raises(ValueError, match="mix bool"):
            ua.Algebra([0, False], {"id": [0, False]})
        with pytest.raises(ValueError, match="mix bool"):
            ua.Algebra([1, True], {"id": [1, True]})

    def test_intenum_colliding_with_bool_rejected(self):
        from enum import IntEnum

        class Bit(IntEnum):
            F = 0
            T = 1

        with pytest.raises(ValueError, match="mix bool"):
            ua.Algebra([False, Bit.F], {"id": [False, Bit.F]})
        with pytest.raises(ValueError, match="mix bool"):
            ua.Algebra([True, Bit.T], {"id": [True, Bit.T]})

    def test_numpy_bool_and_int64_labels(self):
        np = pytest.importorskip("numpy")
        A = ua.Algebra([0, 1], {"neg": [1, 0]})
        with pytest.raises(ValueError, match="not in the universe"):
            A.eval("neg", np.True_)
        with pytest.raises(ValueError, match="not in the universe"):
            A.eval("neg", np.False_)
        B = ua.Algebra([False, True], {"neg": [True, False]})
        assert B.eval("neg", np.False_) is True
        assert B.eval("neg", np.True_) is False
        with pytest.raises(ValueError, match="mix bool"):
            ua.Algebra([False, np.int64(0)], {"id": [False, np.int64(0)]})
        with pytest.raises(ValueError, match="mix bool"):
            ua.Algebra([True, np.int64(1)], {"id": [True, np.int64(1)]})


class TestMalcevOverloads:
    def test_jonsson_alvin_and_weak_majority_flags(self):
        lat2 = _load("lat2.ua")
        default = ua.malcev.jonsson_terms(lat2)
        explicit = ua.malcev.jonsson_terms(lat2, alvin_variant=False)
        alvin = ua.malcev.jonsson_terms(lat2, alvin_variant=True)
        assert _terms_str(default) == _terms_str(explicit)
        assert alvin is None or all(isinstance(t, ua.Term) for t in alvin)
        wm = ua.malcev.weak_majority_term(lat2)
        assert _term_str(wm) == _term_str(ua.malcev.weak_majority_term(lat2, False))
        flagged = ua.malcev.weak_majority_term(lat2, True)
        assert flagged is None or isinstance(flagged, ua.Term)

    def test_local_distributivity_level_overloads(self):
        lat2 = _load("lat2.ua")
        whole = ua.malcev.local_distributivity_level(lat2)
        triple = ua.malcev.local_distributivity_level(0, 1, 0, lat2)
        assert isinstance(whole, int)
        assert isinstance(triple, int)
        with pytest.raises(TypeError, match="expects"):
            ua.malcev.local_distributivity_level(0, 1, lat2)

    def test_local_distributivity_level_accepts_none_label(self):
        A = ua.Algebra([None, 0, 1], {"id": [None, 0, 1]})
        level = ua.malcev.local_distributivity_level(0, None, 1, A)
        assert isinstance(level, int)

    def test_local_distributivity_level_memory_limit(self):
        n5 = _load("n5.ua")
        with ua.limits(memory_mb=0):
            with pytest.raises(ua.MemoryLimitError):
                ua.malcev.local_distributivity_level(n5)


class TestOperationSymbolCounterIsolation:
    def test_convert_to_xml_starts_at_b0_after_prior_symbols(self, tmp_path):
        import uacalc_lib

        for _ in range(7):
            uacalc_lib.alg.OperationSymbol.get_operation_symbol(2)
        # The autouse fixture resets between tests; within this test the
        # convert path must still emit a deterministic generated name only
        # after an explicit reset, matching a fresh Java process.
        uacalc_lib.alg.OperationSymbol.reset_operation_symbol_counters()
        alg_path = tmp_path / "counter.alg"
        alg_path.write_text("2\n2\n0\n1\n1\n0\n", encoding="utf-8")
        uacalc_lib.io.convert_to_xml(str(alg_path))
        xml = (tmp_path / "counter.xml").read_text(encoding="utf-8")
        assert "<opName>b_0</opName>" in xml
        assert "<opName>b_7</opName>" not in xml


FREE_PARITY_ALGEBRAS = (
    "cyclic2.ua",
    "cyclic3.ua",
    "lat2.ua",
    "n5.ua",
    "m3.ua",
    "ba2.ua",
    "polin.ua",
)

_JAVA_FREE_SCRIPT = r"""
from org.uacalc.io import AlgebraIO
from org.uacalc.alg import FreeAlgebra
from org.uacalc.ui.tm import ProgressReport
import json
import os

name = os.environ["UACALC_PARITY_ALG"]
path = os.path.join("resources/algebras", name)
alg = AlgebraIO.readAlgebraFile(path)

def coords(elt):
    return [int(elt.get(i)) for i in range(elt.universeSize())]

def gens_of(F):
    out = []
    for g in list(F.generators()):
        out.append(coords(g))
    return out

def terms_of(F):
    return [str(t).replace(" ", "") for t in list(F.getTerms())]

def ids_of(F):
    return [str(t).replace(" ", "") for t in list(F.getIdempotentTerms())]

def univ_of(F):
    out = []
    for i in range(F.cardinality()):
        out.append(coords(F.getElement(i)))
    return out

def term_of_each(F):
    out = []
    for i in range(F.cardinality()):
        elt = F.getElement(i)
        out.append(str(F.getTerm(elt)).replace(" ", ""))
    return out

def record(F):
    return {
        "card": int(F.cardinality()),
        "generators": gens_of(F),
        "universe": univ_of(F),
        "terms": terms_of(F),
        "term_of": term_of_each(F),
        "id_terms": ids_of(F),
        "variables": [str(v).replace(" ", "") for v in list(F.getVariables())],
    }

default = FreeAlgebra(alg, 2)
deferred = FreeAlgebra(alg, 2, False)
decomposed = FreeAlgebra(alg, 2, True, True, True, None, ProgressReport())
out = {
    "default": record(default),
    "deferred_card_before": int(deferred.cardinality()),
    "deferred_generators": gens_of(deferred),
    "decompose": record(decomposed),
}
print("JSON:" + json.dumps(out))
"""

_JAVA_FREE_CACHE: dict[str, dict[str, Any]] = {}


def _java_free_record(filename: str) -> dict[str, Any]:
    cached = _JAVA_FREE_CACHE.get(filename)
    if cached is not None:
        return cached
    _require_jython()
    env = os.environ.copy()
    env["CLASSPATH"] = str(JYTHON_JAR)
    env["UACALC_PARITY_ALG"] = filename
    proc = subprocess.run(
        [str(JYTHON), "-c", _JAVA_FREE_SCRIPT],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Jython failed ({proc.returncode}) for {filename}:\n{proc.stderr}\n{proc.stdout}"
        )
    lines = [line for line in proc.stdout.splitlines() if line.startswith("JSON:")]
    assert lines, f"Jython produced no JSON payload for {filename}:\n{proc.stdout}\n{proc.stderr}"
    rec = json.loads(lines[-1][len("JSON:") :])
    _JAVA_FREE_CACHE[filename] = rec
    return rec


def _python_free_record(F: ua.FreeAlgebra) -> dict[str, Any]:
    universe = [list(element) for element in F.universe]
    terms = [str(term).replace(" ", "") for term in F.terms()]
    return {
        "card": F.cardinality(),
        "generators": [list(gen) for gen in F.generators],
        "universe": universe,
        "terms": terms,
        "term_of": [str(F.term_of(element)).replace(" ", "") for element in F.universe],
        "id_terms": [str(term).replace(" ", "") for term in F.id_terms()],
        "variables": [str(var).replace(" ", "") for var in F.variables()],
    }


class TestFreeAlgebraJavaParity:
    @pytest.mark.parametrize("filename", FREE_PARITY_ALGEBRAS)
    def test_default_free_algebra_matches_java(self, filename):
        expected = _java_free_record(filename)["default"]
        got = _python_free_record(ua.free_algebra(_load(filename), 2))
        assert got == expected, (filename, got, expected)

    @pytest.mark.parametrize("filename", FREE_PARITY_ALGEBRAS)
    def test_deferred_universe_matches_java(self, filename):
        expected = _java_free_record(filename)
        A = _load(filename)
        deferred = ua.free_algebra(A, 2, make_universe=False)
        assert [list(gen) for gen in deferred.generators] == expected["deferred_generators"]
        assert [str(var).replace(" ", "") for var in deferred.variables()] == expected[
            "default"
        ]["variables"]
        # Java reports cardinality -1 before makeUniverse; Python materializes
        # on first universe access and then matches the default constructor.
        assert deferred.cardinality() == expected["default"]["card"]
        assert _python_free_record(deferred) == expected["default"]

    @pytest.mark.parametrize("filename", FREE_PARITY_ALGEBRAS)
    def test_decompose_matches_java(self, filename):
        expected = _java_free_record(filename)["decompose"]
        got = _python_free_record(ua.free_algebra(_load(filename), 2, decompose=True))
        assert got == expected, (filename, got, expected)


_JAVA_RELATIONS_SCRIPT = r"""
from org.uacalc.io import AlgebraIO
from org.uacalc.alg import FreeAlgebra
from org.uacalc.ui.tm import ProgressReport
from org.uacalc.terms import Terms, Variable, NonVariableTerm
from org.uacalc.eq import Equation
from java.util import ArrayList
import json

def coords(elt):
    return [int(elt.get(i)) for i in range(elt.universeSize())]

def record(F):
    gens = [coords(g) for g in list(F.generators())]
    univ = [coords(F.getElement(i)) for i in range(F.cardinality())]
    terms = [str(t).replace(" ", "") for t in list(F.getTerms())]
    return {
        "card": int(F.cardinality()),
        "generators": gens,
        "universe": univ,
        "terms": terms,
    }

n5 = AlgebraIO.readAlgebraFile("resources/algebras/n5.ua")
n5_rels = ArrayList()
n5_rels.add(Equation(Terms.stringToTerm("join(x,y)"), Terms.stringToTerm("join(y,x)")))
n5_F = FreeAlgebra(n5, 2, n5_rels, ProgressReport())

c2 = AlgebraIO.readAlgebraFile("resources/algebras/cyclic2.ua")
plus_sym = c2.operations().get(0).symbol()

def plus(a, b):
    children = ArrayList()
    children.add(a)
    children.add(b)
    return NonVariableTerm(plus_sym, children)

c2_rels = ArrayList()
c2_rels.add(Equation(plus(Variable.x, Variable.x), plus(Variable.y, Variable.y)))
c2_F = FreeAlgebra(c2, 2, c2_rels, ProgressReport())

print("JSON:" + json.dumps({"n5": record(n5_F), "cyclic2": record(c2_F)}))
"""


class TestFreeAlgebraRelationsJavaParity:
    def test_presented_algebras_match_java(self):
        payload = json.loads(_run_jython(_JAVA_RELATIONS_SCRIPT, timeout=60))
        n5 = ua.free_algebra(
            _load("n5.ua"), 2, relations=["join(x,y) = join(y,x)"]
        )
        got_n5 = {
            "card": n5.cardinality(),
            "generators": [list(gen) for gen in n5.generators],
            "universe": [list(element) for element in n5.universe],
            "terms": [str(term).replace(" ", "") for term in n5.terms()],
        }
        assert got_n5 == payload["n5"]

        c2 = _load("cyclic2.ua")
        plus = c2.term_ops()["+"]
        x, y = ua.vars("x y")
        presented = ua.free_algebra(
            c2, 2, relations=[ua.Eq(plus(x, x), plus(y, y))]
        )
        got_c2 = {
            "card": presented.cardinality(),
            "generators": [list(gen) for gen in presented.generators],
            "universe": [list(element) for element in presented.universe],
            "terms": [str(term).replace(" ", "") for term in presented.terms()],
        }
        assert got_c2 == payload["cyclic2"]


_JAVA_FIND_EQUATION_SCRIPT = r"""
from org.uacalc.io import AlgebraIO
from org.uacalc.alg.FreeAlgebra import findEquationOfAnotB
from org.uacalc.ui.tm import ProgressReport
import json
import os


class QuietReport(ProgressReport):
    def setTimeLeft(self, time):
        pass
    def setTimeNext(self, time):
        pass

cases = [
    ("cyclic2.ua", "cyclic3.ua", [0, 1, 2]),
    ("cyclic3.ua", "cyclic2.ua", [0, 1]),
    ("cyclic2.ua", "cyclic2.ua", [0, 1]),
    ("lat2.ua", "n5.ua", [0, 1, 2, 3, 4]),
    ("n5.ua", "lat2.ua", [0, 1]),
    ("m3.ua", "lat2.ua", [0, 1]),
    ("lat2.ua", "m3.ua", [0, 1, 2, 3, 4]),
]
out = []
for a_name, b_name, gens in cases:
    A = AlgebraIO.readAlgebraFile(os.path.join("resources/algebras", a_name))
    B = AlgebraIO.readAlgebraFile(os.path.join("resources/algebras", b_name))
    eq = findEquationOfAnotB(A, B, gens, QuietReport())
    rec = {
        "a": a_name,
        "b": b_name,
        "gens": gens,
        "found": eq is not None,
        "equation": None if eq is None else str(eq).replace(" ", ""),
        "holds_in_a": None if eq is None else (eq.findFailure(A) is None),
        "holds_in_b": None if eq is None else (eq.findFailure(B) is None),
    }
    out.append(rec)
print("JSON:" + json.dumps(out))
"""


class TestFindEquationJavaParity:
    def test_witnesses_agree_with_java(self):
        payload = json.loads(_run_jython(_JAVA_FIND_EQUATION_SCRIPT, timeout=90))
        for rec in payload:
            A = _load(rec["a"])
            B = _load(rec["b"])
            eq = ua.find_equation_of_a_not_b(A, B, rec["gens"])
            found = eq is not None
            assert found is rec["found"], (rec, None if eq is None else str(eq))
            if eq is None:
                continue
            assert A.satisfies(eq) is True
            assert B.satisfies(eq) is False
            assert rec["holds_in_a"] is True
            assert rec["holds_in_b"] is False
            assert str(eq).replace(" ", "") == rec["equation"]

