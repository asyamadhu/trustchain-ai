# Claims ledger

Status: **built** = implemented and tested; **partial** = works with a stated gap; **not built** = do not claim it.
All evidence below is from a simulator whose assumptions match the engine's. Benchmarks test mechanisms, not real fraud.

| # | Claim | Status | Backed by | Gap / caveat |
|---|---|---|---|---|
| 1 | Every decision ships as a hashed package listing evidence used, fetched-but-unused, rejected, and not fetched | built | `tests/unit/test_replay_known_packages.py` | |
| 2 | An independent verifier recomputes methods A, B, C (point and interval), the action, costs, ablation and omission audit | built | `test_verifier_method_b.py`, `test_mutation_sweep.py` | Uses numpy's generator; does not recompute the confidence block, evidence_quality, VOI block, prior, or source parameters (`not_verified` in every report) |
| 3 | A forged package with recomputed hashes is rejected | built | `test_mutation_sweep.py` (verified-field mutants all caught by recomputation) | A fully self-consistent forgery is only caught by the chain anchors (claim 4) |
| 4 | A package is anchored to the audit chain, the parameter snapshot in force, and the trust state rebuilt from breaker events | built | `test_anchoring.py` | Trust state resets on process restart; the engine code hash is recorded but not independently attested; the signed-checkpoint key must be pinned (claim 6) |
| 5 | Tamper-evident hash-chained audit log | built | `test_tamper_detection.py` | Needs an externally published checkpoint to detect a full consistent rewrite |
| 6 | Signed checkpoints verify against a pinned key, not the key inside the file | built | `test_pinned_checkpoint_key.py` | Pinning needs `CHECKPOINT_PUBKEY` or the server key; UNPINNED is reported otherwise. No witness or cosigner service |
| 7 | Known-answer probes and a circuit breaker quarantine drifting sources, on their own clock with age-decayed evidence | built | `test_probe_clock.py`, `test_breaker_state_machine.py`, `experiments/results/benchmark.md` | A source that recognises probes can evade it (not defended); detection is slow because each source gets two fraud probes per round |
| 8 | Quarantine lowers cost during a fault | **not supported** | `experiments/results/benchmark.md` section 1 (20 seeds) | Every paired cost difference (full minus no_probes) has a 95% CI that includes zero, and the point estimates are slightly positive (probes cost more), so do not claim a cost benefit. What is supported: detection (20/20 silent faults caught, median 22 probe rounds, about 9 decisions) and no false trips in about 1.04 million source-rounds across 60 clean runs (95% upper bound 0.009 per 1,000) |
| 9 | Dependent sources are collapsed by declared lineage | built (mechanism); benefit **not shown** | `test_dependency_handling.py`; benchmark section 2 | Versus no dependency handling, the paired cost difference has a CI that includes zero in shared_upstream (+0.039, CI -0.005 to +0.097), hidden_dependence and misspecified. **Undeclared** dependence is not detected |
| 10 | Selective-label correction by audit sampling and inverse-propensity weights | built; benefit in the benchmark **not shown** | `test_selective_label_experiment.py` (estimate recovery); benchmark section 2 (`naive_learning`) | End-to-end cost difference vs learning only from allowed cases includes zero in all three scenarios at 1,200 cases per run. Weights capped at 50, which biases estimates |
| 11 | Learning is gated and reversible (snapshots, rollback) | built | `test_update_gate.py` | Gate has no risk-band check or flip-rate cap |
| 12 | Conflicting evidence changes the decision | partial | `test_conflict_guard.py` | Optional and off by default: it raised cost in every tested scenario |
| 13 | Failure attribution finds the responsible source | partial | `test_attribution_*` | Not yet scored against planted faults inside vs outside the fault window (`threshold_fault` scenario exists for it) |
| 14 | One decision per case id; spelling variants are the same case; concurrent duplicates give 409 | built | `test_duplicate_case_id.py`, `test_api_decide_verify.py` | |
| 15 | Write endpoints are gated; demo load and attribution are rate limited | built | `test_api_decide_verify.py` | Single process, in-memory limiter |
| 16 | Calibration | partial | `learning/calibration.py`, ledger view | Reported, not fitted; reliability by band and Brier skill vs prior are shown |
| 17 | Anytime-valid breaker with a provable false-trip bound | not built | | Trip rule is P > 0.99 for 3 consecutive rounds; the benchmark reports an empirical false-trip count, not a proof |
| 18 | Label-free source health (spectral / Dawid-Skene) | not built | | |
| 19 | Live fault injection in the demo | not built | | The demo replays a simulated scenario |
| 20 | Prior model replay (verifier recomputes the prior from features) | not built | | The prior is taken from the package |
| 21 | Witnessed append-only checkpoints, Merkle consistency proofs | not built | | Merkle roots are computed per checkpoint only |
| 22 | Works on real fraud data | not built | | All data is synthetic |
| 23 | Probes catch an adversary that recognises them | **not supported (known limit)** | `test_probe_aware_adversary.py`; `experiments/results/probe_aware.md` (5 seeds) | Naive silent fault: caught 5/5, median 1.5 h. If the source answers probes honestly even half the time (h=0.5), 0/5 are caught. In this scenario the undetected fault barely lowers fraud recall (0.93 vs 0.94), because other sources compensate. Defences not built: probes indistinguishable from live traffic (canary transactions), label-based detection |
