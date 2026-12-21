use pyo3::exceptions::{PyKeyboardInterrupt, PyMemoryError, PyTimeoutError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::PyAny;
use std::sync::Once;
use std::time::Duration;
use uacalc::resource::{self, set_signal_hook, UaError};

static SIGNAL_HOOK_ONCE: Once = Once::new();

pyo3::create_exception!(
    uacalc_lib,
    ResourceLimitError,
    PyMemoryError,
    "Cooperative resource limit exceeded (memory or element budget)."
);

fn install_signal_hook() {
    SIGNAL_HOOK_ONCE.call_once(|| {
        set_signal_hook(Some(Box::new(|| {
            Python::attach(|py| py.check_signals().map_err(|_| UaError::Interrupted))
        })));
    });
}

fn resource_limit_py(
    py: Python<'_>,
    kind: &'static str,
    message: String,
    current: Option<u64>,
    limit: Option<u64>,
) -> PyErr {
    let py_err = ResourceLimitError::new_err(message);
    if let Ok(obj) = py_err.value(py).cast::<PyAny>() {
        let _ = obj.setattr("limit_kind", kind);
        let _ = match current {
            Some(v) => obj.setattr("current", v),
            None => obj.setattr("current", py.None()),
        };
        let _ = match limit {
            Some(v) => obj.setattr("limit", v),
            None => obj.setattr("limit", py.None()),
        };
    }
    py_err
}

/// Map [`UaError`] to the appropriate Python exception (PyO3 0.21).
/// Map Rust limit errors surfaced as strings (legacy call sites) to Python exceptions.
pub fn limit_string_to_py(msg: &str, py: Python<'_>) -> PyErr {
    if msg.contains("memory limit") {
        resource_limit_py(py, "memory", msg.to_string(), None, None)
    } else if msg.contains("element limit") {
        resource_limit_py(py, "element", msg.to_string(), None, None)
    } else if msg.contains("computation interrupted") {
        ua_to_py(UaError::Interrupted, py)
    } else if msg.contains("time limit") {
        ua_to_py(UaError::TimeLimit, py)
    } else {
        PyValueError::new_err(msg.to_string())
    }
}

pub fn ua_to_py(err: UaError, py: Python<'_>) -> PyErr {
    match err {
        UaError::Memory { used, limit } => {
            resource_limit_py(py, "memory", err.to_string(), Some(used), Some(limit))
        }
        UaError::ElementLimit { count, limit } => {
            resource_limit_py(py, "element", err.to_string(), Some(count), Some(limit))
        }
        UaError::Interrupted => PyKeyboardInterrupt::new_err("computation interrupted"),
        UaError::TimeLimit => PyTimeoutError::new_err("time limit exceeded"),
        UaError::Message(s) => PyValueError::new_err(s),
    }
}

/// Set the per-thread cooperative memory budget (bytes). Limits are thread-local.
#[pyfunction]
#[pyo3(signature = (limit=None))]
fn set_memory_limit(limit: Option<u64>) -> PyResult<()> {
    install_signal_hook();
    resource::set_memory_limit(limit);
    Ok(())
}

/// Active per-thread memory budget in bytes, or ``None`` when unset (thread-local).
#[pyfunction]
fn get_memory_limit() -> Option<u64> {
    resource::memory_limit()
}

/// Set the per-thread element-count budget. Limits are thread-local.
#[pyfunction]
#[pyo3(signature = (limit=None))]
fn set_element_limit(limit: Option<u64>) -> PyResult<()> {
    install_signal_hook();
    resource::set_element_limit(limit);
    Ok(())
}

/// Active per-thread element-count budget, or ``None`` when unset (thread-local).
#[pyfunction]
fn get_element_limit() -> Option<u64> {
    resource::element_limit()
}

/// Set the per-thread time budget (seconds). Limits are thread-local; each new
/// top-level computation scope restarts the deadline from this duration.
#[pyfunction]
#[pyo3(signature = (seconds=None))]
fn set_time_limit(seconds: Option<f64>) -> PyResult<()> {
    install_signal_hook();
    let dur = seconds.map(Duration::from_secs_f64);
    resource::set_time_limit(dur);
    Ok(())
}

/// Configured per-computation time duration for this thread, or ``None`` when unset.
///
/// This is the limit length, not remaining wall time. Saving and restoring this value
/// for nested ``ua.limits(...)`` re-applies the duration; a new computation scope
/// starts a fresh deadline rather than tracking a shared wall clock.
#[pyfunction]
fn get_time_limit() -> Option<f64> {
    resource::time_limit_secs()
}

#[pyfunction]
fn cancel() -> PyResult<()> {
    resource::request_cancel();
    Ok(())
}

#[pyfunction]
fn clear_cancel() -> PyResult<()> {
    resource::clear_cancel();
    Ok(())
}

#[pyfunction]
fn reset_all_limits() -> PyResult<()> {
    resource::reset_all_limits();
    Ok(())
}

/// Keep the thread-local budget alive across Python preflight and native calls.
#[pyclass(unsendable, module = "uacalc_lib")]
struct ComputationScope {
    guard: Option<resource::ComputationScope>,
}

#[pymethods]
impl ComputationScope {
    #[new]
    fn new() -> Self {
        Self { guard: None }
    }

    fn __enter__(&mut self) -> PyResult<()> {
        if self.guard.is_some() {
            return Err(pyo3::exceptions::PyRuntimeError::new_err(
                "computation scope is already active",
            ));
        }
        self.guard = Some(resource::ComputationScope::enter_with_timeout_cap());
        Ok(())
    }

    fn __exit__(
        &mut self,
        _ty: &Bound<'_, PyAny>,
        _value: &Bound<'_, PyAny>,
        _traceback: &Bound<'_, PyAny>,
    ) {
        self.guard = None;
    }
}

/// Cooperative limit poll for long pure-Python loops (org.uacalc term tables).
#[pyfunction]
fn checkpoint(py: Python<'_>) -> PyResult<()> {
    resource::checkpoint().map_err(|e| ua_to_py(e, py))
}

/// Fast cancel-only poll for tight Python loops between full checkpoints.
#[pyfunction]
fn poll_cancel(py: Python<'_>) -> PyResult<()> {
    resource::poll_cancel().map_err(|e| ua_to_py(e, py))
}

#[pyfunction]
fn checkpoint_force(py: Python<'_>) -> PyResult<()> {
    resource::checkpoint_force().map_err(|e| ua_to_py(e, py))
}

/// Return ``memory`` or ``element`` for [`ResourceLimitError`]; ``None`` otherwise.
#[pyfunction]
fn resource_limit_kind(exc: &Bound<'_, PyAny>) -> Option<String> {
    if !exc.is_instance_of::<ResourceLimitError>() {
        return None;
    }
    exc.getattr("limit_kind")
        .ok()
        .and_then(|kind| kind.extract::<String>().ok())
}

pub fn register(py: Python<'_>, m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<ComputationScope>()?;
    install_signal_hook();
    m.add("ResourceLimitError", py.get_type::<ResourceLimitError>())?;
    m.add_function(wrap_pyfunction!(set_memory_limit, m)?)?;
    m.add_function(wrap_pyfunction!(get_memory_limit, m)?)?;
    m.add_function(wrap_pyfunction!(set_element_limit, m)?)?;
    m.add_function(wrap_pyfunction!(get_element_limit, m)?)?;
    m.add_function(wrap_pyfunction!(set_time_limit, m)?)?;
    m.add_function(wrap_pyfunction!(get_time_limit, m)?)?;
    m.add_function(wrap_pyfunction!(cancel, m)?)?;
    m.add_function(wrap_pyfunction!(clear_cancel, m)?)?;
    m.add_function(wrap_pyfunction!(reset_all_limits, m)?)?;
    m.add_function(wrap_pyfunction!(checkpoint, m)?)?;
    m.add_function(wrap_pyfunction!(poll_cancel, m)?)?;
    m.add_function(wrap_pyfunction!(checkpoint_force, m)?)?;
    m.add_function(wrap_pyfunction!(resource_limit_kind, m)?)?;
    Ok(())
}
