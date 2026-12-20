"""Bindings tests: uacalc_lib Malcev term finders and terms/eq vs org.uacalc (Java semantics)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

import uacalc_lib

REPO_ROOT = Path(__file__).resolve().parents[3]
ALG_DIR = REPO_ROOT / "resources" / "algebras"


def _term_str(term) -> str | None:
    if term is None:
        return None
    return str(term).replace(" ", "")


def _read_alg(name: str):
    path = ALG_DIR / name
    if not path.is_file():
        pytest.skip(f"missing algebra fixture {path}")
    reader = uacalc_lib.io.AlgebraReader.new_from_file(str(path))
    return reader.read_algebra_file()


def _lib_malcev(name: str, alg, *args):
    fn = getattr(uacalc_lib.alg, name)
    return fn(alg, *args)


@pytest.fixture(scope="module")
def org_malcev():
    from org.uacalc.io import AlgebraIO
    from org.uacalc.alg import Malcev

    return AlgebraIO, Malcev


@pytest.mark.parametrize(
    "algebra_file,fn_name,java_name,extra_args",
    [
        ("cyclic2.ua", "malcev_term", "malcevTerm", ()),
        ("cyclic3.ua", "malcev_term", "malcevTerm", ()),
        ("lat2.ua", "majority_term", "majorityTerm", ()),
        ("cyclic2.ua", "minority_term", "minorityTerm", ()),
        ("lat2.ua", "pixley_term", "pixleyTerm", ()),
        ("cyclic3.ua", "difference_term", "differenceTerm", ()),
        ("lat2.ua", "semilattice_term", "semilatticeTerm", ()),
        ("cyclic2.ua", "join_term", "joinTerm", ()),
        ("cyclic3.ua", "nu_term", "nuTerm", (3,)),
        ("lat2.ua", "weak_nu_term", "weakNUTerm", (3,)),
        ("lat2.ua", "jonsson_terms", "jonssonTerms", ()),
        ("lat2.ua", "gumm_terms", "gummTerms", ()),
        ("lat2.ua", "hagemann_mitschke_terms", "hagemannMitschkeTerms", ()),
        ("lat2.ua", "sd_meet_terms", "sdmeetTerms", ()),
        ("cyclic2.ua", "sd_terms", "sdTerms", ()),
    ],
)
def test_malcev_term_finder_matches_java(
    algebra_file, fn_name, java_name, extra_args, org_malcev
):
    AlgebraIO, Malcev = org_malcev
    lib_alg = _read_alg(algebra_file)
    java_alg = AlgebraIO.readAlgebraFile(str(ALG_DIR / algebra_file))

    lib_result = _lib_malcev(fn_name, lib_alg, *extra_args)
    java_fn = getattr(Malcev, java_name)
    java_result = java_fn(java_alg, *extra_args)

    if isinstance(lib_result, list):
        java_list = list(java_result) if java_result is not None else None
        if java_list is None:
            assert lib_result is None
        else:
            assert len(lib_result) == len(java_list)
            assert [_term_str(t) for t in lib_result] == [_term_str(t) for t in java_list]
    else:
        assert _term_str(lib_result) == _term_str(java_result)


def test_string_to_term_matches_terms_facade(org_malcev):
    from org.uacalc.terms import Terms, VariableImp
    from org.uacalc.alg.op import OperationSymbol

    plus = OperationSymbol("+", 2)
    x = VariableImp("x")
    y = VariableImp("y")
    _ = plus, x, y  # setup parity with golden scripts
    s = "f(x,y)"
    lib_term = uacalc_lib.terms.string_to_term(s)
    shim_term = Terms.stringToTerm(s)
    assert _term_str(lib_term) == _term_str(shim_term)


def test_equation_find_failure_matches_java(org_malcev):
    from org.uacalc.eq import Equation, Equations
    from org.uacalc.terms import VariableImp
    from org.uacalc.alg.op import OperationSymbol
    from org.uacalc.io import AlgebraIO

    c2 = AlgebraIO.readAlgebraFile(str(ALG_DIR / "cyclic2.ua"))
    lib_c2 = _read_alg("cyclic2.ua")
    java_op = list(c2.operations())[0]
    sym = java_op.symbol()
    eq_java = Equations.associativeLaw(sym)
    lib_sym = uacalc_lib.alg.OperationSymbol(sym.name(), int(sym.arity()))
    eq_lib = uacalc_lib.eq.associative_law(lib_sym)
    assert str(eq_java) == str(eq_lib)
    fail_java = eq_java.findFailure(c2)
    fail_lib = eq_lib.find_failure(lib_c2)
    if fail_java is None:
        assert fail_lib is None
    else:
        assert fail_lib is not None
        assert list(fail_java) == list(fail_lib)


def test_sd_path_matches_java(org_malcev):
    from org.uacalc.alg import BigProductAlgebra, SubProductAlgebra, Malcev
    from org.uacalc.io import AlgebraIO
    from org.uacalc.util import IntArray

    c2 = AlgebraIO.readAlgebraFile(str(ALG_DIR / "cyclic2.ua"))
    bp3 = BigProductAlgebra(c2, 3)
    g0 = IntArray([0, 0, 0])
    g2 = IntArray([1, 1, 1])
    gmid = IntArray([0, 0, 1])
    sub = SubProductAlgebra("", bp3, [g0, g2, gmid])
    path_univ = list(sub.getUniverseList())

    java_path = Malcev.sdPath(path_univ, g0, g2)
    lib_sub = []
    for ia in path_univ:
        getter = getattr(ia, "getArray", None) or getattr(ia, "to_array", None)
        lib_sub.append(list(getter()))
    lib_g0 = list(g0.getArray())
    lib_g2 = list(g2.getArray())
    lib_path = uacalc_lib.alg.sd_path(lib_sub, lib_g0, lib_g2)

    def _rows(path):
        if path is None:
            return None
        out = []
        for ia in path:
            if hasattr(ia, "to_array"):
                out.append(list(ia.to_array()))
            elif hasattr(ia, "get_array"):
                out.append(list(ia.get_array()))
            else:
                out.append(list(ia))
        return out

    assert _rows(java_path) == _rows(lib_path)


def test_day_quadruple_on_lat2(org_malcev):
    from org.uacalc.io import AlgebraIO
    from org.uacalc.alg import Malcev

    lat2 = AlgebraIO.readAlgebraFile(str(ALG_DIR / "lat2.ua"))
    lib_lat2 = _read_alg("lat2.ua")
    for quad in ((0, 1, 0, 1), (0, 0, 1, 1)):
        a, b, c, d = quad
        assert Malcev.dayQuadruple(a, b, c, d, lat2) == uacalc_lib.alg.day_quadruple(
            a, b, c, d, lib_lat2
        )


def test_malcev_term_objects_support_eval(org_malcev):
    """Phase 5: returned terms are real term objects, not strings."""
    alg = _read_alg("cyclic2.ua")
    term = uacalc_lib.alg.malcev_term(alg)
    assert term is not None
    assert hasattr(term, "eval")
    assert term.eval(alg, {"x": 0, "y": 1, "z": 0}) is not None