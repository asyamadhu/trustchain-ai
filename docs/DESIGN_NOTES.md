# Design notes: changes after v1

All numbers here come from the simulator, whose assumptions match the engine's. They show that the code
behaves as designed, not that it works on real fraud data. Samples are small (tuning seeds 0-3, 1,000 cases).

## Fix 1. Write performance
SQLite now runs in WAL mode with `synchronous=NORMAL`, every decision/label/probe-round is one transaction
(`Database.transaction()`), and probe rows are inserted with one `executemany`. A 1,500-case scenario that
stalled on per-row commits now runs in a few seconds.

## Fix 2. Probes on their own clock, old probes fade
- `ProbeScheduler.ticks_until(now)` returns every probe round due by `now`, each at its own timestamp
  (k * interval_s). Rounds no longer wait for a decision to arrive. After a long idle gap only the latest
  200 rounds run.
- `ProbeHealth` weights each probe by `0.5 ** (age / half_life_s)` (`probe.half_life_s`, default 1800 s). The
  breaker passes the round time, so the evidence is the recent past, not the last 40 probes whenever they were.
- Observed once (silent_wrong, seed 7, 1,500 cases): first quarantine 8,659 s after fault onset before, 5,400 s
  after; no false quarantine on baseline_clean. Cost per case did not change (3.4846 vs 3.4855). One run is an
  anecdote; the real measurement belongs in the M1 benchmark.
- Limit: only 2 fraud-probes per source per round, so Se evidence accumulates slowly. That caps detection speed.

## Fix 3. Conflict can change the decision (opt-in)
`policy.conflict_guard = {threshold, min_weight, min_action}`: if the kept evidence has conflict mass >= threshold
and total |log LR| >= min_weight, the action is raised to at least `min_action`. The package records
`guard` (triggered, cost-optimal action, final action). The verifier recomputes the mass and the rule from the
package's own policy block and fails a package whose action disagrees.

Measured on the simulator (cost per case, mean of 4 tuning seeds; lower is better):

| scenario | guard off | threshold 0.95 | 0.9 | 0.5 |
|---|---|---|---|---|
| baseline_clean | 0.852 | 0.884 | 0.941 | 1.472 |
| shared_upstream | 0.848 | 0.881 | 0.967 | 1.458 |
| interacting_failure | 1.325 | 1.343 | 1.415 | 1.867 |

The guard raised cost in every scenario at every setting tried and did not change fraud recall. In this world the
sources are calibrated, so the posterior is already right and the guard only adds step-up friction. **It is therefore
OFF by default (`conflict_guard: null`).** The mechanism is kept because its case is model misspecification
(undeclared dependence, direction A), which the simulator barely exercises. Whether it pays off there is a question
for the M2 benchmark, not something to assume.

## Fix 4. One case, one decision (audit finding F2)
`decide_case` raises `DuplicateCase` for a repeated case_id and the ledger uses a plain INSERT, so a replayed id can
no longer overwrite a stored label (the API returns 409).

