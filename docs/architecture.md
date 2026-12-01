# Architecture

```
case + raw evidence ──► ingestion/normalisation ──► ENGINE ──► decision package (plain JSON, hashed)
                                                     │              │
                          trust states ◄── BREAKER ◄─ probes        ├──► audit hash chain ──► signed checkpoints
                          (per source)      (known-answer tests)    ├──► outcome ledger (pending/matured/unobservable)
                                                                    └──► INDEPENDENT VERIFIER (replay, ablation, omission)
labels ──► label validation ──► ledger ──► learning (propensity-weighted) ──► UPDATE GATE ──► snapshot (rollback-able)
wrong decision + label ──► counterfactual attribution (singles, then pairs among the top 3)
```

## One decision, step by step
1. Each source's reading becomes a binary signal (`fired`). Its **likelihood ratio** comes from its current sensitivity (Se) and specificity (Sp): LR+ = Se/(1-Sp) if it fired, LR- = (1-Se)/Sp if not.
2. Evidence is rejected, with a recorded reason, if the source is not `trusted`, if it is from the future, or if it is older than the source's validity window. Repeated readings from one source keep only the newest.
3. Sources sharing an upstream (same `lineage`) count **once** (method C keeps the strongest member). Method A ignores this; B adds Se/Sp uncertainty.
4. Posterior odds = prior odds × product of kept LRs. The prior comes from a logistic-regression scorer.
5. The action minimises expected cost: `op + p*leak*amount + (1-p)*friction*amount` (see `configs/policy_v1.yaml`).
6. The package records every input, every evidence state (`used`, `fetched_unused`, `fetched_rejected`, `available_not_fetched`, `not_available`), value of information for unfetched sources, and hashes of everything.

## Why the verifier is separate
`trustchain/verifier` re-implements the arithmetic from the package alone and is forbidden (by `tests/unit/test_verifier_independence.py`) from importing the engine. A bug or tampering in the engine therefore cannot silently agree with itself.

## Trust circuit breaker
Probes (synthetic cases with known truth) measure each source's Se and Sp in a sliding window. The breaker trips a source to `quarantined` when P(Se or Sp is below its contract floor) exceeds 0.99 on 3 consecutive probe rounds. After a cooldown (doubling after each failed retest, capped) it moves to `retesting` with a fresh window and is restored only if that probability falls below 0.05.

## Learning
Matured labels update per-source Beta posteriors, weighted by 1/propensity of the label being observed. A candidate must beat the current parameters on the most recent 30% of matured cases (log-loss and realised cost) and may not move any source by more than 0.15 in one step. Accepted updates are stored as hashed snapshots and can be rolled back.
