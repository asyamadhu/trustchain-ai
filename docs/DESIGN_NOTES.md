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

## Fix 5. The verifier now recomputes method B and the C interval (review issue 1)
Before, the verifier recomputed A and C's point estimate but took method B's probability from the package, so a
forged B (with the hash recomputed) passed. The package now records `n_samples`, `seed` (from the case id) and the
numpy version for B and C. The verifier re-draws the Beta samples itself and checks mean, 5th and 95th percentile.
- Same numpy version: exact match (1e-9). Different version: the random stream may differ, so it accepts a
  Monte Carlo band (6 sigma of the difference of two means) and nothing wider.
- Packages written before this change have no sampling fields; they are marked "legacy, not re-checked", not failed.
- Remaining limits: the verifier still uses numpy's generator, so "independent" means independent code, not an
  independent random library. It also still proves the package is self-consistent, not that the inputs were true.
  The parameter snapshot, trust state and code version are not yet committed to (milestone M3).

## Fix 6. Duplicate-case hardening (review issue 2)
- The duplicate check now runs inside the database transaction, which holds the database lock, so check and write
  are atomic in-process. A second process that still collides hits the primary key; the `IntegrityError` is
  converted to `DuplicateCase` and the chain append rolls back.
- The API returns 409 only for `DuplicateCase`, 422 for a malformed case id, and lets real bugs surface as 500s
  (before, every exception was reported as 409).
- Case ids are canonicalised: Unicode NFKC, trimmed, case-folded; internal whitespace and control characters are
  refused. `Case-1`, ` CASE-1 ` and full-width spellings are one case. Labels are canonicalised the same way.
- Tests: 12 threads race one id (exactly one decision, valid chain); 8 concurrent API posts give one 200 and seven
  409s; a simulated lost race rolls back cleanly.
