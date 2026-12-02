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

## Fix 7. Review batch: must-fix items
- **Verifier fails closed.** A package with missing, out-of-range (100-20,000) or non-integer sampling fields is
  invalid. The seed is derived from the case id by the verifier, never read from the package. v1-era packages
  therefore now fail the interval check; that is intended.
- **Ablation, omission audit and failure attribution use the guarded action** (the one actually taken), tested
  against fresh engine decisions.
- **Pinned checkpoint key.** `integrity()` verifies checkpoints against `CHECKPOINT_PUBKEY` or, failing that, the
  server's own signing key, never the key embedded in the checkpoint file. With neither, it reports UNPINNED.
  `GET /api/pubkey` returns the key to publish.
- **API lock-down.** `/decide`, `/outcomes`, `/learn`, `/rollback`, `/checkpoint` need `X-Admin-Token`
  (`ADMIN_TOKEN`); with no token configured they accept direct loopback callers only. `/demo/load` is rate limited
  (4/min/IP) and `wait=true` is admin-only; `/attribute` is limited to 20/min/IP. Client-supplied `now`, `ts` and
  `prior` are ignored unless `ALLOW_CLIENT_INPUTS=1`.
- **Not verified by the verifier** (listed in every report as `not_verified`): the confidence block,
  `evidence_quality`, the unfetched/value-of-information block, and the prior and source parameters themselves.
- **.gitignore** ignored `tests/data/` through the pattern `data/`; it is now `/data/`.

## Fix 8. Benchmark, commitments, dashboard (second review batch)
- **Benchmark** (`python -m experiments.benchmark`, results in `experiments/results/benchmark.md`): 20 reporting seeds
  (100-119), 7 scenarios, paired differences with bootstrap CIs, B0 threshold tuned on seeds 0-4 only. Four scenarios
  are less circular than v1: `misspecified` (true Se/Sp differ from the priors, probes optimistic, 30% of allowed
  fraud unreported, a hidden correlation), `hidden_dependence` (undeclared correlation across lineages),
  `threshold_fault` (a mild fault near the trip threshold). Honest reading of the first run:
  quarantine detects faults (20/20 silent faults; median 22 probe rounds, 9 decisions) and never tripped falsely
  in about 1.04 million clean source-rounds, but **no paired cost benefit of probes, dependency handling, or audit
  sampling is demonstrated** (all CIs include zero). Fusion itself beats every simple baseline by a wide margin,
  which is partly circular because the simulator generates signals the way the engine models them.
- **Commitments and anchors** (`audit/anchoring.py`): every package commits to the parameter hash, the trust-state hash,
  the snapshot version, the engine version and a hash of the engine source. `check_anchors` verifies that the package
  equals the one written to the chain at decision time, that the parameters match the snapshot entry on the chain,
  and that the trust state matches the breaker events recorded before the decision. Still missing: independent
  attestation of the code hash, trust-state persistence across restarts, and prior-model replay.
- **Verifier mutation sweep** (`verifier/mutation.py`, dashboard Integrity tab): 20 verified-field mutants must all be caught by
  recomputation. The sweep found two real gaps in my own verifier, now closed: a changed `selected_method` and a
  changed per-evidence `log_lr` both slipped through. Display fields are not recomputed but cannot be altered after issue (anchors).
- **Dashboard**: breaker events grouped into incidents; tiny probabilities shown as "<0.01%"; reliability by risk band with Brier skill versus the prior.
- **Removed**: `learning/conformal.py` and `learning/shadow.py` (unused).
- **Speed**: probe health uses vectorised, pruned windows and `scipy.special.betainc`; a 1,500-case run takes about 5 s.
