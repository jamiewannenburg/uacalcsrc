# Python API design: `import uacalc`

**Status:** Living specification (2026-12-20)  
**Scope:** User-facing `uacalc` package layered on `uacalc_lib`, with `org.uacalc` as the Java-faithful adapter.

This document is the contract for the new Pythonic API. Implementation proceeds in **six phases (0–5)**; each phase lands with tests and without breaking `org.uacalc` or Jython parity guarantees.

---

## Goals and engineering priorities

1. **Correctness and trust** — Results must match UACalc (Java/Jython) semantics; parity tests are the source of truth.
2. **Readability** — Prefer clear, UACalc-aligned names and flows over clever Python-only abstractions.
3. **Stay close to UACalc** — Constructions, lattice views, term syntax, and file formats follow the calculator users already know.
4. **Performance is secondary** in API design (the Rust core still owns hot paths; the Python layer should be thin).

---

## Architecture

```text
                    ┌─────────────────────────────────────┐
                    │  User scripts & notebooks           │
                    │  import uacalc as ua                │
                    └─────────────────┬───────────────────┘
                                      │
                    ┌─────────────────▼───────────────────┐
                    │  python/uacalc/  (this design)      │
                    │  Algebra, Term, limits, ua.lat.*    │
                    └─────────────────┬───────────────────┘
                                      │ uacalc._bridge (private)
                    ┌─────────────────▼───────────────────┐
                    │  uacalc_lib  (PyO3 / Rust bindings) │
                    └─────────────────┬───────────────────┘
                                      │
                    ┌─────────────────▼───────────────────┐
                    │  uacalc crate (Rust core)           │
                    └─────────────────────────────────────┘

  Parallel track (unchanged by this design):
                    ┌─────────────────────────────────────┐
                    │  org.uacalc  — Jython-style shims     │
                    │  import uacalc_lib via _lib_call      │
                    └─────────────────────────────────────┘
```

| Layer | Role |
|-------|------|
| **`uacalc`** | Stable, documented, Pythonic API (`Algebra`, `Term`, `ua.product`, …). |
| **`uacalc_lib`** | Generated/low-level binding surface; import directly for internals and `org.uacalc`. |
| **`org.uacalc`** | Package layout and names mirroring `org.uacalc.*` Java classes; parity suite targets this. |
| **Jython parity** | `tests/parity`, `jython_comparison/`, and `python/uacalc/tests/test_jython_*` — fixed behavioral ground truth. |

**Transition (immediate):** `python/uacalc/__init__.py` no longer does `from uacalc_lib import *`. Legacy code that relied on that re-export should use `import uacalc_lib` explicitly. `org.uacalc` is not deprecated and keeps its own exception mapping (`OutOfMemoryError`, etc.) for Jython parity.

---

## Error model

All public `uacalc` exceptions live in `uacalc.errors` and are re-exported from `uacalc`:

| Class | Bases | When |
|-------|-------|------|
| `UACalcError` | `Exception` | Base for API errors |
| `LimitError` | `UACalcError` | Any resource limit |
| `TimeLimitError` | `LimitError`, `TimeoutError` | Wall-clock budget (`uacalc_lib` → `TimeoutError`) |
| `MemoryLimitError` | `LimitError`, `MemoryError` | Memory charging limit |
| `SizeLimitError` | `LimitError`, `MemoryError` | Element / kept-size limit |

`MemoryLimitError` and `SizeLimitError` subclass `MemoryError` so user code can write `except MemoryError:` for cooperative limits. **`org.uacalc` is not switched to `uacalc.errors`** — shims continue to raise Java-named types (`OutOfMemoryError`, etc.) per the parity suite.

Limit errors expose `kind` (time, memory or element), plus `current` and `limit` when available. The bridge recognizes binding `ResourceLimitError` by memory or element metadata, then by message. For exact built-ins `MemoryError`, `TimeoutError` and `ValueError`, it checks messages for “memory limit”, “element limit”, then “time limit”. Unmatched errors and Java shim subclasses pass through. Validation can raise ordinary Python exceptions such as `ValueError` and `TypeError`.

---

## Area 1 — Algebra and operation construction (1A & 1B)

### `Algebra`

Primary typed wrapper around `uacalc_lib.alg.BasicAlgebra` (and related algebra types where needed).

```python
import uacalc as ua

# Universe labels must be unique and hashable (not necessarily ordered or comparable).
A = ua.Algebra(
    universe=[0, 1, 2],
    ops={
        "meet": [[0, 0, 0], [0, 1, 1], [0, 1, 2]],  # binary table, row-major, universe order
        "neg": [0, 2, 1],                            # unary: flat sequence length |A|
        "zero": 0,                                   # nullary: scalar constant
        "join": lambda x, y: max(x, y),              # labels in, labels out
    },
    name="C3",
)
```

**Constructor:**

```python
class Algebra:
    def __init__(
        self,
        universe: Sequence[Any],
        ops: Mapping[str, Any] | Sequence[Operation],
        *,
        name: str | None = None,
    ) -> None: ...
```

- **`ops` as `dict`:** Values may be:
  - **Callable** — called with **universe labels**; maps labels ↔ indices at construction time.
  - **Dictionary** — supply exactly one output label for every argument tuple in the universe’s Cartesian power. Use `()` for a constant, a label or singleton tuple for unary inputs, and tuples for higher arities. Tuple labels count as single labels. Empty, incomplete or duplicate normalized entries raise `ValueError`. `Operation.from_dict` infers arity when possible and also accepts `arity=` (with explicit zero, `None` also works as the sole key).
  - **Table** — nested sequences for arity ≥ 2; **unary** ops use a **flat** sequence of length `|A|`; **nullary** (constant) ops use a **scalar** value in the universe.
  - Indices in tables follow **`universe` order** (same as `.ua` files).
- **`ops` as `list[Operation]`:** Explicit operation objects (see below).

Universe elements must be **pairwise distinct** and **hashable**. Properties / methods (public API): `.name`, `.universe`, `.cardinality()`, `.op(name)`, I/O round-trips via bridge.

### Saving labels

Default integer universes use standard `.ua` XML. For custom labels, `save` adds a versioned `uacalc-labels` XML processing instruction. Python's `load` restores strings, integers, booleans, finite floats, `None`, and nested tuples of those values. Other readers may show integer indices and discard the labels when saving again. Unsupported label types and nonfinite floats raise an error before the destination is opened.

### `Operation`

```python
class Operation:
    @staticmethod
    def from_func(
        name: str,
        universe: Sequence[Any] = ...,
        func: Callable[..., Any] = ...,
        *,
        size: int | None = None,
        arity: int | None = None,
    ) -> Operation: ...

    @staticmethod
    def from_table(
        name: str,
        universe: Sequence[Any] = ...,
        table: Any = ...,
        *,
        size: int | None = None,
        arity: int | None = None,
    ) -> Operation: ...

    @staticmethod
    def from_dict(
        name: str,
        universe: Sequence[Any] = ...,
        mapping: Mapping[Any, Any] = ...,
        *,
        size: int | None = None,
        arity: int | None = None,
    ) -> Operation: ...
```

Supply exactly one of `universe` and `size`, plus the operation specification. A positive integer `size=n` selects `range(n)`. For example, `Operation.from_table("neg", size=2, table=[1, 0])` is equivalent to `Operation.from_table("neg", range(2), [1, 0])`.

**`arity` must be supplied** when it cannot be inferred (builtins like `max`, `*args` callables, or ambiguous tables). Factories build `uacalc_lib` operations without exposing PyO3 types in user code.

---

## Area 2 — Universal algebra constructions (2C & 2A)

**Functional constructors** (top-level module functions, also available as `ua.*`):

```python
ua.product(A, B, *others, name=None) -> Algebra
ua.power(A, n: int, name=None) -> Algebra
ua.subalgebra(A, generators, closed=False) -> Algebra
ua.quotient(A, congruence) -> Algebra
ua.reduct(A, ops) -> Algebra
ua.subdirect_product(A, B, generators=generators) -> Algebra
ua.homomorphic_image(A, phi) -> Algebra
```

**Algebraic operators** (sugar on `Algebra`):

```python
A * B          # ua.product(A, B)
A ** n         # ua.power(A, n)
A / theta      # ua.quotient(A, theta)
```

**Convenience methods** on `Algebra` delegate to the same implementations as the functions above (no duplicated semantics).

---

## Area 3 — Analysis tools and lattices (3B)

### Subalgebra and congruence lattices as views

```python
lat_sub = A.sub()   # -> ua.lat.SubLattice of frozensets of labels
lat_con = A.con()   # -> ua.lat.ConLattice of ua.lat.Congruence objects
```

### Standalone lattice tools

```python
ua.lat.join_irreducibles(lat_sub)
ua.lat.congruence_representatives(A, lat_con.zero())
```

### `.lat()` — single lattice `Algebra` representation

```python
G = A.sub().lat()
H = A.con().lat()
```

Each view’s `.lat()` returns a plain `Algebra` with integer labels from zero through the lattice size minus one. Use the view’s `.universe()` for the original elements. On an algebra, `A.lat()` calls `ua.lat.as_lattice(A)` to obtain a lattice with `join` and `meet`.

---

## Area 4 — Free algebras and limits (4B)

### Free algebra

Matches UACalc: **`FreeAlgebra(SmallAlgebra alg, int num_gens)`** — the free algebra in the variety generated by **`alg`**, with **`num_gens`** generators (not a bare similarity type).

```python
F = ua.free_algebra(A, num_gens=3)
# optional UACalc flags:
F = ua.free_algebra(
    A, 3, name=None, make_universe=True, thin_generators=False, decompose=False, relations=None
)
```

(`A` is a `uacalc.Algebra`. The result is a `FreeAlgebra`, a first-class `Algebra` with generator and term metadata.)

### Context manager

```python
with ua.limits(timeout=30.0, memory_mb=2048, max_size=10_000):
    card = A.sub().cardinality()
```

| Parameter | Maps to Rust / `uacalc_lib` | Meaning |
|-----------|-----------------------------|---------|
| `timeout` | `set_time_limit(seconds)` | Wall-clock budget for **each top-level computation** (see below) |
| `memory_mb` | `set_memory_limit(bytes)` | **Charged** bytes budget (cooperative accounting in the Rust core), **not** process RSS. Values are **mebibytes (MiB)**; documented synonym `MB` in user-facing text when we mean MiB. |
| `max_size` | `set_element_limit(n)` | Max **kept** elements (closure / lattice nodes) |

Each guarded top-level computation gets fresh counters and a fresh deadline. Nested computations share that budget. Omitted options inherit thread-local settings, explicit `None` clears a limit, and context exit restores prior settings.

Use `ua.limits.cancel()` to request cooperative cancellation, `ua.limits.checkpoint()` to poll in Python loops and `ua.limits.clear_cancel()` to clear the request. Cancellation raises `KeyboardInterrupt`.

### Direct kwargs

Functions that run guarded computations accept optional `timeout=`, `memory_mb=`, `max_size=` for that call.

### Exceptions

Limit violations from the `uacalc` API raise `TimeLimitError`, `MemoryLimitError`, or `SizeLimitError`.

---

## Area 5 — Malcev and expensive derived computations (5A)

Pass a `ua.Algebra` directly to `ua.malcev` term finders. Separately, `A.con().commutator(S, T)` accepts congruences or tolerances and returns a `ua.lat.Congruence`.

Representative bindings (Java names in snake_case where needed):

```python
ua.malcev.malcev_term(alg) -> Term | None
ua.malcev.majority_term(alg) -> Term | None
ua.malcev.minority_term(alg) -> Term | None
ua.malcev.difference_term(alg) -> Term | None
ua.malcev.jonsson_terms(alg, ...) -> list[Term] | None
ua.malcev.gumm_terms(alg, ...) -> list[Term] | None
ua.malcev.nu_term(alg, arity) -> Term | None
ua.malcev.sdmeet_terms(alg) -> list[Term] | None
# ... and other Malcev.java term finders (pixley, semilattice, hagemann_mitschke, weak_majority, ...)
```

Return types match Java: `Term`, `list[Term]`, or `None` when no term exists. Share `ua.limits(...)` and per-call limit kwargs with Areas 3–4.

---

## Area 6 — Terms, equations, and term handling (6A & 6B)

SciPy / SMT-LIB–inspired symbolic layer; **prefix notation only** (UACalc/Java).

```python
x, y, z = ua.vars("x y z")
t = ua.Term("mul(add(x, y), z)")
eq = ua.Eq(t, ua.Term("x"))
assert ua.Equation is ua.Eq
```

- String parsing delegates to Java-aligned parsers (`string_to_term`, etc.).
- **No predefined op helpers** like `ua.dot`.

### 6B — Symbolic operations and algebra operations

To build terms over an algebra’s signature without hard-coding Python callables:

```python
f = ua.op("f", 2)          # symbolic operation symbol, arity 2
ops = A.term_ops()         # mapping name -> symbolic op for each operation of A
t = ua.Term("meet(x, y)", ops=ops)
```

`A.term_ops()` (or `ua.term_ops(A)`) produces symbols compatible with `Term` construction and evaluation on `A`. Algebra **runtime** operations (tables, `intValueAt`, …) convert to term-level symbols through this layer; users may also define new symbolic ops explicitly with `ua.op(name, arity)`.

---

## Module layout

```text
python/uacalc/
  __init__.py
  errors.py
  _bridge.py           # private
  algebra.py
  operation.py
  constructions.py
  free.py
  io.py
  lat.py
  _horner.py
  _label_io.py
  _universe.py
  limits.py
  malcev.py
  terms.py
  py.typed
  examples/
  tests/
```

---

## Implementation roadmap

| Phase | Deliverable | Depends on |
|-------|-------------|------------|
| **0** | Package skeleton: `errors`, `_bridge`, clean `__init__.py`, `py.typed`, Phase 0 tests; this document | — |
| **1** | `Algebra`, `Operation`, I/O hooks | 0 |
| **2** | `ua.product`, `ua.power`, quotients, reducts, operators | 1 |
| **3** | `.sub()`, `.con()`, views, `ua.lat.*`, `.lat()` | 1–2 |
| **4** | `ua.limits`, `free_algebra`, limit kwargs | 0–3 |
| **5** | `Term`, `Eq`, `ua.vars`, `ua.malcev.*`, `ua.op` / `term_ops` | 1–4 |

---

## Testing strategy

| Suite | Purpose |
|-------|---------|
| `python/uacalc/tests/test_uacalc_phase0.py` | Package surface, errors, bridge |
| `python/uacalc/tests/` | Behavioral tests vs Java; **must keep passing** |
| `tests/parity/` | `org.uacalc` shim parity |
| Jython | Golden outputs via `jython_comparison/` |

---

## Packaging notes

- Wheels ship **`uacalc_lib`** (extension) plus pure packages declared in **`[tool.maturin] python-packages`**: **`uacalc`** (public API) and **`org`** (`org.uacalc` shims for parity installs).
- Wheels exclude `python/uacalc/tests/**` and `python/uacalc/examples/**` via **`[tool.maturin] exclude`** (they remain in the git tree and sdist for developers).
- **`uacalc/py.typed`** is included in wheels for PEP 561 typing.

---

## Example — a two-element group and its square

```python
import uacalc as ua

A = ua.Algebra([0, 1], {"add": lambda x, y: (x + y) % 2, "zero": 0}, name="C2")
with ua.limits(timeout=60, max_size=50_000):
    P = A * A
    n_sub = P.sub().cardinality()
    m = ua.malcev.malcev_term(P)
    assert isinstance(m, ua.Term)
    con = P.con()
    comm = con.commutator(con.one(), con.one())
    assert isinstance(comm, ua.lat.Congruence)
```

---

## Change log

| Date | Change |
|------|--------|
| 2026-12-20 | Initial locked-in areas 1–6, six-phase roadmap, Phase 0 scope |
| 2026-12-20 | Callable ops use universe labels; limit translation message rules |
| 2026-12-20 | Review fixes: Malcev term API, FreeAlgebra signature, limits scope semantics, wheel excludes, private bridge |
