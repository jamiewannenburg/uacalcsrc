/*! Congruence Lattice implementation
 *
 * This module implements the congruence lattice of a SmallAlgebra using
 * Ralph Freese's fast algorithms from "Computing Congruences Efficiently".
 */

use std::collections::{BTreeSet, HashMap, HashSet};
use std::sync::Arc;
use std::fmt::{self, Display, Debug};
use std::hash::Hash;
use once_cell::sync::Lazy;

use crate::alg::{
    Algebra, AlgebraType, BasicAlgebra, BigProductAlgebra, SmallAlgebra, Subalgebra,
    SubProductAlgebra,
};
use crate::alg::op::{Operation, OperationSymbol, SimilarityType};
use crate::util::horner;
use crate::alg::conlat::{Partition, BinaryRelation, BasicBinaryRelation, Subtrace, TypeFinder};
use crate::util::simple_list::SimpleList;
use crate::util::int_array::{IntArray, IntArrayTrait};
use crate::lat::{Lattice, Order};

/// Maximum lattice size for drawing
pub const MAX_DRAWABLE_SIZE: usize = 150;
pub const MAX_DRAWABLE_INPUT_SIZE: usize = 2500;

/// Java `Object.toString()` for a `SmallAlgebra`: `ClassName@hexIdentityHash`.
fn java_algebra_identity<T>(alg: &dyn SmallAlgebra<UniverseItem = T>) -> String
where
    T: Clone + PartialEq + Eq + Hash + Debug + Display + Send + Sync + 'static,
{
    let class = match alg.algebra_type() {
        AlgebraType::Basic => "org.uacalc.alg.BasicAlgebra",
        AlgebraType::BasicLattice => "org.uacalc.lat.BasicLattice",
        AlgebraType::Quotient => "org.uacalc.alg.QuotientAlgebra",
        AlgebraType::Subalgebra => "org.uacalc.alg.Subalgebra",
        AlgebraType::Product => "org.uacalc.alg.ProductAlgebra",
        AlgebraType::Power => "org.uacalc.alg.PowerAlgebra",
        AlgebraType::MatrixPower => "org.uacalc.alg.MatrixPowerAlgebra",
        AlgebraType::Reduct => "org.uacalc.alg.ReductAlgebra",
        AlgebraType::Subproduct => "org.uacalc.alg.SubProductAlgebra",
        AlgebraType::Free => "org.uacalc.alg.FreeAlgebra",
        AlgebraType::PolinLike => "org.uacalc.alg.PolinLikeAlgebra",
        AlgebraType::UnaryTermsMonoid => "org.uacalc.alg.UnaryTermsMonoid",
        AlgebraType::FiniteField => "org.uacalc.example.FiniteField",
    };
    let id = alg as *const dyn SmallAlgebra<UniverseItem = T> as *const u8 as usize;
    format!("{}@{:x}", class, id as u32)
}

/// A congruence lattice of a SmallAlgebra.
///
/// This struct represents the lattice of all congruences on a given algebra,
/// using efficient algorithms for computing congruences and the lattice structure.
///
/// # Examples
/// ```
/// use uacalc::alg::{SmallAlgebra, BasicAlgebra};
/// use uacalc::alg::conlat::CongruenceLattice;
/// use std::collections::HashSet;
///
/// // Create a simple algebra
/// let alg = Box::new(BasicAlgebra::new(
///     "A".to_string(),
///     HashSet::from([0, 1, 2]),
///     Vec::new()
/// )) as Box<dyn SmallAlgebra<UniverseItem = i32>>;
///
/// // Create the congruence lattice
/// let con_lat = CongruenceLattice::new(alg);
/// assert_eq!(con_lat.alg_size(), 3);
/// ```
pub struct CongruenceLattice<T>
where
    T: Clone + PartialEq + Eq + Hash + Debug + Display + Send + Sync + 'static
{
    /// The algebra whose congruence lattice we're computing
    pub alg: Box<dyn SmallAlgebra<UniverseItem = T>>,
    
    /// Size of the algebra's universe
    pub alg_size: usize,
    
    /// Number of operations in the algebra
    pub num_ops: usize,
    /// Cached, Arc-backed operations snapshot for this lattice
    ops_arc: Vec<Arc<dyn Operation>>,
    
    /// The zero congruence (all elements in separate blocks)
    pub zero_cong: Partition,
    
    /// The one congruence (all elements in one block)
    pub one_cong: Partition,
    
    /// Optional description
    pub description: Option<String>,
    
    /// Is the lattice too large to draw?
    pub non_drawable: bool,
    
    // Cached computations
    /// The universe of all congruences (Vec maintains insertion order)
    universe: Option<Vec<Partition>>,
    
    /// Map from pairs [i,j] to Cg(i, j)
    principal_congruences_lookup: Option<HashMap<IntArray, Partition>>,
    
    /// Map from principal congruences to generating pairs
    principal_congruences_rep: Option<HashMap<Partition, IntArray>>,
    
    /// List of principal congruences sorted by rank
    principal_congruences: Option<Vec<Partition>>,
    
    /// Join irreducible congruences
    join_irreducibles: Option<Vec<Partition>>,
    
    /// Map from join irreducibles to their lower covers
    lower_cover_of_jis: Option<HashMap<Partition, Partition>>,
    
    /// Atoms of the lattice
    atoms: Option<Vec<Partition>>,
    
    /// Meet irreducible congruences
    meet_irreducibles: Option<Vec<Partition>>,
    
    /// Upper covers map
    upper_covers_map: Option<HashMap<Partition, Vec<Partition>>>,
    
    /// Permutability level (-1 if not computed)
    permutability_level: i32,
    
    /// Permutability level witnesses. Java stores a two-slot array that stays
    /// `[null, null]` when Con is a chain (no incomparable pair).
    permutability_level_witnesses: Option<[Option<Partition>; 2]>,
    
    /// Size computed during universe generation
    size_computed: usize,
    
    /// Have principals been made?
    principals_made: bool,
    
    /// Cached BasicLattice view of this congruence lattice (for visualization)
    /// Only populated when T = Partition
    basic_lat: Option<crate::lat::BasicLattice<Partition>>,

    /// Lazy `TypeFinder` (Java `getTypeFinder()`).
    type_finder: Option<Box<TypeFinder<T>>>,

    /// Join irreducible → subtrace cache (Java `joinIrredToSubtraceMap`).
    join_irred_to_subtrace_map: Option<HashMap<Partition, Subtrace>>,

    /// Cached set of TCT types in the lattice (Java `typeSet` field).
    tct_type_set: Option<HashSet<i32>>,
}

impl<T> fmt::Debug for CongruenceLattice<T>
where
    T: Clone + PartialEq + Eq + Hash + Debug + Display + Send + Sync + 'static
{
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("CongruenceLattice")
            .field("alg_name", &self.alg.name())
            .field("alg_size", &self.alg_size)
            .field("num_ops", &self.num_ops)
            .field("principals_made", &self.principals_made)
            .finish()
    }
}

impl<T> Clone for CongruenceLattice<T>
where
    T: Clone + PartialEq + Eq + Hash + Debug + Display + Send + Sync + 'static
{
    fn clone(&self) -> Self {
        CongruenceLattice {
            alg: self.alg.clone_box(),
            alg_size: self.alg_size,
            num_ops: self.num_ops,
            ops_arc: self.ops_arc.iter().cloned().collect(),
            zero_cong: self.zero_cong.clone(),
            one_cong: self.one_cong.clone(),
            description: self.description.clone(),
            non_drawable: self.non_drawable,
            universe: None,
            principal_congruences_lookup: None,
            principal_congruences_rep: None,
            principal_congruences: None,
            join_irreducibles: None,
            lower_cover_of_jis: None,
            atoms: None,
            meet_irreducibles: None,
            upper_covers_map: None,
            permutability_level: -1,
            permutability_level_witnesses: None,
            size_computed: 0,
            principals_made: false,
            basic_lat: None,
            type_finder: None,
            join_irred_to_subtrace_map: None,
            tct_type_set: None,
        }
    }
}

impl CongruenceLattice<Partition> {
    /// Get the BasicLattice view of this congruence lattice.
    ///
    /// # Arguments
    /// * `make_if_null` - If true, create the BasicLattice if it doesn't exist
    ///
    /// # Returns
    /// * `Some(BasicLattice)` - The BasicLattice if available or created
    /// * `None` - If make_if_null is false and BasicLattice doesn't exist
    pub fn get_basic_lattice(&mut self, make_if_null: bool) -> Option<crate::lat::BasicLattice<Partition>> {
        if self.basic_lat.is_none() && make_if_null {
            // Create BasicLattice with TCT labeling
            match crate::lat::BasicLattice::new_from_congruence_lattice(
                "CongruenceLattice".to_string(),
                self,
                true, // label with TCT types
            ) {
                Ok(basic_lat) => {
                    self.basic_lat = Some(basic_lat);
                }
                Err(_) => {
                    return None;
                }
            }
        }
        self.basic_lat.clone()
    }
    
    /// Get the BasicLattice view (default: create if null).
    pub fn get_basic_lattice_default(&mut self) -> Option<crate::lat::BasicLattice<Partition>> {
        self.get_basic_lattice(true)
    }
}

impl<T> CongruenceLattice<T>
where
    T: Clone + PartialEq + Eq + Hash + Debug + Display + Send + Sync + 'static
{
    /// Create a new congruence lattice from a SmallAlgebra.
    ///
    /// # Arguments
    /// * `alg` - The algebra to compute the congruence lattice for
    ///
    /// # Returns
    /// A new CongruenceLattice instance
    pub fn new(alg: Box<dyn SmallAlgebra<UniverseItem = T>>) -> Self {
        let alg_size = alg.cardinality() as usize;
        // Snapshot shared operations once. Older algebra implementations can
        // still use the boxed fallback while Arc-backed implementations avoid
        // cloning tables or wrapper state.
        let ops_arc: Vec<Arc<dyn Operation>> =
            if let Some(operations) = alg.operations_ref_arc() {
                operations.to_vec()
            } else {
                alg.operations().into_iter().map(Arc::from).collect()
            };
        let num_ops = ops_arc.len();
        let zero_cong = Partition::zero(alg_size);
        let one_cong = Partition::one(alg_size);
        
        CongruenceLattice {
            alg,
            alg_size,
            num_ops,
            ops_arc,
            zero_cong,
            one_cong,
            description: None,
            non_drawable: false,
            universe: None,
            principal_congruences_lookup: None,
            principal_congruences_rep: None,
            principal_congruences: None,
            join_irreducibles: None,
            lower_cover_of_jis: None,
            atoms: None,
            meet_irreducibles: None,
            upper_covers_map: None,
            permutability_level: -1,
            permutability_level_witnesses: None,
            size_computed: 0,
            principals_made: false,
            basic_lat: None,
            type_finder: None,
            join_irred_to_subtrace_map: None,
            tct_type_set: None,
        }
    }
}


impl<T> CongruenceLattice<T>
where
    T: Clone + PartialEq + Eq + Hash + Debug + Display + Send + Sync + 'static
{
    /// Get the size of the algebra's universe.
    pub fn alg_size(&self) -> usize {
        self.alg_size
    }
    
    /// Get the zero congruence (all elements in separate blocks).
    pub fn zero(&self) -> Partition {
        self.zero_cong.clone()
    }
    
    /// Get the one congruence (all elements in one block).
    pub fn one(&self) -> Partition {
        self.one_cong.clone()
    }
    
    /// Get the name of the algebra this is the congruence lattice of.
    pub fn get_algebra_name(&self) -> &str {
        self.alg.name()
    }
    
    /// Get or set the description.
    ///
    /// Java `CongruenceLattice.getDescription()` is
    /// `"Congruence Lattice of " + alg`, and default `Algebra.toString()` is
    /// `getClass().getName() + "@" + identityHashCode`. Match that form.
    pub fn get_description(&self) -> String {
        if let Some(ref desc) = self.description {
            desc.clone()
        } else {
            format!("Congruence Lattice of {}", java_algebra_identity(self.alg.as_ref()))
        }
    }
    
    /// Set the description.
    pub fn set_description(&mut self, desc: String) {
        self.description = Some(desc);
    }
    
    /// Check if the lattice is smaller than the given size.
    pub fn is_smaller_than(&mut self, size: usize) -> bool {
        self.is_smaller_than_checked(size)
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn is_smaller_than_checked(
        &mut self,
        size: usize,
    ) -> Result<bool, crate::resource::UaError> {
        if let Some(ref univ) = self.universe {
            return Ok(univ.len() < size);
        }

        if let Some(ref jis) = self.join_irreducibles {
            if jis.len() >= size {
                return Ok(false);
            }
        }

        match self.make_universe_with_limit_checked(size) {
            Ok(()) => {}
            Err(e) => {
                self.universe = None;
                return Err(e);
            }
        }
        if self.universe.is_none() {
            return Ok(false);
        }

        Ok(true)
    }
    
    /// Check if the lattice is drawable (small enough).
    pub fn is_drawable(&mut self) -> bool {
        self.is_drawable_checked()
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn is_drawable_checked(&mut self) -> Result<bool, crate::resource::UaError> {
        if let Some(ref univ) = self.universe {
            return Ok(univ.len() <= MAX_DRAWABLE_SIZE);
        }

        if self.size_computed > 0 {
            return Ok(false);
        }

        self.is_smaller_than_checked(MAX_DRAWABLE_SIZE + 1)
    }
}

impl<T> fmt::Display for CongruenceLattice<T>
where
    T: Clone + PartialEq + Eq + Hash + Debug + Display + Send + Sync + 'static
{
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "Con({})", self.alg.name())
    }
}

// Implement Order trait for Partition comparison
impl<T> Order<Partition> for CongruenceLattice<T>
where
    T: Clone + PartialEq + Eq + Hash + Debug + Display + Send + Sync + 'static
{
    fn leq(&self, a: &Partition, b: &Partition) -> bool {
        a.leq(b)
    }
}

// Core congruence computation methods
impl<T> CongruenceLattice<T>
where
    T: Clone + PartialEq + Eq + Hash + Debug + Display + Send + Sync + 'static
{
    /// Compute the principal congruence generated by elements a and b.
    ///
    /// # Arguments
    /// * `a` - First element (as index)
    /// * `b` - Second element (as index)
    ///
    /// # Returns
    /// The congruence generated by (a, b)
    ///
    /// # Examples
    /// ```
    /// use uacalc::alg::{SmallAlgebra, BasicAlgebra};
    /// use uacalc::alg::conlat::CongruenceLattice;
    /// use std::collections::HashSet;
    ///
    /// let alg = Box::new(BasicAlgebra::new(
    ///     "A".to_string(),
    ///     HashSet::from([0, 1, 2]),
    ///     Vec::new()
    /// )) as Box<dyn SmallAlgebra<UniverseItem = i32>>;
    ///
    /// let mut con_lat = CongruenceLattice::new(alg);
    /// let cg = con_lat.cg(0, 1);
    /// assert!(cg.is_related(0, 1));
    /// ```
    pub fn cg(&mut self, a: usize, b: usize) -> Partition {
        self.cg_checked(a, b).unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn cg_checked(&mut self, a: usize, b: usize) -> Result<Partition, crate::resource::UaError> {
        if a == b {
            return Ok(self.zero());
        }

        let (a, b) = if a > b { (b, a) } else { (a, b) };

        if let Some(ref lookup) = self.principal_congruences_lookup {
            let mut key = IntArray::new(2).map_err(crate::resource::UaError::message)?;
            key.set(0, a as i32).map_err(crate::resource::UaError::message)?;
            key.set(1, b as i32).map_err(crate::resource::UaError::message)?;
            if let Some(part) = lookup.get(&key) {
                return Ok(part.clone());
            }
        }

        self.make_cg_checked(a, b)
    }
    
    /// Internal method to compute Cg(a, b) assuming a < b.
    fn make_cg(&self, a: usize, b: usize) -> Partition {
        self.make_cg_checked(a, b).unwrap_or_else(|e| panic!("{}", e))
    }

    fn make_cg_checked(&self, a: usize, b: usize) -> Result<Partition, crate::resource::UaError> {
        let mut part = vec![-1_i32; self.alg_size];
        part[a] = -2;
        part[b] = a as i32;

        let mut pairs = SimpleList::new();
        pairs = pairs.cons_panic([a as i32, b as i32]);

        self.make_cg_aux(part, pairs)
    }

    /// Auxiliary method for computing congruences from a partition and pairs.
    fn make_cg_aux(
        &self,
        mut part: Vec<i32>,
        mut pairs: Arc<SimpleList<[i32; 2]>>,
    ) -> Result<Partition, crate::resource::UaError> {
        use crate::resource::checkpoint;
        let mut loop_step = 0u32;
        while !pairs.is_empty() {
            loop_step = loop_step.wrapping_add(1);
            checkpoint()?;
            let pair = pairs
                .first()
                .ok_or_else(|| crate::resource::UaError::message("empty pair list"))?;
            let x = pair[0] as usize;
            let y = pair[1] as usize;
            pairs = pairs.rest();
            
            // For each operation f
            for op_index in 0..self.num_ops {
                let op = &self.ops_arc[op_index];
                let arity = op.arity();
                if arity == 0 {
                    continue;
                }
                
                let mut arg = vec![0_i32; arity as usize];
                
                // For each position index in the operation
                for index in 0..arity {
                    // Reset arg
                    for k in 0..arity as usize {
                        arg[k] = 0;
                    }
                    
                    // Increment through all possible arguments, varying all positions except 'index'
                    loop {
                        arg[index as usize] = x as i32;
                        let r_val = match op.int_value_at(&arg) {
                            Ok(val) => val as usize,
                            Err(_) => {
                                // Skip if operation fails (result not in subalgebra)
                                if !Self::increment_arg(&mut arg, index as usize, self.alg_size - 1) {
                                    break;
                                }
                                continue;
                            }
                        };
                        // Use root function that modifies array (matches Java's BasicPartition.root())
                        let r = Self::root_mut_in_array(r_val, &mut part);
                        
                        arg[index as usize] = y as i32;
                        let s_val = match op.int_value_at(&arg) {
                            Ok(val) => val as usize,
                            Err(_) => {
                                // Skip if operation fails (result not in subalgebra)
                                if !Self::increment_arg(&mut arg, index as usize, self.alg_size - 1) {
                                    break;
                                }
                                continue;
                            }
                        };
                        // Use root function that modifies array (matches Java's BasicPartition.root())
                        let s = Self::root_mut_in_array(s_val, &mut part);
                        
                        if r != s {
                            Self::join_blocks_in_array(r, s, &mut part);
                            pairs = pairs.cons_panic([r as i32, s as i32]);
                        }
                        
                        // Increment arg (excluding position 'index')
                        // Use alg_size - 1 as max (matching Java: max = algSize - 1)
                        if !Self::increment_arg(&mut arg, index as usize, self.alg_size - 1) {
                            break;
                        }
                    }
                }
            }
        }
        
        Partition::new(part).map_err(crate::resource::UaError::message)
    }
    
    /// Find the root of an element in a partition array with path compression.
    /// Modifies the array during traversal (matches Java's BasicPartition.root()).
    fn root_mut_in_array(i: usize, part: &mut [i32]) -> usize {
        if i >= part.len() {
            return i;
        }
        let j = part[i];
        if j < 0 {
            return i;
        }
        let r = Self::root_mut_in_array(j as usize, part);
        part[i] = r as i32;
        r
    }
    
    /// Find the root of an element in a partition array (no modification).
    fn find_root(mut elem: usize, part: &[i32]) -> usize {
        while part[elem] >= 0 {
            elem = part[elem] as usize;
        }
        elem
    }
    
    /// Join two blocks in a partition array.
    fn join_blocks_in_array(r: usize, s: usize, part: &mut [i32]) {
        if r == s {
            return;
        }
        
        let size_r = (-part[r]) as usize;
        let size_s = (-part[s]) as usize;
        
        if size_r >= size_s {
            part[s] = r as i32;
            part[r] = -((size_r + size_s) as i32);
        } else {
            part[r] = s as i32;
            part[s] = -((size_r + size_s) as i32);
        }
    }
    
    /// Increment an argument array for all positions except the given index.
    fn increment_arg(arg: &mut [i32], index: usize, max: usize) -> bool {
        let length = arg.len();
        if length < 2 {
            return false;
        }
        
        for i in 0..length {
            if i == index {
                continue;
            }
            
            if (arg[i] as usize) < max {
                arg[i] += 1;
                return true;
            }
            arg[i] = 0;
        }
        
        false
    }
    
    /// Compute the principal congruence generated by a partition.
    ///
    /// # Arguments
    /// * `init_part` - The initial partition
    ///
    /// # Returns
    /// The congruence generated by the partition
    pub fn cg_partition(&self, init_part: &Partition) -> Partition {
        self.cg_partition_checked(init_part)
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn cg_partition_checked(&self, init_part: &Partition) -> Result<Partition, crate::resource::UaError> {
        let mut ans = vec![0_i32; self.alg_size];
        let init_array = init_part.to_array();
        ans.copy_from_slice(&init_array);

        let mut pairs = SimpleList::new();
        let blocks = init_part.get_blocks();

        for block in blocks {
            let r = block[0];
            for j in 1..block.len() {
                pairs = pairs.cons_panic([r as i32, block[j] as i32]);
            }
        }

        self.make_cg_aux(ans, pairs)
    }
    
    /// Compute all principal congruences.
    ///
    /// This method generates all congruences of the form Cg(i, j) for i < j
    /// and stores them sorted by rank.
    fn clear_principals_cache(&mut self) {
        self.principals_made = false;
        self.principal_congruences = None;
        self.principal_congruences_lookup = None;
        self.principal_congruences_rep = None;
    }

    fn clear_join_irreducibles_cache(&mut self) {
        self.join_irreducibles = None;
        self.lower_cover_of_jis = None;
    }

    /// Drop partial congruence-lattice caches after a limit/cancel failure.
    fn clear_con_lattice_computation_caches(&mut self) {
        self.universe = None;
        self.size_computed = 0;
        self.clear_principals_cache();
        self.clear_join_irreducibles_cache();
    }

    pub fn make_principals(&mut self) {
        let _ = self.make_principals_checked();
    }

    pub fn make_principals_checked(&mut self) -> Result<(), crate::resource::UaError> {
        use crate::resource::{charge_kept_partition, checkpoint, ComputationScope};
        let _scope = ComputationScope::enter();
        let mut pc_id_map: HashMap<Partition, Partition> = HashMap::new();
        let mut principals = Vec::new();
        let mut lookup = HashMap::new();
        let mut rep_map = HashMap::new();

        let result = (|| {
            for i in 0..(self.alg_size - 1) {
                checkpoint()?;
                for j in (i + 1)..self.alg_size {
                    checkpoint()?;
                    let part_cong = self.make_cg_checked(i, j)?;

                    if !pc_id_map.contains_key(&part_cong) {
                        charge_kept_partition(self.alg_size)?;
                        pc_id_map.insert(part_cong.clone(), part_cong.clone());
                        principals.push(part_cong.clone());
                        let mut rep_key =
                            IntArray::new(2).map_err(crate::resource::UaError::message)?;
                        rep_key
                            .set(0, i as i32)
                            .map_err(crate::resource::UaError::message)?;
                        rep_key
                            .set(1, j as i32)
                            .map_err(crate::resource::UaError::message)?;
                        rep_map.insert(part_cong.clone(), rep_key);
                    }

                    let canonical = pc_id_map
                        .get(&part_cong)
                        .ok_or_else(|| {
                            crate::resource::UaError::message("principal congruence map")
                        })?
                        .clone();
                    let mut lookup_key =
                        IntArray::new(2).map_err(crate::resource::UaError::message)?;
                    lookup_key
                        .set(0, i as i32)
                        .map_err(crate::resource::UaError::message)?;
                    lookup_key
                        .set(1, j as i32)
                        .map_err(crate::resource::UaError::message)?;
                    lookup.insert(lookup_key, canonical);
                }
            }
            Ok::<(), crate::resource::UaError>(())
        })();

        if let Err(e) = result {
            self.clear_principals_cache();
            return Err(e);
        }

        Self::sort_by_rank(&mut principals);

        self.principal_congruences = Some(principals);
        self.principal_congruences_lookup = Some(lookup);
        self.principal_congruences_rep = Some(rep_map);
        self.principals_made = true;
        Ok(())
    }

    pub fn principals_checked(&mut self) -> Result<&Vec<Partition>, crate::resource::UaError> {
        if !self.principals_made {
            if let Err(e) = self.make_principals_checked() {
                self.clear_principals_cache();
                return Err(e);
            }
        }
        self.principal_congruences
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("principal congruences not available"))
    }

    /// Get the list of principal congruences.
    pub fn principals(&mut self) -> &Vec<Partition> {
        self.principals_checked()
            .unwrap_or_else(|e| panic!("{}", e))
    }
    
    /// Sort partitions by rank (in the partition lattice).
    /// Rank is defined as size - number_of_blocks.
    fn sort_by_rank(partitions: &mut Vec<Partition>) {
        partitions.sort_by(|a, b| {
            let rank_a = a.universe_size() - a.number_of_blocks();
            let rank_b = b.universe_size() - b.number_of_blocks();
            rank_a.cmp(&rank_b)
        });
    }
    
    /// Generate the universe of all congruences.
    ///
    /// This method computes all congruences on the algebra by taking joins
    /// of join irreducibles.
    pub fn make_universe(&mut self) {
        self.make_universe_with_limit_checked(usize::MAX)
            .expect("failed to build congruence lattice universe");
    }
    
    /// Generate the universe with a size limit.
    ///
    /// # Arguments
    /// * `max_size` - Maximum size before stopping (usize::MAX for no limit)
    pub fn make_universe_with_limit(&mut self, max_size: usize) -> Result<(), crate::resource::UaError> {
        use crate::resource::{charge_kept_partition, checkpoint, checkpoint_entry, ComputationScope};
        let _scope = ComputationScope::enter();
        checkpoint_entry()?;
        let stop_if_big = max_size < usize::MAX;

        if self.join_irreducibles.is_none() {
            self.make_join_irreducibles_checked()?;
        }

        let jis = self
            .join_irreducibles
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("join irreducibles not available"))?;
        let mut univ: Vec<Partition> = jis.clone();
        let mut hash: HashSet<Partition> = jis.iter().cloned().collect();

        self.size_computed = univ.len();
        let size = jis.len();

        for k in 0..size {
            checkpoint()?;
            let elem = jis[k].clone();
            let n = univ.len();

            for i in k..n {
                checkpoint()?;
                let join = elem
                    .join(&univ[i])
                    .map_err(|e| crate::resource::UaError::message(e))?;

                if !hash.contains(&join) {
                    self.size_computed += 1;

                    if stop_if_big && self.size_computed >= max_size {
                        return Ok(());
                    }

                    charge_kept_partition(self.alg_size)?;
                    hash.insert(join.clone());
                    univ.push(join);
                }
            }
        }

        hash.insert(self.zero_cong.clone());
        univ.insert(0, self.zero_cong.clone());

        self.universe = Some(univ);
        Ok(())
    }

    /// Like [`make_universe_with_limit`] but clears partial universe state on failure.
    pub fn make_universe_with_limit_checked(
        &mut self,
        max_size: usize,
    ) -> Result<(), crate::resource::UaError> {
        match self.make_universe_with_limit(max_size) {
            Ok(()) => Ok(()),
            Err(e) => {
                self.clear_con_lattice_computation_caches();
                Err(e)
            }
        }
    }
    
    /// Get the universe of all congruences.
    ///
    /// # Returns
    /// A vector of all congruences (generates if not already computed)
    pub fn universe(&mut self) -> &Vec<Partition> {
        if self.universe.is_none() {
            self.make_universe_with_limit_checked(usize::MAX)
                .expect("failed to build congruence lattice universe");
        }
        self.universe
            .as_ref()
            .expect("congruence lattice universe missing")
    }

    /// Universe with resource limits; clears partial caches on failure.
    pub fn universe_checked(&mut self) -> Result<Vec<Partition>, crate::resource::UaError> {
        if self.universe.is_none() {
            self.make_universe_with_limit_checked(usize::MAX)?;
        }
        Ok(self.universe.as_ref().unwrap().clone())
    }
    
    /// Get the cardinality of the congruence lattice.
    /// This will compute the universe if it hasn't been computed yet.
    pub fn con_cardinality(&mut self) -> usize {
        self.con_cardinality_checked()
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn con_cardinality_checked(&mut self) -> Result<usize, crate::resource::UaError> {
        if self.universe.is_none() {
            self.make_universe_with_limit_checked(usize::MAX)?;
        }
        Ok(self.universe.as_ref().unwrap().len())
    }

    /// Recompute the congruence universe `repeats` times (for limit/cancel tests).
    pub fn con_universe_stress(&mut self, repeats: usize) -> Result<usize, crate::resource::UaError> {
        use crate::resource::{checkpoint_entry, ComputationScope};
        let _scope = ComputationScope::enter();
        checkpoint_entry()?;
        for _ in 0..repeats {
            self.clear_con_lattice_computation_caches();
            self.make_universe_with_limit_checked(usize::MAX)?;
            checkpoint_entry()?;
        }
        Ok(self
            .universe
            .as_ref()
            .map(|u| u.len())
            .unwrap_or(0))
    }
    
    /// Check if the universe has been computed.
    pub fn universe_found(&self) -> bool {
        self.universe.is_some()
    }
    
    /// Java `joinIrreduciblesFound()`: whether the JI list has been computed.
    pub fn join_irreducibles_found(&self) -> bool {
        self.join_irreducibles.is_some()
    }

    /// Compute the join irreducible congruences.
    ///
    /// A congruence is join irreducible if it cannot be expressed as the
    /// join of two strictly smaller congruences.
    pub fn make_join_irreducibles(&mut self) {
        let _ = self.make_join_irreducibles_checked();
    }

    pub fn make_join_irreducibles_checked(&mut self) -> Result<(), crate::resource::UaError> {
        use crate::resource::checkpoint;
        if !self.principals_made {
            self.make_principals_checked()?;
        }
        let principals = self
            .principal_congruences
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("missing principal congruences"))?;
        let mut jis = Vec::new();
        let mut lower_covers = HashMap::new();

        let result = (|| {
            for part in principals {
                checkpoint()?;
                let mut join = self.zero();

                for part2 in principals {
                    if part2.leq(part) && part != part2 {
                        join = join
                            .join(part2)
                            .map_err(crate::resource::UaError::message)?;
                    }
                    if join.number_of_blocks() == part.number_of_blocks()
                        && join.leq(part)
                        && part.leq(&join)
                    {
                        break;
                    }
                }

                if !(join.number_of_blocks() == part.number_of_blocks()
                    && join.leq(part)
                    && part.leq(&join))
                {
                    jis.push(part.clone());
                    lower_covers.insert(part.clone(), join);
                }
            }
            Ok::<(), crate::resource::UaError>(())
        })();

        if let Err(e) = result {
            self.clear_join_irreducibles_cache();
            return Err(e);
        }

        self.join_irreducibles = Some(jis);
        self.lower_cover_of_jis = Some(lower_covers);
        Ok(())
    }
    
    /// Get the join irreducible congruences.
    ///
    /// # Returns
    /// A list of join irreducible congruences (sorted by rank)
    pub fn join_irreducibles(&mut self) -> &Vec<Partition> {
        if self.join_irreducibles.is_none() {
            self.make_join_irreducibles_checked().unwrap_or_else(|e| panic!("{}", e));
        }
        self.join_irreducibles.as_ref().unwrap()
    }

    pub fn join_irreducibles_checked(
        &mut self,
    ) -> Result<&Vec<Partition>, crate::resource::UaError> {
        if self.join_irreducibles.is_none() {
            self.make_join_irreducibles_checked()?;
        }
        self.join_irreducibles
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("join irreducibles not available"))
    }
    
    /// Check if a partition is join irreducible.
    ///
    /// # Arguments
    /// * `part` - The partition to check
    ///
    /// # Returns
    /// `true` if the partition is join irreducible, `false` otherwise
    pub fn join_irreducible(&mut self, part: &Partition) -> bool {
        self.join_irreducible_checked(part)
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn join_irreducible_checked(
        &mut self,
        part: &Partition,
    ) -> Result<bool, crate::resource::UaError> {
        self.join_irreducibles_checked()?;
        Ok(self
            .lower_cover_of_jis
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("join irreducible covers not available"))?
            .contains_key(part))
    }
    
    /// Get the lower cover of a join irreducible element.
    ///
    /// # Arguments
    /// * `beta` - A join irreducible congruence
    ///
    /// # Returns
    /// * `Some(partition)` - The lower cover if beta is join irreducible
    /// * `None` - If beta is not join irreducible or is zero
    pub fn lower_star(&mut self, beta: &Partition) -> Option<Partition> {
        self.lower_star_checked(beta)
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn lower_star_checked(
        &mut self,
        beta: &Partition,
    ) -> Result<Option<Partition>, crate::resource::UaError> {
        if self.join_irreducibles.is_some() {
            return Ok(self
                .lower_cover_of_jis
                .as_ref()
                .and_then(|map| map.get(beta).cloned()));
        }

        if beta == &self.zero() {
            return Ok(None);
        }

        let mut alpha = self.zero();
        let blocks = beta.get_blocks();

        for block in blocks {
            for j in 0..block.len() {
                for k in (j + 1)..block.len() {
                    crate::resource::checkpoint()?;
                    let par = self.cg_checked(block[j], block[k])?;
                    if beta != &par {
                        alpha = alpha
                            .join(&par)
                            .map_err(crate::resource::UaError::message)?;
                    }
                    if beta == &alpha {
                        return Ok(None);
                    }
                }
            }
        }

        Ok(Some(alpha))
    }
    
    /// Compute the atoms of the lattice.
    ///
    /// An atom is a minimal non-zero element.
    pub fn make_atoms(&mut self) {
        let _ = self.make_atoms_checked();
    }

    pub fn make_atoms_checked(&mut self) -> Result<(), crate::resource::UaError> {
        if self.join_irreducibles.is_none() {
            self.make_join_irreducibles_checked()?;
        }

        let jis = self
            .join_irreducibles
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("join irreducibles not available"))?
            .clone();
        let mut atoms_vec: Vec<Partition> = Vec::new();

        for ji in &jis {
            crate::resource::checkpoint()?;
            let mut is_atom = true;
            for par in &atoms_vec {
                if par.leq(ji) {
                    is_atom = false;
                    break;
                }
            }
            if is_atom {
                atoms_vec.push(ji.clone());
            }
        }

        self.atoms = Some(atoms_vec);
        Ok(())
    }
    
    /// Get the atoms of the lattice.
    pub fn atoms(&mut self) -> &Vec<Partition> {
        if self.atoms.is_none() {
            self.make_atoms_checked()
                .unwrap_or_else(|e| panic!("{}", e));
        }
        self.atoms.as_ref().unwrap()
    }

    pub fn atoms_checked(&mut self) -> Result<&Vec<Partition>, crate::resource::UaError> {
        if self.atoms.is_none() {
            self.make_atoms_checked()?;
        }
        self.atoms
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("atoms not available"))
    }
    
    /// Compute the meet irreducible congruences.
    pub fn make_meet_irreducibles(&mut self) {
        let _ = self.make_meet_irreducibles_checked();
    }

    pub fn make_meet_irreducibles_checked(&mut self) -> Result<(), crate::resource::UaError> {
        if self.universe.is_none() {
            self.make_universe_with_limit_checked(usize::MAX)?;
        }
        if self.upper_covers_map.is_none() {
            self.make_upper_covers_checked()?;
        }

        let univ = self
            .universe
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("congruence lattice universe missing"))?
            .clone();
        let uc_map = self
            .upper_covers_map
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("upper covers not available"))?
            .clone();

        let mut mis = Vec::new();
        for elem in univ {
            crate::resource::checkpoint()?;
            if let Some(ucs) = uc_map.get(&elem) {
                if ucs.len() == 1 {
                    mis.push(elem);
                }
            }
        }

        self.meet_irreducibles = Some(mis);
        Ok(())
    }
    
    /// Get the meet irreducible congruences.
    pub fn meet_irreducibles(&mut self) -> &Vec<Partition> {
        if self.meet_irreducibles.is_none() {
            self.make_meet_irreducibles_checked()
                .unwrap_or_else(|e| panic!("{}", e));
        }
        self.meet_irreducibles.as_ref().unwrap()
    }

    pub fn meet_irreducibles_checked(
        &mut self,
    ) -> Result<&Vec<Partition>, crate::resource::UaError> {
        if self.meet_irreducibles.is_none() {
            self.make_meet_irreducibles_checked()?;
        }
        self.meet_irreducibles
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("meet irreducibles not available"))
    }
    
    /// Get the join irreducible congruences as an OrderedSet.
    ///
    /// # Returns
    /// An OrderedSet containing the join irreducible elements with their order relations
    pub fn join_irreducibles_po(&mut self) -> Result<crate::lat::ordered_set::OrderedSet<Partition>, String> {
        let jis = self
            .join_irreducibles_checked()
            .map_err(|e| e.to_string())?
            .clone();
        self.make_ordered_set_from_subset(&jis, "JoinIrreducibles".to_string())
    }
    
    /// Get the meet irreducible congruences as an OrderedSet.
    ///
    /// # Returns
    /// An OrderedSet containing the meet irreducible elements with their order relations
    pub fn meet_irreducibles_po(&mut self) -> Result<crate::lat::ordered_set::OrderedSet<Partition>, String> {
        let mis = self
            .meet_irreducibles_checked()
            .map_err(|e| e.to_string())?
            .clone();
        self.make_ordered_set_from_subset(&mis, "MeetIrreducibles".to_string())
    }
    
    /// Create an OrderedSet from a subset of partitions with their order relations.
    fn make_ordered_set_from_subset(
        &self,
        subset: &[Partition],
        name: String,
    ) -> Result<crate::lat::ordered_set::OrderedSet<Partition>, String> {
        use crate::lat::ordered_set::OrderedSet;
        
        let mut upper_covers_list: Vec<Vec<Partition>> = Vec::new();
        
        for elem1 in subset {
            let mut covers = Vec::new();
            
            // Find all elements that are greater than elem1
            let greater_than: Vec<&Partition> = subset.iter()
                .filter(|elem2| elem1 != *elem2 && self.leq(elem1, elem2))
                .collect();
            
            // Find minimal elements among those greater than elem1
            // An element is a cover if it's minimal among the greater elements
            for candidate in &greater_than {
                let mut is_minimal = true;
                for other in &greater_than {
                    if candidate != other && self.leq(other, candidate) {
                        is_minimal = false;
                        break;
                    }
                }
                if is_minimal {
                    covers.push((*candidate).clone());
                }
            }
            
            upper_covers_list.push(covers);
        }
        
        OrderedSet::new(Some(name), subset.to_vec(), upper_covers_list)
    }
    
    /// Check if a partition is meet irreducible.
    pub fn meet_irreducible(&mut self, part: &Partition) -> bool {
        self.meet_irreducible_checked(part)
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn meet_irreducible_checked(
        &mut self,
        part: &Partition,
    ) -> Result<bool, crate::resource::UaError> {
        if self.upper_covers_map.is_none() {
            self.make_upper_covers_checked()?;
        }

        if let Some(uc_map) = &self.upper_covers_map {
            if let Some(uc) = uc_map.get(part) {
                return Ok(uc.len() == 1);
            }
        }

        Ok(false)
    }
    
    /// Compute the upper covers map.
    fn make_upper_covers(&mut self) {
        let _ = self.make_upper_covers_checked();
    }

    fn make_upper_covers_checked(&mut self) -> Result<(), crate::resource::UaError> {
        if self.universe.is_none() {
            self.make_universe_with_limit_checked(usize::MAX)?;
        }
        if self.join_irreducibles.is_none() {
            self.make_join_irreducibles_checked()?;
        }

        let univ = self
            .universe
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("congruence lattice universe missing"))?
            .clone();
        let jis = self
            .join_irreducibles
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("join irreducibles not available"))?
            .clone();

        let mut uc_map: HashMap<Partition, Vec<Partition>> = HashMap::new();

        for elem in &univ {
            crate::resource::checkpoint()?;
            let mut hs = HashSet::new();
            let mut covs: Vec<Partition> = Vec::new();

            for ji in &jis {
                if !ji.leq(elem) {
                    let join = ji
                        .join(elem)
                        .map_err(crate::resource::UaError::message)?;
                    if !hs.contains(&join) {
                        hs.insert(join.clone());

                        // Match Java CongruenceLattice.makeUpperCovers ListIterator:
                        // if cov.leq(join) { above = true; break; }  // keep cov
                        // else if join.leq(cov) { remove cov }
                        // Vec::retain is not equivalent: it would drop cov when
                        // cov.leq(join) and would keep scanning after `above`.
                        let mut above = false;
                        let mut i = 0;
                        while i < covs.len() {
                            if covs[i].leq(&join) {
                                above = true;
                                break;
                            }
                            if join.leq(&covs[i]) {
                                covs.remove(i);
                            } else {
                                i += 1;
                            }
                        }

                        if !above {
                            covs.push(join);
                        }
                    }
                }
            }

            uc_map.insert(elem.clone(), covs);
        }

        self.upper_covers_map = Some(uc_map);
        Ok(())
    }
    
    /// Get the upper covers map.
    pub fn upper_covers_map(&mut self) -> &HashMap<Partition, Vec<Partition>> {
        if self.upper_covers_map.is_none() {
            self.make_upper_covers_checked()
                .unwrap_or_else(|e| panic!("{}", e));
        }
        self.upper_covers_map.as_ref().unwrap()
    }

    pub fn upper_covers_map_checked(
        &mut self,
    ) -> Result<&HashMap<Partition, Vec<Partition>>, crate::resource::UaError> {
        if self.upper_covers_map.is_none() {
            self.make_upper_covers_checked()?;
        }
        self.upper_covers_map
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("upper covers not available"))
    }
    
    /// Test if the lattice is distributive.
    ///
    /// A lattice is distributive if every join irreducible is join prime.
    pub fn is_distributive(&mut self) -> bool {
        self.is_distributive_checked()
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn is_distributive_checked(&mut self) -> Result<bool, crate::resource::UaError> {
        let jis = self.join_irreducibles_checked()?.clone();

        for par in &jis {
            crate::resource::checkpoint()?;
            if !self.join_prime_checked(par)? {
                return Ok(false);
            }
        }

        Ok(true)
    }
    
    /// Test if a partition is join prime.
    ///
    /// An element β is join prime if whenever β ≤ ∨S, then β ≤ s for some s ∈ S.
    pub fn join_prime(&mut self, beta: &Partition) -> bool {
        self.join_prime_checked(beta)
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn join_prime_checked(
        &mut self,
        beta: &Partition,
    ) -> Result<bool, crate::resource::UaError> {
        let jis = self.join_irreducibles_checked()?.clone();
        let mut join = self.zero();

        for part in &jis {
            crate::resource::checkpoint()?;
            if !beta.leq(part) {
                join = join
                    .join(part)
                    .map_err(crate::resource::UaError::message)?;
                if beta.leq(&join) {
                    return Ok(false);
                }
            }
        }

        Ok(true)
    }
    
    /// Compute the permutability level of the lattice.
    ///
    /// The permutability level is the maximum n such that there exist
    /// incomparable partitions α and β with permutability level n.
    pub fn permutability_level(&mut self) -> i32 {
        self.permutability_level_checked()
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn permutability_level_checked(&mut self) -> Result<i32, crate::resource::UaError> {
        if self.permutability_level >= 0 {
            return Ok(self.permutability_level);
        }

        if self.universe.is_none() {
            self.make_universe_with_limit_checked(usize::MAX)?;
        }

        let univ: Vec<Partition> = self
            .universe
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("congruence lattice universe missing"))?
            .iter()
            .cloned()
            .collect();
        let size = univ.len();
        let mut level = 0;
        // Java `new Partition[2]` is `[null, null]` until an incomparable pair is found.
        let mut hi_level_pars: [Option<Partition>; 2] = [None, None];

        use crate::resource::checkpoint;
        for i in 0..size {
            checkpoint()?;
            let par0 = &univ[i];
            for j in (i + 1)..size {
                checkpoint()?;
                let par1 = &univ[j];

                // Skip if comparable
                if par1.leq(par0) || par0.leq(par1) {
                    continue;
                }

                let lev = Partition::permutability_level_of_join(par0, par1).unwrap_or(-1);
                if lev > level {
                    level = lev;
                    hi_level_pars = [Some(par0.clone()), Some(par1.clone())];
                }
            }
        }

        self.permutability_level = level;
        self.permutability_level_witnesses = Some(hi_level_pars);

        Ok(level)
    }
    
    /// Get the permutability level witnesses.
    ///
    /// After `permutability_level()`, Java always returns a two-element array
    /// (slots may be null). Before it is computed the field is null.
    pub fn get_permutability_level_witnesses(&self) -> Option<&[Option<Partition>; 2]> {
        self.permutability_level_witnesses.as_ref()
    }
    
    /// Find an upper cover of a congruence.
    ///
    /// # Arguments
    /// * `congr` - The congruence to find an upper cover for
    ///
    /// # Returns
    /// * `Some(partition)` - An upper cover if one exists
    /// * `None` - If congr is the top element
    pub fn find_upper_cover(&mut self, congr: &Partition) -> Option<Partition> {
        self.find_upper_cover_checked(congr)
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn find_upper_cover_checked(
        &mut self,
        congr: &Partition,
    ) -> Result<Option<Partition>, crate::resource::UaError> {
        if congr == &self.one() {
            return Ok(None);
        }

        let jis = self.join_irreducibles_checked()?.clone();

        let mut not_below = Vec::new();
        for par in jis {
            crate::resource::checkpoint()?;
            if !par.leq(congr) {
                not_below.push(par);
            }
        }

        let min_not_below = Self::minimal_elements(&not_below);
        let mut ans = self.one();

        for par in min_not_below {
            let join = congr
                .join(&par)
                .map_err(crate::resource::UaError::message)?;
            if join.leq(&ans) {
                ans = join;
            }
        }

        Ok(Some(ans))
    }
    
    /// Find the minimal elements in a topologically sorted list.
    fn minimal_elements(par_list: &[Partition]) -> Vec<Partition> {
        let mut ans = Vec::new();
        
        if par_list.is_empty() {
            return ans;
        }
        
        for par in par_list {
            let mut par_ok = true;
            for par0 in &ans {
                if par0.leq(par) {
                    par_ok = false;
                    break;
                }
            }
            if par_ok {
                ans.push(par.clone());
            }
        }
        
        ans
    }
    
    /// Find a principal chain in the lattice.
    ///
    /// Returns a chain where each element is the join of the previous one
    /// and a principal congruence.
    pub fn find_principal_chain(&mut self) -> Vec<Partition> {
        self.find_principal_chain_checked()
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn find_principal_chain_checked(
        &mut self,
    ) -> Result<Vec<Partition>, crate::resource::UaError> {
        let mut ans = Vec::new();

        if self.alg_size == 1 {
            return Ok(ans);
        }

        let mut congr = self.zero();

        loop {
            crate::resource::checkpoint()?;
            ans.push(congr.clone());
            let reps = congr.representatives();
            let cg = self.cg_checked(reps[0], reps[1])?;
            congr = congr
                .join(&cg)
                .map_err(crate::resource::UaError::message)?;

            if congr == self.one() {
                break;
            }
        }

        Ok(ans)
    }
    
    /// Find complements of a partition in the lattice.
    ///
    /// # Arguments
    /// * `par` - The partition to find complements for
    ///
    /// # Returns
    /// A list of all complements of par
    pub fn complements(&mut self, par: &Partition) -> Vec<Partition> {
        self.complements_checked(par)
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn complements_checked(
        &mut self,
        par: &Partition,
    ) -> Result<Vec<Partition>, crate::resource::UaError> {
        if self.universe.is_none() {
            self.make_universe_with_limit_checked(usize::MAX)?;
        }

        let univ = self
            .universe
            .as_ref()
            .ok_or_else(|| crate::resource::UaError::message("congruence lattice universe missing"))?
            .clone();
        let mut ans = Vec::new();

        for comp in univ {
            crate::resource::checkpoint()?;
            let join_val = par
                .join(&comp)
                .map_err(crate::resource::UaError::message)?;
            let meet_val = par
                .meet(&comp)
                .map_err(crate::resource::UaError::message)?;
            if self.one() == join_val && self.zero() == meet_val {
                ans.push(comp);
            }
        }

        Ok(ans)
    }
    
    /// Java `irredundantMeetDecomposition()`: an irredundant set of meet
    /// irreducibles whose meet is zero.
    ///
    /// Walks `atoms()`, takes `findMeetIrred(zero, atom)` for each, keeps a
    /// factor when it is not already above the meet so far, and stops at
    /// zero. Then `makeIrredundantMeet` drops redundant factors from the
    /// front. This is the SI-factor order FreeAlgebra(`decompose=true`) uses.
    ///
    /// # Returns
    /// A list of meet irreducible congruences that form an irredundant meet decomposition
    ///
    /// # Examples
    /// ```
    /// use uacalc::alg::{SmallAlgebra, BasicAlgebra};
    /// use uacalc::alg::conlat::CongruenceLattice;
    /// use std::collections::HashSet;
    ///
    /// let alg = Box::new(BasicAlgebra::new(
    ///     "A".to_string(),
    ///     HashSet::from([0, 1, 2]),
    ///     Vec::new()
    /// )) as Box<dyn SmallAlgebra<UniverseItem = i32>>;
    ///
    /// let mut con_lat = CongruenceLattice::new(alg);
    /// let decomposition = con_lat.irredundant_meet_decomposition();
    /// // The decomposition should contain meet irreducible congruences
    /// ```
    pub fn irredundant_meet_decomposition(&mut self) -> Vec<Partition> {
        self.irredundant_meet_decomposition_checked()
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn irredundant_meet_decomposition_checked(
        &mut self,
    ) -> Result<Vec<Partition>, crate::resource::UaError> {
        if self.alg_size == 1 {
            return Ok(Vec::new());
        }

        let mut decomp = Vec::new();
        let mut theta = self.one();
        let zero = self.zero();
        let atoms = self.atoms_checked()?.clone();
        for atom in &atoms {
            crate::resource::checkpoint()?;
            let Some(mi) = self.find_meet_irred_checked(&zero, atom)? else {
                continue;
            };
            if !theta.leq(&mi) {
                theta = theta
                    .meet(&mi)
                    .map_err(crate::resource::UaError::message)?;
                decomp.push(mi);
                if theta == zero {
                    break;
                }
            }
        }
        Ok(self.make_irredundant_meet(&decomp))
    }

    /// Java `makeIrredundantMeet(list)`: drop a factor when the meet of the
    /// remaining factors still equals the meet of the whole list.
    pub fn make_irredundant_meet(&self, list: &[Partition]) -> Vec<Partition> {
        let bot = self.meet_list(list);
        let mut ans = Vec::new();
        let mut ans_meet = self.one();
        for i in 0..list.len() {
            let rest_meet = self.meet_list(&list[i + 1..]);
            let b = ans_meet.meet(&rest_meet).unwrap();
            if b != bot {
                ans.push(list[i].clone());
                ans_meet = ans_meet.meet(&list[i]).unwrap();
            }
        }
        ans
    }
}

// Implement Lattice trait
impl<T> Lattice<Partition> for CongruenceLattice<T>
where
    T: Clone + PartialEq + Eq + Hash + Debug + Display + Send + Sync + 'static
{
    fn join_irreducibles(&self) -> Option<Vec<Partition>> {
        self.join_irreducibles.clone()
    }
    
    fn meet_irreducibles(&self) -> Option<Vec<Partition>> {
        self.meet_irreducibles.clone()
    }
    
    fn atoms(&self) -> Option<Vec<Partition>> {
        self.atoms.clone()
    }
    
    fn coatoms(&self) -> Option<Vec<Partition>> {
        // Coatoms are not implemented yet
        None
    }
    
    fn join(&self, a: &Partition, b: &Partition) -> Partition {
        a.join(b).unwrap()
    }
    
    fn join_list(&self, args: &[Partition]) -> Partition {
        if args.is_empty() {
            return self.zero_cong.clone();
        }
        
        let mut result = args[0].clone();
        for part in &args[1..] {
            result = result.join(part).unwrap();
        }
        result
    }
    
    fn meet(&self, a: &Partition, b: &Partition) -> Partition {
        a.meet(b).unwrap()
    }
    
    fn meet_list(&self, args: &[Partition]) -> Partition {
        if args.is_empty() {
            return self.one_cong.clone();
        }
        
        let mut result = args[0].clone();
        for part in &args[1..] {
            result = result.meet(part).unwrap();
        }
        result
    }
}

// Implement Algebra trait
impl<T> Algebra for CongruenceLattice<T>
where
    T: Clone + PartialEq + Eq + Hash + Debug + Display + Send + Sync + 'static
{
    type UniverseItem = Partition;
    
    fn universe(&self) -> Box<dyn Iterator<Item = Self::UniverseItem>> {
        if let Some(ref univ) = self.universe {
            let cloned = univ.clone();
            Box::new(cloned.into_iter())
        } else {
            Box::new(std::iter::empty())
        }
    }
    
    fn cardinality(&self) -> i32 {
        if let Some(ref univ) = self.universe {
            univ.len() as i32
        } else {
            -1
        }
    }
    
    fn input_size(&self) -> i32 {
        let card = self.cardinality();
        if card < 0 {
            return -1;
        }
        self.similarity_type().input_size(card)
    }
    
    fn is_unary(&self) -> bool {
        false
    }
    
    fn iterator(&self) -> Box<dyn Iterator<Item = Self::UniverseItem>> {
        self.universe()
    }
    
    fn operations(&self) -> Vec<Box<dyn Operation>> {
        // CongruenceLattice operations are join and meet
        // This is a simplified implementation
        Vec::new()
    }
    
    fn get_operation(&self, _sym: &OperationSymbol) -> Option<Box<dyn Operation>> {
        None
    }
    
    fn get_operations_map(&self) -> HashMap<OperationSymbol, Box<dyn Operation>> {
        HashMap::new()
    }
    
    fn name(&self) -> &str {
        "CongruenceLattice"
    }
    
    fn set_name(&mut self, _name: String) {
        // Not supported
    }
    
    fn description(&self) -> Option<&str> {
        self.description.as_deref()
    }
    
    fn set_description(&mut self, desc: Option<String>) {
        self.description = desc;
    }
    
    fn similarity_type(&self) -> &SimilarityType {
        static LATTICE_TYPE: Lazy<SimilarityType> = Lazy::new(|| {
            // Create join and meet operation symbols
            let join_sym = OperationSymbol::new("join", 2, false);
            let meet_sym = OperationSymbol::new("meet", 2, false);
            SimilarityType::new(vec![join_sym, meet_sym])
        });
        &LATTICE_TYPE
    }
    
    fn update_similarity_type(&mut self) {
        // Similarity type is fixed for lattices
    }
    
    fn is_similar_to(&self, other: &dyn Algebra<UniverseItem = Self::UniverseItem>) -> bool {
        self.similarity_type() == other.similarity_type()
    }
    
    fn make_operation_tables(&mut self) {
        // Not needed for CongruenceLattice
    }
    
    fn constant_operations(&self) -> Vec<Box<dyn Operation>> {
        Vec::new()
    }
    
    fn is_idempotent(&self) -> bool {
        true
    }
    
    fn is_total(&self) -> bool {
        true
    }
    
    fn monitoring(&self) -> bool {
        false
    }
    
    fn get_monitor(&self) -> Option<&dyn crate::alg::algebra::ProgressMonitor> {
        None
    }
    
    fn set_monitor(&mut self, _monitor: Option<Box<dyn crate::alg::algebra::ProgressMonitor>>) {
        // Monitoring not supported yet
    }
}

// Stub methods for functionality requiring unimplemented dependencies
impl<T> CongruenceLattice<T>
where
    T: Clone + PartialEq + Eq + Hash + Debug + Display + Send + Sync + 'static
{
    /// Compute the tolerance generated by two elements.
    ///
    /// This uses the algorithm from section 2.8 of Freese-McKenzie-Valeriote.
    /// A tolerance is a reflexive, symmetric subuniverse of A x A.
    ///
    /// # Arguments
    /// * `a` - First element (as index)
    /// * `b` - Second element (as index)
    ///
    /// # Returns
    /// * `Ok(relation)` - The tolerance relation
    /// * `Err(msg)` - If computation fails
    pub fn tg(&mut self, a: usize, b: usize) -> Result<BasicBinaryRelation, String> {
        use crate::alg::conlat::BasicBinaryRelation;
        use crate::alg::{BigProductAlgebra, SubProductAlgebra};
        use crate::util::int_array::IntArray;
        
        // Create the square product A^2
        let alg_clone = self.alg.clone_box();
        let product = BigProductAlgebra::new_power_safe(alg_clone, 2)?;
        
        // Create generators for the tolerance
        let mut gens = Vec::new();
        
        // Add (a,b) and (b,a) for symmetry
        gens.push(IntArray::from_array(vec![a as i32, b as i32])?);
        gens.push(IntArray::from_array(vec![b as i32, a as i32])?);
        
        // Add diagonal elements (i,i) for reflexivity
        for i in 0..self.alg_size {
            gens.push(IntArray::from_array(vec![i as i32, i as i32])?);
        }
        
        // Create the subproduct algebra (tolerance)
        let sub_prod = SubProductAlgebra::new_safe(
            "Tg".to_string(),
            product,
            gens,
            false
        )?;
        
        // Get the universe as IntArray pairs
        let univ = sub_prod.get_universe_list().to_vec();
        
        // Convert to BasicBinaryRelation
        let relation = BasicBinaryRelation::from_pairs(univ, self.alg_size)?;
        
        Ok(relation)
    }
    
    /// Find the generating pair for a principal congruence.
    ///
    /// # Arguments
    /// * `part` - A principal congruence
    ///
    /// # Returns
    /// * `Some(IntArray)` - The generating pair [a, b] if part is principal
    /// * `None` - If part is not principal
    pub fn generating_pair(&mut self, part: &Partition) -> Option<IntArray> {
        self.generating_pair_checked(part)
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn generating_pair_checked(
        &mut self,
        part: &Partition,
    ) -> Result<Option<IntArray>, crate::resource::UaError> {
        if !self.principals_made {
            self.make_principals_checked()?;
        }

        Ok(self
            .principal_congruences_rep
            .as_ref()
            .and_then(|rep_map| rep_map.get(part).cloned()))
    }
    
    /// Find a coatom above the given congruence.
    ///
    /// # Arguments
    /// * `theta` - The congruence to find a coatom above
    ///
    /// # Returns
    /// The coatom above theta
    pub fn find_coatom_above(&mut self, theta: &Partition) -> Partition {
        self.find_coatom_above_checked(theta)
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn find_coatom_above_checked(
        &mut self,
        theta: &Partition,
    ) -> Result<Partition, crate::resource::UaError> {
        let reps = theta.representatives();
        for i in 0..reps.len() {
            for j in (i + 1)..reps.len() {
                crate::resource::checkpoint()?;
                let cg = self.cg_checked(reps[i], reps[j])?;
                let join = theta
                    .join(&cg)
                    .map_err(crate::resource::UaError::message)?;
                if join != self.one() {
                    return self.find_coatom_above_checked(&join);
                }
            }
        }
        Ok(theta.clone())
    }
    
    /// Find a join irreducible congruence between a and b.
    ///
    /// # Arguments
    /// * `a` - Lower congruence
    /// * `b` - Upper congruence
    ///
    /// # Returns
    /// * `Some(Partition)` - Join irreducible between a and b
    /// * `None` - If b <= a
    pub fn find_join_irred(&mut self, a: &Partition, b: &Partition) -> Option<Partition> {
        self.find_join_irred_checked(a, b)
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn find_join_irred_checked(
        &mut self,
        a: &Partition,
        b: &Partition,
    ) -> Result<Option<Partition>, crate::resource::UaError> {
        if b.leq(a) {
            return Ok(None);
        }

        let jis = self.join_irreducibles_checked()?.clone();
        let mut result = b.clone();
        for ji in jis {
            crate::resource::checkpoint()?;
            if ji.leq(b) && !ji.leq(a) {
                result = ji;
            }
        }

        Ok(Some(result))
    }
    
    /// Find a meet irreducible above `a` and not above `b`.
    ///
    /// Java's current `findMeetIrred`: join join-irreducibles into `a` while
    /// the join stays below `b`. If `a` is covered by `b`, `[a,b]` transposes
    /// up to `[m, m*]`.
    ///
    /// # Arguments
    /// * `a` - Lower congruence
    /// * `b` - Upper congruence
    ///
    /// # Returns
    /// * `Some(Partition)` - Meet irreducible between a and b
    /// * `None` - If b <= a
    pub fn find_meet_irred(&mut self, a: &Partition, b: &Partition) -> Option<Partition> {
        self.find_meet_irred_checked(a, b)
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn find_meet_irred_checked(
        &mut self,
        a: &Partition,
        b: &Partition,
    ) -> Result<Option<Partition>, crate::resource::UaError> {
        if b.leq(a) {
            return Ok(None);
        }

        let jis = self.join_irreducibles_checked()?.clone();
        let mut result = a.clone();
        for ji in jis {
            crate::resource::checkpoint()?;
            let j = ji
                .join(&result)
                .map_err(crate::resource::UaError::message)?;
            if !b.leq(&j) {
                result = j;
            }
        }

        Ok(Some(result))
    }
    
    /// Find a maximal chain in the lattice.
    ///
    /// # Returns
    /// A chain from zero to one
    pub fn find_maximal_chain(&mut self) -> Vec<Partition> {
        self.find_maximal_chain_checked()
            .unwrap_or_else(|e| panic!("{}", e))
    }

    pub fn find_maximal_chain_checked(
        &mut self,
    ) -> Result<Vec<Partition>, crate::resource::UaError> {
        let mut ans = Vec::new();
        ans.push(self.zero());

        if self.alg_size == 1 {
            return Ok(ans);
        }

        let mut current_top = self.zero();
        let jis = self.join_irreducibles_checked()?.clone();

        for ji in jis {
            crate::resource::checkpoint()?;
            let join = current_top
                .join(&ji)
                .map_err(crate::resource::UaError::message)?;
            if join != current_top {
                current_top = join;
                ans.push(current_top.clone());
            }
        }

        Ok(ans)
    }
    
    /// Compute the Delta congruence on alpha as a subalgebra.
    ///
    /// Java: the congruence on `alpha` as a subalgebra of `A × A` generated
    /// by `((a,a),(b,b))` for `(a,b)` in `beta`.
    ///
    /// # Arguments
    /// * `alpha` - The congruence to use as subalgebra
    /// * `beta` - The congruence to compute Delta for
    ///
    /// # Returns
    /// The Delta congruence
    pub fn delta(&mut self, alpha: &Partition, beta: &Partition) -> Partition {
        match self.delta_matching_java(alpha, beta) {
            Ok(part) => part,
            Err(msg) if msg.contains("limit") || msg.contains("interrupted") => panic!("{}", msg),
            Err(_) => self.zero(),
        }
    }

    pub fn delta_checked(
        &mut self,
        alpha: &Partition,
        beta: &Partition,
    ) -> Result<Partition, String> {
        match self.delta_matching_java(alpha, beta) {
            Ok(part) => Ok(part),
            Err(msg) if msg.contains("limit") || msg.contains("interrupted") => Err(msg),
            Err(_) => Ok(self.zero()),
        }
    }

    fn delta_matching_java(
        &mut self,
        alpha: &Partition,
        beta: &Partition,
    ) -> Result<Partition, String> {
        let universe: HashSet<i32> = (0..self.alg_size as i32).collect();
        let ops = crate::alg::op::ops::make_int_operations(self.alg.operations())?;
        let snapshot = BasicAlgebra::new(self.alg.name().to_string(), universe, ops);
        let alg_box = Box::new(snapshot) as Box<dyn SmallAlgebra<UniverseItem = i32>>;
        let alpha_as_alg = Subalgebra::<i32>::congruence_as_algebra(alg_box, alpha)?;
        let mut alpha_con = CongruenceLattice::new(alpha_as_alg);
        let mut delta = alpha_con.zero();
        let n = self.alg_size as i32;
        for block in beta.get_blocks() {
            if block.len() < 2 {
                continue;
            }
            let lead = block[0];
            let aa_enc = horner::horner_same_size(&[lead as i32, lead as i32], n);
            let aa = match alpha_con.alg.element_index(&aa_enc) {
                Some(idx) => idx,
                None => continue,
            };
            for &elem in &block[1..] {
                let bb_enc = horner::horner_same_size(&[elem as i32, elem as i32], n);
                let bb = match alpha_con.alg.element_index(&bb_enc) {
                    Some(idx) => idx,
                    None => continue,
                };
                let cong = alpha_con
                    .cg_checked(aa, bb)
                    .map_err(|e| e.to_string())?;
                delta = delta.join(&cong)?;
            }
        }
        Ok(delta)
    }
    
    /// Alternative commutator using Delta.
    ///
    /// Java `CongruenceLattice.commutator2(alpha, beta)`:
    /// `B = congruenceAsAlgebra(A, beta)`, `Delta = Delta(beta, alpha)`,
    /// then the join of `Cg(x, y)` for every pair `(x, y)` in a Delta-block
    /// of some diagonal `(a, a)`.
    pub fn commutator2(
        &mut self,
        alpha: &Partition,
        beta: &Partition,
    ) -> Result<Partition, String> {
        self.commutator2_matching_java(alpha, beta)
    }

    fn commutator2_matching_java(
        &mut self,
        alpha: &Partition,
        beta: &Partition,
    ) -> Result<Partition, String> {
        let universe: HashSet<i32> = (0..self.alg_size as i32).collect();
        let ops = crate::alg::op::ops::make_int_operations(self.alg.operations())?;
        let snapshot = BasicAlgebra::new(self.alg.name().to_string(), universe, ops);
        let alg_box = Box::new(snapshot) as Box<dyn SmallAlgebra<UniverseItem = i32>>;
        let b_alg = Subalgebra::<i32>::congruence_as_algebra(alg_box, beta)?;
        let delta = self.delta_matching_java(beta, alpha)?;
        let blocks = delta.get_blocks();
        let n = self.alg_size as i32;
        let mut ans = self.zero();
        let mut visited: BTreeSet<usize> = BTreeSet::new();
        for i in 0..self.alg_size {
            let aa_enc = horner::horner_same_size(&[i as i32, i as i32], n);
            let aa = match b_alg.element_index(&aa_enc) {
                Some(idx) => idx,
                None => continue,
            };
            let aa_block_index = match delta.block_index(aa) {
                Ok(idx) => idx,
                Err(_) => continue,
            };
            if !visited.insert(aa_block_index) {
                continue;
            }
            let block = match blocks.get(aa_block_index) {
                Some(b) => b,
                None => continue,
            };
            for &elem in block {
                let encoded = match b_alg.get_element(elem) {
                    Some(e) => e,
                    None => continue,
                };
                let pair = horner::horner_inv_same_size(encoded, n, 2);
                if pair.len() < 2 {
                    continue;
                }
                let x = pair[0];
                let y = pair[1];
                if x < 0 || y < 0 {
                    continue;
                }
                let cong = self
                    .cg_checked(x as usize, y as usize)
                    .map_err(|e| e.to_string())?;
                ans = ans.join(&cong)?;
            }
        }
        Ok(ans)
    }
    
    /// Test if S centralizes T modulo delta.
    ///
    /// Java: no matrix in M(S,T) has `delta` relating the first row and not
    /// the second (`a00 ≡ a01` and `a10 ≢ a11`).
    pub fn centralizes(
        &self,
        s: &dyn BinaryRelation,
        t: &dyn BinaryRelation,
        delta: &Partition,
    ) -> bool {
        self.centrality_failure(s, t, delta).is_none()
    }
    
    /// Find nonconstant idempotent members of Pol_1(A).
    ///
    /// Java builds `A^{|A|}` generated by the identity tuple `(0,…,n-1)` and
    /// the constants (via `includeConstants`). The source writes power `1`,
    /// but the identity generator has length `algSize`, which is the unary
    /// function space `A^A`.
    ///
    /// # Returns
    /// List of idempotent unary polynomials as IntArray
    pub fn idempotent_polynomials(&mut self) -> Result<Vec<IntArray>, String> {
        if self.alg_size == 0 {
            return Ok(Vec::new());
        }
        let alg_clone = self.alg.clone_box();
        let product = BigProductAlgebra::new_power_safe(alg_clone, self.alg_size)?;
        let identity: Vec<i32> = (0..self.alg_size as i32).collect();
        let gens = vec![IntArray::from_array(identity)?];
        let sub_prod = SubProductAlgebra::new_full_safe(
            String::new(),
            product,
            gens,
            false,
            true,
        )?;
        let mut idempotent = Vec::new();
        for poly in sub_prod.get_universe_list().iter() {
            if poly.is_idempotent() && !poly.is_constant() {
                idempotent.push(poly.clone());
            }
        }
        Ok(idempotent)
    }
    
    /// Calculate centrality data for every congruence delta.
    ///
    /// Returns one `CentralityData` per `delta` in `Con(A)`, with failure
    /// witnesses as 4-tuples from `M(S,T)` (Java `SubProductElement`).
    /// Witnesses are stored as `IntArray` coordinates; the originating
    /// `SubProductAlgebra` is not retained (the Java object identity of
    /// the matrix algebra is not compared).
    pub fn calc_centrality(
        &mut self,
        s: &dyn BinaryRelation,
        t: &dyn BinaryRelation,
    ) -> Result<Vec<(Partition, Option<IntArray>, Option<IntArray>, Option<IntArray>)>, String> {
        let mats = self.matrices(s, t)?;
        let univ = self.universe_checked().map_err(|e| e.to_string())?;
        let mut ans = Vec::with_capacity(univ.len());
        for par in univ {
            let cent = Self::matrix_witness(&mats, &par, |x, y, u, v| {
                delta_related(&par, x, y) && !delta_related(&par, u, v)
            });
            let weak = Self::matrix_witness(&mats, &par, |x, y, u, v| {
                delta_related(&par, x, y)
                    && delta_related(&par, y, u)
                    && !delta_related(&par, u, v)
            });
            let strong = Self::matrix_witness(&mats, &par, |_x, y, u, v| {
                delta_related(&par, y, u) && !delta_related(&par, u, v)
            });
            ans.push((par, cent, weak, strong));
        }
        ans.sort_by(|a, b| a.0.cmp(&b.0));
        Ok(ans)
    }

    fn matrix_witness(
        mats: &SubProductAlgebra<T>,
        _delta: &Partition,
        pred: impl Fn(i32, i32, i32, i32) -> bool,
    ) -> Option<IntArray> {
        for mat in mats.get_universe_list() {
            let x = mat.get(0)?;
            let y = mat.get(1)?;
            let u = mat.get(2)?;
            let v = mat.get(3)?;
            if pred(x, y, u, v) {
                return Some(mat.clone());
            }
        }
        None
    }

    fn fold_commutator<F>(
        &mut self,
        s: &dyn BinaryRelation,
        t: &dyn BinaryRelation,
        keep: F,
    ) -> Partition
    where
        F: Fn(&Partition, &SubProductAlgebra<T>) -> bool,
    {
        self.fold_commutator_checked(s, t, keep)
            .unwrap_or_else(|e| panic!("{}", e))
    }

    fn fold_commutator_checked<F>(
        &mut self,
        s: &dyn BinaryRelation,
        t: &dyn BinaryRelation,
        keep: F,
    ) -> Result<Partition, crate::resource::UaError>
    where
        F: Fn(&Partition, &SubProductAlgebra<T>) -> bool,
    {
        match self.matrices(s, t) {
            Ok(mats) => {
                let univ = self.universe_checked()?;
                let mut ans = self.one();
                for par in univ {
                    crate::resource::checkpoint()?;
                    if keep(&par, &mats) {
                        if let Ok(met) = ans.meet(&par) {
                            ans = met;
                        }
                    }
                }
                Ok(ans)
            }
            Err(msg) => {
                if msg.contains("limit") || msg.contains("interrupted") {
                    // Preserve the original limit phrase so Python can map it.
                    if msg.contains("time limit") {
                        Err(crate::resource::UaError::TimeLimit)
                    } else if msg.contains("memory limit") {
                        Err(crate::resource::UaError::Memory { used: 0, limit: 0 })
                    } else if msg.contains("element limit") {
                        Err(crate::resource::UaError::ElementLimit { count: 0, limit: 0 })
                    } else if msg.contains("interrupted") {
                        Err(crate::resource::UaError::Interrupted)
                    } else {
                        Err(crate::resource::UaError::message(msg))
                    }
                } else {
                    Ok(self.one())
                }
            }
        }
    }

    /// Strong rectangularity commutator of tolerances/congruences S and T.
    pub fn strong_rectangularity_commutator(
        &mut self,
        s: &dyn BinaryRelation,
        t: &dyn BinaryRelation,
    ) -> Partition {
        self.fold_commutator(s, t, |par, mats| {
            Self::matrix_witness(mats, par, |_x, y, u, v| {
                delta_related(par, y, u) && !delta_related(par, u, v)
            })
            .is_none()
        })
    }

    /// Weak commutator of tolerances/congruences S and T.
    pub fn weak_commutator(
        &mut self,
        s: &dyn BinaryRelation,
        t: &dyn BinaryRelation,
    ) -> Partition {
        self.fold_commutator(s, t, |par, mats| {
            Self::matrix_witness(mats, par, |x, y, u, v| {
                delta_related(par, x, y)
                    && delta_related(par, y, u)
                    && !delta_related(par, u, v)
            })
            .is_none()
        })
    }

    /// Commutator of tolerances/congruences S and T (Java `commutator(S, T)`).
    pub fn commutator(
        &mut self,
        s: &dyn BinaryRelation,
        t: &dyn BinaryRelation,
    ) -> Partition {
        self.fold_commutator(s, t, |par, mats| {
            Self::matrix_witness(mats, par, |x, y, u, v| {
                delta_related(par, x, y) && !delta_related(par, u, v)
            })
            .is_none()
        })
    }

    pub fn commutator_checked(
        &mut self,
        s: &dyn BinaryRelation,
        t: &dyn BinaryRelation,
    ) -> Result<Partition, crate::resource::UaError> {
        self.fold_commutator_checked(s, t, |par, mats| {
            Self::matrix_witness(mats, par, |x, y, u, v| {
                delta_related(par, x, y) && !delta_related(par, u, v)
            })
            .is_none()
        })
    }

    pub fn weak_commutator_checked(
        &mut self,
        s: &dyn BinaryRelation,
        t: &dyn BinaryRelation,
    ) -> Result<Partition, crate::resource::UaError> {
        self.fold_commutator_checked(s, t, |par, mats| {
            Self::matrix_witness(mats, par, |x, y, u, v| {
                delta_related(par, x, y)
                    && delta_related(par, y, u)
                    && !delta_related(par, u, v)
            })
            .is_none()
        })
    }

    pub fn strong_rectangularity_commutator_checked(
        &mut self,
        s: &dyn BinaryRelation,
        t: &dyn BinaryRelation,
    ) -> Result<Partition, crate::resource::UaError> {
        self.fold_commutator_checked(s, t, |par, mats| {
            Self::matrix_witness(mats, par, |_x, y, u, v| {
                delta_related(par, y, u) && !delta_related(par, u, v)
            })
            .is_none()
        })
    }
    
    /// Lazy `TypeFinder` (Java `getTypeFinder()`).
    pub fn get_type_finder(&mut self) -> Result<&mut TypeFinder<T>, String> {
        if self.type_finder.is_none() {
            self.type_finder = Some(Box::new(TypeFinder::new(self.alg.clone_box())?));
        }
        Ok(self.type_finder.as_mut().unwrap().as_mut())
    }

    fn join_irred_to_subtrace_map_mut(&mut self) -> &mut HashMap<Partition, Subtrace> {
        if self.join_irred_to_subtrace_map.is_none() {
            self.join_irred_to_subtrace_map = Some(HashMap::new());
        }
        self.join_irred_to_subtrace_map.as_mut().unwrap()
    }

    /// Find a subtrace for join irreducible `beta` (Java `subtrace(Partition beta)`).
    pub fn subtrace(&mut self, beta: &Partition) -> Result<Subtrace, String> {
        if self.join_irred_to_subtrace_map_mut().get(beta).is_none() {
            let st = self.get_type_finder()?.find_subtrace(beta)?;
            self.join_irred_to_subtrace_map_mut()
                .insert(beta.clone(), st);
        }
        Ok(self
            .join_irred_to_subtrace_map
            .as_ref()
            .unwrap()
            .get(beta)
            .unwrap()
            .clone())
    }

    /// Find the TCT type of join irreducible `beta` (Java `typeJI`).
    pub fn type_ji(&mut self, beta: &Partition) -> Result<i32, String> {
        self.subtrace(beta)?;
        let needs_type = self
            .join_irred_to_subtrace_map
            .as_ref()
            .unwrap()
            .get(beta)
            .unwrap()
            .type_value()
            <= 0;
        if needs_type {
            let st = self
                .join_irred_to_subtrace_map
                .as_ref()
                .unwrap()
                .get(beta)
                .unwrap()
                .clone();
            // Java `findType` mutates the cached subtrace (type and matrix universe).
            let typed = self.get_type_finder()?.find_type_from_subtrace(st)?;
            self.join_irred_to_subtrace_map_mut()
                .insert(beta.clone(), typed);
        }
        Ok(self
            .join_irred_to_subtrace_map
            .as_ref()
            .unwrap()
            .get(beta)
            .unwrap()
            .type_value())
    }

    /// Find the TCT type for `beta` over `alpha` (Java `type(beta, alpha)`).
    ///
    /// `beta` is assumed to cover `alpha`. Uses `find_join_irred(alpha, beta)`.
    pub fn type_interval(
        &mut self,
        beta: &Partition,
        alpha: &Partition,
    ) -> Result<i32, String> {
        let gamma = self
            .find_join_irred_checked(alpha, beta)
            .map_err(|e| e.to_string())?
            .ok_or_else(|| format!("no join irreducible between {} and {}", alpha, beta))?;
        self.type_ji(&gamma)
    }

    /// Get the set of all TCT types in the lattice (Java `typeSet()`).
    pub fn type_set(&mut self) -> Result<HashSet<i32>, String> {
        if let Some(ref ts) = self.tct_type_set {
            return Ok(ts.clone());
        }
        use crate::resource::checkpoint;
        let jis = self
            .join_irreducibles_checked()
            .map_err(|e| e.to_string())?
            .clone();
        let mut type_set = HashSet::new();
        for part in &jis {
            checkpoint().map_err(|e| e.to_string())?;
            type_set.insert(self.type_ji(part)?);
        }
        self.tct_type_set = Some(type_set.clone());
        Ok(type_set)
    }

    /// Java `coatoms()` — always throws `UnsupportedOperationException`.
    pub fn coatoms_unsupported(&self) -> Result<Vec<Partition>, String> {
        Err("UnsupportedOperationException: Not implemented yet.".to_string())
    }
    
    /// The set M(S,T): subalgebra of A^4 generated by the diagonal, the
    /// row embeddings of S, and the column embeddings of T.
    pub fn matrices(
        &self,
        s: &dyn BinaryRelation,
        t: &dyn BinaryRelation,
    ) -> Result<SubProductAlgebra<T>, String> {
        let mut gens = Vec::new();
        for i in 0..self.alg_size as i32 {
            gens.push(IntArray::from_array(vec![i, i, i, i])?);
        }
        for pair in s.get_pairs() {
            let a = pair.get(0).unwrap_or(0);
            let b = pair.get(1).unwrap_or(0);
            if a != b {
                gens.push(IntArray::from_array(vec![a, a, b, b])?);
            }
        }
        for pair in t.get_pairs() {
            let a = pair.get(0).unwrap_or(0);
            let b = pair.get(1).unwrap_or(0);
            if a != b {
                gens.push(IntArray::from_array(vec![a, b, a, b])?);
            }
        }
        let product = BigProductAlgebra::new_power_safe(self.alg.clone_box(), 4)?;
        SubProductAlgebra::new_safe(String::new(), product, gens, true)
    }

    /// Witness that S does not centralize T modulo delta, or None.
    pub fn centrality_failure(
        &self,
        s: &dyn BinaryRelation,
        t: &dyn BinaryRelation,
        delta: &Partition,
    ) -> Option<IntArray> {
        let mats = self.matrices(s, t).ok()?;
        Self::matrix_witness(&mats, delta, |x, y, u, v| {
            delta_related(delta, x, y) && !delta_related(delta, u, v)
        })
    }

    /// Witness that S does not weakly centralize T modulo delta, or None.
    pub fn weak_centrality_failure(
        &self,
        s: &dyn BinaryRelation,
        t: &dyn BinaryRelation,
        delta: &Partition,
    ) -> Option<IntArray> {
        let mats = self.matrices(s, t).ok()?;
        Self::matrix_witness(&mats, delta, |x, y, u, v| {
            delta_related(delta, x, y)
                && delta_related(delta, y, u)
                && !delta_related(delta, u, v)
        })
    }

    /// Witness that S is not strongly rectangular modulo delta, or None.
    pub fn strong_rectangularity_failure(
        &self,
        s: &dyn BinaryRelation,
        t: &dyn BinaryRelation,
        delta: &Partition,
    ) -> Option<IntArray> {
        let mats = self.matrices(s, t).ok()?;
        Self::matrix_witness(&mats, delta, |_x, y, u, v| {
            delta_related(delta, y, u) && !delta_related(delta, u, v)
        })
    }
}

fn delta_related(delta: &Partition, a: i32, b: i32) -> bool {
    if a < 0 || b < 0 {
        return false;
    }
    delta.is_related(a as usize, b as usize)
}
