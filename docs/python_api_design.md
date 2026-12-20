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

Private `uacalc._bridge.translate_lib_exception` applies only to **`MemoryError`**, **`TimeoutError`**, and **`ValueError`**, checking message substrings in the same order as `limit_string_to_py` in `uacalc_lib/src/resource.rs`: `memory limit` → `element limit` → `time limit`. Other exception types (e.g. `KeyError`, `FileNotFoundError`) are never translated, even if the message contains those words.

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
        ops: Mapping[str, Callable[..., Any] | Mapping[tuple[Any, ...], Any] | Any | Sequence[Any]],
        *,
        name: str | None = None,
    ) -> None: ...
```

- **`ops` as `dict`:** Values may be:
  - **Callable** — called with **universe labels**; maps labels ↔ indices at construction time.
  - **`dict`** — sparse representation: keys are argument label tuples.
  - **Table** — nested sequences for arity ≥ 2; **unary** ops use a **flat** sequence of length `|A|`; **nullary** (constant) ops use a **scalar** value in the universe (or constructible label).
  - Indices in tables follow **`universe` order** (same as `.ua` files).
- **`ops` as `list[Operation]`:** Explicit operation objects (see below).

Universe elements must be **pairwise distinct** and **hashable**. Properties / methods (Phase 1+): `.name`, `.universe`, `.cardinality()`, `.op(name)`, I/O round-trips via bridge.

### `Operation`

```python
class Operation:
    @staticmethod
    def from_func(
        name: str,
        universe: Sequence[Any],
        func: Callable[..., Any],
        *,
        arity: int | None = None,
    ) -> Operation: ...

    @staticmethod
    def from_table(
        name: str,
        universe: Sequence[Any],
        table: Sequence[Any],
        *,
        arity: int | None = None,
    ) -> Operation: ...

    @staticmethod
    def from_dict(
        name: str,
        universe: Sequence[Any],
        mapping: Mapping[tuple[Any, ...], Any],
        *,
        arity: int,
    ) -> Operation: ...
```

`universe` (or an explicit `size: int` when labels are `range(n)`) is required so tables and callables align with the parent algebra. **`arity` must be supplied** when it cannot be inferred (builtins like `max`, `*args` callables, or ambiguous tables). Factories build `uacalc_lib` operations without exposing PyO3 types in user code.

---

## Area 2 — Universal algebra constructions (2C & 2A)

**Functional constructors** (top-level module functions, also available as `ua.*`):

```python
ua.product(A, B, *others, name=None) -> Algebra
ua.power(A, n: int, name=None) -> Algebra
ua.subalgebra(A, generators, ...) -> Algebra
ua.quotient(A, congruence) -> Algebra
ua.reduct(A, ops) -> Algebra
ua.subdirect_product(A, B, ...) -> Algebra
ua.homomorphic_image(A, phi, ...) -> Algebra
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
lat_sub = A.sub()   # -> SubalgebraLattice view
lat_con = A.con()   # -> CongruenceLattice view
```

### Standalone lattice tools

```python
ua.lat.join_irreducibles(L)
ua.lat.congruence_representatives(A, ...)
```

### `.lat()` — single lattice `Algebra` representation

```python
G = A.sub().lat()
H = A.con().lat()
```

`.lat()` produces a plain `Algebra` whose elements label lattice nodes, so lattice algorithms are not duplicated across `.sub()` and `.con()` view types.

---

## Area 4 — Free algebras and limits (4B)

### Free algebra

Matches UACalc: **`FreeAlgebra(SmallAlgebra alg, int num_gens)`** — the free algebra in the variety generated by **`alg`**, with **`num_gens`** generators (not a bare similarity type).

```python
F = ua.free_algebra(A, num_gens=3)
# optional UACalc flags:
F = ua.free_algebra(
    A, 3, name=None, make_universe=True, thin_generators=False, decompose=False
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

**Semantics (`ComputationScope::enter` in `src/resource.rs`):** When a top-level guarded computation starts and `scope_depth` is zero, counters (`memory_used`, `element_count`) and the wall-clock **deadline** are **reset**. Each such entry gets a fresh `timeout` (so `timeout=30` is **per call**, not one shared bucket for the whole `with` block unless the implementation explicitly accumulates). Nested scopes share the same budget and do not re-reset. On context-manager **exit**, limit knobs are **restored** to their prior thread-local values (requires limit getters from the Rust side; see Track B / PR #118).

**Outside the context manager:** Unset parameters mean “no limit” for that dimension (same as `None` passed to `set_*_limit` today), unless a caller passes per-call `timeout=` / `memory_mb=` / `max_size=` kwargs on a specific API entry point.

**Cancel:** `uacalc_lib.cancel()` sets the global cooperative flag; polling raises **`KeyboardInterrupt`** with message `computation interrupted` (not `uacalc` limit types).

### Direct kwargs

Functions that run guarded computations accept optional `timeout=`, `memory_mb=`, `max_size=` for that call.

### Exceptions

Limit violations from the `uacalc` API raise `TimeLimitError`, `MemoryLimitError`, or `SizeLimitError`.

---

## Area 5 — Malcev and expensive derived computations (5A)

Flat namespace **`ua.malcev.*`**, mirroring static methods on **`org.uacalc.alg.Malcev`** (term finders on a `SmallAlgebra`). These are **not** congruence-lattice operators: e.g. **`CongruenceLattice.commutator(S, T)`** remains on the lattice API and returns a **`Partition`**, not a `Term`.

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
Equation = Eq  # alias
```

- String parsing delegates to Java-aligned parsers (`string_to_term`, etc.).
- **No predefined op helpers** like `ua.dot`.

### 6B — Symbolic operations and algebra operations

To build terms over an algebra’s signature without hard-coding Python callables:

```python
f = ua.op("f", 2)          # symbolic operation symbol, arity 2
ops = A.term_ops()         # mapping name -> symbolic op for each operation of A
t = ua.Term("f(x, y)", ops=ops)
```

`A.term_ops()` (or `ua.term_ops(A)`) produces symbols compatible with `Term` construction and evaluation on `A`. Algebra **runtime** operations (tables, `intValueAt`, …) convert to term-level symbols through this layer; users may also define new symbolic ops explicitly with `ua.op(name, arity)`.

---

## Module layout (target)

```text
python/uacalc/
  __init__.py
  errors.py
  _bridge.py           # private
  algebra.py
  operation.py
  constructions.py
  free.py
  lattice.py
  lat/
  limits.py
  malcev.py
  terms.py
  py.typed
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
- **`uacalc/tests`** and **`uacalc/examples`** are excluded from wheels via **`[tool.maturin] exclude`** (they remain in the git tree and sdist for developers).
- **`uacalc/py.typed`** is included in wheels for PEP 561 typing.

---

## Examples (end-state sketch)

```python
import uacalc as ua

L = ua.Algebra(universe=[0, 1, 2], ops={...}, name="C3")

with ua.limits(timeout=60, max_size=50_000):
    P = L * L
    n_sub = P.sub().cardinality()
    m = ua.malcev.malcev_term(P.small_algebra())

    theta = P.con()
    part = theta.commutator(S, T)  # Partition on congruence lattice, not ua.malcev
```

---

## Change log

| Date | Change |
|------|--------|
| 2026-12-20 | Initial locked-in areas 1–6, six-phase roadmap, Phase 0 scope |
| 2026-12-20 | Callable ops use universe labels; limit translation message rules |
| 2026-12-20 | Review fixes: Malcev term API, FreeAlgebra signature, limits scope semantics, wheel excludes, private bridge |