# UACalc Python guide

This is a practical guide to the public `import uacalc as ua` API. Results follow UACalc (Java) semantics. The design contract lives in [`python_api_design.md`](python_api_design.md).

```python
import uacalc as ua
```

## Loading and constructing algebras

Universe labels must be unique and hashable. Labels are type-strict: `True` is not `1`, and `False` is not `0`. `None` is a legal label.

```python
import uacalc as ua

C3 = ua.Algebra(
    universe=[0, 1, 2],
    ops={
        "+": lambda x, y: (x + y) % 3,
        "-": [0, 2, 1],
    },
    name="C3",
)
assert C3.cardinality() == 3
assert C3.eval("+", 1, 2) == 0
assert C3.op("-")(1) == 2
```

Tables use universe order. Unary tables are flat sequences of length `|A|`. Binary tables are nested rows. Nullary operations are scalar constants.

```python
import uacalc as ua

L = ua.Algebra(
    [0, 1],
    {
        "meet": [[0, 0], [0, 1]],
        "join": [[0, 1], [1, 1]],
        "zero": 0,
    },
    name="L2",
)
assert L.eval("meet", 0, 1) == 0
assert L.eval("zero") == 0
```

Load and save UACalc `.ua` / XML algebra files with `ua.load` and `ua.save`:

```python
from pathlib import Path
import tempfile
import uacalc as ua

C2 = ua.Algebra([0, 1], {"xor": lambda x, y: x ^ y}, name="C2")
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "c2.ua"
    ua.save(C2, path)
    loaded = ua.load(path)
    assert loaded.cardinality() == 2
    assert loaded.eval("xor", 1, 1) == 0
```

Only the default `0 .. n-1` `int` universe is stored as plain `.ua` XML. Custom labels (including non-default integers, strings, booleans, finite floats, `None`, and nested tuples of those) are saved in a `uacalc-labels` processing instruction and restored by `ua.load`.

From a source checkout you can also load the bundled fixtures, for example `ua.load("resources/algebras/n5.ua")`.

## Operations

`Operation.from_func`, `Operation.from_table`, and `Operation.from_dict` build operations on a universe. Pass that universe, or `size=n` for `range(n)`. `Algebra.operations` is a name-to-operation map; `A.op(name)` looks one up. `ua.save` and `ua.load` round-trip custom labels through the `uacalc-labels` instruction described above.

```python
import uacalc as ua

universe = [0, 1, 2]
meet = ua.Operation.from_table("meet", universe, [[0, 0, 0], [0, 1, 1], [0, 1, 2]])
A = ua.Algebra(universe, [meet], name="meet-semilattice")
assert A.op("meet")(1, 2) == 1

neg = ua.Operation.from_table("neg", size=2, table=[1, 0])
assert neg(0) == 1
```

## Products, powers, subalgebras, quotients, and operators

```python
import uacalc as ua

C2 = ua.Algebra([0, 1], {"+": lambda x, y: (x + y) % 2}, name="C2")
C3 = ua.Algebra([0, 1, 2], {"+": lambda x, y: (x + y) % 3}, name="C3")

P = C2 * C3                 # ua.product(C2, C3)
assert P.cardinality() == 6
assert P.universe[0] == (0, 0)

Q = C3 ** 2                 # ua.power(C3, 2)
assert Q.cardinality() == 9

S = ua.subalgebra(C3, [1])   # generated subalgebra
assert set(S.universe) <= set(C3.universe)

# Quotient by a congruence given as blocks of labels.
R = C3 / [[0], [1], [2]]    # equality congruence
assert R.cardinality() == 3
S2 = C2 / [[0, 1]]          # total congruence
assert S2.cardinality() == 1
```

Related constructors: `ua.reduct`, `ua.homomorphic_image`, `ua.subdirect_product`. The same constructions are methods on `Algebra` (`A.product(B)`, `A.power(n)`, `A.quotient(theta)`, …).

Product and power elements are tuples of factor labels in UACalc Horner order (the first coordinate varies fastest).

## Terms and equations

Term strings use UACalc prefix notation. Operation names in strings must start with a letter. Symbols such as `+` are built with `ua.op` or `A.term_ops()`.

```python
import uacalc as ua

C3 = ua.Algebra([0, 1, 2], {"+": lambda x, y: (x + y) % 3}, name="C3")
x, y = ua.vars("x y")
plus = C3.term_ops()["+"]
term = plus(x, plus(x, x))
assert term.eval(C3, x=1, y=0) == 0

parsed = ua.parse_term("f(x, y)")
assert str(parsed) == "f(x,y)"

eq = ua.Eq(plus(x, y), plus(y, x))
assert eq.holds_in(C3)
assert C3.satisfies(eq) is True

# Prefix strings work when every operation name starts with a letter.
join_comm = ua.parse_eq("join(x,y) = join(y,x)")
assert str(join_comm.lhs) == "join(x,y)"
```

`ua.Term("join(meet(x,y),z)")` and `ua.parse_term(...)` are equivalent. `Equation` is an alias of `Eq`.

## Mal'cev conditions

`ua.malcev` mirrors `org.uacalc.alg.Malcev`. Term finders return a `Term`, a list of terms, or `None` when no term exists. Level helpers return `int`; predicate helpers return `bool`.

```python
import uacalc as ua

C2 = ua.Algebra([0, 1], {"+": lambda x, y: (x + y) % 2}, name="C2")
malcev = ua.malcev.malcev_term(C2)
assert malcev is not None
assert ua.malcev.majority_term(C2) is None

L2 = ua.Algebra(
    [0, 1],
    {"meet": [[0, 0], [0, 1]], "join": [[0, 1], [1, 1]]},
    name="L2",
)
assert ua.malcev.majority_term(L2) is not None
# Java weakMajorityTerm(alg) searches as if the algebra were not idempotent.
wm = ua.malcev.weak_majority_term(L2)
assert str(wm) == "join(x,join(y,z))"
assert str(ua.malcev.weak_majority_term(L2, True)) == "join(x,join(y,z))"
```

## Free algebras and equations that separate varieties

`ua.free_algebra(A, n)` is the free algebra on `n` generators in the variety generated by `A`, matching Java `new FreeAlgebra(alg, n)`. Elements are coordinate tuples. `F.term_of(element)` is type-strict.

```python
import uacalc as ua

C2 = ua.Algebra([0, 1], {"+": lambda x, y: (x + y) % 2}, name="C2")
F = ua.free_algebra(C2, 2)
assert F.cardinality() == 4
assert [str(v) for v in F.variables()] == ["x", "y"]
assert str(F.term_of(F.generators[0])) == "x"
assert F.element_of_term("x") == F.generators[0]

deferred = ua.free_algebra(C2, 2, make_universe=False)
assert deferred.generators == F.generators
assert deferred.cardinality() == 4

decomposed = ua.free_algebra(C2, 2, decompose=True)
assert decomposed.cardinality() == 4

plus = C2.term_ops()["+"]
x, y = ua.vars("x y")
presented = ua.free_algebra(C2, 2, relations=[ua.Eq(plus(x, x), plus(y, y))])
assert presented.cardinality() <= F.cardinality()
```

`ua.find_equation_of_a_not_b(A, B, generators)` returns an equation that holds in `A` and fails in `B` under the given generators of `B`, or `None`.

```python
import uacalc as ua

C2 = ua.Algebra([0, 1], {"+": lambda x, y: (x + y) % 2}, name="C2")
C3 = ua.Algebra([0, 1, 2], {"+": lambda x, y: (x + y) % 3}, name="C3")
eq = ua.find_equation_of_a_not_b(C2, C3, [0, 1, 2])
assert eq is not None
assert C2.satisfies(eq) is True
assert C3.satisfies(eq) is False
```

## Resource limits

`with ua.limits(...)` applies cooperative limits on the current thread. Omitted parameters inherit the current value. Explicit `None` clears that dimension.

| Parameter | Meaning |
|-----------|---------|
| `timeout` | Wall-clock budget in seconds for each top-level computation |
| `memory_mb` | Charged-memory budget in mebibytes (MiB), not process RSS |
| `max_size` | Maximum kept elements (closure / lattice nodes) |

```python
import uacalc as ua

C2 = ua.Algebra([0, 1], {"+": lambda x, y: (x + y) % 2}, name="C2")
with ua.limits(timeout=30.0, memory_mb=2048, max_size=10_000):
    F = ua.free_algebra(C2, 2)
    assert F.cardinality() == 4

try:
    with ua.limits(timeout=0):
        ua.free_algebra(C2, 2)
except ua.TimeLimitError as err:
    assert err.kind == "time"

try:
    with ua.limits(max_size=1):
        ua.free_algebra(C2, 3)
except ua.SizeLimitError as err:
    assert err.kind == "element"
```

Limit failures raise `ua.TimeLimitError`, `ua.MemoryLimitError`, or `ua.SizeLimitError`. The memory and size errors subclass `MemoryError`; the time error subclasses `TimeoutError`. Several constructors also accept per-call `timeout=`, `memory_mb=`, and `max_size=` keyword arguments.

## Congruences, subalgebras, and lattices

`A.con()` and `A.sub()` return lightweight lattice views. `.lat()` converts a view, or a lattice algebra, to a plain `Algebra` with `join` and `meet`. Standalone tools live in `ua.lat`.

```python
import uacalc as ua

C3 = ua.Algebra([0, 1, 2], {"+": lambda x, y: (x + y) % 3}, name="C3")
con = C3.con()
sub = C3.sub()
assert con.cardinality() == 2
assert con.is_simple() is True
assert sub.cardinality() == 3
assert sub.sg([1]) == frozenset({0, 1, 2})

L = con.lat()
assert L.cardinality() == 2
assert set(L.operations) == {"join", "meet"}
assert ua.lat.is_distributive(con) is True
assert ua.lat.congruence_representatives(C3) == (0, 1, 2)
assert ua.lat.congruence_representatives(C3, con.one()) == (0,)
```

Classic lattices such as `M3` can be given as `join`/`meet` algebras:

```python
import uacalc as ua

M3 = ua.Algebra(
    [0, 1, 2, 3, 4],
    {
        "join": [
            [0, 1, 2, 3, 4],
            [1, 1, 4, 4, 4],
            [2, 4, 2, 4, 4],
            [3, 4, 4, 3, 4],
            [4, 4, 4, 4, 4],
        ],
        "meet": [
            [0, 0, 0, 0, 0],
            [0, 1, 0, 0, 1],
            [0, 0, 2, 0, 2],
            [0, 0, 0, 3, 3],
            [0, 1, 2, 3, 4],
        ],
    },
    name="M3",
)
assert M3.lat() is M3
assert ua.lat.is_modular(M3) is True
assert ua.lat.is_distributive(M3) is False
assert ua.lat.join_irreducibles(M3) == (1, 2, 3)
assert ua.lat.join(M3, 1, 2) == 4
assert ua.lat.meet(M3, 1, 2) == 0
```

## Low-level bindings

`import uacalc_lib` is the PyO3 surface. `org.uacalc` remains the Java-faithful adapter used by the Jython parity suite. Day-to-day Python code should use `import uacalc as ua`.
