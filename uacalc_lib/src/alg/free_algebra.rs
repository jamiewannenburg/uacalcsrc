use crate::alg::big_product_algebra::PyBigProductAlgebra;
use crate::alg::conlat::congruence_lattice::PyCongruenceLatticeIntArray;
use crate::alg::convert::{
    algebra_type_java_name, operation_to_py, ops_to_basic_algebra, py_to_term, term_to_py,
    vars_map_to_py,
};
use crate::alg::universe_map::PyUniverseMap;
use crate::alg::PyBasicAlgebra;
use crate::eq::PyEquation;
use crate::terms::PyVariableImp;
use crate::util::PyIntArray;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::conversion::IntoPyObjectExt;
use pyo3::types::{PyAny, PyTuple};
use std::collections::HashMap;
use uacalc::alg::{Algebra, SmallAlgebra};
use uacalc::util::int_array::{IntArray, IntArrayTrait};

fn free_py_err(py: Python<'_>, err: String) -> PyErr {
    crate::resource::limit_string_to_py(&err, py)
}

/// Python wrapper for FreeAlgebra
#[pyclass(skip_from_py_object)]
pub struct PyFreeAlgebra {
    inner: uacalc::alg::FreeAlgebra,
    element_map: Option<PyUniverseMap>,
}

impl PyFreeAlgebra {
    pub(crate) fn as_inner(&self) -> &uacalc::alg::FreeAlgebra {
        &self.inner
    }

    fn element_to_python(&self, py: Python<'_>, element: IntArray) -> PyResult<Py<PyAny>> {
        if let Some(map) = &self.element_map {
            let labels = element
                .as_slice()
                .iter()
                .map(|&index| map.element_or_error(index, "Free algebra coordinate"))
                .collect::<PyResult<Vec<_>>>()?;
            Ok(PyTuple::new(py, labels)?.into_py_any(py)?)
        } else {
            Ok(Py::new(py, PyIntArray { inner: element })?.into_any())
        }
    }

    fn element_from_python(
        &self,
        py: Python<'_>,
        element: &Bound<'_, PyAny>,
    ) -> PyResult<IntArray> {
        if let Ok(array) = element.extract::<PyRef<PyIntArray>>() {
            return Ok(array.inner.clone());
        }
        let map = self
            .element_map
            .as_ref()
            .ok_or_else(|| PyValueError::new_err("Expected an IntArray free-algebra element"))?;
        let coordinates: Vec<Py<PyAny>> = element.extract().map_err(|_| {
            PyValueError::new_err("Expected an IntArray or a sequence of base-algebra elements")
        })?;
        let indices = coordinates
            .iter()
            .map(|coordinate| {
                map.index_of(py, coordinate.bind(py))?
                    .map(|index| index as i32)
                    .ok_or_else(|| {
                        PyValueError::new_err("Free-algebra coordinate is not in the base universe")
                    })
            })
            .collect::<PyResult<Vec<_>>>()?;
        IntArray::from_array(indices).map_err(PyValueError::new_err)
    }
}

#[pymethods]
impl PyFreeAlgebra {
    /// Create a new FreeAlgebra with the given base algebra and number of generators.
    ///
    /// Args:
    ///     base (BasicAlgebra): The base algebra
    ///     number_of_gens (int): Number of generators
    ///
    /// Raises:
    ///     ValueError: If construction fails
    #[new]
    fn new(py: Python<'_>, base: &PyBasicAlgebra, number_of_gens: i32) -> PyResult<Self> {
        let rust_base =
            Box::new(base.inner.clone()) as Box<dyn uacalc::alg::SmallAlgebra<UniverseItem = i32>>;

        match uacalc::alg::FreeAlgebra::new_safe(rust_base, number_of_gens) {
            Ok(inner) => Ok(PyFreeAlgebra {
                inner,
                element_map: base.element_map().cloned(),
            }),
            Err(e) => Err(free_py_err(py, e)),
        }
    }

    /// Create a new FreeAlgebra with a custom name.
    ///
    /// Args:
    ///     name (str): The name for the free algebra
    ///     base (BasicAlgebra): The base algebra
    ///     number_of_gens (int): Number of generators
    ///
    /// Raises:
    ///     ValueError: If construction fails
    #[staticmethod]
    fn new_with_name(
        py: Python<'_>,
        name: String,
        base: &PyBasicAlgebra,
        number_of_gens: i32,
    ) -> PyResult<Self> {
        let rust_base =
            Box::new(base.inner.clone()) as Box<dyn uacalc::alg::SmallAlgebra<UniverseItem = i32>>;

        match uacalc::alg::FreeAlgebra::new_with_name_safe(name, rust_base, number_of_gens) {
            Ok(inner) => Ok(PyFreeAlgebra {
                inner,
                element_map: base.element_map().cloned(),
            }),
            Err(e) => Err(free_py_err(py, e)),
        }
    }

    /// Create a new FreeAlgebra with progress control.
    ///
    /// Args:
    ///     base (BasicAlgebra): The base algebra
    ///     number_of_gens (int): Number of generators
    ///     make_universe (bool): Whether to compute the universe
    ///     thin_gens (bool): Whether to thin generators
    ///     decompose (bool): Whether to decompose
    ///
    /// Raises:
    ///     ValueError: If construction fails
    #[staticmethod]
    fn new_with_progress(
        py: Python<'_>,
        base: &PyBasicAlgebra,
        number_of_gens: i32,
        make_universe: bool,
        thin_gens: bool,
        decompose: bool,
    ) -> PyResult<Self> {
        let rust_base =
            Box::new(base.inner.clone()) as Box<dyn uacalc::alg::SmallAlgebra<UniverseItem = i32>>;
        let name = format!("F({}) over {}", number_of_gens, base.inner.name());

        match uacalc::alg::FreeAlgebra::new_with_decompose_safe(
            name,
            rust_base,
            number_of_gens,
            make_universe,
            thin_gens,
            decompose,
            None,
            None,
        ) {
            Ok(inner) => Ok(PyFreeAlgebra {
                inner,
                // SI-factor coordinates are not elements of the base algebra.
                element_map: if decompose {
                    None
                } else {
                    base.element_map().cloned()
                },
            }),
            Err(e) => Err(free_py_err(py, e)),
        }
    }

    /// Create a new FreeAlgebra with relations (finitely presented algebra).
    ///
    /// Args:
    ///     base (BasicAlgebra): The base algebra
    ///     number_of_gens (int): Number of generators
    ///     relations (List[Equation]): The relations
    ///
    /// Raises:
    ///     ValueError: If construction fails
    #[staticmethod]
    fn new_with_relations(
        py: Python<'_>,
        base: &PyBasicAlgebra,
        number_of_gens: i32,
        relations: Vec<PyEquation>,
    ) -> PyResult<Self> {
        let rust_base =
            Box::new(base.inner.clone()) as Box<dyn uacalc::alg::SmallAlgebra<UniverseItem = i32>>;
        let rust_relations: Vec<uacalc::eq::Equation> =
            relations.into_iter().map(|eq| eq.inner).collect();

        match uacalc::alg::FreeAlgebra::new_with_relations_safe(
            rust_base,
            number_of_gens,
            rust_relations,
            None,
        ) {
            Ok(inner) => Ok(PyFreeAlgebra {
                inner,
                // Relations use SI decomposition, so coordinates are factor indices.
                element_map: None,
            }),
            Err(e) => Err(free_py_err(py, e)),
        }
    }

    /// Compute the universe of a free algebra built with ``make_universe=False``.
    fn compute_universe(&mut self, py: Python<'_>) -> PyResult<()> {
        self.inner
            .compute_universe_safe()
            .map_err(|e| free_py_err(py, e))
    }

    /// Get the idempotent terms.
    ///
    /// Returns:
    ///     List[Term]: Idempotent terms (VariableImp / NonVariableTerm)
    fn get_idempotent_terms(&self, py: Python<'_>) -> PyResult<Vec<Py<PyAny>>> {
        match self.inner.get_idempotent_terms() {
            Ok(terms) => terms.iter().map(|t| term_to_py(py, t.as_ref())).collect(),
            Err(e) => Err(free_py_err(py, e)),
        }
    }

    /// Get the algebra type.
    ///
    /// Returns:
    ///     str: The algebra type
    fn algebra_type(&self) -> String {
        algebra_type_java_name(self.inner.algebra_type())
    }

    /// Switch x and y automorphism.
    ///
    /// Returns:
    ///     Optional[Operation]: The automorphism operation, or None if fewer than 2 generators
    fn switch_x_and_y_automorphism(&self, py: Python<'_>) -> PyResult<Option<Py<PyAny>>> {
        match self.inner.switch_x_and_y_automorphism() {
            Ok(Some(op)) => Ok(Some(operation_to_py(py, op.as_ref())?)),
            Ok(None) => Ok(None),
            Err(e) => Err(free_py_err(py, e)),
        }
    }

    /// Java `FreeAlgebra(name, alg, n, makeUniverse, thinGens)`.
    #[staticmethod]
    fn new_with_name_thin(
        py: Python<'_>,
        name: String,
        base: &PyBasicAlgebra,
        number_of_gens: i32,
        make_universe: bool,
        thin_gens: bool,
    ) -> PyResult<Self> {
        let rust_base =
            Box::new(base.inner.clone()) as Box<dyn uacalc::alg::SmallAlgebra<UniverseItem = i32>>;
        match uacalc::alg::FreeAlgebra::new_with_name_thin_safe(
            name,
            rust_base,
            number_of_gens,
            make_universe,
            thin_gens,
        ) {
            Ok(inner) => Ok(PyFreeAlgebra {
                inner,
                element_map: base.element_map().cloned(),
            }),
            Err(e) => Err(free_py_err(py, e)),
        }
    }

    /// Java `FreeAlgebra(name, prod, gens, univList)`.
    #[staticmethod]
    fn new_from_product(
        py: Python<'_>,
        name: String,
        prod: &PyBigProductAlgebra,
        generators: Vec<PyIntArray>,
        universe: Vec<PyIntArray>,
    ) -> PyResult<Self> {
        let gens: Vec<IntArray> = generators.iter().map(|g| g.inner.clone()).collect();
        let univ: Vec<IntArray> = universe.iter().map(|g| g.inner.clone()).collect();
        match uacalc::alg::FreeAlgebra::new_from_product_safe(name, prod.clone_inner(), gens, univ)
        {
            Ok(inner) => Ok(PyFreeAlgebra {
                inner,
                element_map: None,
            }),
            Err(e) => Err(free_py_err(py, e)),
        }
    }

    /// Find equation of A not B.
    ///
    /// Args:
    ///     a (BasicAlgebra): Algebra A
    ///     b (BasicAlgebra): Algebra B
    ///     b_gens (List[int]): Generators for algebra B
    ///
    /// Returns:
    ///     Optional[Equation]: The equation, or None if not found
    #[staticmethod]
    fn find_equation_of_a_not_b(
        py: Python<'_>,
        a: &PyBasicAlgebra,
        b: &PyBasicAlgebra,
        b_gens: Vec<i32>,
    ) -> PyResult<Option<PyEquation>> {
        let a_boxed = a.clone_box();
        let b_boxed = b.clone_box();

        match uacalc::alg::FreeAlgebra::find_equation_of_a_not_b(a_boxed, b_boxed, b_gens) {
            Ok(Some(eq)) => Ok(Some(PyEquation { inner: eq })),
            Ok(None) => Ok(None),
            Err(e) => Err(free_py_err(py, e)),
        }
    }

    /// Get the cardinality of the algebra.
    ///
    /// Returns:
    ///     int: The cardinality
    fn cardinality(&self) -> i32 {
        self.inner.cardinality()
    }

    /// Get the name of the algebra.
    ///
    /// Returns:
    ///     str: The name
    fn name(&self) -> String {
        self.inner.name().to_string()
    }

    /// Set the name of the algebra.
    ///
    /// Args:
    ///     name (str): The new name
    fn set_name(&mut self, name: String) {
        self.inner.set_name(name);
    }

    /// Check if this algebra is unary.
    ///
    /// Returns:
    ///     bool: True if the algebra is unary
    fn is_unary(&self) -> bool {
        self.inner.is_unary()
    }

    /// Check if this algebra is idempotent.
    ///
    /// Returns:
    ///     bool: True if the algebra is idempotent
    fn is_idempotent(&self) -> bool {
        self.inner.is_idempotent()
    }

    /// Check if this algebra is total.
    ///
    /// Returns:
    ///     bool: True if the algebra is total
    fn is_total(&self) -> bool {
        self.inner.is_total()
    }

    /// Get the number of operations.
    ///
    /// Returns:
    ///     int: The number of operations
    fn operations_count(&self) -> usize {
        self.inner.get_operations_ref().len()
    }

    /// Java `operations()` — table-backed ops so `intValueAt` works from Python.
    fn operations(&self, py: Python<'_>) -> PyResult<Vec<Py<PyAny>>> {
        let mut result = Vec::new();
        for op in self.inner.operations() {
            result.push(operation_to_py(py, op.as_ref())?);
        }
        Ok(result)
    }

    /// Java `getTerms()`.
    fn get_terms(&self, py: Python<'_>) -> PyResult<Vec<Py<PyAny>>> {
        match self.inner.get_inner().get_terms() {
            Some(terms) => terms.iter().map(|t| term_to_py(py, t.as_ref())).collect(),
            None => Ok(Vec::new()),
        }
    }

    /// Java `getTerm(elt)`.
    fn get_term(&self, py: Python<'_>, element: &Bound<'_, PyAny>) -> PyResult<Option<Py<PyAny>>> {
        let element = self.element_from_python(py, element)?;
        match self.inner.get_inner().get_term(&element) {
            Some(term) => Ok(Some(term_to_py(py, term)?)),
            None => Ok(None),
        }
    }

    /// Java `getElementFromTerm(term)`.
    fn get_element_from_term(
        &self,
        py: Python<'_>,
        term: &Bound<'_, PyAny>,
    ) -> PyResult<Option<Py<PyAny>>> {
        let rust_term = py_to_term(term)?;
        self.inner
            .get_inner()
            .get_element_from_term(rust_term.as_ref())
            .map(|element| self.element_to_python(py, element))
            .transpose()
    }

    /// Java `getProductAlgebra()`.
    fn get_product_algebra(&self) -> PyBigProductAlgebra {
        PyBigProductAlgebra::from_cloned(self.inner.get_inner().get_product_algebra())
    }

    /// Java `superAlgebra()` — same as the product algebra for a free algebra.
    fn super_algebra(&self) -> PyBigProductAlgebra {
        self.get_product_algebra()
    }

    /// Java `generators()`.
    fn generators(&self, py: Python<'_>) -> PyResult<Vec<Py<PyAny>>> {
        self.inner
            .get_inner()
            .generators()
            .iter()
            .cloned()
            .map(|element| self.element_to_python(py, element))
            .collect()
    }

    /// Java `getVariables()`.
    fn get_variables(&self) -> Vec<PyVariableImp> {
        self.inner
            .get_inner()
            .get_variables()
            .unwrap_or_default()
            .into_iter()
            .map(|inner| PyVariableImp { inner })
            .collect()
    }

    /// Java `getVariableToGeneratorMap()`.
    fn get_variable_to_generator_map(&self, py: Python<'_>) -> PyResult<Option<Py<PyAny>>> {
        match self.inner.get_inner().get_variable_to_generator_map() {
            Some(map) => Ok(Some(vars_map_to_py(py, map)?)),
            None => Ok(None),
        }
    }

    /// Get the universe as a list.
    ///
    /// Returns:
    ///     List[IntArray]: The universe elements
    fn get_universe_list(&self, py: Python<'_>) -> PyResult<Vec<Py<PyAny>>> {
        self.inner
            .universe()
            .map(|element| self.element_to_python(py, element))
            .collect()
    }

    /// Get the universe order as a dictionary.
    ///
    /// Returns:
    ///     Dict[IntArray, int]: The universe order mapping
    fn get_universe_order(&self) -> Option<HashMap<PyIntArray, usize>> {
        // This is a simplified implementation
        // The full implementation would need to handle IntArray as keys
        None
    }

    /// Get an element by its index.
    ///
    /// Args:
    ///     index (int): The index of the element
    ///
    /// Returns:
    ///     IntArray: The element at the given index
    fn get_element(&self, py: Python<'_>, index: usize) -> PyResult<Option<Py<PyAny>>> {
        self.inner
            .get_element(index)
            .map(|element| self.element_to_python(py, element))
            .transpose()
    }

    /// Get the index of an element.
    ///
    /// Args:
    ///     element (IntArray): The element to find the index for
    ///
    /// Returns:
    ///     int: The index of the element
    fn element_index(&self, py: Python<'_>, element: &Bound<'_, PyAny>) -> PyResult<Option<usize>> {
        let element = self.element_from_python(py, element)?;
        Ok(self.inner.element_index(&element))
    }

    /// String representation of the algebra.
    ///
    /// Returns:
    ///     str: String representation
    fn __str__(&self) -> String {
        format!("{}", self.inner)
    }

    /// String representation for debugging.
    ///
    /// Returns:
    ///     str: Debug string representation
    fn __repr__(&self) -> String {
        format!(
            "FreeAlgebra(name='{}', cardinality={})",
            self.name(),
            self.cardinality()
        )
    }

    /// Equality comparison.
    ///
    /// Args:
    ///     other (FreeAlgebra): The other algebra to compare with
    ///
    /// Returns:
    ///     bool: True if equal
    fn __eq__(&self, other: &PyFreeAlgebra) -> bool {
        self.inner == other.inner
    }

    /// Hash function for use in sets and dictionaries.
    ///
    /// Returns:
    ///     int: Hash value
    fn __hash__(&self) -> u64 {
        use std::collections::hash_map::DefaultHasher;
        use std::hash::{Hash, Hasher};

        let mut hasher = DefaultHasher::new();
        self.inner.hash(&mut hasher);
        hasher.finish()
    }

    /// Length function for use with len().
    ///
    /// Returns:
    ///     int: Cardinality of the algebra
    fn __len__(&self) -> usize {
        self.inner.cardinality() as usize
    }

    fn to_basic_algebra(&self) -> PyResult<PyBasicAlgebra> {
        ops_to_basic_algebra(
            self.inner.name().to_string(),
            self.inner.cardinality(),
            uacalc::alg::Algebra::operations(&self.inner),
        )
    }

    /// Get the congruence lattice (lazy initialization).
    ///
    /// Returns:
    ///     CongruenceLatticeIntArray: The congruence lattice
    fn con(&mut self) -> PyCongruenceLatticeIntArray {
        let con_lat = self.inner.con();
        PyCongruenceLatticeIntArray {
            inner: con_lat.clone(),
        }
    }
}
