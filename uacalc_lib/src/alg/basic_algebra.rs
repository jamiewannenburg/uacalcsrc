use pyo3::prelude::*;
use pyo3::conversion::IntoPyObjectExt;
use pyo3::exceptions::PyValueError;
use pyo3::types::{PyAny, PyDict, PyList};
use uacalc::alg::*;
use uacalc::alg::op::{Operation, IntOperation, BasicOperation};
use crate::alg::convert::{operation_to_py, operations_to_py};
use crate::alg::op::similarity_type::PySimilarityType;
use crate::alg::PySubalgebraLattice;
use crate::alg::PyCongruenceLattice;
use crate::alg::PyOperationSymbol;
use crate::alg::universe_map::PyUniverseMap;

/// Python wrapper for BasicAlgebra (for integer universes)
#[pyclass(skip_from_py_object)]
pub struct PyBasicAlgebra {
    pub(crate) inner: uacalc::alg::BasicAlgebra<i32>,
    pub(crate) element_map: Option<PyUniverseMap>,
}

impl PyBasicAlgebra {
    /// Create PyBasicAlgebra from inner Rust type (not exposed to Python)
    pub fn from_inner(inner: uacalc::alg::BasicAlgebra<i32>) -> Self {
        PyBasicAlgebra {
            inner,
            element_map: None,
        }
    }

    pub(crate) fn from_inner_with_map(
        inner: uacalc::alg::BasicAlgebra<i32>,
        element_map: PyUniverseMap,
    ) -> Self {
        PyBasicAlgebra {
            inner,
            element_map: Some(element_map),
        }
    }

    pub(crate) fn from_inner_with_optional_map(
        inner: uacalc::alg::BasicAlgebra<i32>,
        element_map: Option<PyUniverseMap>,
    ) -> Self {
        PyBasicAlgebra { inner, element_map }
    }

    /// Get the inner algebra (for internal use)
    pub(crate) fn get_inner(&self) -> &uacalc::alg::BasicAlgebra<i32> {
        &self.inner
    }

    /// Clone the inner algebra as a boxed trait object.
    /// This is needed for the MaltsevProductDecomposition constructor.
    pub(crate) fn clone_box(&self) -> Box<dyn SmallAlgebra<UniverseItem = i32>> {
        Box::new(self.inner.clone()) as Box<dyn SmallAlgebra<UniverseItem = i32>>
    }

    pub(crate) fn element_map(&self) -> Option<&PyUniverseMap> {
        self.element_map.as_ref()
    }
}

/// Helper function to extract operations from a Python list
fn extract_operations(
    py: Python<'_>,
    ops_list: &Bound<'_, PyList>,
    universe_map: &PyUniverseMap,
) -> PyResult<Vec<Box<dyn Operation>>> {
    let mut rust_ops = Vec::new();
    
    for item in ops_list.iter() {
        
        // Try to extract as PyIntOperation
        if let Ok(op) = item.extract::<PyRef<crate::alg::op::int_operation::PyIntOperation>>() {
            rust_ops.push(Box::new(op.inner.clone()) as Box<dyn Operation>);
        }
        // Try to extract as PyBasicOperation
        else if let Ok(op) = item.extract::<PyRef<crate::alg::op::operation::PyBasicOperation>>() {
            rust_ops.push(Box::new(op.inner.clone()) as Box<dyn Operation>);
        }
        else if let Ok(op) = item.extract::<PyRef<crate::alg::op::abstract_operation::PyAbstractOperationNew>>() {
            op.require_compatible_universe(py, universe_map)?;
            let mut materialized = op.clone();
            let int_op = materialized.materialize_int_operation()?;
            rust_ops.push(Box::new(int_op) as Box<dyn Operation>);
        }
        // Try to extract as PyTermOperationImp
        else if let Ok(term_op) = item.extract::<PyRef<crate::alg::op::term_operation_imp::PyTermOperationImp>>() {
            // Convert TermOperationImp to IntOperation by extracting its table
            let table = term_op.inner.get_table()
                .ok_or_else(|| PyValueError::new_err("TermOperationImp has no table"))?
                .to_vec();
            let symbol = term_op.inner.symbol().clone();
            let set_size = term_op.inner.get_set_size();
            let int_op = IntOperation::new(symbol, set_size, table)
                .map_err(|e| PyValueError::new_err(e))?;
            rust_ops.push(Box::new(int_op) as Box<dyn Operation>);
        }
        else {
            return Err(PyValueError::new_err(
                "Operations must be IntOperation, BasicOperation, AbstractOperation, or TermOperationImp"
            ));
        }
    }
    
    Ok(rust_ops)
}

#[pymethods]
impl PyBasicAlgebra {
    /// Create a new BasicAlgebra (matches Rust BasicAlgebra::new).
    ///
    /// Args:
    ///     name (str): The name of the algebra
    ///     universe (List[int]): The universe set as a list of integers
    ///     operations (Optional[List[Operation]]): List of operations (optional, defaults to empty)
    ///         Supported operation types: IntOperation, BasicOperation, AbstractOperation
    ///
    /// Returns:
    ///     BasicAlgebra: A new BasicAlgebra instance
    ///
    /// Raises:
    ///     ValueError: If operations list contains unsupported types
    #[new]
    #[pyo3(signature = (name, universe, operations=None))]
    fn new(
        py: Python<'_>,
        name: String,
        universe: Vec<Py<PyAny>>,
        operations: Option<&Bound<'_, PyList>>,
    ) -> PyResult<Self> {
        let map = PyUniverseMap::from_objects(py, universe, true)?;
        let set_size = i32::try_from(map.len())
            .map_err(|_| PyValueError::new_err("Universe is too large"))?;
        // Extract operations if provided
        let ops = if let Some(ops_list) = operations {
            extract_operations(py, ops_list, &map)?
        } else {
            Vec::new()
        };

        for operation in &ops {
            if operation.get_set_size() != set_size {
                return Err(PyValueError::new_err(format!(
                    "Operation {} has set size {}, expected {}",
                    operation.symbol(),
                    operation.get_set_size(),
                    set_size
                )));
            }
        }

        let universe_set = (0..set_size).collect();
        let element_map = (!map.is_dense_integer_identity(py)).then_some(map);
        Ok(PyBasicAlgebra {
            inner: uacalc::alg::BasicAlgebra::new(name, universe_set, ops),
            element_map,
        })
    }

    /// Create a new BasicAlgebra with a constant operation.
    ///
    /// Args:
    ///     name (str): The name of the algebra
    ///     universe (Set[int]): The universe set as a list of integers
    ///
    /// Returns:
    ///     BasicAlgebra: A new BasicAlgebra instance with a constant operation
    #[staticmethod]
    fn new_with_constant_op(
        py: Python<'_>,
        name: String,
        universe: Vec<Py<PyAny>>,
    ) -> PyResult<Self> {
        let map = PyUniverseMap::from_objects(py, universe, true)?;
        let set_size = i32::try_from(map.len())
            .map_err(|_| PyValueError::new_err("Universe is too large"))?;
        let universe_set = (0..set_size).collect();
        let mut operations = Vec::new();
        
        if set_size > 0 {
            // Create a constant operation that returns 0
            match uacalc::alg::op::ops::make_constant_int_operation(set_size, 0) {
                Ok(op) => operations.push(op),
                Err(e) => return Err(PyValueError::new_err(format!("Failed to create constant operation: {}", e))),
            }
        }
        
        Ok(PyBasicAlgebra {
            inner: uacalc::alg::BasicAlgebra::new(name, universe_set, operations),
            element_map: (!map.is_dense_integer_identity(py)).then_some(map),
        })
    }

    /// Create a BasicAlgebra from a GeneralAlgebra.
    ///
    /// This constructor converts a GeneralAlgebra (which can have arbitrary Python objects
    /// as universe elements) to a BasicAlgebra (which requires integer universe elements).
    ///
    /// Args:
    ///     general_algebra (GeneralAlgebra): The GeneralAlgebra to convert
    ///
    /// Returns:
    ///     BasicAlgebra: A new BasicAlgebra instance with the same name, universe (as integers),
    ///                   and operations (converted to IntOperation)
    ///
    /// Raises:
    ///     ValueError: If universe elements cannot be converted to integers, or if operations
    ///                  cannot be converted to IntOperation
    #[staticmethod]
    fn from_general_algebra(
        py: Python<'_>,
        general_algebra: &Bound<'_, crate::alg::general_algebra::PyGeneralAlgebra>
    ) -> PyResult<Self> {
        general_algebra.borrow().to_basic_algebra(py)
    }

    /// Get the name of this algebra.
    ///
    /// Returns:
    ///     str: The name of the algebra
    fn name(&self) -> &str {
        self.inner.name()
    }

    /// Set the name of this algebra.
    ///
    /// Args:
    ///     name (str): The new name for the algebra
    fn set_name(&mut self, name: String) {
        self.inner.set_name(name);
    }

    /// Get the description of this algebra.
    ///
    /// Returns:
    ///     Optional[str]: The description of the algebra, or None if not set
    fn description(&self) -> Option<&str> {
        self.inner.description()
    }

    /// Set the description of this algebra.
    ///
    /// Args:
    ///     desc (Optional[str]): The new description for the algebra
    fn set_description(&mut self, desc: Option<String>) {
        self.inner.set_description(desc);
    }

    /// Get the cardinality of this algebra.
    ///
    /// Returns:
    ///     int: The cardinality of the algebra
    fn cardinality(&self) -> i32 {
        self.inner.cardinality()
    }

    /// Get the input size for this algebra.
    ///
    /// Returns:
    ///     int: The input size, or -1 if it exceeds maximum integer value
    fn input_size(&self) -> i32 {
        self.inner.input_size()
    }

    /// Check if this algebra is unary.
    ///
    /// Returns:
    ///     bool: True if all operations have arity 1
    fn is_unary(&self) -> bool {
        self.inner.is_unary()
    }

    /// Check if all operations in this algebra are idempotent.
    ///
    /// Returns:
    ///     bool: True if all operations are idempotent
    fn is_idempotent(&self) -> bool {
        self.inner.is_idempotent()
    }

    /// Check if all operations in this algebra are total.
    ///
    /// Returns:
    ///     bool: True if all operations are total
    fn is_total(&self) -> bool {
        self.inner.is_total()
    }

    /// Check if monitoring is enabled for this algebra.
    ///
    /// Returns:
    ///     bool: True if monitoring is enabled
    fn monitoring(&self) -> bool {
        self.inner.monitoring()
    }

    /// Get the universe using the original Python labels.
    ///
    /// Returns:
    ///     List[Any]: The universe elements as a list
    fn get_universe(&self, py: Python<'_>) -> Vec<Py<PyAny>> {
        if let Some(map) = &self.element_map {
            return map.labels_owned();
        }
        self.inner
            .get_universe_list()
            .unwrap_or_default()
            .into_iter()
            .map(|element| element.into_py_any(py).unwrap())
            .collect()
    }

    /// Get the algebra type.
    ///
    /// Returns:
    ///     str: The algebra type as a string
    fn algebra_type(&self) -> String {
        format!("{:?}", self.inner.algebra_type())
    }

    /// Get the k-th element of the universe.
    ///
    /// Args:
    ///     k (int): The index of the element to retrieve
    ///
    /// Returns:
    ///     Any: The element at index k, or -1/None if k is out of bounds
    fn get_element(&self, py: Python<'_>, k: usize) -> Py<PyAny> {
        if let Some(map) = &self.element_map {
            return map.element(k).unwrap_or_else(|| py.None());
        }
        self.inner.get_element(k).unwrap_or(-1).into_py_any(py).unwrap()
    }

    /// Get the index of an element in the universe.
    ///
    /// Args:
    ///     elem (Any): The element to find the index for
    ///
    /// Returns:
    ///     int: The index of the element, or -1 if not found
    fn element_index(
        &self,
        py: Python<'_>,
        elem: &Bound<'_, PyAny>,
    ) -> PyResult<i32> {
        let index = if let Some(map) = &self.element_map {
            map.index_of(py, elem)?
        } else {
            elem.extract::<i32>()
                .ok()
                .and_then(|element| self.inner.element_index(&element))
        };
        Ok(match index {
            Some(idx) => idx as i32,
            None => -1,
        })
    }

    /// Get the universe as a list.
    ///
    /// Returns:
    ///     List[Any]: The universe elements as a list, or None if not available
    fn get_universe_list(&self, py: Python<'_>) -> Option<Vec<Py<PyAny>>> {
        if let Some(map) = &self.element_map {
            return Some(map.labels_owned());
        }
        self.inner.get_universe_list().map(|universe| {
            universe
                .into_iter()
                .map(|element| element.into_py_any(py).unwrap())
                .collect()
        })
    }

    /// Get the universe order map.
    ///
    /// Returns:
    ///     dict: A mapping from elements to their indices, or None if labels are unhashable
    fn get_universe_order(&self, py: Python<'_>) -> PyResult<Option<Py<PyAny>>> {
        let order = PyDict::new(py);
        if let Some(map) = &self.element_map {
            for (index, label) in map.labels().iter().enumerate() {
                if order.set_item(label.bind(py), index).is_err() {
                    return Ok(None);
                }
            }
        } else {
            for (element, index) in self.inner.get_universe_order().unwrap_or_default() {
                order.set_item(element, index)?;
            }
        }
        Ok(Some(order.into_py_any(py)?))
    }

    /// Check if this algebra uses an integer universe.
    ///
    /// Returns:
    ///     bool: True if the universe is just integers from 0 to n-1
    fn int_universe(&self) -> bool {
        self.element_map.is_none() && self.inner.int_universe()
    }

    /// Reset cached congruence and subalgebra lattices.
    fn reset_con_and_sub(&mut self) {
        self.inner.reset_con_and_sub();
    }

    /// Convert operations to default-value operations (Java UI helper).
    fn convert_to_default_value_ops(&mut self) {
        self.inner.convert_to_default_value_ops();
    }

    /// Python string representation
    fn __str__(&self) -> String {
        self.inner.to_string()
    }

    /// Python repr representation
    fn __repr__(&self) -> String {
        format!("BasicAlgebra({})", self.inner.to_string())
    }

    /// Python equality comparison
    fn __eq__(
        &self,
        py: Python<'_>,
        other: &PyBasicAlgebra,
    ) -> PyResult<bool> {
        if self.inner.name() != other.inner.name()
            || self.inner.cardinality() != other.inner.cardinality()
        {
            return Ok(false);
        }
        match (&self.element_map, &other.element_map) {
            (Some(left), Some(right)) => left.equals(py, right),
            (None, None) => Ok(true),
            _ => Ok(false),
        }
    }

    /// Get the operations of this algebra.
    ///
    /// Returns:
    ///     list: List of Operation objects (IntOperation or BasicOperation)
    ///     
    /// Note: This uses Arc references to avoid deep cloning through trait objects,
    /// which can cause infinite recursion. Operations are reconstructed from their
    /// symbol and table data, which is a shallow operation.
    fn operations(&self, py: Python<'_>) -> PyResult<Vec<Py<PyAny>>> {
        let ops_arc = self.inner.operations_ref_arc();
        let mut result = Vec::new();
        
        for op_arc in ops_arc {
            let symbol = op_arc.symbol().clone();
            let set_size = op_arc.get_set_size();

            if let Some(map) = &self.element_map {
                let table = if let Some(table) = op_arc.get_table() {
                    table.to_vec()
                } else {
                    let table_size = if op_arc.arity() == 0 {
                        1
                    } else {
                        (set_size as usize)
                            .checked_pow(op_arc.arity() as u32)
                            .ok_or_else(|| {
                                PyValueError::new_err("Operation table size overflow")
                            })?
                    };
                    let mut table = Vec::with_capacity(table_size);
                    for encoded in 0..table_size {
                        let args = uacalc::util::horner::horner_inv_same_size(
                            encoded as i32,
                            set_size,
                            op_arc.arity() as usize,
                        );
                        table.push(op_arc.int_value_at(&args).map_err(
                            PyValueError::new_err,
                        )?);
                    }
                    table
                };
                let py_op =
                    crate::alg::op::abstract_operation::PyAbstractOperationNew::from_value_table(
                        symbol,
                        table,
                        map.clone(),
                    )?;
                result.push(Py::new(py, py_op)?.into_any());
                continue;
            }
            
            // Try to get the table - if available, we can reconstruct the operation
            if let Some(table) = op_arc.get_table() {
                let table_vec = table.to_vec();
                
                // Try to create as IntOperation first (most common case)
                if let Ok(int_op) = IntOperation::new(symbol.clone(), set_size, table_vec.clone()) {
                    let py_op = crate::alg::op::int_operation::PyIntOperation {
                        inner: int_op,
                    };
                    result.push(Py::new(py, py_op)?.into_any());
                    continue;
                }
                
                // Try to create as BasicOperation
                if let Ok(basic_op) = BasicOperation::new_with_table(symbol.clone(), set_size, table_vec) {
                    let py_op = crate::alg::op::operation::PyBasicOperation {
                        inner: basic_op,
                    };
                    result.push(Py::new(py, py_op)?.into_any());
                    continue;
                }
            }
            
            // If no table is available, try to create a BasicOperation without a table
            // This is a fallback for operations that don't have tables yet
            if let Ok(basic_op) = BasicOperation::new_safe(symbol.clone(), set_size) {
                let py_op = crate::alg::op::operation::PyBasicOperation {
                    inner: basic_op,
                };
                result.push(Py::new(py, py_op)?.into_any());
                continue;
            }
            
            // If all else fails, return an error
            return Err(PyValueError::new_err(format!(
                "Operation {} (arity: {}, set_size: {}) could not be converted to Python binding",
                symbol.name(),
                symbol.arity(),
                set_size
            )));
        }
        
        Ok(result)
    }

    /// Get the number of operations in this algebra.
    ///
    /// Returns:
    ///     int: The number of operations
    fn operations_count(&self) -> usize {
        // Use get_operations_ref() to avoid infinite recursion limitation in operations()
        self.inner.get_operations_ref().len()
    }

    /// Get the congruence lattice (lazy initialization).
    ///
    /// Returns:
    ///     CongruenceLattice: The congruence lattice
    fn con(&mut self) -> PyCongruenceLattice {
        // Construct a new congruence lattice for this algebra.
        // We create a fresh lattice instance rather than exposing an internal reference.
        PyCongruenceLattice::from_algebra(self)
    }

    /// Get the subalgebra lattice (lazy initialization).
    ///
    /// Returns:
    ///     SubalgebraLattice: The subalgebra lattice
    fn sub(&mut self) -> PySubalgebraLattice {
        // Initialize the subalgebra lattice in the inner algebra and get a reference
        let sub_lat_ref = self.inner.sub();
        // Clone the subalgebra lattice and wrap it for Python
        PySubalgebraLattice::from_inner(sub_lat_ref.clone())
    }

    /// Look up an operation by symbol. Returns None if the symbol is absent
    /// (including a None argument, matching Java HashMap.get).
    fn get_operation(&self, py: Python<'_>, sym: &Bound<'_, PyAny>) -> PyResult<Option<Py<PyAny>>> {
        if sym.is_none() {
            return Ok(None);
        }
        let py_sym: PyRef<PyOperationSymbol> = match sym.extract() {
            Ok(s) => s,
            Err(_) => return Ok(None),
        };
        match Algebra::get_operation(&self.inner, &py_sym.get_inner()) {
            Some(op) => Ok(Some(operation_to_py(py, op.as_ref())?)),
            None => Ok(None),
        }
    }

    /// Map from operation symbols to operations.
    fn get_operations_map(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        let dict = PyDict::new(py);
        for (sym, op) in Algebra::get_operations_map(&self.inner) {
            let py_sym = Py::new(py, PyOperationSymbol::from_inner(sym))?;
            dict.set_item(py_sym, operation_to_py(py, op.as_ref())?)?;
        }
        Ok(dict.into_py_any(py)?)
    }

    /// Similarity type of this algebra.
    fn similarity_type(&self) -> PySimilarityType {
        PySimilarityType::from_inner(self.inner.similarity_type().clone())
    }

    /// Rebuild the similarity type from the current operations.
    fn update_similarity_type(&mut self) {
        Algebra::update_similarity_type(&mut self.inner);
    }

    /// True when ``other`` has the same similarity type.
    fn is_similar_to(&self, other: &PyBasicAlgebra) -> bool {
        self.inner.similarity_type() == other.inner.similarity_type()
    }

    /// Precompute operation tables (no-op when tables already exist).
    fn make_operation_tables(&mut self) {
        Algebra::make_operation_tables(&mut self.inner);
    }

    /// Operations of arity 0.
    fn constant_operations(&self, py: Python<'_>) -> PyResult<Vec<Py<PyAny>>> {
        operations_to_py(py, Algebra::constant_operations(&self.inner))
    }

    /// Universe as a list of labels (Java ``Algebra.universe()`` iteration order).
    fn universe(&self, py: Python<'_>) -> Vec<Py<PyAny>> {
        self.get_universe(py)
    }

    /// Iterator over the universe (materialized list, matching finite Java sets).
    fn iterator(&self, py: Python<'_>) -> Vec<Py<PyAny>> {
        self.get_universe(py)
    }

    /// Parent algebra; None for BasicAlgebra.
    fn parent(&self) -> Option<Py<PyAny>> {
        None
    }

    /// Parent algebras; None for BasicAlgebra.
    fn parents(&self) -> Option<Vec<Py<PyAny>>> {
        None
    }
}