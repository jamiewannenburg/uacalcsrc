//! Resource limits on SubalgebraLattice and partition join closures.

use std::path::Path;
use std::sync::mpsc::sync_channel;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use uacalc::alg::conlat::partition::Partition;
use uacalc::alg::conlat::CongruenceLattice;
use uacalc::alg::sublat::SubalgebraLattice;
use uacalc::io::algebra_io::read_algebra_file;
use uacalc::resource::{
    checkpoint_force, request_cancel, reset_all_limits, set_element_limit, set_memory_limit,
    set_time_limit, test_isolation_guard, ComputationScope, UaError,
};
use serial_test::serial;

const STRESS_REPEATS_UNBOUNDED: usize = usize::MAX / 4;
const CANCEL_WAKE_MS: u64 = 150;
const GENEROUS_TEST_BOUND: Duration = Duration::from_secs(10);
const M4_SUB_CARD: usize = 31;

fn m4_sub_lat() -> SubalgebraLattice<i32> {
    let alg = read_algebra_file(Path::new("resources/algebras/m4.ua")).expect("m4.ua");
    SubalgebraLattice::new_safe(alg).expect("sub lattice")
}

fn lyndon_con_lat() -> CongruenceLattice<i32> {
    let alg = read_algebra_file(Path::new("resources/algebras/lyndon.ua")).expect("lyndon.ua");
    CongruenceLattice::new(alg)
}

#[test]
fn sublattice_memory_limit_universe() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut lat = m4_sub_lat();
    set_memory_limit(Some(64));
    assert!(matches!(
        lat.cardinality_checked(),
        Err(UaError::Memory { .. })
    ));
    reset_all_limits();
    assert_eq!(lat.cardinality_checked().unwrap(), M4_SUB_CARD);
}

#[test]
fn sublattice_element_limit_universe() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut lat = m4_sub_lat();
    set_element_limit(Some(4));
    let _scope = ComputationScope::enter();
    assert!(matches!(
        lat.cardinality_checked(),
        Err(UaError::ElementLimit { .. })
    ));
    reset_all_limits();
    assert_eq!(lat.cardinality_checked().unwrap(), M4_SUB_CARD);
}

#[test]
#[serial]
fn sublattice_time_limit_universe() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut lat = m4_sub_lat();
    set_time_limit(Some(Duration::ZERO));
    assert!(matches!(lat.cardinality_checked(), Err(UaError::TimeLimit)));
    reset_all_limits();
    assert_eq!(lat.cardinality_checked().unwrap(), M4_SUB_CARD);
}

#[test]
#[serial]
fn sublattice_cancel_during_stress_universe() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let (ready_tx, ready_rx) = sync_channel::<()>(0);
    let outcome: Arc<Mutex<Option<Result<usize, UaError>>>> = Arc::new(Mutex::new(None));
    let outcome_worker = outcome.clone();
    let handle = thread::spawn(move || {
        let mut lat = m4_sub_lat();
        ready_tx.send(()).unwrap();
        outcome_worker
            .lock()
            .unwrap()
            .replace(lat.universe_stress(STRESS_REPEATS_UNBOUNDED));
    });
    ready_rx.recv().unwrap();
    thread::sleep(Duration::from_millis(CANCEL_WAKE_MS));
    request_cancel();
    let t0 = Instant::now();
    handle.join().unwrap();
    let run = outcome.lock().unwrap().take().unwrap();
    reset_all_limits();
    assert!(matches!(run, Err(UaError::Interrupted)));
    assert!(t0.elapsed() < GENEROUS_TEST_BOUND);
    assert_eq!(m4_sub_lat().cardinality_checked().unwrap(), M4_SUB_CARD);
}

#[test]
fn con_lattice_memory_limit_universe_lyndon() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut con = lyndon_con_lat();
    set_memory_limit(Some(128));
    assert!(matches!(
        con.con_cardinality_checked(),
        Err(UaError::Memory { .. })
    ));
    reset_all_limits();
    let card = con.con_cardinality_checked().unwrap();
    assert!(card >= 10);
    assert_eq!(con.con_cardinality_checked().unwrap(), card);
}

#[test]
fn con_lattice_element_limit_simple_m4() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let alg = read_algebra_file(Path::new("resources/algebras/m4.ua")).expect("m4.ua");
    let mut con = CongruenceLattice::new(alg);
    set_element_limit(Some(1));
    let _scope = ComputationScope::enter();
    assert!(matches!(
        con.con_cardinality_checked(),
        Err(UaError::ElementLimit { .. })
    ));
    reset_all_limits();
    assert_eq!(con.con_cardinality_checked().unwrap(), 2);
}

#[test]
fn con_lattice_element_limit_universe_lyndon_recovery() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let expected = {
        let mut con = lyndon_con_lat();
        con.con_cardinality_checked().unwrap()
    };
    assert!(expected >= 10);
    reset_all_limits();
    set_element_limit(Some(4));
    let _scope = ComputationScope::enter();
    let mut con = lyndon_con_lat();
    assert!(matches!(
        con.con_cardinality_checked(),
        Err(UaError::ElementLimit { .. })
    ));
    assert!(!con.universe_found());
    reset_all_limits();
    let mut con = lyndon_con_lat();
    assert_eq!(con.con_cardinality_checked().unwrap(), expected);
}

#[test]
fn partition_join_closure_respects_memory_limit() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let p = Partition::from_string("|0 1|2|").unwrap();
    let q = Partition::from_string("|0|1 2|").unwrap();
    let parts = [p, q];
    set_memory_limit(Some(48));
    let _scope = ComputationScope::enter();
    let err = Partition::join_closure_checked(&parts).unwrap_err();
    assert!(matches!(err, UaError::Memory { .. }));
    reset_all_limits();
    assert!(Partition::join_closure_checked(&parts).is_ok());
}

#[test]
#[serial]
fn sublattice_no_stale_cache_after_limit_failure() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut lat = m4_sub_lat();
    set_memory_limit(Some(64));
    let _ = lat.cardinality_checked();
    assert!(!lat.universe_found());
    reset_all_limits();
    assert_eq!(lat.cardinality_checked().unwrap(), M4_SUB_CARD);
    assert!(lat.universe_found());
}

#[test]
#[serial]
fn sublattice_checked_paths_usable_after_cancelled_universe() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let (ready_tx, ready_rx) = sync_channel::<()>(0);
    let outcome: Arc<Mutex<Option<Result<usize, UaError>>>> = Arc::new(Mutex::new(None));
    let outcome_worker = outcome.clone();
    let handle = thread::spawn(move || {
        let mut lat = m4_sub_lat();
        ready_tx.send(()).unwrap();
        outcome_worker
            .lock()
            .unwrap()
            .replace(lat.universe_stress(STRESS_REPEATS_UNBOUNDED));
    });
    ready_rx.recv().unwrap();
    thread::sleep(Duration::from_millis(CANCEL_WAKE_MS));
    request_cancel();
    handle.join().unwrap();
    assert!(matches!(
        outcome.lock().unwrap().take().unwrap(),
        Err(UaError::Interrupted)
    ));
    reset_all_limits();
    let mut lat = m4_sub_lat();
    let _scope = ComputationScope::enter();
    lat.join_irreducibles_checked().expect("join irreducibles after cancel");
    let one = lat.zero().clone();
    lat.filter_checked(&one).expect("filter after cancel");
    assert_eq!(lat.cardinality_checked().unwrap(), M4_SUB_CARD);
}

#[test]
fn sublattice_join_irreducibles_then_filter_same_lattice() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut lat = m4_sub_lat();
    let _scope = ComputationScope::enter();
    let jis = lat.join_irreducibles_checked().unwrap().clone();
    assert!(!jis.is_empty());
    lat.filter_checked(&jis[0]).expect("filter needs universe cache");
    assert_eq!(lat.cardinality_checked().unwrap(), M4_SUB_CARD);
    reset_all_limits();
}

/// Nested checked calls on one lattice: `join_irreducibles` then explicit `universe`.
#[test]
fn sublattice_join_irreducibles_then_universe_same_lattice() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut lat = m4_sub_lat();
    let _scope = ComputationScope::enter();
    assert!(!lat.join_irreducibles_checked().unwrap().is_empty());
    assert_eq!(lat.universe_checked().unwrap().len(), M4_SUB_CARD);
    reset_all_limits();
}

/// Filter populates universe-related caches; a follow-up `universe` must succeed on the same lattice.
#[test]
fn sublattice_filter_then_universe_same_lattice() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut lat = m4_sub_lat();
    let _scope = ComputationScope::enter();
    let one = lat.zero().clone();
    lat.filter_checked(&one).expect("filter without universe cache");
    assert_eq!(lat.universe_checked().unwrap().len(), M4_SUB_CARD);
    reset_all_limits();
}

/// `join_irreducibles_checked` builds on one-generated data; `cardinality_checked` needs `universe`.
#[test]
fn sublattice_join_irreducibles_then_cardinality_same_lattice() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut lat = m4_sub_lat();
    let _scope = ComputationScope::enter();
    assert!(!lat.join_irreducibles_checked().unwrap().is_empty());
    assert_eq!(lat.cardinality_checked().unwrap(), M4_SUB_CARD);
    reset_all_limits();
}

/// Filter without a cached universe walks one-generated / closure paths (exercises universe hooks).
#[test]
fn sublattice_filter_then_cardinality_same_lattice() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut lat = m4_sub_lat();
    let _scope = ComputationScope::enter();
    let one = lat.zero().clone();
    lat.filter_checked(&one).expect("filter without universe cache");
    assert_eq!(lat.cardinality_checked().unwrap(), M4_SUB_CARD);
    reset_all_limits();
}

/// Mirrors the `Arc<Mutex<SubalgebraLattice>>` Python wrapper: universe on one thread, filter on another (no deadlock).
#[test]
fn sublattice_arc_mutex_universe_then_filter_on_other_thread() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let lat = Arc::new(Mutex::new(m4_sub_lat()));
    let (ready_tx, ready_rx) = sync_channel::<()>(0);
    let worker_lat = Arc::clone(&lat);
    let universe_handle = thread::spawn(move || {
        let mut g = worker_lat.lock().unwrap();
        ready_tx.send(()).unwrap();
        g.universe_checked().expect("universe on worker");
    });
    ready_rx.recv().unwrap();
    let filter_lat = Arc::clone(&lat);
    let filter_handle = thread::spawn(move || {
        let mut g = filter_lat.lock().unwrap();
        let z = g.zero().clone();
        g.filter_checked(&z).expect("filter after worker universe")
    });
    universe_handle.join().unwrap();
    filter_handle.join().unwrap();
    reset_all_limits();
    assert_eq!(
        lat.lock().unwrap().cardinality_checked().unwrap(),
        M4_SUB_CARD
    );
}

#[test]
fn con_lattice_principals_element_limit_same_instance_recovery() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut con = lyndon_con_lat();
    set_element_limit(Some(1));
    let _scope = ComputationScope::enter();
    assert!(matches!(
        con.principals_checked(),
        Err(UaError::ElementLimit { .. })
    ));
    reset_all_limits();
    let principals = con.principals_checked().expect("principals after recovery");
    assert!(!principals.is_empty());
    let card = con.con_cardinality_checked().unwrap();
    assert!(card >= 10);
}

#[test]
fn con_lattice_join_and_meet_irreducibles_time_limit_recovery() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut con = lyndon_con_lat();
    set_time_limit(Some(Duration::ZERO));
    assert!(matches!(
        con.join_irreducibles_checked(),
        Err(UaError::TimeLimit)
    ));
    assert!(matches!(
        con.meet_irreducibles_checked(),
        Err(UaError::TimeLimit)
    ));
    reset_all_limits();
    assert!(!con.join_irreducibles_checked().unwrap().is_empty());
    assert!(!con.meet_irreducibles_checked().unwrap().is_empty());
    assert!(con.con_cardinality_checked().unwrap() >= 10);
}

#[test]
fn con_lattice_cg_time_limit_recovery() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut con = lyndon_con_lat();
    set_time_limit(Some(Duration::ZERO));
    let _scope = ComputationScope::enter();
    assert!(matches!(con.cg_checked(0, 1), Err(UaError::TimeLimit)));
    drop(_scope);
    reset_all_limits();
    let cg = con.cg_checked(0, 1).expect("cg after recovery");
    assert!(cg.is_related(0, 1));
}

#[test]
fn sublattice_sg_and_join_irreducibles_element_limit_recovery() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut lat = m4_sub_lat();
    set_element_limit(Some(1));
    let _scope = ComputationScope::enter();
    assert!(matches!(
        lat.join_irreducibles_checked(),
        Err(UaError::ElementLimit { .. })
    ));
    reset_all_limits();
    assert!(!lat.join_irreducibles_checked().unwrap().is_empty());
    let sg = lat.sg_checked(&[0, 1]).expect("sg after recovery");
    assert!(sg.universe_size() >= 2);
    assert_eq!(lat.cardinality_checked().unwrap(), M4_SUB_CARD);
}

#[test]
fn sublattice_sg_time_limit_recovery() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let lat = m4_sub_lat();
    set_time_limit(Some(Duration::ZERO));
    assert!(matches!(lat.sg_checked(&[0, 1]), Err(UaError::TimeLimit)));
    reset_all_limits();
    let sg = lat.sg_checked(&[0, 1]).expect("sg after recovery");
    assert!(sg.universe_size() >= 2);
}

#[test]
fn con_lattice_is_smaller_than_time_limit_recovery() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut con = lyndon_con_lat();
    set_time_limit(Some(Duration::ZERO));
    assert!(matches!(
        con.is_smaller_than_checked(100),
        Err(UaError::TimeLimit)
    ));
    reset_all_limits();
    assert!(con.is_smaller_than_checked(100).unwrap());
    assert!(con.con_cardinality_checked().unwrap() >= 10);
}

#[test]
fn con_lattice_chain_and_complements_time_limit_recovery() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut con = lyndon_con_lat();
    set_time_limit(Some(Duration::ZERO));
    assert!(matches!(
        con.find_maximal_chain_checked(),
        Err(UaError::TimeLimit)
    ));
    assert!(matches!(
        con.complements_checked(&con.zero()),
        Err(UaError::TimeLimit)
    ));
    reset_all_limits();
    assert!(!con.find_maximal_chain_checked().unwrap().is_empty());
    let _ = con.complements_checked(&con.zero()).unwrap();
}

#[test]
fn sublattice_minimal_generating_set_time_limit_recovery() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    let mut lat = m4_sub_lat();
    set_time_limit(Some(Duration::ZERO));
    assert!(matches!(
        lat.find_minimal_sized_generating_set_checked(),
        Err(UaError::TimeLimit)
    ));
    reset_all_limits();
    let gens = lat
        .find_minimal_sized_generating_set_checked()
        .expect("minimal generating set after recovery");
    assert!(gens.universe_size() >= 1);
    assert_eq!(lat.cardinality_checked().unwrap(), M4_SUB_CARD);
}

#[test]
#[serial]
fn cancel_consumed_at_checkpoint_force() {
    let _resource_test_guard = test_isolation_guard();
    reset_all_limits();
    request_cancel();
    assert!(matches!(checkpoint_force(), Err(UaError::Interrupted)));
    reset_all_limits();
}