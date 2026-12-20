"""Phase 5 tests: Term, Eq, ua.vars, ua.op, A.term_ops(), and ua.malcev.*."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

import uacalc as ua
import uacalc_lib
from uacalc.errors import MemoryLimitError

pytest.importorskip("uacalc_lib")

REPO_ROOT = Path(__file__).resolve().parents[3]
ALGEBRAS = REPO_ROOT / "resources" / "algebras"
JYTHON = Path.home() / "jython" / "bin" / "jython"
JYTHON_JAR = REPO_ROOT / "jars" / "uacalc.jar"


def _load(name: str) -> ua.Algebra:
    path = ALGEBRAS / name
    if not path.is_file():
        pytest.skip(f"missing {path}")
    return ua.load(path)


def _term_str(term: ua.Term | None) -> str | None:
    if term is None:
        return None
    return str(term).replace(" ", "")


def _terms_str(terms: list[ua.Term] | None) -> list[str] | None:
    if terms is None:
        return None
    return [_term_str(t) or "" for t in terms]


def _jython_available() -> bool:
    return JYTHON.is_file() and JYTHON_JAR.is_file()


def _run_jython(script: str) -> str:
    if not _jython_available():
        pytest.skip("Jython or jars/uacalc.jar not available")
    env = os.environ.copy()
    env["CLASSPATH"] = str(JYTHON_JAR)
    proc = subprocess.run(
        [str(JYTHON), "-c", script],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Jython failed ({proc.returncode}):\n{proc.stderr}\n{proc.stdout}"
        )
    lines = [
        line
        for line in proc.stdout.splitlines()
        if line.startswith("JSON:")
    ]
    assert lines, f"Jython produced no JSON payload:\n{proc.stdout}\n{proc.stderr}"
    return lines[-1][len("JSON:") :]


class TestVarsAndOps:
    def test_vars_space_separated(self):
        x, y, z = ua.vars("x y z")
        assert (str(x), str(y), str(z)) == ("x", "y", "z")
        assert x.is_variable and x.name == "x"

    def test_vars_separate_arguments(self):
        x, y = ua.vars("x", "y")
        assert str(x) == "x" and str(y) == "y"

    def test_vars_single_name(self):
        x = ua.vars("x")
        assert isinstance(x, ua.Term)
        assert str(x) == "x"

    def test_vars_comma_separated(self):
        x, y, z = ua.vars("x, y, z")
        assert [str(v) for v in (x, y, z)] == ["x", "y", "z"]

    def test_op_builds_prefix_term(self):
        x, y = ua.vars("x y")
        f = ua.op("f", 2)
        t = f(x, y)
        assert str(t) == "f(x,y)"
        assert t.depth() == 1
        assert t.length() == 3
        assert not t.is_variable
        assert [str(v) for v in t.variables()] == ["x", "y"]

    def test_op_accepts_string_arguments(self):
        t = ua.op("join", 2)("x", "meet(y, z)")
        assert str(t) == "join(x,meet(y,z))"

    def test_op_wrong_arity(self):
        with pytest.raises(TypeError, match="expects 2"):
            ua.op("f", 2)(ua.vars("x"))

    def test_nullary_op(self):
        t = ua.op("e", 0)()
        assert str(t) == "e()"
        assert t.variables() == ()

    def test_no_predefined_dot(self):
        assert not hasattr(ua, "dot")


class TestTermParsingAndStructure:
    def test_parse_accepts_spaces_prints_uacalc_prefix(self):
        t = ua.Term("f(x, y)")
        assert str(t) == "f(x,y)"
        assert ua.parse_term("join(meet(x,y),z)").to_string() == "join(meet(x,y),z)"

    def test_parse_matches_lib_and_rejects_plus_symbol(self):
        import uacalc_lib

        lib_term = uacalc_lib.terms.string_to_term("f(g(x),y)")
        assert str(ua.parse_term("f(g(x),y)")) == str(lib_term)
        with pytest.raises(ValueError, match="function symbol|cannot be made"):
            ua.parse_term("+(x,y)")

    def test_plus_built_symbolically(self):
        x, y = ua.vars("x y")
        t = ua.op("+", 2)(x, y)
        assert str(t) == "+(x,y)"

    def test_equality_and_hash(self):
        a = ua.Term("f(x,y)")
        b = ua.parse_term("f(x, y)")
        c = ua.Term("f(y,x)")
        assert a == b
        assert hash(a) == hash(b)
        assert a != c
        assert {a, b, c} == {a, c}

    def test_variable_rejects_invalid_names(self):
        with pytest.raises(ValueError, match="valid UACalc variable"):
            ua.Term.variable("f(x)")
        with pytest.raises(ValueError, match="valid UACalc variable"):
            ua.vars("f(x)")

    def test_repr(self):
        assert repr(ua.Term("f(x,y)")) == "Term('f(x,y)')"

    def test_substitute(self):
        x, y, z = ua.vars("x y z")
        t = ua.op("f", 2)(x, y)
        assert str(t.substitute(x=z)) == "f(z,y)"
        assert str(t.substitute({x: y})) == "f(y,y)"

    def test_ops_signature_check(self):
        A = _load("n5.ua")
        ops = A.term_ops()
        t = ua.Term("join(x,y)", ops=ops)
        assert str(t) == "join(x,y)"
        with pytest.raises(ValueError, match="not in the given signature"):
            ua.Term("f(x,y)", ops=ops)


class TestTermEvaluation:
    def test_eval_and_interpret_on_n5(self):
        A = _load("n5.ua")
        ops = A.term_ops()
        x, y = ua.vars("x y")
        t = ops["join"](x, y)
        for a in A.universe:
            for b in A.universe:
                assert t.eval(A, x=a, y=b) == A.eval("join", a, b)
        join_op = t.interpret(A, [x, y])
        assert join_op.arity == 2
        assert join_op(0, 1) == A.eval("join", 0, 1)

    def test_eval_on_labeled_universe(self):
        labels = ("red", "green", "blue")

        def add(p, q):
            i = labels.index(p)
            j = labels.index(q)
            return labels[(i + j) % 3]

        A = ua.Algebra(labels, {"add": add}, name="C3labels")
        x, y = ua.vars("x y")
        t = A.term_ops()["add"](x, y)
        assert t.eval(A, {"x": "red", "y": "green"}) == "green"
        assert t.eval(A, x="green", y="green") == "blue"
        interpreted = t.interpret(A)
        assert interpreted("blue", "green") == "red"
        with pytest.raises(ValueError, match="not in the universe"):
            t.eval(A, x="red", y=0)

    def test_malcev_term_eval_identities_c3(self):
        A = _load("cyclic3.ua")
        m = ua.malcev.malcev_term(A)
        assert m is not None
        x, y, z = ua.vars("x y z")
        # m(x,y,y) = x and m(x,x,y) = y
        for a in A.universe:
            for b in A.universe:
                assert m.eval(A, x=a, y=b, z=b) == a
                assert m.eval(A, x=a, y=a, z=b) == b
        interpreted = m.interpret(A, [x, y, z], use_all=True)
        assert interpreted.arity == 3
        assert interpreted(1, 2, 2) == 1

    def test_noncommutative_operation(self):
        A = _load("lyndon.ua")
        ops = A.term_ops()
        x, y = ua.vars("x y")
        t = ops["b"](x, y)
        saw_noncomm = False
        for a in A.universe:
            for b in A.universe:
                left = t.eval(A, x=a, y=b)
                right = t.eval(A, x=b, y=a)
                assert left == A.eval("b", a, b)
                if left != right:
                    saw_noncomm = True
        assert saw_noncomm

    def test_nullary_constant_term(self):
        A = ua.Algebra([0, 1], {"e": 1, "neg": [1, 0]}, name="with-const")
        e = A.term_ops()["e"]
        t = e()
        assert str(t) == "e()"
        assert t.eval(A) == 1
        interpreted = t.interpret(A)
        assert interpreted.arity == 0
        assert interpreted() == 1

    def test_interpret_unused_variables(self):
        A = _load("n5.ua")
        ops = A.term_ops()
        x, y, z = ua.vars("x y z")
        t = ops["join"](y, z)
        interpreted = t.interpret(A, [x, y, z], use_all=True)
        assert interpreted.arity == 3
        for a in A.universe:
            for b in A.universe:
                expected = A.eval("join", a, b)
                for unused in A.universe:
                    assert interpreted(unused, a, b) == expected

    def test_eval_on_non_default_integer_labels(self):
        labels = (10, 20, 30)

        def add(p, q):
            i = labels.index(p)
            j = labels.index(q)
            return labels[(i + j) % 3]

        A = ua.Algebra(labels, {"add": add}, name="C3-shifted")
        x, y = ua.vars("x y")
        t = A.term_ops()["add"](x, y)
        assert t.eval(A, x=10, y=20) == 20
        assert t.eval(A, x=20, y=20) == 30
        interpreted = t.interpret(A)
        assert interpreted(30, 20) == 10
        eq = ua.Eq(t, A.term_ops()["add"](y, x))
        assert eq.holds_in(A)
        witness_eq = ua.Eq(A.term_ops()["add"](x, y), x)
        witness = witness_eq.find_counterexample(A)
        if witness is not None:
            assert witness["x"] in labels and witness["y"] in labels


class TestEquations:
    def test_parse_and_alias(self):
        eq = ua.Eq.parse("join(x, y) = join(y, x)")
        assert ua.Equation is ua.Eq
        assert str(eq) == "join(x,y) = join(y,x)"
        assert str(eq.lhs) == "join(x,y)"
        assert str(eq.rhs) == "join(y,x)"
        assert ua.parse_eq("f(x,y)=f(y,x)").to_string() == "f(x,y) = f(y,x)"

    def test_holds_and_satisfies_n5(self):
        A = _load("n5.ua")
        eq = ua.Eq.parse("join(x,y) = join(y,x)")
        assert eq.holds_in(A)
        assert eq.check(A)
        assert A.satisfies(eq)
        assert A.satisfies("meet(x,y) = meet(y,x)")
        assert eq.find_counterexample(A) is None

    def test_counterexample_returns_labels(self):
        labels = ("u", "v")
        A = ua.Algebra(
            labels,
            {"p": lambda a, b: a},
            name="proj",
        )
        eq = ua.Eq.parse("p(x,y) = p(y,x)")
        witness = eq.find_counterexample(A)
        assert witness is not None
        assert set(witness) == {"x", "y"}
        assert witness["x"] in labels and witness["y"] in labels
        assert witness["x"] != witness["y"]
        assert not eq.holds_in(A)
        # The reported assignment really falsifies the equation.
        p = A.term_ops()["p"]
        x, y = ua.vars("x y")
        left = p(x, y).eval(A, witness)
        right = p(y, x).eval(A, witness)
        assert left != right

    def test_equation_from_symbolic_plus(self):
        A = _load("cyclic3.ua")
        plus = A.term_ops()["+"]
        x, y = ua.vars("x y")
        eq = ua.Eq(plus(x, y), plus(y, x))
        assert eq.holds_in(A)

    def test_bad_equation_string(self):
        with pytest.raises(ValueError, match="missing '='"):
            ua.Eq.parse("join(x,y)")
        with pytest.raises(ValueError, match="more than one"):
            ua.Eq.parse("x = y = z")

    def test_equation_equality_includes_variable_list(self):
        e1 = ua.Eq("x", "y")
        e2 = ua.Eq("x", "y", variables=["x", "y", "z"])
        assert e1 != e2
        assert [str(v) for v in e1.variables()] == ["x", "y"]
        assert [str(v) for v in e2.variables()] == ["x", "y", "z"]


class TestAlgebraTermOps:
    def test_term_ops_and_module_helper(self):
        A = _load("n5.ua")
        ops = A.term_ops()
        assert set(ops) == {"join", "meet"}
        assert ops["join"].arity == 2
        x, y = ua.vars("x y")
        assert str(ops["meet"](x, y)) == "meet(x,y)"
        assert str(ua.term_ops(A)["join"](x, y)) == "join(x,y)"


class TestMalcevTerms:
    def test_returns_wrapped_terms_not_lib_objects(self):
        A = _load("cyclic3.ua")
        term = ua.malcev.malcev_term(A)
        assert isinstance(term, ua.Term)
        assert not type(term).__module__.startswith("uacalc_lib")

    def test_none_when_missing(self):
        assert ua.malcev.malcev_term(_load("n5.ua")) is None
        assert ua.malcev.malcev_term(_load("m3.ua")) is None
        assert ua.malcev.majority_term(_load("cyclic3.ua")) is None

    @pytest.mark.parametrize(
        "filename,fn_name,expected",
        [
            ("cyclic2.ua", "malcev_term", "+(x,+(y,z))"),
            ("cyclic3.ua", "malcev_term", "+(+(x,y),+(y,z))"),
            ("n5.ua", "majority_term", "join(meet(x,y),join(meet(x,z),meet(y,z)))"),
            ("m3.ua", "majority_term", "join(meet(x,y),join(meet(x,z),meet(y,z)))"),
            ("lat2.ua", "majority_term", "join(meet(x,y),join(meet(x,z),meet(y,z)))"),
            ("cyclic2.ua", "minority_term", "+(x,+(y,z))"),
            ("lat2.ua", "join_term", "join(join(x,y),join(y,x))"),
            ("sym3.ua", "malcev_term", "p(p(x,p(y,y)),p(p(y,y),p(y,z)))"),
        ],
    )
    def test_known_term_strings(self, filename, fn_name, expected):
        A = _load(filename)
        result = getattr(ua.malcev, fn_name)(A)
        assert _term_str(result) == expected

    def test_list_finders_lat2(self):
        A = _load("lat2.ua")
        jonsson = ua.malcev.jonsson_terms(A)
        assert _terms_str(jonsson) == [
            "x",
            "join(meet(x,y),join(meet(x,z),meet(y,z)))",
            "z",
        ]
        assert all(isinstance(t, ua.Term) for t in jonsson)
        assert ua.malcev.sd_terms(A) is not None
        assert _terms_str(ua.malcev.gumm_terms(A)) == [
            "x",
            "join(meet(x,y),join(meet(x,z),meet(y,z)))",
            "z",
        ]
        assert ua.malcev.sd_meet_terms(A) == ua.malcev.sdmeet_terms(A)

    @pytest.mark.parametrize(
        "filename,expected",
        [
            ("cyclic2.ua", ["x", "+(x,+(y,z))"]),
            ("cyclic3.ua", ["x", "+(+(x,y),+(y,z))"]),
            ("lat2.ua", ["x", "join(meet(x,y),join(meet(x,z),meet(y,z)))", "z"]),
            ("n5.ua", ["x", "join(meet(x,y),join(meet(x,z),meet(y,z)))", "z"]),
            ("baker2.ua", ["x", "bak(x,y,z)", "bak(x,z,z)", "bak(z,x,y)", "z"]),
        ],
    )
    def test_gumm_terms_match_java(self, filename, expected):
        A = _load(filename)
        assert _terms_str(ua.malcev.gumm_terms(A)) == expected

    def test_gumm_terms_on_labeled_c3(self):
        labels = ("a", "b", "c")

        def add(p, q):
            i = labels.index(p)
            j = labels.index(q)
            return labels[(i + j) % 3]

        A = ua.Algebra(labels, {"add": add}, name="C3abc")
        assert _terms_str(ua.malcev.gumm_terms(A)) == ["x", "add(add(x,y),add(y,z))"]

    def test_nu_and_wnu(self):
        n5 = _load("n5.ua")
        nu = ua.malcev.nu_term(n5, 3)
        assert _term_str(nu) == "join(meet(x,y),join(meet(x,z),meet(y,z)))"
        assert ua.malcev.wnu_term(_load("cyclic3.ua"), 3) is None
        assert ua.malcev.weak_nu_term(_load("cyclic3.ua"), 3) is None

    def test_more_finders_on_sample_algebras(self):
        c3 = _load("cyclic3.ua")
        n5 = _load("n5.ua")
        lat2 = _load("lat2.ua")
        baker2 = _load("baker2.ua")
        lyndon = _load("lyndon.ua")
        assert ua.malcev.difference_term(c3) is not None
        assert ua.malcev.hagemann_mitschke_terms(c3) is not None
        assert ua.malcev.pixley_term(_load("cyclic2.ua")) is None
        assert ua.malcev.semilattice_term(lat2) is not None
        assert ua.malcev.weak_majority_term(n5) is not None
        assert ua.malcev.malcev_term(baker2) is None
        assert ua.malcev.malcev_term(lyndon) is None
        # baker2 is a 2-element algebra; just ensure the finder returns Term|None
        pix = ua.malcev.pixley_term(baker2)
        assert pix is None or isinstance(pix, ua.Term)

    def test_sd_path_and_day_quadruple(self):
        path = ua.malcev.sd_path(
            [[0, 0, 0], [1, 1, 1], [0, 0, 1]],
            [0, 0, 0],
            [1, 1, 1],
        )
        assert path == [(0, 0, 0), (0, 0, 1), (1, 1, 1)]
        ia = uacalc_lib.util.IntArray.from_array
        path_ia = ua.malcev.sd_path(
            [ia([0, 0, 0]), ia([1, 1, 1]), ia([0, 0, 1])],
            ia([0, 0, 0]),
            ia([1, 1, 1]),
        )
        assert path_ia == path
        lat2 = _load("lat2.ua")
        assert ua.malcev.day_quadruple(0, 1, 0, 1, lat2) is False
        lyndon = _load("lyndon.ua")
        assert ua.malcev.day_quadruple(0, 1, 2, 3, lyndon) is True
        found = ua.malcev.find_day_quadruple_in_square(lyndon)
        assert found is not None
        assert len(found) == 4
        assert all(v in lyndon.universe for v in found)
        labels = tuple(f"e{i}" for i in lyndon.universe)
        table = [
            [labels[lyndon.eval("b", a, c)] for c in lyndon.universe]
            for a in lyndon.universe
        ]
        labeled = ua.Algebra(labels, {"b": table}, name="lyndon-labels")
        assert ua.malcev.day_quadruple("e0", "e1", "e2", "e3", labeled) is True
        labeled_found = ua.malcev.find_day_quadruple_in_square(labeled)
        assert labeled_found is not None
        assert all(v in labeled.universe for v in labeled_found)

    def test_labeled_universe_malcev_and_day(self):
        labels = ("a", "b", "c")

        def add(p, q):
            i = labels.index(p)
            j = labels.index(q)
            return labels[(i + j) % 3]

        A = ua.Algebra(labels, {"add": add}, name="C3abc")
        term = ua.malcev.malcev_term(A)
        assert term is not None
        assert str(term).startswith("add(")
        for a in labels:
            for b in labels:
                assert term.eval(A, x=a, y=b, z=b) == a
        level = ua.malcev.local_distributivity_level("a", "b", "a", A)
        assert isinstance(level, int)

    def test_malcev_limit_error_translated(self):
        import uacalc_lib

        A = _load("lat2.ua")
        uacalc_lib.reset_all_limits()
        uacalc_lib.set_memory_limit(500)
        try:
            with pytest.raises(MemoryLimitError):
                ua.malcev.jonsson_terms(A)
        finally:
            uacalc_lib.reset_all_limits()

    def test_public_malcev_surface(self):
        for name in (
            "malcev_term",
            "majority_term",
            "minority_term",
            "pixley_term",
            "nu_term",
            "wnu_term",
            "jonsson_terms",
            "gumm_terms",
            "hagemann_mitschke_terms",
            "sd_terms",
            "sd_meet_terms",
            "sd_path",
            "day_quadruple",
            "primality_terms",
            "difference_term",
        ):
            assert hasattr(ua.malcev, name)


class TestJythonParity:
    def test_terms_equations_and_malcev_match_jython(self):
        payload = json.loads(
            _run_jython(
                r"""
from org.uacalc.io import AlgebraIO
from org.uacalc.alg import Malcev
from org.uacalc.terms import Terms
from org.uacalc.eq import Equation
from org.uacalc.ui.tm import ProgressReport

def ts(t):
    if t is None:
        return None
    return str(t).replace(" ", "")

def tslist(lst):
    if lst is None:
        return None
    return [ts(t) for t in list(lst)]

c2 = AlgebraIO.readAlgebraFile("resources/algebras/cyclic2.ua")
c3 = AlgebraIO.readAlgebraFile("resources/algebras/cyclic3.ua")
n5 = AlgebraIO.readAlgebraFile("resources/algebras/n5.ua")
m3 = AlgebraIO.readAlgebraFile("resources/algebras/m3.ua")
lat2 = AlgebraIO.readAlgebraFile("resources/algebras/lat2.ua")
sym3 = AlgebraIO.readAlgebraFile("resources/algebras/sym3.ua")
baker2 = AlgebraIO.readAlgebraFile("resources/algebras/baker2.ua")
lyndon = AlgebraIO.readAlgebraFile("resources/algebras/lyndon.ua")

join_comm = Equation(Terms.stringToTerm("join(x,y)"), Terms.stringToTerm("join(y,x)"))
meet_comm = Equation(Terms.stringToTerm("meet(x,y)"), Terms.stringToTerm("meet(y,x)"))
parsed = Terms.stringToTerm("f(x, y)")

out = {
    "parsed": ts(parsed),
    "malcev_c2": ts(Malcev.malcevTerm(c2)),
    "malcev_c3": ts(Malcev.malcevTerm(c3)),
    "malcev_n5": ts(Malcev.malcevTerm(n5)),
    "malcev_m3": ts(Malcev.malcevTerm(m3)),
    "malcev_sym3": ts(Malcev.malcevTerm(sym3)),
    "malcev_baker2": ts(Malcev.malcevTerm(baker2)),
    "malcev_lyndon": ts(Malcev.malcevTerm(lyndon)),
    "majority_n5": ts(Malcev.majorityTerm(n5)),
    "majority_m3": ts(Malcev.majorityTerm(m3)),
    "majority_lat2": ts(Malcev.majorityTerm(lat2)),
    "minority_c2": ts(Malcev.minorityTerm(c2)),
    "pixley_c2": ts(Malcev.pixleyTerm(c2)),
    "jonsson_lat2": tslist(Malcev.jonssonTerms(lat2)),
    "gumm_c2": tslist(Malcev.gummTerms(c2, ProgressReport())),
    "gumm_c3": tslist(Malcev.gummTerms(c3, ProgressReport())),
    "gumm_lat2": tslist(Malcev.gummTerms(lat2, ProgressReport())),
    "gumm_n5": tslist(Malcev.gummTerms(n5, ProgressReport())),
    "gumm_baker2": tslist(Malcev.gummTerms(baker2, ProgressReport())),
    "sd_lat2": tslist(Malcev.sdTerms(lat2, None)),
    "sdmeet_lat2": tslist(Malcev.sdmeetTerms(lat2)),
    "hm_c3": tslist(Malcev.hagemannMitschkeTerms(c3)),
    "nu_n5_3": ts(Malcev.nuTerm(n5, 3)),
    "wnu_c3_3": ts(Malcev.weakNUTerm(c3, 3)),
    "difference_c3": ts(Malcev.differenceTerm(c3)),
    "join_lat2": ts(Malcev.joinTerm(lat2)),
    "n5_join_comm_holds": join_comm.findFailure(n5) is None,
    "n5_meet_comm_holds": meet_comm.findFailure(n5) is None,
}
print("JSON:" + __import__("json").dumps(out))
"""
            )
        )

        c2 = _load("cyclic2.ua")
        c3 = _load("cyclic3.ua")
        n5 = _load("n5.ua")
        m3 = _load("m3.ua")
        lat2 = _load("lat2.ua")
        sym3 = _load("sym3.ua")
        baker2 = _load("baker2.ua")
        lyndon = _load("lyndon.ua")

        assert str(ua.parse_term("f(x, y)")) == payload["parsed"]
        assert _term_str(ua.malcev.malcev_term(c2)) == payload["malcev_c2"]
        assert _term_str(ua.malcev.malcev_term(c3)) == payload["malcev_c3"]
        assert _term_str(ua.malcev.malcev_term(n5)) == payload["malcev_n5"]
        assert _term_str(ua.malcev.malcev_term(m3)) == payload["malcev_m3"]
        assert _term_str(ua.malcev.malcev_term(sym3)) == payload["malcev_sym3"]
        assert _term_str(ua.malcev.malcev_term(baker2)) == payload["malcev_baker2"]
        assert _term_str(ua.malcev.malcev_term(lyndon)) == payload["malcev_lyndon"]
        assert _term_str(ua.malcev.majority_term(n5)) == payload["majority_n5"]
        assert _term_str(ua.malcev.majority_term(m3)) == payload["majority_m3"]
        assert _term_str(ua.malcev.majority_term(lat2)) == payload["majority_lat2"]
        assert _term_str(ua.malcev.minority_term(c2)) == payload["minority_c2"]
        assert _term_str(ua.malcev.pixley_term(c2)) == payload["pixley_c2"]
        assert _terms_str(ua.malcev.jonsson_terms(lat2)) == payload["jonsson_lat2"]
        assert _terms_str(ua.malcev.gumm_terms(c2)) == payload["gumm_c2"]
        assert _terms_str(ua.malcev.gumm_terms(c3)) == payload["gumm_c3"]
        assert _terms_str(ua.malcev.gumm_terms(lat2)) == payload["gumm_lat2"]
        assert _terms_str(ua.malcev.gumm_terms(n5)) == payload["gumm_n5"]
        assert _terms_str(ua.malcev.gumm_terms(baker2)) == payload["gumm_baker2"]
        assert _terms_str(ua.malcev.sd_terms(lat2)) == payload["sd_lat2"]
        assert _terms_str(ua.malcev.sd_meet_terms(lat2)) == payload["sdmeet_lat2"]
        assert _terms_str(ua.malcev.hagemann_mitschke_terms(c3)) == payload["hm_c3"]
        assert _term_str(ua.malcev.nu_term(n5, 3)) == payload["nu_n5_3"]
        assert _term_str(ua.malcev.wnu_term(c3, 3)) == payload["wnu_c3_3"]
        assert _term_str(ua.malcev.difference_term(c3)) == payload["difference_c3"]
        assert _term_str(ua.malcev.join_term(lat2)) == payload["join_lat2"]
        assert n5.satisfies("join(x,y) = join(y,x)") is payload["n5_join_comm_holds"]
        assert n5.satisfies("meet(x,y) = meet(y,x)") is payload["n5_meet_comm_holds"]


class TestPublicSurface:
    def test_phase5_exports(self):
        for name in (
            "Term",
            "Eq",
            "Equation",
            "vars",
            "op",
            "parse_term",
            "parse_eq",
            "term_ops",
            "malcev",
        ):
            assert name in ua.__all__
            assert hasattr(ua, name)
