"""Bindings tests: Malcev term finders vs Jython golden data and algebraic identities."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import uacalc_lib

REPO_ROOT = Path(__file__).resolve().parents[3]
ALG_DIR = REPO_ROOT / "resources" / "algebras"
GOLDEN_PATH = REPO_ROOT / "tests" / "parity" / "alg" / "golden_data" / "malcev_jython.json"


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


def _golden_by_id() -> dict[str, dict]:
    with open(GOLDEN_PATH, encoding="utf-8") as fh:
        data = json.load(fh)
    return {tc["id"]: tc for tc in data.get("test_cases", [])}


GOLDEN = _golden_by_id()

# golden_id, algebra file, uacalc_lib.alg function name, extra args
GOLDEN_TERM_CASES = [
    ("malcev_term_c2", "cyclic2.ua", "malcev_term", ()),
    ("malcev_term_c3", "cyclic3.ua", "malcev_term", ()),
    ("majority_term_lat2", "lat2.ua", "majority_term", ()),
    ("minority_term_c2", "cyclic2.ua", "minority_term", ()),
    ("pixley_term_c2", "cyclic2.ua", "pixley_term", ()),
    ("join_term_lat2", "lat2.ua", "join_term", ()),
    ("jonsson_terms_lat2", "lat2.ua", "jonsson_terms", ()),
]


@pytest.mark.parametrize(
    "golden_id,algebra_file,fn_name,extra_args",
    GOLDEN_TERM_CASES,
)
def test_term_finder_matches_jython_golden(golden_id, algebra_file, fn_name, extra_args):
    tc = GOLDEN[golden_id]
    expected = tc["result"]["return_value"]
    alg = _read_alg(algebra_file)
    fn = getattr(uacalc_lib.alg, fn_name)
    result = fn(alg, *extra_args)
    if isinstance(expected, list):
        assert result is not None
        assert [_term_str(t) for t in result] == expected
    else:
        assert _term_str(result) == expected


def _is_term(obj) -> bool:
    return hasattr(obj, "eval") and (
        hasattr(obj, "isa_variable") or type(obj).__name__ in ("VariableImp", "NonVariableTerm")
    )


def test_jonsson_terms_lat2_are_term_objects_not_strings():
    lat2 = _read_alg("lat2.ua")
    terms = uacalc_lib.alg.jonsson_terms(lat2)
    assert terms is not None
    assert len(terms) == 3
    for t in terms:
        assert not isinstance(t, str)
        assert _is_term(t)
        assert hasattr(t, "isa_variable")
        _ = t.eval(lat2, {"x": 0, "y": 1, "z": 0})


def test_alg_jonsson_terms_not_shadowed_by_strings():
    """Regression: algebras.jonsson_terms used to register after malcev and return str."""
    lat2 = _read_alg("lat2.ua")
    terms = uacalc_lib.alg.jonsson_terms(lat2)
    assert terms and not isinstance(terms[0], str)


@pytest.mark.parametrize(
    "algebra_file,fn_name",
    [
        ("cyclic2.ua", "malcev_term"),
        ("cyclic3.ua", "malcev_term"),
        ("lat2.ua", "majority_term"),
        ("lat2.ua", "jonsson_terms"),
    ],
)
def test_term_eval_smoke(algebra_file, fn_name):
    alg = _read_alg(algebra_file)
    fn = getattr(uacalc_lib.alg, fn_name)
    result = fn(alg)
    terms = result if isinstance(result, list) else [result]
    assert terms and terms[0] is not None
    env = {"x": 0, "y": 0, "z": 0}
    for t in terms:
        assert t.eval(alg, env) is not None


def test_equation_to_string_matches_str():
    sym = uacalc_lib.alg.OperationSymbol("+", 2)
    eq = uacalc_lib.eq.associative_law(sym)
    assert eq.to_string() == str(eq)


def _ia_rows(path):
    out = []
    for ia in path:
        if hasattr(ia, "to_array"):
            out.append(list(ia.to_array()))
        elif hasattr(ia, "get_array"):
            out.append(list(ia.get_array()))
        else:
            out.append(list(ia))
    return out


def test_sd_path_matches_golden_and_round_trips_int_arrays():
    ia = uacalc_lib.util.IntArray.from_array
    sub = [ia([0, 0, 0]), ia([1, 1, 1]), ia([0, 0, 1])]
    g0 = ia([0, 0, 0])
    g2 = ia([1, 1, 1])
    path = uacalc_lib.alg.sd_path(sub, g0, g2)
    assert path is not None
    assert _ia_rows(path) == GOLDEN["sd_path_c2"]["result"]["return_value"]
    path2 = uacalc_lib.alg.sd_path(sub, path[0], path[-1])
    assert path2 is not None


def test_sd_path_rejects_short_rows():
    g0 = [0, 0, 0]
    g2 = [1, 1, 1]
    with pytest.raises(ValueError, match="at least 3"):
        uacalc_lib.alg.sd_path([[0, 1]], g0, g2)


def test_day_quadruple_oob_index_error():
    lat2 = _read_alg("lat2.ua")
    with pytest.raises(IndexError):
        uacalc_lib.alg.day_quadruple(0, 1, 0, 99, lat2)


def test_malcev_finder_raises_resource_limit_not_value_error():
    script = """
import os
import uacalc_lib
root = os.environ["UACALC_REPO"]
path = os.path.join(root, "resources", "algebras", "lat2.ua")
lat2 = uacalc_lib.io.AlgebraReader.new_from_file(path).read_algebra_file()
uacalc_lib.reset_all_limits()
uacalc_lib.set_memory_limit(500)
try:
    uacalc_lib.alg.jonsson_terms(lat2)
except ValueError:
    raise SystemExit("expected limit exception, not ValueError")
except uacalc_lib.ResourceLimitError as exc:
    if exc.limit_kind != "memory":
        raise SystemExit(f"unexpected limit_kind {exc.limit_kind!r}")
else:
    raise SystemExit("expected ResourceLimitError")
"""
    env = {**os.environ, "UACALC_REPO": str(REPO_ROOT)}
    subprocess.run([sys.executable, "-c", script], check=True, env=env, cwd=REPO_ROOT)


def test_string_to_term_matches_terms_facade():
    from org.uacalc.terms import Terms

    s = "f(x,y)"
    lib_term = uacalc_lib.terms.string_to_term(s)
    shim_term = Terms.stringToTerm(s)
    assert _term_str(lib_term) == _term_str(shim_term)

