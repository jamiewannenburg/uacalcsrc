use std::sync::Arc;

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::conversion::IntoPyObjectExt;
use pyo3::types::PyBool;

/// Stable Python-facing labels for a dense Rust universe `0..n`.
///
/// The Rust core never owns Python objects. Bindings share this sidecar across
/// algebra and operation wrappers so algorithms use integers while values
/// crossing the Python boundary retain their original representation.
#[derive(Clone, Debug)]
pub(crate) struct PyUniverseMap {
    labels: Arc<Vec<Py<PyAny>>>,
}

impl PyUniverseMap {
    pub(crate) fn from_objects(
        py: Python<'_>,
        labels: Vec<Py<PyAny>>,
        deduplicate: bool,
    ) -> PyResult<Self> {
        if !deduplicate {
            return Ok(Self {
                labels: Arc::new(labels),
            });
        }

        let mut unique = Vec::with_capacity(labels.len());
        for label in labels {
            let duplicate = unique
                .iter()
                .try_fold(false, |found, existing: &Py<PyAny>| {
                    if found {
                        Ok(true)
                    } else {
                        label.bind(py).eq(existing.bind(py))
                    }
                })?;
            if !duplicate {
                unique.push(label);
            }
        }
        Ok(Self {
            labels: Arc::new(unique),
        })
    }

    pub(crate) fn len(&self) -> usize {
        self.labels.len()
    }

    pub(crate) fn is_empty(&self) -> bool {
        self.labels.is_empty()
    }

    pub(crate) fn labels(&self) -> &[Py<PyAny>] {
        self.labels.as_slice()
    }

    pub(crate) fn labels_owned(&self) -> Vec<Py<PyAny>> {
        self.labels.as_ref().clone()
    }

    pub(crate) fn is_dense_integer_identity(&self, py: Python<'_>) -> bool {
        self.labels.iter().enumerate().all(|(index, label)| {
            let obj = label.bind(py);
            // PyO3 extracts Python bool as i32 (`True` -> 1, `False` -> 0).
            // Bool universes must keep their element map so labels stay bools.
            if obj.is_instance_of::<PyBool>() {
                return false;
            }
            matches!(
                obj.extract::<i32>(),
                Ok(value) if value == index as i32
            )
        })
    }

    pub(crate) fn element(&self, index: usize) -> Option<Py<PyAny>> {
        self.labels.get(index).cloned()
    }

    pub(crate) fn element_or_error(
        &self,
        index: i32,
        context: &str,
    ) -> PyResult<Py<PyAny>> {
        if index < 0 {
            return Err(PyValueError::new_err(format!(
                "{} index {} is negative",
                context, index
            )));
        }
        self.element(index as usize).ok_or_else(|| {
            PyValueError::new_err(format!(
                "{} index {} is out of range [0, {})",
                context,
                index,
                self.len()
            ))
        })
    }

    pub(crate) fn index_of(
        &self,
        py: Python<'_>,
        value: &Bound<'_, PyAny>,
    ) -> PyResult<Option<usize>> {
        for (index, label) in self.labels.iter().enumerate() {
            if value.eq(label.bind(py))? {
                return Ok(Some(index));
            }
        }
        Ok(None)
    }

    pub(crate) fn equals(
        &self,
        py: Python<'_>,
        other: &Self,
    ) -> PyResult<bool> {
        if self.len() != other.len() {
            return Ok(false);
        }
        for (left, right) in self.labels.iter().zip(other.labels.iter()) {
            if !left.bind(py).eq(right.bind(py))? {
                return Ok(false);
            }
        }
        Ok(true)
    }
}
