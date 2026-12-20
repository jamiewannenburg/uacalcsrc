"""Live Java/Jython parity for Phase 3 (:mod:`uacalc.lat`, ``A.con()``, ``A.sub()``)."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

import uacalc as ua
from uacalc.lat import Congruence

pytest.importorskip("uacalc_lib")

REPO_ROOT = Path(__file__).resolve().parents[3]
ALGEBRAS = REPO_ROOT / "resources" / "algebras"
JYTHON_JAR = REPO_ROOT / "jars" / "uacalc.jar"

PHASE3_ALGEBRAS = (
    "cyclic2.ua",
    "cyclic3.ua",
    "lat2.ua",
    "m3.ua",
    "n5.ua",
    "ba2.ua",
    "sym3.ua",
    "baker2.ua",
)


def _jython_exe() -> Path | None:
    env = os.environ.get("JYTHON")
    if env:
        candidate = Path(env)
        if candidate.is_file():
            return candidate
    for candidate in (
        Path.home() / "jython" / "bin" / "jython",
        Path.home() / "jython" / "bin" / "jython.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Jython" / "bin" / "jython.exe",
    ):
        if candidate.is_file():
            return candidate
    return None


def _jython_available() -> bool:
    return _jython_exe() is not None and JYTHON_JAR.is_file()


def _require_jython() -> None:
    if not _jython_available():
        pytest.skip("Jython or jars/uacalc.jar not available")


def _run_jython(script: str, *, timeout: int = 180, env_extra: dict[str, str] | None = None) -> str:
    _require_jython()
    env = os.environ.copy()
    env["CLASSPATH"] = str(JYTHON_JAR)
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [str(_jython_exe()), "-c", script],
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
        pytest.skip(f"missing algebra fixture {path}")
    return ua.load(path)


def _block_key(block: frozenset[Any]) -> tuple[str, ...]:
    return tuple(sorted(repr(x) for x in block))


def _cong_key(cong: Congruence) -> str:
    blocks = sorted((_block_key(block) for block in cong.blocks))
    return json.dumps(blocks, sort_keys=True)


def _sub_key(sub: frozenset[Any]) -> str:
    return json.dumps(sorted(repr(x) for x in sub), sort_keys=True)


def _sorted_cong_keys(congs: Any) -> list[str]:
    return sorted(_cong_key(c) for c in congs)


def _tol_pairs_sorted(tol: Any) -> list[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    for a, b in tol:
        pair = tuple(sorted((repr(a), repr(b))))
        pairs.add((pair[0], pair[1]))
    return sorted(pairs)


def _lat_props(view: Any) -> dict[str, Any]:
    lat = view.lat()
    return {
        "lat_card": lat.cardinality(),
        "lat_join_01": ua.lat.join(lat, 0, 1),
        "lat_meet_01": ua.lat.meet(lat, 0, 1),
        "lat_is_distributive": ua.lat.is_distributive(lat),
        "lat_is_modular": ua.lat.is_modular(lat),
        "lat_atoms": sorted(ua.lat.atoms(lat)),
        "lat_ji": sorted(ua.lat.join_irreducibles(lat)),
    }


def _python_phase3_record(filename: str) -> dict[str, Any]:
    A = _load(filename)
    con = A.con()
    sub = A.sub()
    u = A.universe
    a0, a1 = u[0], u[1] if len(u) > 1 else u[0]
    tol = con.tg(a0, a1)
    z, o = con.zero(), con.one()
    principals = con.principals()
    rec: dict[str, Any] = {
        "filename": filename,
        "alg_card": A.cardinality(),
        "con_card": con.cardinality(),
        "sub_card": sub.cardinality(),
        "con_is_distributive": con.is_congruence_distributive(),
        "con_is_simple": con.is_simple(),
        "con_is_sdi": con.is_subdirectly_irreducible(),
        "con_perm_level": con.permutability_level(),
        "con_cg_00": _cong_key(con.cg(a0, a0)),
        "con_cg_01": _cong_key(con.cg(a0, a1)),
        "con_join_zo": _cong_key(con.join(z, o)),
        "con_meet_zo": _cong_key(con.meet(z, o)),
        "con_ji": _sorted_cong_keys(ua.lat.join_irreducibles(con)),
        "con_mi": _sorted_cong_keys(ua.lat.meet_irreducibles(con)),
        "con_atoms": _sorted_cong_keys(ua.lat.atoms(con)),
        "con_principals_n": len(principals),
        "con_principals": _sorted_cong_keys(principals),
        "con_commutator_zo": _cong_key(con.commutator(z, o)),
        "con_centralizes": con.centralizes(z, o, z),
        "sub_sg_a0": _sub_key(sub.sg([a0])),
        "sub_ji": sorted(_sub_key(s) for s in ua.lat.join_irreducibles(sub)),
        "con_lat": _lat_props(con),
        "tol_pairs": [list(p) for p in _tol_pairs_sorted(tol)],
    }
    mono = con.monolith()
    rec["con_monolith"] = _cong_key(mono) if mono is not None else None
    for theta in principals[:3]:
        pair = con.cg_pairs(theta)
        if pair is not None:
            rec.setdefault("cg_pairs_sample", []).append(
                {
                    "theta": _cong_key(theta),
                    "pair": [repr(pair[0]), repr(pair[1])],
                }
            )
    return rec


_JAVA_PHASE3_SCRIPT = r"""
from org.uacalc.io import AlgebraIO
from org.uacalc.alg import ProductAlgebra, QuotientAlgebra, Subalgebra
from org.uacalc.alg.conlat import BasicPartition
from java.util import ArrayList
import json
import os

def part_key(part, alg):
    blocks = []
    for block in part.getBlocks():
        labels = sorted(repr(alg.getElement(int(block[i]))) for i in range(len(block)))
        blocks.append(labels)
    return json.dumps(sorted(blocks))

def sub_key(bs, alg):
    labels = sorted(
        repr(alg.getElement(int(bs.get(i)))) for i in range(bs.universeSize())
    )
    return json.dumps(labels)

def tol_pairs_sorted(tol, alg):
    out = set()
    for p in tol.getPairs():
        i, j = int(p.get(0)), int(p.get(1))
        pair = tuple(sorted([repr(alg.getElement(i)), repr(alg.getElement(j))]))
        out.add((pair[0], pair[1]))
    return [list(p) for p in sorted(out)]

def lat_check(univ_parts, join_fn, meet_fn, alg):
    elems = list(univ_parts)
    n = len(elems)

    def leq(a, b):
        return meet_fn(a, b).equals(a)

    def is_dist():
        for a in elems:
            for b in elems:
                for c in elems:
                    left = meet_fn(a, join_fn(b, c))
                    right = join_fn(meet_fn(a, b), meet_fn(a, c))
                    if not left.equals(right):
                        return False
        return True

    def is_mod():
        for a in elems:
            for b in elems:
                for c in elems:
                    if not leq(a, c):
                        continue
                    left = join_fn(a, meet_fn(b, c))
                    right = meet_fn(join_fn(a, b), c)
                    if not left.equals(right):
                        return False
        return True

    def atoms():
        bot = elems[0]
        for x in elems:
            if all(leq(x, y) for y in elems):
                bot = x
        out = []
        for x in elems:
            if x.equals(bot):
                continue
            covers_bot = True
            for y in elems:
                if y.equals(x) or y.equals(bot):
                    continue
                if leq(bot, y) and leq(y, x) and not y.equals(x):
                    covers_bot = False
                    break
            if covers_bot:
                out.append(part_key(x, alg))
        return sorted(out)

    return {
        "lat_card": n,
        "lat_is_distributive": is_dist(),
        "lat_is_modular": is_mod(),
        "lat_atoms": atoms(),
    }

name = os.environ["UACALC_PARITY_ALG"]
path = os.path.join("resources", "algebras", name)
alg = AlgebraIO.readAlgebraFile(path)
con = alg.con()
sub = alg.sub()
b_idx = 1 if alg.cardinality() > 1 else 0
tol = con.Tg(0, b_idx)
tol_pairs = tol_pairs_sorted(tol, alg)

u = alg.getUniverseList()
a0 = alg.getElement(0)
a1 = alg.getElement(1 if alg.cardinality() > 1 else 0)
z = con.zero()
o = con.one()

def join_part(a, b):
    return a.join(b)

def meet_part(a, b):
    return a.meet(b)

con_univ = list(con.universe())
con_lat = lat_check(con_univ, join_part, meet_part, alg)

principals = con.principals()
cg_pairs_sample = []
for i in range(min(3, len(principals))):
    p = principals[i]
    gp = con.generatingPair(p)
    if gp is not None:
        cg_pairs_sample.append({
            "theta": part_key(p, alg),
            "pair": [repr(alg.getElement(int(gp.get(0)))), repr(alg.getElement(int(gp.get(1))))],
        })

atoms_java = sorted(part_key(p, alg) for p in (con.atoms() or []))
ji = sorted(part_key(p, alg) for p in (con.joinIrreducibles() or []))
mi = sorted(part_key(p, alg) for p in (con.meetIrreducibles() or []))
sub.makeJoinIrreducibles()
sub_ji_list = sub.joinIrreducibles() or []
sub_atoms_list = sub.atoms() or []

out = {
    "filename": name,
    "alg_card": alg.cardinality(),
    "con_card": con.cardinality(),
    "sub_card": sub.cardinality(),
    "con_is_distributive": con.isDistributive(),
    "con_is_simple": con.cardinality() == 2,
    "con_is_sdi": len(con.atoms()) == 1,
    "con_perm_level": con.permutabilityLevel(),
    "con_cg_00": part_key(con.Cg(a0, a0), alg),
    "con_cg_01": part_key(con.Cg(a0, a1), alg),
    "con_join_zo": part_key(z.join(o), alg),
    "con_meet_zo": part_key(z.meet(o), alg),
    "con_ji": ji,
    "con_mi": mi,
    "con_atoms": atoms_java,
    "con_principals_n": len(principals),
    "con_principals": sorted(part_key(p, alg) for p in principals),
    "con_commutator_zo": part_key(con.commutator(z, o), alg),
    "con_centralizes": con.centralizes(z, o, z),
    "sub_sg_a0": sub_key(sub.sg([0]), alg),
    "sub_ji": sorted(sub_key(x, alg) for x in sub_ji_list),
    "sub_atoms": sorted(sub_key(x, alg) for x in sub_atoms_list),
    "con_lat": con_lat,
    "cg_pairs_sample": cg_pairs_sample,
    "con_monolith": atoms_java[0] if len(atoms_java) == 1 else None,
    "tol_pairs": tol_pairs,
}
print("JSON:" + json.dumps(out))
"""


_JAVA_CONSTRUCTION_PHASE3 = r"""
from org.uacalc.io import AlgebraIO
from org.uacalc.alg import ProductAlgebra, QuotientAlgebra, Subalgebra
from org.uacalc.alg.conlat import BasicPartition
from java.util import ArrayList
import json

c2 = AlgebraIO.readAlgebraFile("resources/algebras/cyclic2.ua")
c3 = AlgebraIO.readAlgebraFile("resources/algebras/cyclic3.ua")
n5 = AlgebraIO.readAlgebraFile("resources/algebras/n5.ua")
factors = ArrayList()
factors.add(c2)
factors.add(c3)
prod = ProductAlgebra(factors)
quot = QuotientAlgebra(c3, BasicPartition.one(3))
sg_set = n5.sub().sg([0, 1])
sub = Subalgebra(n5, sg_set.getArray())

def cards(alg):
    return {"con": alg.con().cardinality(), "sub": alg.sub().cardinality()}

out = {
    "product": cards(prod),
    "quotient": cards(quot),
    "subalgebra": cards(sub),
}
print("JSON:" + json.dumps(out))
"""


def _java_phase3_record(filename: str) -> dict[str, Any]:
    payload = _run_jython(
        _JAVA_PHASE3_SCRIPT,
        env_extra={"UACALC_PARITY_ALG": filename},
        timeout=300 if filename == "sym3.ua" else 180,
    )
    return json.loads(payload)


_COMPARE_KEYS = (
    "alg_card",
    "con_card",
    "sub_card",
    "con_is_distributive",
    "con_is_simple",
    "con_is_sdi",
    "con_perm_level",
    "con_cg_00",
    "con_cg_01",
    "con_join_zo",
    "con_meet_zo",
    "con_ji",
    "con_mi",
    "con_atoms",
    "con_principals_n",
    "con_principals",
    "con_commutator_zo",
    "con_centralizes",
    "sub_sg_a0",
    "con_monolith",
    "tol_pairs",
)


class TestPhase3AlgebraJavaParity:
    @pytest.mark.parametrize("filename", PHASE3_ALGEBRAS)
    def test_phase3_views_match_java(self, filename: str) -> None:
        expected = _java_phase3_record(filename)
        got = _python_phase3_record(filename)
        for key in _COMPARE_KEYS:
            assert got[key] == expected[key], (filename, key, got[key], expected[key])
        if got["sub_card"] == 1:
            assert got["sub_ji"] == [], (filename, "sub_ji", got["sub_ji"])
            assert expected["sub_ji"] == ['["0", "1"]'], (
                filename,
                "java_sub_ji_at_singleton",
                expected["sub_ji"],
            )
        elif got["sub_card"] >= 2:
            assert got["sub_ji"] == expected["sub_ji"], (filename, "sub_ji")
        assert got["con_lat"]["lat_card"] == expected["con_lat"]["lat_card"]
        assert (
            got["con_lat"]["lat_is_distributive"]
            == expected["con_lat"]["lat_is_distributive"]
        )
        assert got["con_lat"]["lat_is_modular"] == expected["con_lat"]["lat_is_modular"]
        assert got.get("cg_pairs_sample") == expected.get("cg_pairs_sample")


class TestPhase3ConstructionsJavaParity:
    def test_product_quotient_subalgebra_lattices_match_java(self) -> None:
        expected = json.loads(_run_jython(_JAVA_CONSTRUCTION_PHASE3, timeout=120))
        c2 = _load("cyclic2.ua")
        c3 = _load("cyclic3.ua")
        n5 = _load("n5.ua")
        prod = ua.product(c2, c3)
        quot = ua.quotient(c3, [[0, 1, 2]])
        sub = ua.subalgebra(n5, [0, 1])
        got = {
            "product": {"con": prod.con().cardinality(), "sub": prod.sub().cardinality()},
            "quotient": {
                "con": quot.con().cardinality(),
                "sub": quot.sub().cardinality(),
            },
            "subalgebra": {"con": sub.con().cardinality(), "sub": sub.sub().cardinality()},
        }
        assert got == expected


class TestPhase3SubLatticePythonSemantics:
    """Sub lattice meet/modular checks (Java ``SubalgebraLattice.meet`` is unset)."""

    @pytest.mark.parametrize("filename", ("m3.ua", "n5.ua", "sym3.ua"))
    def test_sub_lat_modular_and_distributive_flags(self, filename: str) -> None:
        A = _load(filename)
        sub = A.sub()
        assert isinstance(ua.lat.is_distributive(sub), bool)
        assert isinstance(ua.lat.is_modular(sub), bool)
        assert sub.lat().cardinality() == sub.cardinality()


class TestPhase3StandaloneLatJavaParity:
    def test_m3_lat_functions_match_on_plain_algebra_and_views(self) -> None:
        expected = _java_phase3_record("m3.ua")
        M3 = _load("m3.ua")
        assert ua.lat.is_distributive(M3) is False
        assert ua.lat.is_modular(M3) is True
        assert sorted(ua.lat.atoms(M3)) == [1, 2, 3]
        con = M3.con()
        sub = M3.sub()
        assert con.cardinality() == expected["con_card"]
        assert sub.cardinality() == expected["sub_card"]
        for view in (con, sub):
            L = view.lat()
            assert ua.lat.is_distributive(view) == ua.lat.is_distributive(L)