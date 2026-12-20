use pyo3::prelude::*;
use pyo3::conversion::IntoPyObjectExt;
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::types::PyAny;

use crate::alg::basic_algebra::PyBasicAlgebra;
use crate::alg::conlat::partition::PyPartition;
use crate::alg::conlat::basic_binary_relation::PyBasicBinaryRelation;
use crate::util::PyIntArray;

/// Python wrapper for CongruenceLattice
#[pyclass(skip_from_py_object)]
pub struct PyCongruenceLattice {
    pub(crate) inner: uacalc::alg::conlat::CongruenceLattice<i32>,
}

// Rust-visible constructor for internal use (separate from the #[new] Python ctor)
impl PyCongruenceLattice {
    pub fn from_algebra(algebra: &PyBasicAlgebra) -> Self {
        use uacalc::alg::SmallAlgebraWrapper;
        let con_lat = uacalc::alg::conlat::CongruenceLattice::new(
            Box::new(SmallAlgebraWrapper::new(Box::new(algebra.inner.clone())))
        );
        // Java CongruenceLattice(SmallAlgebra) is lazy; do not precompute.
        PyCongruenceLattice {
            inner: con_lat,
        }
    }
}

#[pymethods]
impl PyCongruenceLattice {
    /// Create a new congruence lattice for an algebra.
    #[new]
    fn new(algebra: &Bound<'_, PyAny>) -> PyResult<Self> {
        if let Ok(alg) = algebra.extract::<PyRef<PyBasicAlgebra>>() {
            return Ok(Self::from_algebra(&alg));
        }
        if let Ok(inner) = algebra.getattr("_inner") {
            if let Ok(alg) = inner.extract::<PyRef<PyBasicAlgebra>>() {
                return Ok(Self::from_algebra(&alg));
            }
        }
        Err(PyRuntimeError::new_err(
            "CongruenceLattice() requires a BasicAlgebra / SmallAlgebra instance",
        ))
    }

    fn alg_size(&self) -> usize { self.inner.alg_size() }

    fn zero(&self) -> PyPartition { PyPartition { inner: self.inner.zero() } }

    fn one(&self) -> PyPartition { PyPartition { inner: self.inner.one() } }

    fn con_cardinality(&mut self, py: Python<'_>) -> PyResult<usize> {
        py.detach(|| {
            let _resource = crate::worker_limits::AllowThreadsResourceGuard::enter();
            self.inner.con_cardinality_checked()
        })
        .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn is_distributive(&mut self, py: Python<'_>) -> PyResult<bool> {
        self.inner
            .is_distributive_checked()
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn get_description(&self) -> String { self.inner.get_description() }

    fn __str__(&self) -> String { self.inner.to_string() }

    fn __repr__(&self) -> String { format!("CongruenceLattice({})", self.inner.to_string()) }

    fn tg(&mut self, py: Python<'_>, a: usize, b: usize) -> PyResult<PyBasicBinaryRelation> {
        match self.inner.tg(a, b) {
            Ok(relation) => Ok(PyBasicBinaryRelation { inner: relation }),
            Err(e) => Err(crate::resource::limit_string_to_py(&e, py)),
        }
    }

    fn generating_pair(&mut self, py: Python<'_>, partition: &PyPartition) -> PyResult<Option<PyIntArray>> {
        self.inner
            .generating_pair_checked(&partition.inner)
            .map(|opt| opt.map(|ia| PyIntArray { inner: ia }))
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn find_coatom_above(&mut self, py: Python<'_>, partition: &PyPartition) -> PyResult<PyPartition> {
        self.inner
            .find_coatom_above_checked(&partition.inner)
            .map(|p| PyPartition { inner: p })
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn find_join_irred(&mut self, py: Python<'_>, a: &PyPartition, b: &PyPartition) -> PyResult<Option<PyPartition>> {
        self.inner
            .find_join_irred_checked(&a.inner, &b.inner)
            .map(|opt| opt.map(|p| PyPartition { inner: p }))
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn find_meet_irred(&mut self, py: Python<'_>, a: &PyPartition, b: &PyPartition) -> PyResult<Option<PyPartition>> {
        self.inner
            .find_meet_irred_checked(&a.inner, &b.inner)
            .map(|opt| opt.map(|p| PyPartition { inner: p }))
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn join_irreducibles(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        match self.inner.join_irreducibles_checked() {
            Ok(jis) => Ok(jis.iter().map(|p| PyPartition { inner: p.clone() }).collect()),
            Err(e) => Err(crate::resource::ua_to_py(e, py)),
        }
    }

    fn principals(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        match self.inner.principals_checked() {
            Ok(parts) => Ok(parts.iter().map(|p| PyPartition { inner: p.clone() }).collect()),
            Err(e) => Err(crate::resource::ua_to_py(e, py)),
        }
    }

    fn atoms(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        match self.inner.atoms_checked() {
            Ok(atoms) => Ok(atoms.iter().map(|p| PyPartition { inner: p.clone() }).collect()),
            Err(e) => Err(crate::resource::ua_to_py(e, py)),
        }
    }

    fn meet_irreducibles(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        match self.inner.meet_irreducibles_checked() {
            Ok(mis) => Ok(mis.iter().map(|p| PyPartition { inner: p.clone() }).collect()),
            Err(e) => Err(crate::resource::ua_to_py(e, py)),
        }
    }

    fn join_irreducibles_po(&mut self, py: Python<'_>) -> PyResult<crate::lat::PyOrderedSetPartition> {
        use uacalc::alg::conlat::CongruenceLattice;
        match CongruenceLattice::join_irreducibles_po(&mut self.inner) {
            Ok(ordered_set) => Ok(crate::lat::PyOrderedSetPartition {
                inner: std::sync::Arc::new(std::sync::Mutex::new(ordered_set)),
            }),
            Err(e) => Err(crate::resource::limit_string_to_py(&e, py)),
        }
    }

    fn meet_irreducibles_po(&mut self, py: Python<'_>) -> PyResult<crate::lat::PyOrderedSetPartition> {
        use uacalc::alg::conlat::CongruenceLattice;
        match CongruenceLattice::meet_irreducibles_po(&mut self.inner) {
            Ok(ordered_set) => Ok(crate::lat::PyOrderedSetPartition {
                inner: std::sync::Arc::new(std::sync::Mutex::new(ordered_set)),
            }),
            Err(e) => Err(crate::resource::limit_string_to_py(&e, py)),
        }
    }

    fn universe(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        py.detach(|| {
            let _resource = crate::worker_limits::AllowThreadsResourceGuard::enter();
            self.inner.universe_checked()
        })
        .map(|univ| univ.into_iter().map(|p| PyPartition { inner: p }).collect())
        .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn permutability_level(&mut self, py: Python<'_>) -> PyResult<i32> {
        self.inner
            .permutability_level_checked()
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn cg(&mut self, py: Python<'_>, a: usize, b: usize) -> PyResult<PyPartition> {
        match self.inner.cg_checked(a, b) {
            Ok(p) => Ok(PyPartition { inner: p }),
            Err(e) => Err(crate::resource::ua_to_py(e, py)),
        }
    }

    fn complements(&mut self, py: Python<'_>, partition: &PyPartition) -> PyResult<Vec<PyPartition>> {
        self.inner
            .complements_checked(&partition.inner)
            .map(|parts| parts.into_iter().map(|p| PyPartition { inner: p }).collect())
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn find_principal_chain(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        self.inner
            .find_principal_chain_checked()
            .map(|parts| parts.into_iter().map(|p| PyPartition { inner: p }).collect())
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn find_upper_cover(&mut self, py: Python<'_>, congr: &PyPartition) -> PyResult<Option<PyPartition>> {
        self.inner
            .find_upper_cover_checked(&congr.inner)
            .map(|opt| opt.map(|p| PyPartition { inner: p }))
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn irredundant_meet_decomposition(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        self.inner
            .irredundant_meet_decomposition_checked()
            .map(|parts| parts.into_iter().map(|p| PyPartition { inner: p }).collect())
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn find_maximal_chain(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        self.inner
            .find_maximal_chain_checked()
            .map(|parts| parts.into_iter().map(|p| PyPartition { inner: p }).collect())
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn idempotent_polynomials(&mut self, py: Python<'_>) -> PyResult<Vec<PyIntArray>> {
        match self.inner.idempotent_polynomials() {
            Ok(polynomials) => Ok(polynomials
                .into_iter()
                .map(|ia| PyIntArray { inner: ia })
                .collect()),
            Err(e) => Err(crate::resource::limit_string_to_py(&e, py)),
        }
    }

    fn delta(&mut self, py: Python<'_>, alpha: &PyPartition, beta: &PyPartition) -> PyResult<PyPartition> {
        self.inner
            .delta_checked(&alpha.inner, &beta.inner)
            .map(|p| PyPartition { inner: p })
            .map_err(|e| crate::resource::limit_string_to_py(&e, py))
    }

    fn commutator2(&mut self, py: Python<'_>, alpha: &PyPartition, beta: &PyPartition) -> PyResult<PyPartition> {
        match self.inner.commutator2(&alpha.inner, &beta.inner) {
            Ok(part) => Ok(PyPartition { inner: part }),
            Err(e) => Err(crate::resource::limit_string_to_py(&e, py)),
        }
    }

    fn centralizes(&self, s: &PyBasicBinaryRelation, t: &PyBasicBinaryRelation, delta: &PyPartition) -> bool {
        self.inner.centralizes(&s.inner, &t.inner, &delta.inner)
    }

    fn matrices(
        &self,
        py: Python<'_>,
        s: &PyBasicBinaryRelation,
        t: &PyBasicBinaryRelation,
    ) -> PyResult<crate::alg::sub_product_algebra::PySubProductAlgebra> {
        match self.inner.matrices(&s.inner, &t.inner) {
            Ok(mats) => Ok(crate::alg::sub_product_algebra::PySubProductAlgebra::from_inner(mats)),
            Err(e) => Err(crate::resource::limit_string_to_py(&e, py)),
        }
    }

    fn commutator(&mut self, py: Python<'_>, s: &PyBasicBinaryRelation, t: &PyBasicBinaryRelation) -> PyResult<PyPartition> {
        self.inner
            .commutator_checked(&s.inner, &t.inner)
            .map(|p| PyPartition { inner: p })
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn weak_commutator(&mut self, py: Python<'_>, s: &PyBasicBinaryRelation, t: &PyBasicBinaryRelation) -> PyResult<PyPartition> {
        self.inner
            .weak_commutator_checked(&s.inner, &t.inner)
            .map(|p| PyPartition { inner: p })
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn strong_rectangularity_commutator(
        &mut self,
        py: Python<'_>,
        s: &PyBasicBinaryRelation,
        t: &PyBasicBinaryRelation,
    ) -> PyResult<PyPartition> {
        self.inner
            .strong_rectangularity_commutator_checked(&s.inner, &t.inner)
            .map(|p| PyPartition { inner: p })
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn centrality_failure(
        &self,
        s: &PyBasicBinaryRelation,
        t: &PyBasicBinaryRelation,
        delta: &PyPartition,
    ) -> Option<PyIntArray> {
        self.inner
            .centrality_failure(&s.inner, &t.inner, &delta.inner)
            .map(|ia| PyIntArray { inner: ia })
    }

    fn weak_centrality_failure(
        &self,
        s: &PyBasicBinaryRelation,
        t: &PyBasicBinaryRelation,
        delta: &PyPartition,
    ) -> Option<PyIntArray> {
        self.inner
            .weak_centrality_failure(&s.inner, &t.inner, &delta.inner)
            .map(|ia| PyIntArray { inner: ia })
    }

    fn strong_rectangularity_failure(
        &self,
        s: &PyBasicBinaryRelation,
        t: &PyBasicBinaryRelation,
        delta: &PyPartition,
    ) -> Option<PyIntArray> {
        self.inner
            .strong_rectangularity_failure(&s.inner, &t.inner, &delta.inner)
            .map(|ia| PyIntArray { inner: ia })
    }

    fn calc_centrality(
        &mut self,
        py: Python<'_>,
        s: &PyBasicBinaryRelation,
        t: &PyBasicBinaryRelation,
    ) -> PyResult<Vec<(PyPartition, Option<PyIntArray>, Option<PyIntArray>, Option<PyIntArray>)>> {
        match self.inner.calc_centrality(&s.inner, &t.inner) {
            Ok(rows) => Ok(rows
                .into_iter()
                .map(|(p, c, w, r)| {
                    (
                        PyPartition { inner: p },
                        c.map(|ia| PyIntArray { inner: ia }),
                        w.map(|ia| PyIntArray { inner: ia }),
                        r.map(|ia| PyIntArray { inner: ia }),
                    )
                })
                .collect()),
            Err(e) => Err(crate::resource::limit_string_to_py(&e, py)),
        }
    }

    /// Get the cardinality of the congruence lattice.
    ///
    /// Returns:
    ///     int: The cardinality
    fn cardinality(&mut self, py: Python<'_>) -> PyResult<usize> {
        self.con_cardinality(py)
    }

    /// Get the BasicLattice view of this congruence lattice.
    ///
    /// Args:
    ///     make_if_null (bool, optional): Create the BasicLattice if it doesn't exist. Defaults to True.
    ///
    /// Returns:
    ///     BasicLattice: The BasicLattice view, or None if creation fails
    #[pyo3(signature = (make_if_null=None))]
    fn get_basic_lattice(&mut self, py: Python<'_>, make_if_null: Option<bool>) -> PyResult<Option<crate::lat::PyBasicLattice>> {
        use uacalc::lat::Lattice;
        use crate::lat::PyBasicLattice;
        let make = make_if_null.unwrap_or(true);

        // Java makeOrderedSet calls universe() and joinIrreducibles().
        self.inner
            .universe_checked()
            .map_err(|e| crate::resource::ua_to_py(e, py))?;
        self.inner
            .join_irreducibles_checked()
            .map_err(|e| crate::resource::ua_to_py(e, py))?;

        // Convert CongruenceLattice<i32> to BasicLattice using new_from_lattice
        // CongruenceLattice<i32> implements Lattice<Partition>
        match uacalc::lat::BasicLattice::new_from_lattice(
            "CongruenceLattice".to_string(),
            &self.inner as &dyn Lattice<uacalc::alg::conlat::Partition>,
        ) {
            Ok(basic_lat) => {
                // Wrap in Arc<Mutex> for thread safety
                use crate::lat::BasicLatticeInner;
                Ok(Some(PyBasicLattice {
                    inner: BasicLatticeInner::Partition(std::sync::Arc::new(std::sync::Mutex::new(basic_lat))),
                }))
            }
            Err(e) => {
                if make {
                    Err(crate::resource::limit_string_to_py(&e, py))
                } else {
                    Ok(None)
                }
            }
        }
    }

    /// Get the BasicLattice view (default: create if null).
    ///
    /// Returns:
    ///     BasicLattice: The BasicLattice view, or None if creation fails
    fn get_basic_lattice_default(&mut self, py: Python<'_>) -> PyResult<Option<crate::lat::PyBasicLattice>> {
        self.get_basic_lattice(py, Some(true))
    }

    fn get_name(&self) -> String {
        format!("Con({})", self.inner.get_algebra_name())
    }

    fn get_algebra_name(&self) -> String {
        self.inner.get_algebra_name().to_string()
    }

    fn cg_partition(&self, part: &PyPartition) -> PyResult<PyPartition> {
        if part.inner.universe_size() != self.inner.alg_size() {
            return Err(pyo3::exceptions::PyValueError::new_err(format!(
                "partition universe size {} does not match algebra size {}",
                part.inner.universe_size(),
                self.inner.alg_size()
            )));
        }
        Ok(PyPartition {
            inner: self.inner.cg_partition(&part.inner),
        })
    }

    fn is_total(&self) -> bool {
        true
    }

    fn is_unary(&self) -> bool {
        false
    }

    fn is_idempotent(&self) -> bool {
        true
    }

    fn universe_found(&self) -> bool {
        self.inner.universe_found()
    }

    fn join_irreducible(&mut self, py: Python<'_>, part: &PyPartition) -> PyResult<bool> {
        self.inner
            .join_irreducible_checked(&part.inner)
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn meet_irreducible(&mut self, py: Python<'_>, part: &PyPartition) -> PyResult<bool> {
        self.inner
            .meet_irreducible_checked(&part.inner)
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn join_prime(&mut self, py: Python<'_>, beta: &PyPartition) -> PyResult<bool> {
        self.inner
            .join_prime_checked(&beta.inner)
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn lower_star(&mut self, py: Python<'_>, beta: &PyPartition) -> PyResult<Option<PyPartition>> {
        self.inner
            .lower_star_checked(&beta.inner)
            .map(|opt| opt.map(|p| PyPartition { inner: p }))
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn is_smaller_than(&mut self, py: Python<'_>, size: usize) -> PyResult<bool> {
        self.inner
            .is_smaller_than_checked(size)
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn is_drawable(&mut self, py: Python<'_>) -> PyResult<bool> {
        self.inner
            .is_drawable_checked()
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn set_description(&mut self, desc: Option<String>) {
        self.inner.set_description(desc.unwrap_or_default());
    }

    fn make_universe(&mut self, py: Python<'_>) -> PyResult<()> {
        self.inner
            .make_universe_with_limit_checked(usize::MAX)
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn make_principals(&mut self, py: Python<'_>) -> PyResult<()> {
        self.inner
            .make_principals_checked()
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn make_atoms(&mut self, py: Python<'_>) -> PyResult<()> {
        self.inner
            .make_atoms_checked()
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn make_join_irreducibles(&mut self, py: Python<'_>) -> PyResult<()> {
        self.inner
            .make_join_irreducibles_checked()
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn get_universe_list(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        self.universe(py)
    }

    fn lattice_join(&self, a: &PyPartition, b: &PyPartition) -> PyResult<PyPartition> {
        match a.inner.join(&b.inner) {
            Ok(inner) => Ok(PyPartition { inner }),
            Err(e) => Err(PyRuntimeError::new_err(e)),
        }
    }

    fn lattice_meet(&self, a: &PyPartition, b: &PyPartition) -> PyResult<PyPartition> {
        match a.inner.meet(&b.inner) {
            Ok(inner) => Ok(PyPartition { inner }),
            Err(e) => Err(PyRuntimeError::new_err(e)),
        }
    }

    fn lattice_leq(&self, a: &PyPartition, b: &PyPartition) -> bool {
        a.inner.leq(&b.inner)
    }

    fn input_size(&mut self, py: Python<'_>) -> PyResult<i32> {
        use uacalc::alg::Algebra;
        self.inner
            .con_cardinality_checked()
            .map_err(|e| crate::resource::ua_to_py(e, py))?;
        Ok(Algebra::input_size(&self.inner))
    }

    fn upper_covers_map(&mut self, py: Python<'_>) -> PyResult<Vec<(PyPartition, Vec<PyPartition>)>> {
        match self.inner.upper_covers_map_checked() {
            Ok(map) => Ok(map
                .iter()
                .map(|(k, vs)| {
                    (
                        PyPartition { inner: k.clone() },
                        vs.iter()
                            .map(|p| PyPartition { inner: p.clone() })
                            .collect(),
                    )
                })
                .collect()),
            Err(e) => Err(crate::resource::ua_to_py(e, py)),
        }
    }

    fn join_irreducibles_found(&self) -> bool {
        self.inner.join_irreducibles_found()
    }

    fn get_permutability_level_witnesses(&self) -> Option<Vec<Option<PyPartition>>> {
        self.inner.get_permutability_level_witnesses().map(|pair| {
            vec![
                pair[0].as_ref().map(|p| PyPartition { inner: p.clone() }),
                pair[1].as_ref().map(|p| PyPartition { inner: p.clone() }),
            ]
        })
    }

    #[staticmethod]
    fn minimal_elements(pars: Vec<PyRef<PyPartition>>) -> Vec<PyPartition> {
        // Java assumes a topologically sorted list and only compares
        // against elements already accepted.
        let mut out: Vec<PyPartition> = Vec::new();
        for p in &pars {
            let mut par_ok = true;
            for q in &out {
                if q.inner.leq(&p.inner) {
                    par_ok = false;
                    break;
                }
            }
            if par_ok {
                out.push(PyPartition {
                    inner: p.inner.clone(),
                });
            }
        }
        out
    }

    /// TCT type of join irreducible `beta` (Java `typeJI`).
    fn type_ji(&mut self, py: Python<'_>, beta: &PyPartition) -> PyResult<i32> {
        self.inner
            .type_ji(&beta.inner)
            .map_err(|e| crate::resource::limit_string_to_py(&e, py))
    }

    /// TCT type of interval `[alpha, beta]` (Java `type(beta, alpha)`).
    fn type_interval(
        &mut self,
        py: Python<'_>,
        beta: &PyPartition,
        alpha: &PyPartition,
    ) -> PyResult<i32> {
        self.inner
            .type_interval(&beta.inner, &alpha.inner)
            .map_err(|e| crate::resource::limit_string_to_py(&e, py))
    }

    /// Set of TCT types of join irreducibles (Java `typeSet()`).
    fn type_set(&mut self, py: Python<'_>) -> PyResult<std::collections::HashSet<i32>> {
        self.inner
            .type_set()
            .map_err(|e| crate::resource::limit_string_to_py(&e, py))
    }

    /// Lazy `TypeFinder` for this congruence lattice (Java `getTypeFinder()`).
    fn get_type_finder(&mut self) -> PyResult<crate::alg::conlat::type_finder::PyTypeFinder> {
        self.inner
            .get_type_finder()
            .map_err(|e| PyValueError::new_err(e))?;
        match uacalc::alg::conlat::TypeFinder::new(self.inner.alg.clone_box()) {
            Ok(inner) => Ok(crate::alg::conlat::type_finder::PyTypeFinder::from_inner(inner)),
            Err(e) => Err(PyValueError::new_err(e)),
        }
    }

    #[pyo3(name = "getTypeFinder")]
    fn get_type_finder_java(&mut self) -> PyResult<crate::alg::conlat::type_finder::PyTypeFinder> {
        self.get_type_finder()
    }

    /// Java `coatoms()` — not implemented; raises like `UnsupportedOperationException`.
    fn coatoms(&self) -> PyResult<Vec<PyPartition>> {
        match self.inner.coatoms_unsupported() {
            Ok(parts) => Ok(parts.into_iter().map(|p| PyPartition { inner: p }).collect()),
            Err(e) => Err(PyValueError::new_err(e)),
        }
    }
}

/// Test-only: many congruence-universe recomputations under one scope (GIL released).
#[pyfunction]
#[pyo3(name = "stress_con_universe")]
fn stress_con_universe(py: Python<'_>, lat: &PyCongruenceLattice, repeats: usize) -> PyResult<i32> {
    let alg = lat.inner.alg.clone_box();
    let n = py
        .detach(move || {
            let mut fresh = uacalc::alg::conlat::CongruenceLattice::new(alg);
            fresh.con_universe_stress(repeats)
        })
        .map_err(|e| crate::resource::ua_to_py(e, py))?;
    Ok(n as i32)
}

pub fn register_stress_con_universe(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(stress_con_universe, m)?)?;
    Ok(())
}

/// Python wrapper for CongruenceLattice<IntArray>
#[pyclass(skip_from_py_object)]
pub struct PyCongruenceLatticeIntArray {
    pub(crate) inner: uacalc::alg::conlat::CongruenceLattice<uacalc::util::int_array::IntArray>,
}

#[pymethods]
impl PyCongruenceLatticeIntArray {
    fn alg_size(&self) -> usize { self.inner.alg_size() }

    fn zero(&self) -> PyPartition { PyPartition { inner: self.inner.zero() } }

    fn one(&self) -> PyPartition { PyPartition { inner: self.inner.one() } }

    fn con_cardinality(&mut self, py: Python<'_>) -> PyResult<usize> {
        py.detach(|| {
            let _resource = crate::worker_limits::AllowThreadsResourceGuard::enter();
            self.inner.con_cardinality_checked()
        })
        .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn cardinality(&mut self, py: Python<'_>) -> PyResult<usize> { self.con_cardinality(py) }

    fn is_distributive(&mut self, py: Python<'_>) -> PyResult<bool> {
        self.inner
            .is_distributive_checked()
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn get_description(&self) -> String { self.inner.get_description() }

    fn __str__(&self) -> String { self.inner.to_string() }

    fn __repr__(&self) -> String { format!("CongruenceLattice({})", self.inner.to_string()) }

    fn tg(&mut self, py: Python<'_>, a: usize, b: usize) -> PyResult<PyBasicBinaryRelation> {
        match self.inner.tg(a, b) {
            Ok(relation) => Ok(PyBasicBinaryRelation { inner: relation }),
            Err(e) => Err(crate::resource::limit_string_to_py(&e, py)),
        }
    }

    fn generating_pair(&mut self, py: Python<'_>, partition: &PyPartition) -> PyResult<Option<PyIntArray>> {
        self.inner
            .generating_pair_checked(&partition.inner)
            .map(|opt| opt.map(|ia| PyIntArray { inner: ia }))
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn find_coatom_above(&mut self, py: Python<'_>, partition: &PyPartition) -> PyResult<PyPartition> {
        self.inner
            .find_coatom_above_checked(&partition.inner)
            .map(|p| PyPartition { inner: p })
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn find_join_irred(&mut self, py: Python<'_>, a: &PyPartition, b: &PyPartition) -> PyResult<Option<PyPartition>> {
        self.inner
            .find_join_irred_checked(&a.inner, &b.inner)
            .map(|opt| opt.map(|p| PyPartition { inner: p }))
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn find_meet_irred(&mut self, py: Python<'_>, a: &PyPartition, b: &PyPartition) -> PyResult<Option<PyPartition>> {
        self.inner
            .find_meet_irred_checked(&a.inner, &b.inner)
            .map(|opt| opt.map(|p| PyPartition { inner: p }))
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn join_irreducibles(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        match self.inner.join_irreducibles_checked() {
            Ok(jis) => Ok(jis.iter().map(|p| PyPartition { inner: p.clone() }).collect()),
            Err(e) => Err(crate::resource::ua_to_py(e, py)),
        }
    }

    fn principals(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        match self.inner.principals_checked() {
            Ok(parts) => Ok(parts.iter().map(|p| PyPartition { inner: p.clone() }).collect()),
            Err(e) => Err(crate::resource::ua_to_py(e, py)),
        }
    }

    fn atoms(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        match self.inner.atoms_checked() {
            Ok(atoms) => Ok(atoms.iter().map(|p| PyPartition { inner: p.clone() }).collect()),
            Err(e) => Err(crate::resource::ua_to_py(e, py)),
        }
    }

    fn meet_irreducibles(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        match self.inner.meet_irreducibles_checked() {
            Ok(mis) => Ok(mis.iter().map(|p| PyPartition { inner: p.clone() }).collect()),
            Err(e) => Err(crate::resource::ua_to_py(e, py)),
        }
    }

    fn join_irreducibles_po(&mut self, py: Python<'_>) -> PyResult<crate::lat::PyOrderedSetPartition> {
        use uacalc::alg::conlat::CongruenceLattice;
        match CongruenceLattice::join_irreducibles_po(&mut self.inner) {
            Ok(ordered_set) => Ok(crate::lat::PyOrderedSetPartition {
                inner: std::sync::Arc::new(std::sync::Mutex::new(ordered_set)),
            }),
            Err(e) => Err(crate::resource::limit_string_to_py(&e, py)),
        }
    }

    fn meet_irreducibles_po(&mut self, py: Python<'_>) -> PyResult<crate::lat::PyOrderedSetPartition> {
        use uacalc::alg::conlat::CongruenceLattice;
        match CongruenceLattice::meet_irreducibles_po(&mut self.inner) {
            Ok(ordered_set) => Ok(crate::lat::PyOrderedSetPartition {
                inner: std::sync::Arc::new(std::sync::Mutex::new(ordered_set)),
            }),
            Err(e) => Err(crate::resource::limit_string_to_py(&e, py)),
        }
    }

    fn universe(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        py.detach(|| {
            let _resource = crate::worker_limits::AllowThreadsResourceGuard::enter();
            self.inner.universe_checked()
        })
        .map(|univ| univ.into_iter().map(|p| PyPartition { inner: p }).collect())
        .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn permutability_level(&mut self, py: Python<'_>) -> PyResult<i32> {
        self.inner
            .permutability_level_checked()
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn cg(&mut self, py: Python<'_>, a: usize, b: usize) -> PyResult<PyPartition> {
        match self.inner.cg_checked(a, b) {
            Ok(p) => Ok(PyPartition { inner: p }),
            Err(e) => Err(crate::resource::ua_to_py(e, py)),
        }
    }

    fn complements(&mut self, py: Python<'_>, partition: &PyPartition) -> PyResult<Vec<PyPartition>> {
        self.inner
            .complements_checked(&partition.inner)
            .map(|parts| parts.into_iter().map(|p| PyPartition { inner: p }).collect())
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn find_principal_chain(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        self.inner
            .find_principal_chain_checked()
            .map(|parts| parts.into_iter().map(|p| PyPartition { inner: p }).collect())
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn find_upper_cover(&mut self, py: Python<'_>, congr: &PyPartition) -> PyResult<Option<PyPartition>> {
        self.inner
            .find_upper_cover_checked(&congr.inner)
            .map(|opt| opt.map(|p| PyPartition { inner: p }))
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn irredundant_meet_decomposition(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        self.inner
            .irredundant_meet_decomposition_checked()
            .map(|parts| parts.into_iter().map(|p| PyPartition { inner: p }).collect())
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn find_maximal_chain(&mut self, py: Python<'_>) -> PyResult<Vec<PyPartition>> {
        self.inner
            .find_maximal_chain_checked()
            .map(|parts| parts.into_iter().map(|p| PyPartition { inner: p }).collect())
            .map_err(|e| crate::resource::ua_to_py(e, py))
    }

    fn idempotent_polynomials(&mut self, py: Python<'_>) -> PyResult<Vec<PyIntArray>> {
        match self.inner.idempotent_polynomials() {
            Ok(polynomials) => Ok(polynomials
                .into_iter()
                .map(|ia| PyIntArray { inner: ia })
                .collect()),
            Err(e) => Err(crate::resource::limit_string_to_py(&e, py)),
        }
    }

    fn delta(&mut self, py: Python<'_>, alpha: &PyPartition, beta: &PyPartition) -> PyResult<PyPartition> {
        self.inner
            .delta_checked(&alpha.inner, &beta.inner)
            .map(|p| PyPartition { inner: p })
            .map_err(|e| crate::resource::limit_string_to_py(&e, py))
    }

    fn commutator2(&mut self, py: Python<'_>, alpha: &PyPartition, beta: &PyPartition) -> PyResult<PyPartition> {
        match self.inner.commutator2(&alpha.inner, &beta.inner) {
            Ok(part) => Ok(PyPartition { inner: part }),
            Err(e) => Err(crate::resource::limit_string_to_py(&e, py)),
        }
    }

    fn centralizes(&self, s: &PyBasicBinaryRelation, t: &PyBasicBinaryRelation, delta: &PyPartition) -> bool {
        self.inner.centralizes(&s.inner, &t.inner, &delta.inner)
    }
}


