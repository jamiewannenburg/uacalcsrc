/* malcev.rs - Python bindings for Malcev functions
 *
 * This module provides Python bindings for all the Malcev static functions.
 */

use pyo3::prelude::*;
use pyo3::conversion::IntoPyObjectExt;
use pyo3::exceptions::{PyIndexError, PyTypeError, PyValueError};
use pyo3::types::PyAny;
use pyo3::Bound;
use std::collections::BTreeSet;
use crate::alg::PyBasicAlgebra;
use crate::alg::algebra_extract::{extract_basic_algebra, extract_boxed_small_algebra};
use crate::alg::convert::{
    extract_int_array, extract_int_arrays, optional_term_list_to_py, optional_term_to_py,
    run_term_computation,
};
use crate::util::PyIntArray;
use uacalc::alg::malcev;
use uacalc::resource::UaError;
use uacalc::util::int_array::{IntArray, IntArrayTrait};

/// Python module for Malcev functions.
///
/// Since all Malcev methods are static functions in Java, we expose them
/// as module-level functions in Python.
pub fn register_malcev_functions(_py: Python, m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(malcev_term, m)?)?;
    m.add_function(wrap_pyfunction!(majority_term, m)?)?;
    m.add_function(wrap_pyfunction!(minority_term, m)?)?;
    m.add_function(wrap_pyfunction!(pixley_term, m)?)?;
    m.add_function(wrap_pyfunction!(nu_term, m)?)?;
    m.add_function(wrap_pyfunction!(nu_term_idempotent, m)?)?;
    m.add_function(wrap_pyfunction!(weak_nu_term, m)?)?;
    m.add_function(wrap_pyfunction!(weak_majority_term, m)?)?;
    m.add_function(wrap_pyfunction!(semilattice_term, m)?)?;
    m.add_function(wrap_pyfunction!(difference_term, m)?)?;
    m.add_function(wrap_pyfunction!(jonsson_terms, m)?)?;
    m.add_function(wrap_pyfunction!(hagemann_mitschke_terms, m)?)?;
    m.add_function(wrap_pyfunction!(gumm_terms, m)?)?;
    m.add_function(wrap_pyfunction!(join_term, m)?)?;
    m.add_function(wrap_pyfunction!(sd_meet_terms, m)?)?;
    m.add_function(wrap_pyfunction!(sd_path, m)?)?;
    m.add_function(wrap_pyfunction!(sd_terms, m)?)?;
    m.add_function(wrap_pyfunction!(markovic_mckenzie_siggers_taylor_term, m)?)?;
    m.add_function(wrap_pyfunction!(weak_3_edge_term, m)?)?;
    m.add_function(wrap_pyfunction!(is_congruence_dist_idempotent, m)?)?;
    m.add_function(wrap_pyfunction!(is_congruence_modular_idempotent, m)?)?;
    m.add_function(wrap_pyfunction!(congruence_modular_variety, m)?)?;
    m.add_function(wrap_pyfunction!(jonsson_level, m)?)?;
    m.add_function(wrap_pyfunction!(local_distributivity_level, m)?)?;
    m.add_function(wrap_pyfunction!(local_distributivity_level_alg, m)?)?;
    m.add_function(wrap_pyfunction!(day_quadruple, m)?)?;
    m.add_function(wrap_pyfunction!(find_day_quadruple_in_square, m)?)?;
    m.add_function(wrap_pyfunction!(sd_meet_idempotent, m)?)?;
    m.add_function(wrap_pyfunction!(cyclic_term_idempotent, m)?)?;
    m.add_function(wrap_pyfunction!(primality_terms, m)?)?;
    m.add_function(wrap_pyfunction!(fixed_k_edge_term, m)?)?;
    m.add_function(wrap_pyfunction!(fixed_k_qwnu, m)?)?;
    m.add_function(wrap_pyfunction!(jonsson_level_path, m)?)?;
    m.add_function(wrap_pyfunction!(gumm_level_path, m)?)?;
    m.add_function(wrap_pyfunction!(hagemann_mitschke_level_path, m)?)?;
    m.add_function(wrap_pyfunction!(jonsson_level_aux, m)?)?;
    m.add_function(wrap_pyfunction!(nu_term_idempotent_bad, m)?)?;
    m.add_function(wrap_pyfunction!(fixed_k_edge_idempotent, m)?)?;
    m.add_function(wrap_pyfunction!(fixed_k_perm_idempotent, m)?)?;
    m.add_function(wrap_pyfunction!(perm_level_idempotent, m)?)?;
    m.add_function(wrap_pyfunction!(sd_idempotent, m)?)?;
    m.add_function(wrap_pyfunction!(cp_idempotent, m)?)?;
    m.add_function(wrap_pyfunction!(cube_term_blocker_idempotent, m)?)?;
    m.add_function(wrap_pyfunction!(type_set_idempotent, m)?)?;
    m.add_function(wrap_pyfunction!(types_in_sof_a_idempotent, m)?)?;
    m.add_function(wrap_pyfunction!(types_in_sof_a_strictly_simple_idempotent, m)?)?;
    m.add_function(wrap_pyfunction!(types_in_sof_a_i_robust_decompdempotent, m)?)?;
    m.add_function(wrap_pyfunction!(omitted_ideal_idempotent, m)?)?;

    Ok(())
}

fn ua_err_to_py(e: UaError) -> PyErr {
    PyValueError::new_err(e.to_string())
}

fn btree_set_to_py(py: Python<'_>, set: BTreeSet<i32>) -> PyResult<Py<PyAny>> {
    let py_set = pyo3::types::PySet::empty(py)?;
    for v in set {
        py_set.add(v)?;
    }
    Ok(py_set.into())
}

/// Find a Malcev term for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check (BasicAlgebra)
///
/// # Returns
/// The Malcev term if one exists, None otherwise
#[pyfunction]
fn malcev_term(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<Option<Py<PyAny>>> {
    let inner = algebra.inner.clone();
    optional_term_to_py(py, move || malcev::malcev_term(&inner))
}

/// Find a majority term for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check (BasicAlgebra)
///
/// # Returns
/// The majority term if one exists, None otherwise
#[pyfunction]
fn majority_term(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<Option<Py<PyAny>>> {
    let inner = algebra.inner.clone();
    optional_term_to_py(py, move || malcev::majority_term(&inner))
}

/// Find a minority term for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check (BasicAlgebra)
///
/// # Returns
/// The minority term if one exists, None otherwise
#[pyfunction]
fn minority_term(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<Option<Py<PyAny>>> {
    let inner = algebra.inner.clone();
    optional_term_to_py(py, move || malcev::minority_term(&inner))
}

/// Find a Pixley term for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check (BasicAlgebra)
///
/// # Returns
/// The Pixley term if one exists, None otherwise
#[pyfunction]
fn pixley_term(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<Option<Py<PyAny>>> {
    let inner = algebra.inner.clone();
    optional_term_to_py(py, move || malcev::pixley_term(&inner))
}

/// Find a near unanimity term of the given arity.
///
/// # Arguments
/// * `algebra` - The algebra to check (BasicAlgebra)
/// * `arity` - The arity of the NU term
///
/// # Returns
/// The NU term if one exists, None otherwise
#[pyfunction]
fn nu_term(py: Python<'_>, algebra: &PyBasicAlgebra, arity: usize) -> PyResult<Option<Py<PyAny>>> {
    let inner = algebra.inner.clone();
    optional_term_to_py(py, move || malcev::nu_term(&inner, arity))
}

/// Test if an idempotent algebra has an NU term of the given arity.
///
/// # Arguments
/// * `algebra` - The idempotent algebra to check
/// * `arity` - The arity of the NU term
///
/// # Returns
/// True if the algebra has an NU term, False otherwise
#[pyfunction]
fn nu_term_idempotent(algebra: &PyBasicAlgebra, arity: usize) -> PyResult<bool> {
    match malcev::nu_term_idempotent(&algebra.inner, arity) {
        Ok(result) => Ok(result),
        Err(e) => Err(PyValueError::new_err(e)),
    }
}

/// Find a weak near unanimity term of the given arity.
///
/// # Arguments
/// * `algebra` - The algebra to check
/// * `arity` - The arity of the weak NU term
///
/// # Returns
/// The weak NU term if one exists, None otherwise
#[pyfunction]
fn weak_nu_term(py: Python<'_>, algebra: &PyBasicAlgebra, arity: usize) -> PyResult<Option<Py<PyAny>>> {
    let inner = algebra.inner.clone();
    optional_term_to_py(py, move || malcev::weak_nu_term(&inner, arity))
}

/// Find a weak majority term for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check (BasicAlgebra)
///
/// # Returns
/// The weak majority term if one exists, None otherwise
#[pyfunction]
#[pyo3(signature = (algebra, is_idempotent=None))]
fn weak_majority_term(
    py: Python<'_>,
    algebra: &PyBasicAlgebra,
    is_idempotent: Option<bool>,
) -> PyResult<Option<Py<PyAny>>> {
    let inner = algebra.inner.clone();
    match is_idempotent {
        Some(flag) => optional_term_to_py(py, move || {
            malcev::weak_majority_term_with_idempotent(&inner, flag)
        }),
        None => optional_term_to_py(py, move || malcev::weak_majority_term(&inner)),
    }
}

/// Find a semilattice term for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check (BasicAlgebra)
///
/// # Returns
/// The semilattice term if one exists, None otherwise
#[pyfunction]
fn semilattice_term(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<Option<Py<PyAny>>> {
    let inner = algebra.inner.clone();
    optional_term_to_py(py, move || malcev::semilattice_term(&inner))
}

/// Find a difference term for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check
///
/// # Returns
/// The difference term if one exists, None otherwise
#[pyfunction]
fn difference_term(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<Option<Py<PyAny>>> {
    let inner = algebra.inner.clone();
    optional_term_to_py(py, move || malcev::difference_term(&inner))
}

/// Find Jonsson terms for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check (BasicAlgebra)
///
/// # Returns
/// List of Jonsson terms if they exist, None otherwise
#[pyfunction]
#[pyo3(signature = (algebra, alvin_variant=false))]
fn jonsson_terms(
    py: Python<'_>,
    algebra: &PyBasicAlgebra,
    alvin_variant: bool,
) -> PyResult<Option<Vec<Py<PyAny>>>> {
    let inner = algebra.inner.clone();
    optional_term_list_to_py(py, move || {
        malcev::jonsson_terms_with_variant(&inner, alvin_variant)
    })
}

/// Find Hagemann-Mitschke terms for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check (BasicAlgebra)
///
/// # Returns
/// List of Hagemann-Mitschke terms if they exist, None otherwise
#[pyfunction]
fn hagemann_mitschke_terms(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<Option<Vec<Py<PyAny>>>> {
    let inner = algebra.inner.clone();
    optional_term_list_to_py(py, move || malcev::hagemann_mitschke_terms(&inner))
}

/// Find Gumm terms for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check
///
/// # Returns
/// List of Gumm terms if they exist, None otherwise
#[pyfunction]
fn gumm_terms(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<Option<Vec<Py<PyAny>>>> {
    let inner = algebra.inner.clone();
    optional_term_list_to_py(py, move || malcev::gumm_terms(&inner))
}

/// Get a join term (Kearnes-Kiss) for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check (BasicAlgebra)
///
/// # Returns
/// The join term if one exists, None otherwise
#[pyfunction]
fn join_term(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<Option<Py<PyAny>>> {
    let inner = algebra.inner.clone();
    optional_term_to_py(py, move || malcev::join_term(&inner))
}

/// Find SD-meet terms for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check
///
/// # Returns
/// List of SD-meet terms if they exist, None otherwise
#[pyfunction]
fn sd_meet_terms(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<Option<Vec<Py<PyAny>>>> {
    let inner = algebra.inner.clone();
    optional_term_list_to_py(py, move || malcev::sd_meet_terms(&inner))
}

/// Find SD terms for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check (BasicAlgebra)
///
/// # Returns
/// List of SD terms if they exist, None otherwise
#[pyfunction]
fn sd_terms(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<Option<Vec<Py<PyAny>>>> {
    let inner = algebra.inner.clone();
    optional_term_list_to_py(py, move || malcev::sd_terms(&inner))
}

/// Find the Markovic-McKenzie-Siggers-Taylor term for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check (BasicAlgebra)
///
/// # Returns
/// The MMST term if one exists, None otherwise
#[pyfunction]
fn markovic_mckenzie_siggers_taylor_term(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<Option<Py<PyAny>>> {
    let inner = algebra.inner.clone();
    optional_term_to_py(py, move || malcev::markovic_mckenzie_siggers_taylor_term(&inner))
}

/// Find a weak 3-edge term for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check
///
/// # Returns
/// The weak 3-edge term if one exists, None otherwise
#[pyfunction]
fn weak_3_edge_term(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<Option<Py<PyAny>>> {
    let inner = algebra.inner.clone();
    optional_term_to_py(py, move || malcev::weak_3_edge_term(&inner))
}

/// Test if an idempotent algebra is congruence distributive.
///
/// # Arguments
/// * `algebra` - The idempotent algebra to check
///
/// # Returns
/// True if the algebra is congruence distributive, False otherwise
#[pyfunction]
fn is_congruence_dist_idempotent(algebra: &PyBasicAlgebra) -> PyResult<bool> {
    match malcev::is_congruence_dist_idempotent(&algebra.inner) {
        Ok(result) => Ok(result),
        Err(e) => Err(PyValueError::new_err(e)),
    }
}

/// Test if an idempotent algebra is congruence modular.
///
/// # Arguments
/// * `algebra` - The idempotent algebra to check
///
/// # Returns
/// True if the algebra is congruence modular, False otherwise
#[pyfunction]
fn is_congruence_modular_idempotent(algebra: &PyBasicAlgebra) -> PyResult<bool> {
    match malcev::is_congruence_modular_idempotent(&algebra.inner) {
        Ok(result) => Ok(result),
        Err(e) => Err(PyValueError::new_err(e)),
    }
}

/// Test if the variety generated by the algebra is congruence modular.
///
/// # Arguments
/// * `algebra` - The algebra to check
///
/// # Returns
/// True if the variety is congruence modular, False otherwise
#[pyfunction]
fn congruence_modular_variety(algebra: &PyBasicAlgebra) -> PyResult<bool> {
    match malcev::congruence_modular_variety(&algebra.inner) {
        Ok(result) => Ok(result),
        Err(e) => Err(PyValueError::new_err(e)),
    }
}

/// Compute the Jonsson level of an algebra.
///
/// # Arguments
/// * `algebra` - The algebra (BasicAlgebra)
///
/// # Returns
/// The Jonsson level
#[pyfunction]
fn jonsson_level(algebra: &PyBasicAlgebra) -> PyResult<i32> {
    match malcev::jonsson_level(&algebra.inner) {
        Ok(level) => Ok(level),
        Err(e) => Err(PyValueError::new_err(e)),
    }
}

/// Compute the local distributivity level for three elements.
///
/// # Arguments
/// * `a` - First element index
/// * `b` - Second element index
/// * `c` - Third element index
/// * `algebra` - The algebra
///
/// # Returns
/// The local distributivity level, or -1 if (a,c) is not in the join
#[pyfunction]
fn local_distributivity_level(
    py: Python<'_>,
    a: usize,
    b: usize,
    c: usize,
    algebra: &PyBasicAlgebra,
) -> PyResult<i32> {
    let inner = algebra.inner.clone();
    run_term_computation(py, move || {
        malcev::local_distributivity_level(a, b, c, &inner)
    })
}

/// Max local distributivity level over the algebra (Java overload on SmallAlgebra).
#[pyfunction]
fn local_distributivity_level_alg(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<i32> {
    let inner = algebra.inner.clone();
    run_term_computation(py, move || malcev::local_distributivity_level_alg(&inner))
}

/// Find a Day quadruple in the square of the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check
///
/// # Returns
/// A tuple (x0, x1, y0, y1) if a Day quadruple is found, None otherwise
#[pyfunction]
fn find_day_quadruple_in_square(algebra: &PyBasicAlgebra) -> PyResult<Option<Vec<usize>>> {
    match malcev::find_day_quadruple_in_square(&algebra.inner) {
        Ok(Some(coords)) => Ok(Some(coords)),
        Ok(None) => Ok(None),
        Err(e) => Err(PyValueError::new_err(e)),
    }
}

/// Find a witness for SD-meet failure in an idempotent algebra.
///
/// # Arguments
/// * `algebra` - The idempotent algebra to check
///
/// # Returns
/// A tuple [x, y] if a witness is found, None otherwise
#[pyfunction]
fn sd_meet_idempotent(algebra: &PyBasicAlgebra) -> PyResult<Option<Vec<usize>>> {
    match malcev::sd_meet_idempotent(&algebra.inner) {
        Ok(Some(coords)) => Ok(Some(coords)),
        Ok(None) => Ok(None),
        Err(e) => Err(PyValueError::new_err(e)),
    }
}

/// Check if a, b, c, d form a Day quadruple in the algebra.
///
/// Note: This is a lower-level function that requires working with congruence lattices.
/// Most users should use `find_day_quadruple_in_square` or `is_congruence_modular_idempotent` instead.
///
/// # Arguments
/// * `_a`, `_b`, `_c`, `_d` - Four element indices
/// * `_algebra` - The algebra
///
/// # Returns
/// True if a Day quadruple exists, False otherwise
#[pyfunction]
fn day_quadruple(
    py: Python<'_>,
    a: usize,
    b: usize,
    c: usize,
    d: usize,
    algebra: &Bound<'_, PyAny>,
) -> PyResult<bool> {
    use uacalc::alg::conlat::CongruenceLattice;
    let alg_box = extract_boxed_small_algebra(algebra)?;
    let n = alg_box.cardinality() as usize;
    for (label, idx) in [("a", a), ("b", b), ("c", c), ("d", d)] {
        if idx >= n {
            return Err(PyIndexError::new_err(format!(
                "{label}={idx} out of range for algebra of size {n}"
            )));
        }
    }
    run_term_computation(py, move || {
        let mut con_lat = CongruenceLattice::new(alg_box);
        malcev::day_quadruple(a, b, c, d, &mut con_lat)
    })
}

fn validate_sd_rows(sub: &[IntArray]) -> PyResult<()> {
    for (i, row) in sub.iter().enumerate() {
        if row.universe_size() < 3 {
            return Err(PyValueError::new_err(format!(
                "sd_path row {i} has length {} but each generator needs at least 3 coordinates",
                row.universe_size()
            )));
        }
    }
    Ok(())
}

/// Java ``Malcev.sdPath``: shortest path from ``g0`` to ``g2`` in an SD subalgebra.
#[pyfunction]
fn sd_path(
    py: Python<'_>,
    subalg: &Bound<'_, PyAny>,
    g0: &Bound<'_, PyAny>,
    g2: &Bound<'_, PyAny>,
) -> PyResult<Option<Vec<PyIntArray>>> {
    let sub = extract_int_arrays(subalg)?;
    validate_sd_rows(&sub)?;
    let g0 = extract_int_array(g0)?;
    let g2 = extract_int_array(g2)?;
    let path = py.detach(move || {
        let _resource = crate::worker_limits::AllowThreadsResourceGuard::enter();
        malcev::sd_path(&sub, &g0, &g2)
    });
    Ok(path.map(|rows| {
        rows.into_iter()
            .map(|ia| PyIntArray { inner: ia })
            .collect()
    }))
}

/// Test if the algebra admits a cyclic term of the given arity.
///
/// This implements an algorithm of Valeriote and Willard for testing if
/// the idempotent algebra has a cyclic term of a given arity.
///
/// # Arguments
/// * `algebra` - The algebra (must be idempotent)
/// * `arity` - The arity of the cyclic term (must be at least 2)
///
/// # Returns
/// True if a cyclic term exists, False otherwise
#[pyfunction]
fn cyclic_term_idempotent(algebra: &PyBasicAlgebra, arity: usize) -> PyResult<bool> {
    match malcev::cyclic_term_idempotent(&algebra.inner, arity) {
        Ok(result) => Ok(result),
        Err(e) => Err(PyValueError::new_err(e)),
    }
}

/// Find primality terms for the algebra.
///
/// This gives unary terms evaluating to the characteristic functions of the one element
/// subsets of alg; a term which applied to these unit vectors gives the identity function;
/// and a binary term giving a semilattice operation on {0, 1}.
///
/// # Arguments
/// * `algebra` - The algebra to check (BasicAlgebra)
///
/// # Returns
/// List of primality terms if they exist, None otherwise
#[pyfunction]
fn primality_terms(py: Python<'_>, algebra: &PyBasicAlgebra) -> PyResult<Option<Vec<Py<PyAny>>>> {
    let inner = algebra.inner.clone();
    optional_term_list_to_py(py, move || malcev::primality_terms(&inner))
}

/// Find a k-edge term for the algebra.
///
/// # Arguments
/// * `algebra` - The algebra to check (BasicAlgebra)
/// * `k` - The parameter k (edge term will have arity k+1)
///
/// # Returns
/// The k-edge term if one exists, None otherwise
#[pyfunction]
fn fixed_k_edge_term(py: Python<'_>, algebra: &PyBasicAlgebra, k: usize) -> PyResult<Option<Py<PyAny>>> {
    let inner = algebra.inner.clone();
    optional_term_to_py(py, move || malcev::fixed_k_edge_term(&inner, k))
}

/// Test if an algebra has a quasi weak near unanimity (QWNU) term of the given arity.
///
/// # Arguments
/// * `algebra` - The algebra to test (BasicAlgebra)
/// * `arity` - The arity of the QWNU term (must be at least 2)
///
/// # Returns
/// True if the algebra has a QWNU term of the given arity, False otherwise
#[pyfunction]
fn fixed_k_qwnu(algebra: &PyBasicAlgebra, arity: usize) -> PyResult<bool> {
    match malcev::fixed_k_qwnu(&algebra.inner, arity) {
        Ok(result) => Ok(result),
        Err(e) => Err(PyValueError::new_err(e)),
    }
}

#[pyfunction]
fn jonsson_level_path(
    middle_zero: Vec<Vec<i32>>,
    g0: Vec<i32>,
    g2: Vec<i32>,
    alvin_variant: bool,
) -> PyResult<Option<Vec<Vec<i32>>>> {
    malcev::jonsson_level_path_pub(&middle_zero, &g0, &g2, alvin_variant)
        .map_err(PyValueError::new_err)
}

#[pyfunction]
fn gumm_level_path(
    middle_zero: Vec<Vec<i32>>,
    first_one: Vec<Vec<i32>>,
    g0: Vec<i32>,
    g2: Vec<i32>,
) -> PyResult<Option<Vec<Vec<i32>>>> {
    malcev::gumm_level_path_pub(&middle_zero, &first_one, &g0, &g2).map_err(PyValueError::new_err)
}

#[pyfunction]
fn hagemann_mitschke_level_path(
    sub: Vec<Vec<i32>>,
    g0: Vec<i32>,
    g2: Vec<i32>,
) -> PyResult<Option<Vec<Vec<i32>>>> {
    malcev::hagemann_mitschke_level_path_pub(&sub, &g0, &g2).map_err(PyValueError::new_err)
}

#[pyfunction]
fn jonsson_level_aux(middle_zero: Vec<Vec<i32>>, g0: Vec<i32>, g2: Vec<i32>) -> PyResult<i32> {
    malcev::jonsson_level_aux_pub(&middle_zero, &g0, &g2).map_err(PyValueError::new_err)
}

#[pyfunction]
fn nu_term_idempotent_bad(algebra: &PyBasicAlgebra, arity: usize) -> PyResult<bool> {
    malcev::nu_term_idempotent_bad(&algebra.inner, arity).map_err(PyValueError::new_err)
}

#[pyfunction]
fn fixed_k_edge_idempotent(algebra: &PyBasicAlgebra, level: usize) -> PyResult<bool> {
    malcev::fixed_k_edge_idempotent(&algebra.inner, level).map_err(PyValueError::new_err)
}

#[pyfunction]
fn fixed_k_perm_idempotent(algebra: &PyBasicAlgebra, level: usize) -> PyResult<bool> {
    malcev::fixed_k_perm_idempotent(&algebra.inner, level).map_err(PyValueError::new_err)
}

#[pyfunction]
fn perm_level_idempotent(algebra: &PyBasicAlgebra) -> PyResult<i32> {
    malcev::perm_level_idempotent(&algebra.inner).map_err(PyValueError::new_err)
}

#[pyfunction]
fn sd_idempotent(algebra: &Bound<'_, PyAny>) -> PyResult<Option<Vec<i32>>> {
    let alg = extract_basic_algebra(algebra)?;
    malcev::sd_idempotent(&alg).map_err(ua_err_to_py)
}

#[pyfunction]
fn cp_idempotent(algebra: &Bound<'_, PyAny>) -> PyResult<Option<Vec<i32>>> {
    let alg = extract_basic_algebra(algebra)?;
    malcev::cp_idempotent(&alg).map_err(ua_err_to_py)
}

#[pyfunction]
fn cube_term_blocker_idempotent(algebra: &Bound<'_, PyAny>) -> PyResult<Option<Vec<Vec<i32>>>> {
    let mut alg = extract_basic_algebra(algebra)?;
    match malcev::cube_term_blocker_idempotent(&mut alg).map_err(ua_err_to_py)? {
        Some((c, d)) => Ok(Some(vec![
            c.elements().clone(),
            d.elements().clone(),
        ])),
        None => Ok(None),
    }
}

#[pyfunction]
fn type_set_idempotent(algebra: &Bound<'_, PyAny>) -> PyResult<Vec<Vec<i32>>> {
    let mut alg = extract_basic_algebra(algebra)?;
    let bounds = malcev::type_set_idempotent(&mut alg).map_err(ua_err_to_py)?;
    Ok(bounds
        .into_iter()
        .map(|s| s.into_iter().collect())
        .collect())
}

#[pyfunction]
#[pyo3(signature = (algebra, types_found=None))]
fn types_in_sof_a_idempotent(
    algebra: &Bound<'_, PyAny>,
    types_found: Option<Vec<i32>>,
) -> PyResult<Vec<i32>> {
    let mut alg = extract_basic_algebra(algebra)?;
    let mut set = BTreeSet::new();
    if let Some(found) = types_found {
        set.extend(found);
    }
    malcev::types_in_sof_a_idempotent(&mut alg, &mut set).map_err(ua_err_to_py)?;
    Ok(set.into_iter().collect())
}

#[pyfunction]
#[pyo3(signature = (algebra, types_found=None))]
fn types_in_sof_a_strictly_simple_idempotent(
    algebra: &Bound<'_, PyAny>,
    types_found: Option<Vec<i32>>,
) -> PyResult<Vec<i32>> {
    let mut alg = extract_basic_algebra(algebra)?;
    let mut set = BTreeSet::new();
    if let Some(found) = types_found {
        set.extend(found);
    }
    malcev::types_in_sof_a_strictly_simple_idempotent(&mut alg, &mut set).map_err(ua_err_to_py)?;
    Ok(set.into_iter().collect())
}

#[pyfunction]
#[pyo3(signature = (algebra, types_found=None))]
fn types_in_sof_a_i_robust_decompdempotent(
    algebra: &Bound<'_, PyAny>,
    types_found: Option<Vec<i32>>,
) -> PyResult<Vec<i32>> {
    let mut alg = extract_basic_algebra(algebra)?;
    let mut set = BTreeSet::new();
    if let Some(found) = types_found {
        set.extend(found);
    }
    malcev::types_in_sof_a_i_robust_decompdempotent(&mut alg, &mut set).map_err(ua_err_to_py)?;
    Ok(set.into_iter().collect())
}

#[pyfunction]
#[pyo3(signature = (algebra, types_found=None))]
fn omitted_ideal_idempotent(
    py: Python<'_>,
    algebra: &Bound<'_, PyAny>,
    types_found: Option<Bound<'_, PyAny>>,
) -> PyResult<Py<PyAny>> {
    if let Some(found) = types_found {
        let mut set = BTreeSet::new();
        let iter = found.try_iter().map_err(|_| {
            PyTypeError::new_err(
                "omitted_ideal_idempotent: types_found must be an iterable of ints",
            )
        })?;
        for item in iter {
            set.insert(item?.extract::<i32>()?);
        }
        return btree_set_to_py(py, malcev::omitted_ideal_idempotent_from_types(&set));
    }
    let mut alg = extract_basic_algebra(algebra)?;
    let ideal = malcev::omitted_ideal_idempotent(&mut alg).map_err(ua_err_to_py)?;
    btree_set_to_py(py, ideal)
}






