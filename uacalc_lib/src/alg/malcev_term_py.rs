//! Shared helpers: map Rust ``Term`` results to Python term objects.

use pyo3::prelude::*;
use pyo3::exceptions::PyValueError;
use uacalc::terms::Term;

use crate::alg::convert::term_to_py;

pub(crate) fn optional_term_to_py(
    py: Python<'_>,
    result: Result<Option<Box<dyn Term>>, String>,
) -> PyResult<Option<Py<PyAny>>> {
    match result {
        Ok(Some(term)) => Ok(Some(term_to_py(py, term.as_ref())?)),
        Ok(None) => Ok(None),
        Err(e) => Err(PyValueError::new_err(e)),
    }
}

pub(crate) fn optional_term_list_to_py(
    py: Python<'_>,
    result: Result<Option<Vec<Box<dyn Term>>>, String>,
) -> PyResult<Option<Vec<Py<PyAny>>>> {
    match result {
        Ok(Some(terms)) => {
            let mut out = Vec::with_capacity(terms.len());
            for term in terms {
                out.push(term_to_py(py, term.as_ref())?);
            }
            Ok(Some(out))
        }
        Ok(None) => Ok(None),
        Err(e) => Err(PyValueError::new_err(e)),
    }
}