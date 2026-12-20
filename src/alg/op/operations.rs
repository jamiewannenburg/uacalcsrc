use std::collections::HashMap;
use std::sync::Arc;
use crate::alg::op::{Operation, OperationSymbol, IntOperation, SimilarityType};
use crate::util::array_incrementor::ArrayIncrementor as PermArrayIncrementor;
use crate::util::sequence_generator::ArrayIncrementor;
use crate::util::horner;
use crate::util::array_string as ArrayString;
use crate::util::permutation_generator::PermutationGenerator;
use crate::util::sequence_generator::SequenceGenerator;

/// Operations is a factory module with static methods to make and test Operations.
/// 
/// This module provides factory methods for creating various types of operations,
/// as well as testing methods for checking properties of operations (commutativity,
/// associativity, idempotence, etc.).

// =============================================================================
// Testing Methods
// =============================================================================

/// Test if a unary operation commutes with another operation.
/// This can be used to test if an operation is an endomorphism (or automorphism).
///
/// # Arguments
/// * `unary_op` - The unary operation to test
/// * `op` - The operation to test against
///
/// # Returns
/// `true` if the operations commute, `false` otherwise
pub fn commutes_unary(unary_op: &dyn Operation, op: &dyn Operation) -> Result<bool, String> {
    if unary_op.arity() != 1 {
        return Err("First operation must be unary".to_string());
    }
    
    let set_size = op.get_set_size();
    if unary_op.get_set_size() != set_size {
        return Err("Operations must have the same set size".to_string());
    }
    
    let arity = op.arity() as usize;
    let total = (set_size as usize).pow(arity as u32);
    
    for idx in 0..total {
        let arr = horner::horner_inv_same_size(idx as i32, set_size, arity);
        let result = op.int_value_at(&arr)?;
        let v = unary_op.int_value_at(&[result])?;
        
        let mut image_arr = vec![0i32; arity];
        for i in 0..arity {
            image_arr[i] = unary_op.int_value_at(&[arr[i]])?;
        }
        
        if op.int_value_at(&image_arr)? != v {
            return Ok(false);
        }
    }
    
    Ok(true)
}

/// Test if a map defines a homomorphism with respect to these operations.
/// The operations must have the same arity.
///
/// # Arguments
/// * `map` - An array defining the map
/// * `op0` - The first operation
/// * `op1` - The second operation
///
/// # Returns
/// `true` if the map is a homomorphism, `false` otherwise
pub fn commutes_map(map: &[i32], op0: &dyn Operation, op1: &dyn Operation) -> Result<bool, String> {
    if op0.arity() != op1.arity() {
        return Err("Operations must have the same arity".to_string());
    }
    
    let set_size = op0.get_set_size();
    let arity = op0.arity() as usize;
    let total = (set_size as usize).pow(arity as u32);
    
    for idx in 0..total {
        let arr = horner::horner_inv_same_size(idx as i32, set_size, arity);
        let result = op0.int_value_at(&arr)?;
        let v = map[result as usize];
        
        let mut image_arr = vec![0i32; arity];
        for i in 0..arity {
            image_arr[i] = map[arr[i] as usize];
        }
        
        if op1.int_value_at(&image_arr)? != v {
            return Ok(false);
        }
    }
    
    Ok(true)
}

/// Test if an operation is total.
pub fn is_total(op: &dyn Operation) -> Result<bool, String> {
    op.is_total()
}

/// Test if an operation is idempotent: f(x,x,...,x) = x for all x.
pub fn is_idempotent(op: &dyn Operation) -> Result<bool, String> {
    op.is_idempotent()
}

/// Test if an operation is binary and commutative.
pub fn is_commutative(op: &dyn Operation) -> Result<bool, String> {
    if op.arity() != 2 {
        return Ok(false);
    }
    is_totally_symmetric(op)
}

/// Test if an operation is totally symmetric (invariant under all permutations of variables).
pub fn is_totally_symmetric(op: &dyn Operation) -> Result<bool, String> {
    is_totally_symmetric_impl(op)
}

/// Java ``Operations.isTotallySymmetric`` semantics (nondecreasing argument tuples,
/// all value permutations must agree).
pub fn is_totally_symmetric_impl(op: &dyn Operation) -> Result<bool, String> {
    let arity = op.arity() as usize;
    let size = op.get_set_size();
    if arity == 0 {
        // Java Operations.isTotallySymmetric throws ArrayIndexOutOfBoundsException on arity 0.
        return Err(
            "isTotallySymmetric is undefined for arity-0 operations (Java ArrayIndexOutOfBoundsException)"
                .to_string(),
        );
    }
    let mut arg = vec![0i32; arity];
    let mut tuples = Vec::new();
    let mut inc = SequenceGenerator::nondecreasing_sequence_incrementor(&mut arg, size - 1);
    while inc.increment() {
        tuples.push(inc.get_current());
    }
    for tuple in tuples {
        if !tuple_invariant_under_value_permutations(op, &tuple)? {
            return Ok(false);
        }
    }
    Ok(true)
}

fn tuple_invariant_under_value_permutations(
    op: &dyn Operation,
    arg: &[i32],
) -> Result<bool, String> {
    let value = op.int_value_at(arg)?;
    let mut argx = arg.to_vec();
    let mut incx = PermutationGenerator::list_incrementor(&mut argx);
    while PermArrayIncrementor::increment(&mut incx) {
        if op.int_value_at(&incx.current())? != value {
            return Ok(false);
        }
    }
    Ok(true)
}

/// Delegate totally-symmetric check for any operation reference (including unsized trait objects).
pub fn is_totally_symmetric_for<O: Operation>(op: &O) -> Result<bool, String> {
    is_totally_symmetric_impl(op)
}

/// Test if an operation is binary and associative.
pub fn is_associative(op: &dyn Operation) -> Result<bool, String> {
    op.is_associative()
}

/// Check if a ternary operation is a Maltsev operation.
/// A Maltsev operation satisfies: f(x,y,y) = x and f(x,x,y) = y for all x,y.
pub fn is_maltsev(op: &dyn Operation) -> Result<bool, String> {
    op.is_maltsev()
}

/// Find the first argument combination where two operations differ.
///
/// # Arguments
/// * `op0` - The first operation
/// * `op1` - The second operation
///
/// # Returns
/// * `Some(args)` - The first argument combination where the operations differ
/// * `None` - If the operations are equal
pub fn find_difference(op0: &dyn Operation, op1: &dyn Operation) -> Result<Option<Vec<i32>>, String> {
    // Match Java Operations.findDifference: set-size check first, then arity,
    // then SequenceGenerator.sequenceIncrementor (rightmost index first).
    let n = op0.get_set_size();
    if n != op1.get_set_size() {
        return Err("Ops have different set sizes".to_string());
    }
    let arity = op0.arity();
    if arity != op1.arity() {
        return Err("Ops have different arities".to_string());
    }

    let mut arr = vec![0i32; arity as usize];
    if op0.int_value_at(&arr)? != op1.int_value_at(&arr)? {
        return Ok(Some(arr));
    }
    let len = arr.len();
    if len == 0 {
        return Ok(None);
    }
    loop {
        let mut i = len;
        let mut incremented = false;
        while i > 0 {
            i -= 1;
            if arr[i] < n - 1 {
                arr[i] += 1;
                for j in (i + 1)..len {
                    arr[j] = 0;
                }
                incremented = true;
                break;
            }
        }
        if !incremented {
            break;
        }
        if op0.int_value_at(&arr)? != op1.int_value_at(&arr)? {
            return Ok(Some(arr));
        }
    }

    Ok(None)
}

/// Test if two operations have the same int values on the common sized set.
/// They may have different symbols.
pub fn equal_values(op0: &dyn Operation, op1: &dyn Operation) -> Result<bool, String> {
    Ok(find_difference(op0, op1)?.is_none())
}

// =============================================================================
// Additional Constructors (matching Java public API)
// =============================================================================

/// Table-ize any operation so later factory methods can return `IntOperation`.
use crate::resource::UaError;

#[inline]
fn int_op_string(r: Result<Box<dyn Operation>, UaError>) -> Result<Box<dyn Operation>, String> {
    r.map_err(Into::into)
}

pub fn make_int_operation_from_dyn(op: &dyn Operation) -> Result<Box<dyn Operation>, UaError> {
    if let Some(table) = op.get_table() {
        return make_int_operation(op.symbol().clone(), op.get_set_size(), table.to_vec());
    }
    let arity = op.arity();
    let set_size = op.get_set_size();
    let table = if arity == 0 {
        vec![op.int_value_at(&[]).map_err(crate::resource::UaError::from)?]
    } else {
        let mut table = crate::resource::alloc_i32_table(set_size as usize, arity as u32)?;
        for i in 0..table.len() {
            crate::resource::checkpoint()?;
            let args = horner::horner_inv_same_size(i as i32, set_size, arity as usize);
            table[i] = op.int_value_at(&args).map_err(crate::resource::UaError::from)?;
        }
        table
    };
    make_int_operation(op.symbol().clone(), set_size, table)
}

/// Make Jónsson operations from a near-unanimity function, omitting the two projections.
///
/// Matches Java `Operations.makeJonssonOperationsFromNUF`. A binary NUF yields
/// `Illegal Capacity: -1` from `new ArrayList<>(2 * arity - 5)`.
pub fn make_jonsson_operations_from_nuf(nuf: &dyn Operation) -> Result<Vec<Box<dyn Operation>>, String> {
    let nuf_arity = nuf.arity();
    let cap = 2 * nuf_arity - 5;
    if cap < 0 {
        return Err(format!("Illegal Capacity: {}", cap));
    }
    let table_op = make_int_operation_from_dyn(nuf).map_err(|e| e.to_string())?;
    let arc: Arc<dyn Operation> = Arc::from(table_op);
    let mut ans = Vec::with_capacity(cap as usize);
    let mut reduct_array = vec![0i32; nuf_arity as usize];
    for i in 0..nuf_arity as usize {
        if i + 1 == nuf_arity as usize {
            reduct_array[i] = 2;
        } else if i + 2 == nuf_arity as usize {
            reduct_array[i] = 1;
        } else {
            reduct_array[i] = 0;
        }
    }
    ans.push(make_derived_operation(arc.clone(), reduct_array.clone(), 3)?);
    let mut k = 1;
    while k < nuf_arity - 2 {
        for i in 0..nuf_arity as usize {
            if (i as i32) < nuf_arity - (k + 1) {
                reduct_array[i] = 0;
            } else {
                reduct_array[i] = 2;
            }
        }
        reduct_array[(nuf_arity - k - 2) as usize] = 1;
        ans.push(make_derived_operation(arc.clone(), reduct_array.clone(), 3)?);
        k += 1;
    }
    Ok(ans)
}

/// The unary operation that cyclically shifts a vector left.
///
/// Algebra size is `root_size ** vec_size`. Symbol name is Java's `"leftshift"`.
pub fn make_left_shift(vec_size: i32, root_size: i32) -> Result<Box<dyn Operation>, String> {
    if vec_size <= 0 || root_size <= 0 {
        return Err("vecSize and rootSize must be positive".to_string());
    }
    let alg_size = power(root_size, vec_size);
    let sym = OperationSymbol::new_safe("leftshift", 1, false)?;
    let table_size = alg_size as usize;
    let mut table = Vec::with_capacity(table_size);
    for encoded in 0..alg_size {
        let mut arr = horner::horner_inv_same_size(encoded, root_size, vec_size as usize);
        if !arr.is_empty() {
            arr.rotate_left(1);
        }
        table.push(horner::horner_same_size(&arr, root_size));
    }
    int_op_string(make_int_operation(sym, alg_size, table))
}

/// Maps a pair of vectors `(x, y)` to `(y_{k-1}, x_0, ..., x_{k-2})`.
///
/// Symbol name is Java's `"binrightshift"`.
pub fn make_binary_left_shift(vec_size: i32, root_size: i32) -> Result<Box<dyn Operation>, String> {
    if vec_size <= 0 || root_size <= 0 {
        return Err("vecSize and rootSize must be positive".to_string());
    }
    let alg_size = power(root_size, vec_size);
    let sym = OperationSymbol::new_safe("binrightshift", 2, false)?;
    let table_size = (alg_size as usize).pow(2);
    let mut table = Vec::with_capacity(table_size);
    for k in 0..table_size {
        let args = horner::horner_inv_same_size(k as i32, alg_size, 2);
        let arr0 = horner::horner_inv_same_size(args[0], root_size, vec_size as usize);
        let arr1 = horner::horner_inv_same_size(args[1], root_size, vec_size as usize);
        let mut ans = vec![0i32; vec_size as usize];
        for i in 1..vec_size as usize {
            ans[i] = arr0[i - 1];
        }
        if vec_size > 0 {
            ans[0] = arr1[(vec_size as usize) - 1];
        }
        table.push(horner::horner_same_size(&ans, root_size));
    }
    int_op_string(make_int_operation(sym, alg_size, table))
}

/// Diagonal operation of arity `vec_size` on `root_size ** vec_size` elements.
///
/// Symbol name is Java's `"diagonal"`.
pub fn make_matrix_diagonal_op(vec_size: i32, root_size: i32) -> Result<Box<dyn Operation>, String> {
    if vec_size <= 0 || root_size <= 0 {
        return Err("vecSize and rootSize must be positive".to_string());
    }
    let alg_size = power(root_size, vec_size);
    let arity = vec_size;
    let sym = OperationSymbol::new_safe("diagonal", arity, false)?;
    let table_size = (alg_size as usize).pow(arity as u32);
    let mut table = Vec::with_capacity(table_size);
    for k in 0..table_size {
        let args = horner::horner_inv_same_size(k as i32, alg_size, arity as usize);
        let mut ans = vec![0i32; vec_size as usize];
        for i in 0..vec_size as usize {
            let vec_i = horner::horner_inv_same_size(args[i], root_size, vec_size as usize);
            ans[i] = vec_i[i];
        }
        table.push(horner::horner_same_size(&ans, root_size));
    }
    int_op_string(make_int_operation(sym, alg_size, table))
}

/// Make a module operation with the given modulus and coefficients: f(x1,...,xk) = sum c_i x_i (mod m).
pub fn make_module_operation(modulus: i32, coeffs: &[i32]) -> Result<Box<dyn Operation>, String> {
    if modulus <= 0 { return Err("Modulus must be positive".to_string()); }
    let arity = coeffs.len() as i32;
    let sym = OperationSymbol::new_safe("module", arity, false)?;
    let table_size = (modulus as usize).pow(arity as u32);
    let mut table = Vec::with_capacity(table_size);
    for k in 0..table_size {
        let args = horner::horner_inv_same_size(k as i32, modulus, arity as usize);
        let mut acc = 0i32;
        for i in 0..arity as usize {
            acc = (acc + coeffs[i] * args[i]) % modulus;
        }
        table.push((acc + modulus) % modulus);
    }
    int_op_string(make_int_operation(sym, modulus, table))
}

/// Number of self-maps of an `n`-element set (`n^n`).
fn transformation_count(n: i32) -> Result<i32, String> {
    if n <= 0 {
        return Err("Set size must be positive".to_string());
    }
    let mut pow: i32 = 1;
    for _ in 0..n {
        pow = pow.checked_mul(n).ok_or_else(|| {
            format!("n^n does not fit in i32 (n={n})")
        })?;
    }
    Ok(pow)
}

/// Compose two self-maps encoded as Horner integers in base `n`.
fn compose_encoded(n: i32, f_code: i32, g_code: i32) -> Result<i32, String> {
    use crate::util::horner;
    let f = horner::horner_inv_same_size(f_code, n, n as usize);
    let g = horner::horner_inv_same_size(g_code, n, n as usize);
    let mut image = vec![0i32; n as usize];
    for i in 0..n as usize {
        let gi = g[i];
        if gi < 0 || gi >= n {
            return Err(format!(
                "decoded map coordinate {gi} is outside 0..{n}"
            ));
        }
        image[i] = f[gi as usize];
    }
    Ok(horner::horner_same_size(&image, n))
}

/// Binary composition of self-maps, evaluated on demand like Java `intValueAt`.
///
/// A value table is filled only by [`Operation::make_table`]. Java builds one
/// only for `n <= 4` (and its `makeTable` is an unfinished stub). Here `n <= 4`
/// materializes a correct base-`pow` table; larger `n` materializes only when a
/// memory limit is set and the table fits in it.
#[derive(Clone, Debug)]
struct CompositionOperation {
    symbol: OperationSymbol,
    n: i32,
    pow: i32,
    table: Option<std::sync::Arc<[i32]>>,
}

impl CompositionOperation {
    fn new(n: i32, pow: i32) -> Result<Self, String> {
        let symbol = OperationSymbol::new_safe("comp", 2, false)?;
        Ok(Self {
            symbol,
            n,
            pow,
            table: None,
        })
    }
}

impl std::fmt::Display for CompositionOperation {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(
            f,
            "CompositionOperation(n={}, pow={}, table={})",
            self.n,
            self.pow,
            self.table.is_some()
        )
    }
}

impl Operation for CompositionOperation {
    fn arity(&self) -> i32 {
        2
    }

    fn get_set_size(&self) -> i32 {
        self.pow
    }

    fn symbol(&self) -> &OperationSymbol {
        &self.symbol
    }

    fn value_at(&self, args: &[i32]) -> Result<i32, String> {
        self.int_value_at(args)
    }

    fn value_at_arrays(&self, args: &[&[i32]]) -> Result<Vec<i32>, String> {
        if args.is_empty() {
            return Err("No argument arrays provided".to_string());
        }
        let length = args[0].len();
        let mut result = Vec::with_capacity(length);
        for i in 0..length {
            let mut single = Vec::with_capacity(args.len());
            for arg in args {
                if arg.len() != length {
                    return Err("All argument arrays must have the same length".to_string());
                }
                single.push(arg[i]);
            }
            result.push(self.int_value_at(&single)?);
        }
        Ok(result)
    }

    fn int_value_at(&self, args: &[i32]) -> Result<i32, String> {
        if args.len() != 2 {
            return Err(format!("Expected 2 arguments, got {}", args.len()));
        }
        for &arg in args {
            if arg < 0 || arg >= self.pow {
                return Err(format!(
                    "Argument {arg} is out of bounds [0, {})",
                    self.pow
                ));
            }
        }
        compose_encoded(self.n, args[0], args[1])
    }

    fn int_value_at_horner(&self, arg: i32) -> Result<i32, String> {
        if let Some(table) = &self.table {
            if arg < 0 || arg as usize >= table.len() {
                return Err(format!(
                    "Horner index {arg} is out of bounds [0, {})",
                    table.len()
                ));
            }
            return Ok(table[arg as usize]);
        }
        let args = crate::util::horner::horner_inv_same_size(arg, self.pow, 2);
        self.int_value_at(&args)
    }

    fn make_table(&mut self) -> Result<(), String> {
        if self.table.is_some() {
            return Ok(());
        }
        let entries = (self.pow as u64)
            .checked_mul(self.pow as u64)
            .ok_or_else(|| "composition table size overflows".to_string())?;
        let bytes = entries
            .checked_mul(4)
            .ok_or_else(|| "composition table size overflows".to_string())?;
        if self.n > 4 {
            match crate::resource::memory_limit() {
                Some(limit) if bytes <= limit => {}
                Some(limit) => {
                    return Err(format!(
                        "composition table of {bytes} bytes exceeds memory limit {limit}"
                    ));
                }
                // Java's makeTable returns immediately for n > 4. With no budget
                // configured, stay lazy instead of allocating pow^2 entries.
                None => return Ok(()),
            }
        }
        let mut table = crate::resource::alloc_i32_table(self.pow as usize, 2)
            .map_err(|e| e.to_string())?;
        for k in 0..table.len() {
            let args = crate::util::horner::horner_inv_same_size(k as i32, self.pow, 2);
            table[k] = compose_encoded(self.n, args[0], args[1])?;
        }
        self.table = Some(table.into());
        Ok(())
    }

    fn get_table(&self) -> Option<&[i32]> {
        self.table.as_deref()
    }

    fn get_table_force(&mut self, make_table: bool) -> Result<&[i32], String> {
        if make_table {
            self.make_table()?;
        }
        self.table
            .as_deref()
            .ok_or_else(|| "composition table is not materialized".to_string())
    }

    fn is_table_based(&self) -> bool {
        self.table.is_some()
    }

    fn is_idempotent(&self) -> Result<bool, String> {
        // comp(x, x) = x for every self-map only on a 1-element set.
        Ok(self.pow <= 1)
    }

    fn is_associative(&self) -> Result<bool, String> {
        Ok(true)
    }

    fn is_commutative(&self) -> Result<bool, String> {
        Ok(self.n <= 1)
    }

    fn is_totally_symmetric(&self) -> Result<bool, String> {
        Ok(self.n <= 1)
    }

    fn is_maltsev(&self) -> Result<bool, String> {
        Ok(false)
    }

    fn is_total(&self) -> Result<bool, String> {
        Ok(true)
    }

    fn clone_box(&self) -> Box<dyn Operation> {
        Box::new(self.clone())
    }
}

/// Make a composition operation for transformation semigroups.
///
/// Composes two self-maps of an `n`-element set. Each map is a length-`n`
/// tuple encoded as a Horner integer in base `n`, so the universe has `n^n`
/// elements and `pow` must be that count. `comp(f, g) = f ∘ g`, where
/// `(f ∘ g)(x) = f(g(x))`. Values are computed on demand (no eager table).
///
/// # Arguments
/// * `n` - The size of the underlying set `{0..n-1}`
/// * `pow` - Must equal `n^n`
pub fn make_composition_op(n: i32, pow: i32) -> Result<Box<dyn Operation>, String> {
    let expected = transformation_count(n)?;
    if pow != expected {
        return Err(format!(
            "pow must be n^n (the number of self-maps of an n-element set); got n={n}, pow={pow}, expected {expected}"
        ));
    }
    Ok(Box::new(CompositionOperation::new(n, pow)?))
}

// =============================================================================
// Factory Methods - Basic Operations
// =============================================================================

/// Construct an Operation from a value table.
///
/// # Arguments
/// * `symbol` - The operation symbol (name and arity)
/// * `alg_size` - The algebra size
/// * `value_table` - A Horner-encoded table of the values of the operation
///
/// # Returns
/// A new IntOperation with the given table
pub fn make_int_operation(
    symbol: OperationSymbol,
    alg_size: i32,
    value_table: Vec<i32>,
) -> Result<Box<dyn Operation>, crate::resource::UaError> {
    crate::resource::try_charge((value_table.len() as u64).saturating_mul(4))?;
    make_int_operation_precharged(symbol, alg_size, value_table)
}

/// Like [`make_int_operation`] when the table bytes were already charged (e.g. via [`alloc_i32_table`]).
pub fn make_int_operation_precharged(
    symbol: OperationSymbol,
    alg_size: i32,
    value_table: Vec<i32>,
) -> Result<Box<dyn Operation>, crate::resource::UaError> {
    let op = IntOperation::new(symbol, alg_size, value_table).map_err(UaError::Message)?;
    Ok(Box::new(op))
}

/// Construct an Operation from a value table with a string symbol name.
pub fn make_int_operation_str(
    symbol: &str,
    arity: i32,
    alg_size: i32,
    value_table: Vec<i32>,
) -> Result<Box<dyn Operation>, crate::resource::UaError> {
    let sym = OperationSymbol::new_safe(symbol, arity, false).map_err(UaError::Message)?;
    make_int_operation(sym, alg_size, value_table)
}

/// Construct a binary operation from a 2D table.
///
/// # Arguments
/// * `symbol` - The operation symbol
/// * `alg_size` - The algebra size
/// * `table` - A 2D table where table[i][j] = f(i,j)
pub fn make_binary_int_operation(
    symbol: OperationSymbol,
    alg_size: i32,
    table: Vec<Vec<i32>>,
) -> Result<Box<dyn Operation>, String> {
    if symbol.arity() != 2 {
        return Err("Symbol must have arity 2 for binary operation".to_string());
    }
    
    let mut value_table = Vec::with_capacity((alg_size * alg_size) as usize);
    for i in 0..alg_size {
        if table[i as usize].len() != alg_size as usize {
            return Err(format!("Row {} has incorrect length", i));
        }
        for j in 0..alg_size {
            value_table.push(table[i as usize][j as usize]);
        }
    }
    
    int_op_string(make_int_operation(symbol, alg_size, value_table))
}

/// Make a constant (nullary) integer operation.
///
/// # Arguments
/// * `alg_size` - The algebra size
/// * `elt` - The constant element to return
pub fn make_constant_int_operation(alg_size: i32, elt: i32) -> Result<Box<dyn Operation>, String> {
    make_constant_int_operation_with_prefix("c", alg_size, elt)
}

/// Make a constant (nullary) integer operation with a custom symbol prefix.
pub fn make_constant_int_operation_with_prefix(
    symbol_prefix: &str,
    alg_size: i32,
    elt: i32,
) -> Result<Box<dyn Operation>, String> {
    if elt < 0 || elt >= alg_size {
        return Err(format!("Element {} out of range [0, {})", elt, alg_size));
    }
    
    let sym = OperationSymbol::new_safe(&format!("{}{}", symbol_prefix, elt), 0, false)?;
    let value_table = vec![elt];
    int_op_string(make_int_operation(sym, alg_size, value_table))
}

/// Make all constant (nullary) operations for the given algebra size.
pub fn make_constant_int_operations(alg_size: i32) -> Result<Vec<Box<dyn Operation>>, String> {
    let mut ops = Vec::with_capacity(alg_size as usize);
    for i in 0..alg_size {
        ops.push(make_constant_int_operation(alg_size, i)?);
    }
    Ok(ops)
}

/// Make a unary operation that transposes (swaps) two elements.
///
/// # Arguments
/// * `alg_size` - The algebra size
/// * `a0` - The first element to swap
/// * `a1` - The second element to swap
pub fn make_transposition(alg_size: i32, a0: i32, a1: i32) -> Result<Box<dyn Operation>, String> {
    if a0 < 0 || a0 >= alg_size || a1 < 0 || a1 >= alg_size {
        return Err("Elements out of range".to_string());
    }
    
    let sym = OperationSymbol::new_safe(&format!("transposition{}-{}", a0, a1), 1, false)?;
    let mut value_table = Vec::with_capacity(alg_size as usize);
    
    for i in 0..alg_size {
        if i == a0 {
            value_table.push(a1);
        } else if i == a1 {
            value_table.push(a0);
        } else {
            value_table.push(i);
        }
    }
    
    int_op_string(make_int_operation(sym, alg_size, value_table))
}

/// Make a unary operation that is a full cycle: f(x) = (x + 1) mod alg_size.
pub fn make_full_cycle(alg_size: i32) -> Result<Box<dyn Operation>, String> {
    let sym = OperationSymbol::new_safe(&format!("cycle{}", alg_size), 1, false)?;
    let mut value_table = Vec::with_capacity(alg_size as usize);
    
    for i in 0..alg_size {
        value_table.push((i + 1) % alg_size);
    }
    
    int_op_string(make_int_operation(sym, alg_size, value_table))
}

// =============================================================================
// Factory Methods - Random Operations
// =============================================================================

/// Make a random operation with the given operation symbol and set size.
///
/// # Arguments
/// * `n` - The set size
/// * `op_sym` - The operation symbol
///
/// # Returns
/// A new random operation
///
/// Note: This function is not deterministic as it uses a random seed.
/// For reproducible results, use make_random_operations_with_seed.
pub fn make_random_operation(n: i32, op_sym: OperationSymbol) -> Result<Box<dyn Operation>, String> {
    // Simple deterministic "random" based on operation name hash for now
    // In Java this uses Random without a seed, which is non-deterministic
    let seed = op_sym.name().bytes().fold(0u64, |acc, b| acc.wrapping_mul(31).wrapping_add(b as u64));
    make_random_operation_with_seed(n, op_sym, seed)
}

/// Make a random operation with a specific seed.
///
/// Uses `java.util.Random(seed)` so tables match Java `Operations.makeRandomOperation`.
pub fn make_random_operation_with_seed(
    n: i32,
    op_sym: OperationSymbol,
    seed: u64,
) -> Result<Box<dyn Operation>, String> {
    let mut rng = crate::util::java_random::JavaRandom::new(seed as i64);
    make_random_operation_with_rng(n, op_sym, &mut rng)
}

fn make_random_operation_with_rng(
    n: i32,
    op_sym: OperationSymbol,
    rng: &mut crate::util::java_random::JavaRandom,
) -> Result<Box<dyn Operation>, String> {
    if n <= 0 {
        return Err(format!("Set size must be positive, got {}", n));
    }
    let arity = op_sym.arity();
    let mut values = crate::resource::alloc_i32_table(n as usize, arity as u32)
        .map_err(|e| e.to_string())?;
    for i in 0..values.len() {
        crate::resource::checkpoint().map_err(|e| e.to_string())?;
        values[i] = rng.next_int(n);
    }
    int_op_string(make_int_operation_precharged(op_sym, n, values))
}

/// Make a list of random operations corresponding to a similarity type and set size.
///
/// # Arguments
/// * `n` - The set size
/// * `sim_type` - The similarity type
///
/// # Returns
/// A list of random operations
pub fn make_random_operations(
    n: i32,
    sim_type: &SimilarityType,
) -> Result<Vec<Box<dyn Operation>>, String> {
    make_random_operations_with_seed(n, sim_type, None)
}

/// Make a list of random operations with an optional seed.
///
/// Matches Java `Operations.makeRandomOperations`: one `java.util.Random`
/// instance is advanced sequentially across the similarity type. Unseeded
/// calls stay deterministic (`seed = 12345`) so existing tests do not flake.
pub fn make_random_operations_with_seed(
    n: i32,
    sim_type: &SimilarityType,
    seed: Option<u64>,
) -> Result<Vec<Box<dyn Operation>>, String> {
    let mut rng = crate::util::java_random::JavaRandom::new(seed.unwrap_or(12345) as i64);
    let op_syms = sim_type.get_operation_symbols();
    let mut ops = Vec::with_capacity(op_syms.len());
    for op_sym in op_syms {
        crate::resource::checkpoint().map_err(|e| e.to_string())?;
        ops.push(make_random_operation_with_rng(n, op_sym.clone(), &mut rng)?);
    }
    Ok(ops)
}

// =============================================================================
// Factory Methods - Derived and Special Operations
// =============================================================================

/// Create an operation derived by equating variables.
///
/// If f(x,y,z) is an operation and [1, 0, 1] is the reduction_array,
/// then the derived operation is g(x,y) = f(y,x,y).
///
/// # Arguments
/// * `op` - The base operation
/// * `reduction_array` - Maps indices of the new operation to indices of the old operation
/// * `new_arity` - The arity of the derived operation
pub fn make_derived_operation(
    op: Arc<dyn Operation>,
    reduction_array: Vec<i32>,
    new_arity: i32,
) -> Result<Box<dyn Operation>, String> {
    let big_arity = op.arity();
    let alg_size = op.get_set_size();
    
    // Validate reduction_array bounds
    for &idx in &reduction_array {
        if idx < 0 || idx >= new_arity {
            return Err(format!("reduction_array contains invalid index {} (must be 0 <= index < {})", idx, new_arity));
        }
    }
    
    // Calculate table for the derived operation
    let table_size = (alg_size as usize).pow(new_arity as u32);
    let mut value_table = Vec::with_capacity(table_size);
    
    // Use Horner utility for robust argument enumeration
    for k in 0..table_size {
        let new_args = horner::horner_inv_same_size(k as i32, alg_size, new_arity as usize);
        let mut big_args = vec![0i32; big_arity as usize];
        
        // Map new arguments to old arguments using reduction_array
        for i in 0..big_arity as usize {
            big_args[i] = new_args[reduction_array[i] as usize];
        }
        
        value_table.push(op.int_value_at(&big_args)?);
    }
    
    let name = format!("{}_derived{}", op.symbol().name(), ArrayString::to_string(&reduction_array));
    let sym = OperationSymbol::new_safe(&name, new_arity, false)?;
    int_op_string(make_int_operation(sym, alg_size, value_table))
}

/// Create a ternary discriminator operation.
/// The discriminator satisfies: d(x,y,z) = z if x = y, otherwise x.
pub fn ternary_discriminator(size: i32) -> Result<Box<dyn Operation>, String> {
    let sym = OperationSymbol::new_safe("disc", 3, false)?;
    let table_size = (size as usize).pow(3);
    let mut value_table = Vec::with_capacity(table_size);
    
    // Build table using horner_inv_same_size to match IntOperation.horner_encode
    // which uses reverse order (matching horner_same_size)
    use crate::util::horner;
    for k in 0..table_size {
        let args = horner::horner_inv_same_size(k as i32, size, 3);
        let x = args[0];
        let y = args[1];
        let z = args[2];
        if x == y {
            value_table.push(z);
        } else {
            value_table.push(x);
        }
    }
    
    int_op_string(make_int_operation(sym, size, value_table))
}

// =============================================================================
// Utility Methods
// =============================================================================

/// Create a hash map from operation symbols to operations.
pub fn make_map(ops: &[Box<dyn Operation>]) -> HashMap<OperationSymbol, usize> {
    let mut map = HashMap::with_capacity(ops.len());
    for (i, op) in ops.iter().enumerate() {
        map.insert(op.symbol().clone(), i);
    }
    map
}

/// Compute base^pow using integer exponentiation.
pub fn power(base: i32, pow: i32) -> i32 {
    let mut ans = 1;
    for _ in 0..pow {
        ans *= base;
    }
    ans
}

/// Write a binary operation as CSV, matching Java `Operations.binaryOpToCSV`.
pub fn binary_op_to_csv(desc: &str, binop: &dyn Operation) -> Result<String, String> {
    if binop.arity() != 2 {
        return Err(String::new());
    }
    let size = binop.get_set_size();
    let mut out = String::new();
    out.push(',');
    out.push('"');
    out.push_str(desc);
    out.push('"');
    out.push(',');
    out.push('\n');
    out.push_str(",,\n");
    out.push_str(",,");
    for i in 0..size {
        out.push_str(&i.to_string());
        out.push(',');
    }
    out.push_str("\n,,\n");
    for i in 0..size {
        out.push_str(&i.to_string());
        out.push_str(",,");
        for j in 0..size {
            let val = binop.int_value_at(&[i, j])?;
            out.push_str(&val.to_string());
            out.push(',');
        }
        out.push('\n');
    }
    // Java `out.println(eol)` prints "\n" plus PrintStream's newline.
    out.push_str("\n\n");
    Ok(out)
}

/// Convert a list of operations to use IntOperation internally.
pub fn make_int_operations(ops: Vec<Box<dyn Operation>>) -> Result<Vec<Box<dyn Operation>>, String> {
    let mut result = Vec::with_capacity(ops.len());
    
    for op in ops {
        // If it already has a table, use it directly
        if let Some(table) = op.get_table() {
            let new_op = make_int_operation(op.symbol().clone(), op.get_set_size(), table.to_vec())?;
            result.push(new_op);
        } else {
            let table = crate::resource::build_i32_table_horner(
                op.get_set_size(),
                op.arity() as usize,
                |args| op.int_value_at(args),
            )?;
            let new_op = make_int_operation(op.symbol().clone(), op.get_set_size(), table)?;
            result.push(new_op);
        }
    }
    
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_is_idempotent() {
        // Create a projection operation (idempotent)
        let sym = OperationSymbol::new("proj", 2, false);
        let table = vec![0, 0, 1, 1]; // f(x,y) = x
        let op = IntOperation::new(sym, 2, table).unwrap();
        assert!(is_idempotent(&op).unwrap());
    }

    #[test]
    fn test_is_commutative() {
        // Create an XOR operation (commutative)
        let op = IntOperation::binary_xor("xor").unwrap();
        assert!(is_commutative(&op).unwrap());
    }

    #[test]
    fn test_is_totally_symmetric_ternary_and_not_symmetric() {
        // f(x,y,z) = x ∧ y on {0,1}; invariant under (x,y) swap only, not all perms.
        let sym = OperationSymbol::new("and3", 3, false);
        let table = vec![0, 0, 0, 0, 0, 0, 1, 1];
        let op = IntOperation::new(sym, 2, table).unwrap();
        assert!(!is_totally_symmetric_impl(&op).unwrap());
    }

    #[test]
    fn test_is_totally_symmetric_ternary_xor() {
        // f(x,y,z) = x ⊕ y ⊕ z on {0,1}
        let sym = OperationSymbol::new("xor3", 3, false);
        let table = vec![0, 1, 1, 0, 1, 0, 0, 1];
        let op = IntOperation::new(sym, 2, table).unwrap();
        assert!(is_totally_symmetric_impl(&op).unwrap());
    }

    #[test]
    fn test_is_totally_symmetric_unary_and_nullary() {
        let null = make_constant_int_operation(3, 1).unwrap();
        assert!(is_totally_symmetric_impl(null.as_ref()).is_err());
        let sym = OperationSymbol::new("neg", 1, false);
        let unary = IntOperation::new(sym, 2, vec![1, 0]).unwrap();
        assert!(is_totally_symmetric_impl(&unary).unwrap());
    }

    #[test]
    fn test_make_constant() {
        let op = make_constant_int_operation(5, 2).unwrap();
        assert_eq!(op.arity(), 0);
        assert_eq!(op.int_value_at(&[]).unwrap(), 2);
    }

    #[test]
    fn test_make_transposition() {
        let op = make_transposition(5, 1, 3).unwrap();
        assert_eq!(op.int_value_at(&[0]).unwrap(), 0);
        assert_eq!(op.int_value_at(&[1]).unwrap(), 3);
        assert_eq!(op.int_value_at(&[2]).unwrap(), 2);
        assert_eq!(op.int_value_at(&[3]).unwrap(), 1);
        assert_eq!(op.int_value_at(&[4]).unwrap(), 4);
    }

    #[test]
    fn test_make_full_cycle() {
        let op = make_full_cycle(5).unwrap();
        assert_eq!(op.int_value_at(&[0]).unwrap(), 1);
        assert_eq!(op.int_value_at(&[1]).unwrap(), 2);
        assert_eq!(op.int_value_at(&[2]).unwrap(), 3);
        assert_eq!(op.int_value_at(&[3]).unwrap(), 4);
        assert_eq!(op.int_value_at(&[4]).unwrap(), 0);
    }

    #[test]
    fn test_ternary_discriminator() {
        let op = ternary_discriminator(3).unwrap();
        // d(x,x,z) = z
        assert_eq!(op.int_value_at(&[0, 0, 2]).unwrap(), 2);
        assert_eq!(op.int_value_at(&[1, 1, 0]).unwrap(), 0);
        // d(x,y,z) = x when x != y
        assert_eq!(op.int_value_at(&[0, 1, 2]).unwrap(), 0);
        assert_eq!(op.int_value_at(&[2, 1, 0]).unwrap(), 2);
    }

    #[test]
    fn test_find_difference() {
        let op1 = IntOperation::binary_xor("xor").unwrap();
        let op2 = IntOperation::binary_and("and").unwrap();
        
        let diff = find_difference(&op1, &op2).unwrap();
        // Java SequenceGenerator increments the rightmost index first: [0,1]
        assert_eq!(diff, Some(vec![0, 1]));
    }

    #[test]
    fn test_make_composition_op_matches_java() {
        let op = make_composition_op(2, 4).unwrap();
        assert_eq!(op.symbol().name(), "comp");
        assert_eq!(op.arity(), 2);
        assert_eq!(op.get_set_size(), 4);
        let values: Vec<i32> = (0..16)
            .map(|k| op.int_value_at_horner(k).unwrap())
            .collect();
        assert_eq!(
            values,
            vec![0, 3, 0, 3, 0, 2, 1, 3, 0, 1, 2, 3, 0, 0, 3, 3]
        );
    }

    #[test]
    fn test_make_composition_op_rejects_pow_not_n_to_the_n() {
        let err = make_composition_op(3, 2).unwrap_err();
        assert!(
            err.contains("pow must be n^n"),
            "{err}"
        );
        assert!(err.contains("expected 27"), "{err}");
        let overflow = make_composition_op(10, 10).unwrap_err();
        assert!(overflow.contains("does not fit in i32"), "{overflow}");
    }

    #[test]
    fn test_make_composition_op_n3_pow27_sample() {
        let mut op = make_composition_op(3, 27).unwrap();
        assert_eq!(op.get_set_size(), 27);
        assert!(op.get_table().is_none());
        // Identity [0,1,2] encodes as 21; constants and a mixed pair.
        assert_eq!(op.int_value_at(&[0, 5]).unwrap(), 0);
        assert_eq!(op.value_at(&[0, 5]).unwrap(), 0);
        assert_eq!(op.int_value_at(&[21, 21]).unwrap(), 21);
        assert_eq!(op.value_at(&[1, 3]).unwrap(), 10);
        op.make_table().unwrap();
        let table = op.get_table().unwrap();
        assert_eq!(table.len(), 27 * 27);
        // Table index is Horner base pow, not base 2: index([1, 3]) = 1 + 27*3.
        assert_eq!(table[1 + 27 * 3], 10);
    }

    #[test]
    fn test_make_composition_op_large_n_stays_lazy() {
        let mut op = make_composition_op(6, 46_656).unwrap();
        assert!(op.get_table().is_none());
        op.make_table().unwrap();
        assert!(op.get_table().is_none());
        assert_eq!(op.int_value_at(&[0, 1]).unwrap(), 0);
    }

    #[test]
    fn test_make_composition_op_honors_memory_limit() {
        struct ClearLimit;
        impl Drop for ClearLimit {
            fn drop(&mut self) {
                crate::resource::set_memory_limit(None);
            }
        }
        let _guard = crate::resource::test_isolation_guard();
        let _clear = ClearLimit;
        crate::resource::set_memory_limit(Some(1024));
        let mut op = make_composition_op(6, 46_656).unwrap();
        let err = op.make_table().unwrap_err();
        assert!(err.contains("exceeds"), "{err}");
    }

    #[test]
    fn test_make_left_shift_matches_java() {
        let op = make_left_shift(2, 2).unwrap();
        assert_eq!(op.symbol().name(), "leftshift");
        assert_eq!(op.arity(), 1);
        assert_eq!(op.get_set_size(), 4);
        // vectors of length 2 over {0,1}: Horner [a,b] = a + 2b
        // left rotate [a,b] -> [b,a] => a' + 2b' = b + 2a
        assert_eq!(op.int_value_at(&[0]).unwrap(), 0); // [0,0] -> [0,0]
        assert_eq!(op.int_value_at(&[1]).unwrap(), 2); // [1,0] -> [0,1] = 2
        assert_eq!(op.int_value_at(&[2]).unwrap(), 1); // [0,1] -> [1,0] = 1
        assert_eq!(op.int_value_at(&[3]).unwrap(), 3); // [1,1] -> [1,1] = 3
    }

    #[test]
    fn test_jonsson_binary_nuf_illegal_capacity() {
        let op = IntOperation::binary_xor("xor").unwrap();
        let err = make_jonsson_operations_from_nuf(&op).unwrap_err();
        assert_eq!(err, "Illegal Capacity: -1");
    }

    #[test]
    fn test_jonsson_ternary_nuf_one_operation() {
        let sym = OperationSymbol::new_safe("nuf", 3, false).unwrap();
        let table = vec![0, 0, 0, 0, 0, 0, 0, 1];
        let nuf = IntOperation::new(sym, 2, table).unwrap();
        let ops = make_jonsson_operations_from_nuf(&nuf).unwrap();
        assert_eq!(ops.len(), 1);
        assert_eq!(ops[0].arity(), 3);
        assert_eq!(ops[0].get_set_size(), 2);
    }

    #[test]
    fn test_equal_values() {
        let op1 = IntOperation::binary_xor("xor1").unwrap();
        let op2 = IntOperation::binary_xor("xor2").unwrap(); // Same values, different name
        
        assert!(equal_values(&op1, &op2).unwrap());
    }

    #[test]
    fn test_make_random_operation_matches_java_util_random() {
        let sym = OperationSymbol::new("r0", 2, false);
        let op = make_random_operation_with_seed(3, sym, 11).unwrap();
        let table: Vec<i32> = (0..9).map(|i| op.int_value_at_horner(i).unwrap()).collect();
        assert_eq!(table, vec![0, 2, 0, 0, 0, 0, 1, 2, 0]);
    }
}
