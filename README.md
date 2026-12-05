# TrustChain AI

**A self-auditing decision engine.** Built for SpectoV National Hackathon SNH'26, challenge SNH-AI-05. Demo domain: fraud transaction **hold / release** on **synthetic data**.

[Live demo](https://trustchain-ai-unfw.onrender.com) (Render free plan: the first request after idle can take about a minute to wake up.)

> **Scope, stated up front.** Every transaction, source, fault and label in this repository is simulated. The experiments test *mechanisms* (does the system notice a broken source, can a decision be re-checked, does tampering get caught), not real-world fraud performance. Nothing here is evidence of accuracy on real data. See [Honest limits](#honest-limits).

---

## Contents

1. [The idea](#the-idea)
2. [Quick start](#quick-start)
3. [Architecture](#architecture)
4. [How one decision is made](#how-one-decision-is-made)
5. [Watching the sources: probes and the breaker](#watching-the-sources-probes-and-the-breaker)
6. [Learning from delayed, biased labels](#learning-from-delayed-biased-labels)
7. [The audit trail](#the-audit-trail)
8. [The independent verifier and the release gate](#the-independent-verifier-and-the-release-gate)
9. [Control Room (live demo)](#control-room-live-demo)
10. [API reference](#api-reference)
11. [Configuration and security](#configuration-and-security)
12. [Deploying to Render](#deploying-to-render)
13. [Experiments and results](#experiments-and-results)
14. [Testing](#testing)
15. [Repository layout](#repository-layout)
16. [Honest limits](#honest-limits)
17. [Further reading and disclosures](#further-reading-and-disclosures)

---

## The idea

A fraud decision usually arrives as one number. If that number is wrong because one data source silently went bad, nobody can tell why, and nobody can prove the decision was computed the way it claims.

TrustChain AI makes the **decision package**, not the number, the product. For every case it produces:

- a probability that the transaction is fraud, with an uncertainty interval;
- one of four actions: `ALLOW`, `STEP_UP`, `HOLD`, `ESCALATE`;
- a hashed package listing the evidence **used**, **fetched but not used**, **rejected**, and **not fetched**, and why;
- a place in a tamper-evident, hash-chained audit log, with signed checkpoints.

Around that, four ideas do the work:

| Idea | What it does |
|---|---|
| **Evidence-weighted decisions** | Each source's report is weighed by how reliable that source currently is, and sources that share an upstream are not double counted. |
| **Self-monitoring** | Known-answer probes test every source on a schedule. A circuit breaker quarantines a source that silently degrades. The system is never told what was broken. |
| **Gated learning** | Only labels that pass validation, with a bias correction for the fact that we only see outcomes for cases we acted on, can move source reliability, and only by small, reversible steps. |
| **Independent re-checking** | A separate verifier, which does not import the engine, recomputes the decision from the package. In the live system a decision that fails recomputation is held, not released. |

---

## Quick start

Requirements: Python 3.10 or newer (Render uses 3.12). Tested on WSL Ubuntu.

```bash
git clone https://github.com/asyamadhu/trustchain-ai.git
cd trustchain-ai
bash scripts/setup_wsl.sh      # once: creates .venv and installs dependencies
make test                      # full test suite
make sim                       # run the centrepiece scenario into data/trustchain.db and sign a checkpoint
make verify                    # verify the audit chain and signed checkpoints
make run                       # dashboard + API at http://localhost:8000
make experiments               # writes experiments/results/results_table.md (ARGS=--quick for a fast pass)
```

In the dashboard, press **Load simulated scenario**, or open the **Control Room** tab for the live demo.

Command-line interface (`python -m trustchain.cli ...`):

| Command | Purpose |
|---|---|
| `simulate --scenario <yaml>` | Run a scenario into the persistent database |
| `verify-chain` | Verify the audit chain and signed checkpoints |
| `verify-package <id>` | Independently verify one decision package |
| `serve` | Start the API and dashboard |

Make targets: `setup`, `test`, `run`, `sim`, `experiments`, `verify`, `lint`, `clean`.

---

## Architecture

```mermaid
flowchart LR
    S[Sources<br/>bureau, device, velocity, ...] --> E[Engine<br/>weigh, fuse, decide]
    P[Probes<br/>known-answer tests] --> H[Source health<br/>+ circuit breaker]
    H --> E
    E --> PKG[Decision package<br/>hashed]
    PKG --> G{Release gate<br/>independent verifier}
    G -- passes --> OUT[Action released]
    G -- fails --> HOLD[Forced HOLD]
    PKG --> A[(Audit chain<br/>SQLite, hash-linked)]
    A --> CP[Signed checkpoints<br/>ed25519 + Merkle]
    OUT --> L[Outcome ledger<br/>delayed labels]
    L --> LG[Learning gate<br/>IPW, snapshots]
    LG --> H
```

All components are wired together in `trustchain/runtime.py` (`System`). The FastAPI app in `trustchain/api/` is a thin layer over it, and a WebSocket hub pushes updates to the dashboard.

---

## How one decision is made

1. **Collect.** Reports arrive from sources, each with a timestamp and a declared lineage (which upstream it ultimately depends on).
2. **Filter.** Reports from the future (beyond a clock-skew tolerance), stale reports, and reports from quarantined sources are rejected and *recorded as rejected*, with the reason.
3. **Convert to evidence.** Each report becomes a likelihood ratio using that source's current sensitivity and specificity.
4. **Fuse in odds form.** Starting from a prior odds (base rate 2% in the default config), the evidence multiplies in, which is Bayes' rule in odds form (a sum in log-odds).
5. **Choose the aggregation method.** Three are computed:
   - **A, independent:** treats sources as independent.
   - **B, reliability-aware:** adds an interval from Beta pseudo-counts on each source's reliability, via Monte Carlo.
   - **C, dependency-aware:** collapses sources that share lineage so one upstream is counted once. **C is the method used for the decision.**
6. **Pick the action by cost, not by a threshold on the score.** Each action has an operating cost, a fraud-leak cost and a customer-friction cost (`configs/default.yaml`, `policy`). The engine picks the action with the lowest expected cost.
7. **Value of information.** The package records which unfetched source would most reduce expected cost, so "fetch more" is a decision, not a guess.
8. **Package and hash.** Everything above is serialized as canonical JSON and hashed (SHA-256).

The four actions: `ALLOW` (let through), `STEP_UP` (ask for extra authentication), `HOLD` (stop and queue for review), `ESCALATE` (urgent human review).

An optional conflict guard exists but is **off by default**, because it raised cost in every tested scenario ([claims ledger](docs/claims.md), claim 12).

---

## Watching the sources: probes and the breaker

Sources fail silently: they keep answering, but wrongly. TrustChain AI tests this directly.

- **Probes.** Every 300 s of (simulated) time, each source is sent 4 cases whose answers are known. Probe evidence decays with a 30-minute half-life, so recent behaviour counts most.
- **Source health.** Observed hits and misses update a posterior on each source's sensitivity and specificity.
- **Trip.** The breaker quarantines a source when the probability that it is below its contracted floor exceeds **0.99 for 3 consecutive rounds**, with **at least 12 probes** seen.
- **Restore.** Only when that probability falls below **0.05**, after a cooldown (600 s, backing off up to 4 h).
- **Effect.** A quarantined source's reports are rejected and listed as such in the package. Decisions keep flowing on the remaining sources.

Known limit: a source that recognises probes and answers them honestly while lying on real traffic is not caught by probes ([claims ledger](docs/claims.md), claim 23). A label-based second channel exists but is switched off (claim 24).

---

## Learning from delayed, biased labels

Fraud outcomes arrive late, and only for cases the system let through or reviewed. Learning naively from them is biased (selective labels).

- **Ledger.** Each case moves through outcome states; labels are validated before use.
- **Audit sampling.** A fraction of otherwise-blocked cases is randomly sampled (10% inside the 0.05 to 0.60 risk band, 3% outside) so every case has a known, positive probability of being observed.
- **Inverse-propensity weighting (IPW).** Each label is weighted by 1 / propensity, capped at 50, to correct the bias.
- **Learning gate.** An update is applied only if there are at least 30 labelled cases, and no source reliability moves more than 0.15 in one step. The decision diff shows what would change before it does.
- **Snapshots and rollback.** Every applied update is snapshotted; `POST /api/rollback` restores a prior state.
- **Calibration.** Reliability by band, ECE and Brier skill versus the prior are reported, not fitted.

---

## The audit trail

- **Hash chain.** Each audit entry stores the hash of the previous one. Changing any stored decision breaks every later link, and verification reports the exact entry.
- **Merkle checkpoints.** Every 50 entries (`merkle_batch_size`) a Merkle root is computed.
- **Signed checkpoints.** Each checkpoint is signed with ed25519. Verification uses a **pinned public key** (`CHECKPOINT_PUBKEY`, or the server's own key), not the key embedded in the file, so a forger cannot just swap in their own key. Without pinning the result is reported as `UNPINNED`.
- **Anchoring.** A package is tied to the chain position, the parameter snapshot in force, and the trust state rebuilt from breaker events.

Detecting a *complete, internally consistent rewrite* needs a checkpoint published somewhere the attacker cannot reach. There is no witness service in this project (claim 21 is not built).

---

## The independent verifier and the release gate

`trustchain/verifier` recomputes a package from its own contents without importing the engine (a test enforces that). It performs:

- replay of methods A, B and C, point estimate and interval, plus the action and costs;
- an **ablation** (what changes if a source is removed) and an **omission audit** (what changes if evidence that was fetched but not used had been used);
- a **mutation sweep** (corrupt each verified field and confirm it is caught) and **metamorphic checks** (shuffling report order, duplicates, older contradicting reports, monotonicity);
- 17 replay checks in total on the package.

**Release gate.** In the live path, every decision is re-computed by the verifier before it is released. A failure turns the action into `HOLD`. This is what catches a software bug in the engine itself, as opposed to bad data.

What the verifier does *not* do: it does not recompute the prior from raw features (the prior is taken from the package, claim 20) and it uses numpy's generator for the interval.

---

## Control Room (live demo)

The first dashboard tab runs a live, simulated stream of decisions through the real engine.

- **Break a source while it runs**: it misses fraud, cries wolf, goes stale, stops answering, or its upstream vendor shifts. Watch the probes, breaker and decisions react.
- **See each step** of a decision (weigh, fuse, check conflict, decide, record, re-check) with live counters.
- **Tamper** with a stored decision and watch the chain flag the exact entry.
- **Inject a bug into the engine** and watch the release gate hold the affected decisions.
- **Guided story**: a 10-step, 2-minute narrated walk through all of the above.

All traffic is simulated. The Control Room is rate-limited and capped at 8,000 cases per run.

Scenarios in `configs/scenarios/`: `centrepiece`, `baseline_clean`, `silent_wrong`, `stale_source`, `shared_upstream`, `hidden_dependence`, `interacting_failure`, `threshold_fault`, `feedback_burst`, `misspecified`, `probe_aware_05`, `probe_aware_10`.

---

## API reference

Base path `/api`. Interactive docs at `/docs` when running. 🔒 = requires the admin token in an `X-Admin-Token` header (see [security](#configuration-and-security)).

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/sources` | Source list and current health |
| POST 🔒 | `/decide` | Decide one case |
| GET | `/packages`, `/packages/{id}` | List / fetch decision packages |
| GET | `/release/{id}` | Release-gate result for a package |
| POST | `/verify/{id}` | Independently verify a package |
| POST 🔒 | `/outcomes` | Submit a delayed outcome label |
| GET | `/ledger` | Outcome ledger and calibration view |
| POST | `/attribute/{id}` | Counterfactual failure attribution (rate limited) |
| GET | `/failures` | Wrong decisions and their attributions |
| GET | `/pubkey` | Server public key for pinning |
| GET | `/mutation` | Mutation-sweep results |
| GET | `/integrity` | Verify the audit chain |
| POST 🔒 | `/checkpoint` | Create a signed checkpoint |
| GET | `/preview` | Preview what a learning update would change |
| POST 🔒 | `/learn`, `/rollback` | Apply a gated update / restore a snapshot |
| GET | `/snapshots` | List snapshots |
| POST | `/demo/load` | Load a simulated scenario (rate limited) |
| GET | `/demo/status`, `/demo/timeline` | Scenario status and timeline |
| POST | `/live/start`, `/pause`, `/speed`, `/fault`, `/clear`, `/tamper`, `/restore`, `/bug`, `/fixbug` | Control Room controls |
| GET | `/live/state` | Control Room state (polled every second) |
| WS | `/ws` | Push updates to the dashboard |

---

## Configuration and security

Behaviour is tuned in `configs/default.yaml` (prior, probe schedule, breaker thresholds, audit sampling, cost policy) and `configs/sources.yaml` (source contracts and lineage). Environment variables:

| Variable | Default | Meaning |
|---|---|---|
| `DB_PATH` | `data/trustchain.db` | SQLite database (WAL mode) |
| `CHECKPOINT_DIR` | `checkpoints` | Where signed checkpoints are written |
| `SIGNING_KEY_PATH` | `keys/ed25519.key` | ed25519 signing key |
| `RANDOM_SEED` | `20261201` | Simulation seed |
| `MERKLE_BATCH_SIZE` | `50` | Entries per Merkle checkpoint |
| `ADMIN_TOKEN` | unset | Secret for write endpoints. **When unset, write endpoints accept loopback requests only.** |
| `ALLOW_CLIENT_INPUTS` | unset | Set to `1` to let clients supply their own inputs to `/decide` |
| `LIVE_REQUIRES_ADMIN` | unset | Set to `1` to lock the Control Room behind `ADMIN_TOKEN` |
| `CHECKPOINT_PUBKEY` | server key | Pinned public key (hex) used to verify checkpoints |

Security notes:

- The admin token is compared with `hmac.compare_digest`. Requests carrying `X-Forwarded-For` are **never** treated as loopback, so a proxy cannot spoof local access.
- **Never commit the token or put it in a screenshot, slide or video.** Keep it in a file outside the repository (for example `~/.trustchain_token`, `chmod 600`). `.env` is read if present; keep it out of git.
- The rate limiter is in-process and in-memory: fine for one instance, not for several.
- `keys/`, `checkpoints/`, `data/` and `.env` are git-ignored. The signing key is generated locally; never commit it.

---

## Deploying to Render

`deploy/render.yaml` is a blueprint for a web service on the free plan:

```yaml
buildCommand: pip install -r requirements.txt && pip install -e .
startCommand: uvicorn trustchain.api.app:app --host 0.0.0.0 --port $PORT
```

Set `ADMIN_TOKEN` in the Render dashboard (Environment). Render auto-deploys on every push to `main`.

Free-plan caveats: the service sleeps when idle, and the filesystem is ephemeral. The database, signing key and checkpoints live in `/tmp`, so **they reset on restart and a new signing key is generated**. To keep checkpoint verification meaningful across restarts, pin `CHECKPOINT_PUBKEY` (this has not been tested end to end on the free plan).

---

## Experiments and results

`make experiments` runs the benchmark, ablations, probe-aware adversary and attribution studies across seeds listed in `experiments/seeds.yaml`. Outputs are written to `experiments/results/` (`results_table.md`, `benchmark.md`, `probe_aware.md`, `attribution.md`). Differences between variants are **paired** over seeds with bootstrap 95% confidence intervals (10,000 resamples); zero-event rates are reported with an upper bound (rule of three, 3/n).

The full status of every claim is in [`docs/claims.md`](docs/claims.md). In short:

| Supported by tests / experiments | Mechanism built, benefit **not shown** | **Not supported** |
|---|---|---|
| Tamper-evident chain, pinned signed checkpoints, independent verification, forged-package rejection, release gate, probe clock and breaker state machine, gated and reversible learning, duplicate-case handling, gated write endpoints | Dependency collapsing, selective-label correction (end-to-end cost benefit not shown) | Quarantine lowering cost during a fault (CIs include zero), failure attribution finding the broken source, catching an adversary that recognises probes, label-based health channel |

Not built: anytime-valid breaker bound, label-free source health, prior replay, witnessed checkpoints and Merkle consistency proofs, and any use of real fraud data.

Probe-aware adversary result (5 seeds): a naive silent fault was caught 5/5 times (median about 1.5 h of simulated time). A source that answers probes honestly and lies otherwise is not caught.

---

## Testing

```bash
make test        # 152 tests: unit and integration
make lint        # ruff, line length 120
```

Highlights: `test_tamper_detection`, `test_pinned_checkpoint_key`, `test_mutation_sweep`, `test_replay_known_packages`, `test_breaker_state_machine`, `test_probe_clock`, `test_update_gate`, `test_release_gate`, `test_metamorphic`, `test_duplicate_case_id`, `test_rate_limit`, `test_live_sim`, `test_live_api`, and a test that the verifier never imports the engine.

---

## Repository layout

| Path | What it is |
|---|---|
| `trustchain/engine` | Aggregation (A, B, C), cost-based actions, value of information |
| `trustchain/verifier` | Independent re-computation, ablation, omission audit. Never imports the engine |
| `trustchain/audit` | Hash chain, Merkle roots, ed25519-signed checkpoints |
| `trustchain/ledger` | Outcome states, audit sampling, propensities, label validation |
| `trustchain/probes` | Known-answer probes, per-source health, circuit breaker |
| `trustchain/learning` | Source-health learning, update gate, decision diff, snapshots, calibration |
| `trustchain/attribution` | Counterfactual failure attribution |
| `trustchain/sim` | Simulator with planted faults (ground truth for evaluation) and the live Control Room simulator |
| `trustchain/api` | FastAPI routes, admin-token and rate-limit dependencies, WebSocket hub |
| `trustchain/runtime.py` | Wires everything together |
| `trustchain/cli.py` | Command-line interface |
| `configs/` | `default.yaml`, `sources.yaml`, `scenarios/*.yaml` |
| `experiments/` | Benchmarks, ablations, probe-aware adversary, attribution, and `results/` |
| `tests/` | Unit and integration tests |
| `ui/` | Dashboard (`index.html` and static views) |
| `deploy/render.yaml` | Render blueprint |
| `docs/` | Architecture, design decisions, hand calculations, metrics, claims, limitations, demo script, submission checklist |

---

## Honest limits

- **Synthetic data only.** Results show the mechanisms work in a simulator whose assumptions match the engine's. They say nothing about real fraud rates or real source behaviour.
- **Several benefits are not demonstrated.** Quarantine lowering cost, dependency handling and selective-label correction have working mechanisms, but their end-to-end cost benefit is not shown statistically. Failure attribution did not reliably name the broken source.
- **Probe-recognising adversaries evade detection.**
- **Trust state and rate limits are per process.** They reset on restart.
- **Tamper-evidence has a boundary.** A complete consistent rewrite needs an externally published checkpoint; no witness service exists.
- **Free-plan hosting is ephemeral.** The demo instance resets its database and signing key on restart.

Read [`docs/limitations.md`](docs/limitations.md) before presenting.

---

## Further reading and disclosures

- [`docs/architecture.md`](docs/architecture.md): components and data flow
- [`docs/claims.md`](docs/claims.md): every claim, its status and evidence
- [`docs/hand_calculations.md`](docs/hand_calculations.md): worked numeric examples you can check by hand
- [`docs/metrics_definitions.md`](docs/metrics_definitions.md): how each metric is defined
- [`docs/design_decisions.md`](docs/design_decisions.md): why things are built the way they are
- [`docs/demo_script.md`](docs/demo_script.md): the demo walkthrough
- [`DISCLOSURES.md`](DISCLOSURES.md): third-party material and tooling used

Built by Abhinav Tripathi (B.Tech CS, IIIT Manipur) for SNH'26.
