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
                                      │ uacalc._bridge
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

**Transition (immediate):** `python/uacalc/__init__.py` no longer does `from uacalc_lib import *`. Legacy code that relied on that re-export should use `import uacalc_lib` explicitly. `org.uacalc` is not deprecated.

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

`MemoryLimitError` and `SizeLimitError` subclass `MemoryError` so existing `org.uacalc` patterns such as `except MemoryError:` continue to work when shims are updated to wrap `uacalc` calls.

`uacalc._bridge.translate_lib_exception` maps exceptions whose message contains `memory limit`, `element limit`, or `time limit` (substring match, same wording as `uacalc_lib/src/resource.rs`). Plain `MemoryError` / `TimeoutError` without those phrases are left unchanged so interpreter OOM and unrelated timeouts are not mislabeled. `ValueError` carrying limit messages is translated the same way. Phase 0 exports `get_lib`, `lib_available`, and `lib_call` as an explicit escape hatch; later phases will route `org.uacalc` shims through the same translator.

---

## Area 1 — Algebra and operation construction (1A & 1B)

### `Algebra`

Primary typed wrapper around `uacalc_lib.alg.BasicAlgebra` (and related algebra types where needed).

```python
import uacalc as ua

# Universe is a sequence of labels (any hashable / comparable labels; stored as indices internally).
A = ua.Algebra(
    universe=[0, 1, 2],
    ops={
        "meet": [[0, 0, 0], [0, 1, 1], [0, 1, 2]],  # table: row-major, universe order
        "join": lambda x, y: max(x, y),
    },
    name="M3",
)
```

**Constructor overload:**

```python
def Algebra(
    universe: Sequence[Any],
    ops: Mapping[str, Callable[..., Any] | Mapping[tuple[Any, ...], Any] | Sequence[Sequence[Any]]]
        | Sequence[Operation],
    *,
    name: str | None = None,
) -> Algebra: ...
```

- **`ops` as `dict`:** Values may be:
  - **Callable** — arity inferred from signature; called with **universe labels** (not raw indices). Arguments and results use the same label type as `universe`; the implementation maps labels to indices once at construction time.
  - **`dict`** — sparse representation: keys are argument tuples in universe order.
  - **Table** — nested sequences; indices follow **`universe` order** (same as `.ua` files).
- **`ops` as `list[Operation]`:** Explicit operation objects (see below).

Properties / methods (non-exhaustive; Phase 1+): `.name`, `.universe`, `.cardinality()`, `.arity`, `.__call__` / `.op(name)`, compatibility with `AlgebraIO` round-trips via bridge.

### `Operation`

```python
class Operation:
    @staticmethod
    def from_func(name: str, func: Callable[..., Any], arity: int | None = None) -> Operation: ...

    @staticmethod
    def from_table(name: str, table: Sequence[Sequence[Any]], arity: int | None = None) -> Operation: ...

    @staticmethod
    def from_dict(name: str, mapping: Mapping[tuple[Any, ...], Any], arity: int) -> Operation: ...
```

Factories build `uacalc_lib` operations without exposing PyO3 types in user code.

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
# ... plus Java-aligned names where they differ only cosmetically
```

**Algebraic operators** (sugar on `Algebra`):

```python
A * B          # ua.product(A, B)
A ** n         # ua.power(A, n)
A / theta      # ua.quotient(A, theta)  — theta a congruence or partition-like view
```

**Convenience methods** on `Algebra` mirror common UACalc entry points (e.g. `.subalgebra(generators)`, `.power(n)`) and delegate to the same implementations as the functions above (no duplicated semantics).

---

## Area 3 — Analysis tools and lattices (3B)

### Subalgebra and congruence lattices as views

```python
lat_sub = A.sub()   # -> SubalgebraLattice view (lazy, not a full materialized list)
lat_con = A.con()   # -> CongruenceLattice view
```

Views are lightweight handles on the underlying algebra; expensive work runs only when iterated or when cardinalities / filters are requested.

### Standalone lattice tools

```python
ua.lat.join_irreducibles(L)
ua.lat.congruence_representatives(A, ...)
# other lattice helpers that do not belong on Algebra directly
```

### `.lat()` — single lattice `Algebra` representation

```python
G = A.sub().lat()   # lattice whose elements are labels for subalgebra lattice elements
H = A.con().lat()   # same for congruence lattice
```

`.lat()` produces a plain `Algebra` suitable for lattice-specific methods (`join`, `meet`, drawing hooks) without duplicating API between `.sub()` and `.con()` view types. View objects implement `.lat()`; lattice algorithms live on the converted `Algebra` or under `ua.lat.*`.

---

## Area 4 — Free algebras and limits (4B)

### Context manager

```python
with ua.limits(timeout=30.0, memory_mb=2048, max_size=10_000):
    F = ua.free_algebra(similarity, generators)
    card = F.sub().cardinality()
```

**Parameters (defaults apply outside the manager too):**

| Parameter | Maps to `uacalc_lib` |
|-----------|----------------------|
| `timeout` | `set_time_limit(seconds)` |
| `memory_mb` | `set_memory_limit(bytes)` |
| `max_size` | `set_element_limit(n)` |

### Direct kwargs

Any function that can hit limits accepts optional `timeout=`, `memory_mb=`, `max_size=` and installs thread-local limits for that call via the same helper used by the context manager.

### Exceptions

Limit violations raise `TimeLimitError`, `MemoryLimitError`, or `SizeLimitError`. Cooperative `cancel()` remains available on the bridge to `uacalc_lib` for advanced use.

---

## Area 5 — Malcev and expensive derived computations (5A)

Flat namespace:

```python
ua.malcev.commutator(x, y, A, ...)
ua.malcev.derived_length(A, ...)
ua.malcev.central_series(A, ...)  # -> list[Term] | None per Java semantics
```

- Returns mirror Java: `Term`, `list[Term]`, or `None` where appropriate.
- Share `ua.limits(...)` and per-call limit kwargs with Areas 3–4.

---

## Area 6 — Terms, equations, and term handling (6A & 6B)

SciPy / SMT-LIB–inspired symbolic layer; **prefix notation only** (UACalc/Java), no custom infix parser in core.

```python
x, y, z = ua.vars("x y z")
t = ua.Term("mul(add(x, y), z)")   # parsed with UACalc prefix rules
eq = ua.Eq(t, ua.Term("x"))
same = ua.Equation  # alias for Eq
```

- **No predefined op helpers** like `ua.dot` — use algebra operations converted to term operations, or define symbolic operations explicitly.
- String parsing delegates to existing `uacalc_lib` / Java-aligned parsers (`string_to_term`, etc.).
- `Term` supports prefix string form for display and `str()` consistent with UACalc.

---

## Module layout (target)

```text
python/uacalc/
  __init__.py          # public exports, version
  errors.py
  _bridge.py           # uacalc_lib import + exception translation (private)
  algebra.py           # Phase 1
  operation.py         # Phase 1
  constructions.py     # Phase 2
  lattice.py           # Phase 3 views + .lat()
  lat/                 # Phase 3 standalone lattice functions
  limits.py            # Phase 4
  malcev.py            # Phase 5
  terms.py             # Phase 5 Term, Eq, vars, parsing
  py.typed
```

---

## Implementation roadmap

| Phase | Deliverable | Depends on |
|-------|-------------|------------|
| **0** | Package skeleton: `errors`, `_bridge`, clean `__init__.py`, `py.typed`, Phase 0 tests; this document | — |
| **1** | `Algebra`, `Operation`, I/O hooks, basic table/func ops | 0 |
| **2** | `ua.product`, `ua.power`, quotients, reducts, operators `*`, `**`, `/` | 1 |
| **3** | `.sub()`, `.con()`, views, `ua.lat.*`, `.lat()` | 1–2 |
| **4** | `ua.limits`, free algebras, limit kwargs on lattice/closure entry points | 0–3 |
| **5** | `Term`, `Eq`, `ua.vars`, `ua.malcev.*` | 1–4 |

Phases are intended to merge as focused PRs; Rust primitives may land in parallel in `uacalc_lib` without changing `org.uacalc` behavior.

---

## Testing strategy

| Suite | Purpose |
|-------|---------|
| `python/uacalc/tests/test_uacalc_phase0.py` | Package surface, errors, bridge |
| `python/uacalc/tests/` (existing) | Behavioral tests vs Java wrappers; **must keep passing** |
| `tests/parity/` | `org.uacalc` shim parity |
| Jython (`~/jython`, JDK 11) | Golden outputs via `jython_comparison/` |

New `uacalc` API tests should compare against `org.uacalc` or Java CLI where semantics are established, not reinvent expectations.

---

## Packaging notes

- **`py.typed`** marks `uacalc` as PEP 561 typed; included in wheels via maturin `python-source = "python"`.
- Wheel module name remains `uacalc_lib` (extension); pure `uacalc` ships in the same distribution.

---

## Examples (end-state sketch)

```python
import uacalc as ua

x, y = ua.vars("x y")
L = ua.Algebra(universe=[0, 1, 2, 3], ops={...})

with ua.limits(timeout=60, max_size=50_000):
    P = L * L
    n_sub = P.sub().cardinality()
    comm = ua.malcev.commutator(x, y, P)

    G = P.con().lat()
    print(G.cardinality())
```

---

## Change log

| Date | Change |
|------|--------|
| 2026-12-20 | Initial locked-in areas 1–6, error model, six-phase roadmap, Phase 0 scope |
| 2026-12-20 | Callable ops use universe labels; limit translation requires message markers |