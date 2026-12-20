//! Tests for Python bindings in uacalc_lib
//! 
//! These tests verify that the PyO3 bindings work correctly
//! and that Python can properly interact with Rust code.

use pyo3::prelude::*;
use pyo3::conversion::IntoPyObjectExt;
use pyo3::types::PyDict;
use std::ffi::CString;

fn run_py(py: Python<'_>, code: &str) -> PyResult<()> {
    let code = CString::new(code).expect("test script contains interior NUL");
    py.run(&code, None, None)
}

#[test]
fn test_python_module_import() {
    Python::attach(|py| {
        // Test that the module can be imported
        let module = py.import("uacalc_lib").expect("Failed to import uacalc_lib");
        assert!(module.getattr("__name__").is_ok());
    });
}

#[test]
fn test_submodule_imports() {
    Python::attach(|py| {
        let module = py.import("uacalc_lib").expect("Failed to import uacalc_lib");
        
        // Test that all submodules can be imported
        let submodules = [
            "alg", "element", "eq", "example", "fplat", "group", "io", "lat", "terms", "util",
        ];
        
        for submodule_name in &submodules {
            let submodule = module.getattr(*submodule_name)
                .expect(&format!("Failed to import submodule: {}", submodule_name));
            assert!(submodule.getattr("__name__").is_ok());
        }
    });
}

#[test]
fn test_limit_getters_exported() {
    Python::attach(|py| {
        let module = py.import("uacalc_lib").expect("Failed to import uacalc_lib");
        for name in [
            "get_memory_limit",
            "get_element_limit",
            "get_time_limit",
            "resource_limit_kind",
            "ResourceLimitError",
        ] {
            assert!(
                module.hasattr(name).unwrap(),
                "missing uacalc_lib export: {name}"
            );
        }
    });
}

#[test]
fn test_limit_getters_round_trip() {
    Python::attach(|py| {
        run_py(
            py,
            r#"
import uacalc_lib
uacalc_lib.reset_all_limits()
assert uacalc_lib.get_memory_limit() is None
uacalc_lib.set_memory_limit(512)
assert uacalc_lib.get_memory_limit() == 512
uacalc_lib.set_element_limit(7)
assert uacalc_lib.get_element_limit() == 7
uacalc_lib.set_time_limit(1.25)
assert abs(uacalc_lib.get_time_limit() - 1.25) < 1e-9
uacalc_lib.reset_all_limits()
"#,
        )
        .expect("limit getter round-trip script failed");
    });
}

#[test]
fn test_basic_algebra_abstract_operation() {
    Python::attach(|py| {
        run_py(
            py,
            r#"
import uacalc_lib
AbstractOperation = uacalc_lib.alg.AbstractOperation
BasicAlgebra = uacalc_lib.alg.BasicAlgebra

def mul2(args):
    return (args[0] * args[1]) % 4

op = AbstractOperation.from_int_value_at_function("mul", 2, 4, mul2)
alg = BasicAlgebra("Z4", [0, 1, 2, 3], [op])
assert alg.cardinality() == 4
assert alg.operations()[0].int_value_at([2, 3]) == 2
"#,
        )
        .expect("BasicAlgebra + AbstractOperation script failed");
    });
}

#[test]
fn test_basic_algebra_rejects_permuted_value_universe() {
    Python::attach(|py| {
        run_py(
            py,
            r#"
import uacalc_lib as u

def id2(args):
    return args[0]

op = u.alg.AbstractOperation.from_value_at_function("pi0", 2, ["a", "b", "c"], id2)
try:
    u.alg.BasicAlgebra("bad", ["c", "b", "a"], [op])
except ValueError as exc:
  assert "universe must match" in str(exc)
else:
    raise AssertionError("expected ValueError for permuted universe")
"#,
        )
        .expect("permuted universe rejection script failed");
    });
}

#[test]
fn test_memory_management() {
    Python::attach(|py| {
        // Test that memory is properly managed between Rust and Python
        // TODO: Add memory leak tests
    });
}
