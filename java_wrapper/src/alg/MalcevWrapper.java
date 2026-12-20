/* MalcevWrapper.java - CLI wrapper for org.uacalc.alg.Malcev
 * 
 * This wrapper exposes all public methods of the Malcev class through
 * a command-line interface for testing and validation against Rust/Python implementations.
 */

package java_wrapper.src.alg;

import java.util.*;
import org.uacalc.alg.*;
import org.uacalc.terms.*;
import org.uacalc.io.*;
import org.uacalc.ui.tm.ProgressReport;
import java_wrapper.src.WrapperBase;

/**
 * CLI wrapper for the Malcev class that provides command-line access
 * to all public methods for testing and validation purposes.
 */
public class MalcevWrapper extends WrapperBase {
    
    /**
     * Main entry point for the Malcev CLI wrapper.
     */
    public static void main(String[] args) {
        MalcevWrapper wrapper = new MalcevWrapper();
        try {
            wrapper.run(args);
        } catch (Exception e) {
            wrapper.handleError("Malcev wrapper failed", e);
        }
    }
    
    /**
     * Run the Malcev CLI wrapper with the given arguments.
     */
    @Override
    public void run(String[] args) throws Exception {
        if (args.length == 0) {
            showUsage();
            return;
        }
        
        Map<String, String> options = parseArgs(args);
        String command = options.get("arg0");
        
        if (command == null) {
            showUsage();
            return;
        }
        
        switch (command) {
            case "help":
                showUsage();
                break;
                
            case "test":
                handleTest(options);
                break;
                
            case "malcev_term":
                handleMalcevTerm(options);
                break;
                
            case "majority_term":
                handleMajorityTerm(options);
                break;
                
            case "minority_term":
                handleMinorityTerm(options);
                break;
                
            case "pixley_term":
                handlePixleyTerm(options);
                break;
                
            case "nu_term":
                handleNuTerm(options);
                break;
                
            case "nu_term_idempotent":
                handleNuTermIdempotent(options);
                break;
                
            case "weak_majority_term":
                handleWeakMajorityTerm(options);
                break;
                
            case "semilattice_term":
                handleSemilatticeTerm(options);
                break;
                
            case "difference_term":
                handleDifferenceTerm(options);
                break;
                
            case "jonsson_terms":
                handleJonssonTerms(options);
                break;
                
            case "hagemann_mitschke_terms":
                handleHagemannMitschkeTerms(options);
                break;
                
            case "is_congruence_modular":
                handleIsCongruenceModular(options);
                break;
                
            case "is_congruence_modular_idempotent":
                handleIsCongruenceModularIdempotent(options);
                break;
                
            case "is_congruence_dist_idempotent":
                handleIsCongruenceDistIdempotent(options);
                break;
                
            case "sd_meet_idempotent":
                handleSdMeetIdempotent(options);
                break;
                
            case "find_day_quadruple_in_square":
                handleFindDayQuadrupleInSquare(options);
                break;
                
            case "sd_terms":
                handleSdTerms(options);
                break;
                
            case "markovic_mckenzie_siggers_taylor_term":
                handleMarkovicMcKenzieSiggersTaylorTerm(options);
                break;
                
            case "join_term":
                handleJoinTerm(options);
                break;
                
            case "jonsson_level":
                handleJonssonLevel(options);
                break;
                
            case "local_distributivity_level":
                handleLocalDistributivityLevel(options);
                break;
                
            case "primality_terms":
                handlePrimalityTerms(options);
                break;
                
            case "fixed_k_edge_term":
                handleFixedKEdgeTerm(options);
                break;
                
            case "fixed_k_qwnu":
                handleFixedKQwnu(options);
                break;
                
            case "cyclic_term_idempotent":
                handleCyclicTermIdempotent(options);
                break;
                
            case "weak_nu_term":
                handleWeakNuTerm(options);
                break;
                
            case "gumm_terms":
                handleGummTerms(options);
                break;
                
            case "sd_meet_terms":
                handleSdMeetTerms(options);
                break;
                
            case "weak_3_edge_term":
                handleWeak3EdgeTerm(options);
                break;
                
            default:
                handleError("Unknown command: " + command, null);
        }
    }
    
    /**
     * Run basic test to verify wrapper functionality.
     */
    private void handleTest(Map<String, String> options) {
        handleSuccess("Malcev wrapper is working correctly");
    }
    
    /**
     * Find a Malcev term for the algebra.
     */
    private void handleMalcevTerm(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        // Load algebra from file
        SmallAlgebra alg = loadAlgebra(algebraPath);
        
        // Find Malcev term
        Term term = Malcev.malcevTerm(alg);
        
        // Return result
        Map<String, Object> result = new HashMap<>();
        result.put("command", "malcev_term");
        result.put("algebra", alg.getName());
        result.put("cardinality", alg.cardinality());
        
        if (term != null) {
            result.put("term_found", true);
            result.put("term", term.toString());
        } else {
            result.put("term_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find a majority term for the algebra.
     */
    private void handleMajorityTerm(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        Term term = Malcev.majorityTerm(alg);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "majority_term");
        result.put("algebra", alg.getName());
        
        if (term != null) {
            result.put("term_found", true);
            result.put("term", term.toString());
        } else {
            result.put("term_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find a minority term for the algebra.
     */
    private void handleMinorityTerm(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        Term term = Malcev.minorityTerm(alg);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "minority_term");
        result.put("algebra", alg.getName());
        
        if (term != null) {
            result.put("term_found", true);
            result.put("term", term.toString());
        } else {
            result.put("term_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find a Pixley term for the algebra.
     */
    private void handlePixleyTerm(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        Term term = Malcev.pixleyTerm(alg);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "pixley_term");
        result.put("algebra", alg.getName());
        
        if (term != null) {
            result.put("term_found", true);
            result.put("term", term.toString());
        } else {
            result.put("term_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find a near unanimity term of the given arity.
     */
    private void handleNuTerm(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        int arity = getIntArg(options, "arity", 3);
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        Term term = Malcev.nuTerm(alg, arity);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "nu_term");
        result.put("algebra", alg.getName());
        result.put("arity", arity);
        
        if (term != null) {
            result.put("term_found", true);
            result.put("term", term.toString());
        } else {
            result.put("term_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Test if an idempotent algebra has an NU term of the given arity.
     */
    private void handleNuTermIdempotent(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        int arity = getIntArg(options, "arity", 3);
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        boolean hasNuTerm = Malcev.nuTermIdempotent(alg, arity, null);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "nu_term_idempotent");
        result.put("algebra", alg.getName());
        result.put("arity", arity);
        result.put("has_nu_term", hasNuTerm);
        
        handleSuccess(result);
    }
    
    /**
     * Find a weak majority term for the algebra.
     */
    private void handleWeakMajorityTerm(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        Term term = Malcev.weakMajorityTerm(alg);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "weak_majority_term");
        result.put("algebra", alg.getName());
        
        if (term != null) {
            result.put("term_found", true);
            result.put("term", term.toString());
        } else {
            result.put("term_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find a semilattice term for the algebra.
     */
    private void handleSemilatticeTerm(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        Term term = Malcev.semilatticeTerm(alg);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "semilattice_term");
        result.put("algebra", alg.getName());
        
        if (term != null) {
            result.put("term_found", true);
            result.put("term", term.toString());
        } else {
            result.put("term_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find a difference term for the algebra.
     */
    private void handleDifferenceTerm(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        Term term = Malcev.differenceTerm(alg);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "difference_term");
        result.put("algebra", alg.getName());
        
        if (term != null) {
            result.put("term_found", true);
            result.put("term", term.toString());
        } else {
            result.put("term_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find Jonsson terms for the algebra.
     */
    private void handleJonssonTerms(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        List<Term> terms = Malcev.jonssonTerms(alg);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "jonsson_terms");
        result.put("algebra", alg.getName());
        
        if (terms != null && !terms.isEmpty()) {
            result.put("terms_found", true);
            result.put("count", terms.size());
            
            List<String> termStrings = new ArrayList<>();
            for (Term term : terms) {
                termStrings.add(term.toString());
            }
            result.put("terms", termStrings);
        } else {
            result.put("terms_found", false);
            result.put("count", 0);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find Hagemann-Mitschke terms for the algebra.
     */
    private void handleHagemannMitschkeTerms(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        List<Term> terms = Malcev.hagemannMitschkeTerms(alg);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "hagemann_mitschke_terms");
        result.put("algebra", alg.getName());
        
        if (terms != null && !terms.isEmpty()) {
            result.put("terms_found", true);
            result.put("count", terms.size());
            
            List<String> termStrings = new ArrayList<>();
            for (Term term : terms) {
                termStrings.add(term.toString());
            }
            result.put("terms", termStrings);
        } else {
            result.put("terms_found", false);
            result.put("count", 0);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Test if the variety generated by the algebra is congruence modular.
     */
    private void handleIsCongruenceModular(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        boolean isModular = Malcev.congruenceModularVariety(alg);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "is_congruence_modular");
        result.put("algebra", alg.getName());
        result.put("is_modular", isModular);
        
        handleSuccess(result);
    }
    
    /**
     * Test if an idempotent algebra is congruence modular.
     */
    private void handleIsCongruenceModularIdempotent(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        boolean isModular = Malcev.isCongruenceModularIdempotent(alg, null);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "is_congruence_modular_idempotent");
        result.put("algebra", alg.getName());
        result.put("is_modular", isModular);
        
        handleSuccess(result);
    }
    
    /**
     * Test if an idempotent algebra is congruence distributive.
     */
    private void handleIsCongruenceDistIdempotent(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        boolean isDist = Malcev.isCongruenceDistIdempotent(alg, null);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "is_congruence_dist_idempotent");
        result.put("algebra", alg.getName());
        result.put("is_distributive", isDist);
        
        handleSuccess(result);
    }
    
    /**
     * Find a witness for SD-meet failure in an idempotent algebra.
     */
    private void handleSdMeetIdempotent(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        org.uacalc.util.IntArray witness = Malcev.sdMeetIdempotent(alg, null);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "sd_meet_idempotent");
        result.put("algebra", alg.getName());
        
        if (witness != null) {
            result.put("witness_found", true);
            result.put("witness", witness.toArray());
        } else {
            result.put("witness_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find a Day quadruple in the square of the algebra.
     */
    private void handleFindDayQuadrupleInSquare(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        org.uacalc.util.IntArray quadruple = Malcev.findDayQuadrupleInSquare(alg, null);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "find_day_quadruple_in_square");
        result.put("algebra", alg.getName());
        
        if (quadruple != null) {
            result.put("quadruple_found", true);
            int[] coords = quadruple.toArray();
            // Day quadruple is [x0, x1, y0, y1]
            if (coords.length == 4) {
                Map<String, Object> data = new HashMap<>();
                data.put("x0", coords[0]);
                data.put("x1", coords[1]);
                data.put("y0", coords[2]);
                data.put("y1", coords[3]);
                result.put("data", data);
            }
            result.put("quadruple", coords);
        } else {
            result.put("quadruple_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find SD (semidistributive) terms for the algebra.
     */
    private void handleSdTerms(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        List<Term> terms = Malcev.sdTerms(alg, null);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "sd_terms");
        result.put("algebra", alg.getName());
        
        if (terms != null && !terms.isEmpty()) {
            result.put("terms_found", true);
            result.put("count", terms.size());
            
            List<String> termStrings = new ArrayList<>();
            for (Term term : terms) {
                termStrings.add(term.toString());
            }
            result.put("terms", termStrings);
        } else {
            result.put("terms_found", false);
            result.put("count", 0);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find a Markovic-McKenzie-Siggers-Taylor term for the algebra.
     */
    private void handleMarkovicMcKenzieSiggersTaylorTerm(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        Term term = Malcev.markovicMcKenzieSiggersTaylorTerm(alg);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "markovic_mckenzie_siggers_taylor_term");
        result.put("algebra", alg.getName());
        
        if (term != null) {
            result.put("term_found", true);
            result.put("term", term.toString());
        } else {
            result.put("term_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find a join term for the algebra.
     */
    private void handleJoinTerm(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        Term term = Malcev.joinTerm(alg);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "join_term");
        result.put("algebra", alg.getName());
        
        if (term != null) {
            result.put("term_found", true);
            result.put("term", term.toString());
        } else {
            result.put("term_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Compute the Jonsson level for the algebra.
     */
    private void handleJonssonLevel(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        int level = Malcev.jonssonLevel(alg);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "jonsson_level");
        result.put("algebra", alg.getName());
        result.put("level", level);
        
        handleSuccess(result);
    }
    
    /**
     * Compute the local distributivity level for three elements.
     */
    private void handleLocalDistributivityLevel(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        String aStr = getRequiredArg(options, "a");
        String bStr = getRequiredArg(options, "b");
        String cStr = getRequiredArg(options, "c");
        
        int a = Integer.parseInt(aStr);
        int b = Integer.parseInt(bStr);
        int c = Integer.parseInt(cStr);
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        int level = Malcev.localDistributivityLevel(a, b, c, alg);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "local_distributivity_level");
        result.put("algebra", alg.getName());
        result.put("a", a);
        result.put("b", b);
        result.put("c", c);
        result.put("level", level);
        
        handleSuccess(result);
    }
    
    /**
     * Find primality terms for the algebra.
     */
    private void handlePrimalityTerms(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        List<Term> terms = Malcev.primalityTerms(alg, null);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "primality_terms");
        result.put("algebra", alg.getName());
        
        if (terms != null && !terms.isEmpty()) {
            result.put("terms_found", true);
            result.put("count", terms.size());
            
            List<String> termStrings = new ArrayList<>();
            for (Term term : terms) {
                termStrings.add(term.toString());
            }
            result.put("terms", termStrings);
        } else {
            result.put("terms_found", false);
            result.put("count", 0);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find a k-edge term for the algebra.
     */
    private void handleFixedKEdgeTerm(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        String kStr = getRequiredArg(options, "k");
        int k = Integer.parseInt(kStr);
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        Term term = Malcev.fixedKEdgeTerm(alg, k, null);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "fixed_k_edge_term");
        result.put("algebra", alg.getName());
        result.put("k", k);
        
        if (term != null) {
            result.put("term_found", true);
            result.put("term", term.toString());
        } else {
            result.put("term_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Test if an algebra has a quasi weak near unanimity (QWNU) term of the given arity.
     */
    private void handleFixedKQwnu(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        String arityStr = getRequiredArg(options, "arity");
        int arity = Integer.parseInt(arityStr);
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        boolean hasQwnu = Malcev.fixedKQwnu(alg, arity, null);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "fixed_k_qwnu");
        result.put("algebra", alg.getName());
        result.put("arity", arity);
        result.put("has_qwnu", hasQwnu);
        
        handleSuccess(result);
    }
    
    /**
     * Test if an idempotent algebra has a cyclic term of the given arity.
     */
    private void handleCyclicTermIdempotent(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        String arityStr = getRequiredArg(options, "arity");
        int arity = Integer.parseInt(arityStr);
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        boolean hasCyclicTerm = Malcev.cyclicTermIdempotent(alg, arity, null);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "cyclic_term_idempotent");
        result.put("algebra", alg.getName());
        result.put("arity", arity);
        result.put("has_cyclic_term", hasCyclicTerm);
        
        handleSuccess(result);
    }
    
    /**
     * Find a weak near unanimity term of the given arity.
     */
    private void handleWeakNuTerm(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        String arityStr = getRequiredArg(options, "arity");
        int arity = Integer.parseInt(arityStr);
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        Term term = Malcev.findWeakNUTerm(alg, arity, null);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "weak_nu_term");
        result.put("algebra", alg.getName());
        result.put("arity", arity);
        
        if (term != null) {
            result.put("term_found", true);
            result.put("term", term.toString());
        } else {
            result.put("term_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find Gumm terms for the algebra.
     */
    private void handleGummTerms(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        // The no-arg Java overload NPEs on a null ProgressReport; pass a live report.
        List<Term> terms = Malcev.gummTerms(alg, new ProgressReport());
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "gumm_terms");
        result.put("algebra", alg.getName());
        
        if (terms != null && !terms.isEmpty()) {
            result.put("terms_found", true);
            List<String> termStrings = new ArrayList<>();
            for (Term t : terms) {
                termStrings.add(t.toString());
            }
            result.put("terms", termStrings);
            result.put("num_terms", terms.size());
        } else {
            result.put("terms_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find SD-meet terms for the algebra.
     */
    private void handleSdMeetTerms(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        List<Term> terms = Malcev.sdmeetTerms(alg, null);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "sd_meet_terms");
        result.put("algebra", alg.getName());
        
        if (terms != null && !terms.isEmpty()) {
            result.put("terms_found", true);
            List<String> termStrings = new ArrayList<>();
            for (Term t : terms) {
                termStrings.add(t.toString());
            }
            result.put("terms", termStrings);
            result.put("num_terms", terms.size());
        } else {
            result.put("terms_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Find a weak 3-edge term for the algebra.
     */
    private void handleWeak3EdgeTerm(Map<String, String> options) throws Exception {
        String algebraPath = getRequiredArg(options, "algebra");
        
        SmallAlgebra alg = loadAlgebra(algebraPath);
        Term term = Malcev.weak3EdgeTerm(alg, null);
        
        Map<String, Object> result = new HashMap<>();
        result.put("command", "weak_3_edge_term");
        result.put("algebra", alg.getName());
        
        if (term != null) {
            result.put("term_found", true);
            result.put("term", term.toString());
        } else {
            result.put("term_found", false);
        }
        
        handleSuccess(result);
    }
    
    /**
     * Load an algebra from a file.
     */
    private SmallAlgebra loadAlgebra(String path) throws Exception {
        AlgebraReader reader = new AlgebraReader(path);
        return reader.readAlgebraFile();
    }
    
    /**
     * Show usage information for the Malcev wrapper.
     */
    private void showUsage() {
        String[] examples = {
            "test - Test wrapper functionality",
            "malcev_term --algebra <path> - Find a Malcev term",
            "majority_term --algebra <path> - Find a majority term",
            "minority_term --algebra <path> - Find a minority term",
            "pixley_term --algebra <path> - Find a Pixley term",
            "nu_term --algebra <path> --arity <n> - Find a near unanimity term",
            "nu_term_idempotent --algebra <path> --arity <n> - Test if idempotent algebra has an NU term",
            "weak_majority_term --algebra <path> - Find a weak majority term",
            "semilattice_term --algebra <path> - Find a semilattice term",
            "difference_term --algebra <path> - Find a difference term",
            "jonsson_terms --algebra <path> - Find Jonsson terms",
            "hagemann_mitschke_terms --algebra <path> - Find Hagemann-Mitschke terms",
            "is_congruence_modular --algebra <path> - Test if variety is congruence modular",
            "is_congruence_modular_idempotent --algebra <path> - Test if idempotent algebra is congruence modular",
            "is_congruence_dist_idempotent --algebra <path> - Test if idempotent algebra is congruence distributive",
            "sd_meet_idempotent --algebra <path> - Find SD-meet failure witness for idempotent algebra",
            "find_day_quadruple_in_square --algebra <path> - Find a Day quadruple in the square of the algebra",
            "sd_terms --algebra <path> - Find SD (semidistributive) terms",
            "markovic_mckenzie_siggers_taylor_term --algebra <path> - Find a Markovic-McKenzie-Siggers-Taylor term",
            "join_term --algebra <path> - Find a join term",
            "jonsson_level --algebra <path> - Compute the Jonsson level",
            "primality_terms --algebra <path> - Find primality terms",
            "fixed_k_edge_term --algebra <path> --k <k> - Find a k-edge term",
            "fixed_k_qwnu --algebra <path> --arity <arity> - Test for quasi weak near unanimity term",
            "cyclic_term_idempotent --algebra <path> --arity <arity> - Test for cyclic term (idempotent algebras)",
            "weak_nu_term --algebra <path> --arity <arity> - Find a weak near unanimity term",
            "gumm_terms --algebra <path> - Find Gumm terms",
            "sd_meet_terms --algebra <path> - Find SD-meet terms",
            "weak_3_edge_term --algebra <path> - Find a weak 3-edge term"
        };
        
        showUsage("Malcev", 
                 "CLI wrapper for org.uacalc.alg.Malcev operations", 
                 examples);
    }
}

