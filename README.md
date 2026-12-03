# TrustChain AI

A self-auditing decision engine (SNH'26, challenge SNH-AI-05). Demo domain: fraud transaction hold/release on **synthetic data**.

Every decision is an evidence-weighted probability and an action (ALLOW / STEP_UP / HOLD / ESCALATE) that ships with a package anyone can re-check independently. The system watches its own sources with known-answer probes, quarantines a source that silently goes bad, learns only through a gate, and can explain which evidence caused a wrong decision.

## Run it (WSL / Linux)

```bash
bash scripts/setup_wsl.sh      # once: venv + dependencies
make test                      # full test suite
make sim                       # run the centrepiece scenario into data/trustchain.db and sign a checkpoint
make verify                    # verify the audit chain and signed checkpoints
make run                       # dashboard + API at http://localhost:8000
# in the dashboard press "Load simulated scenario"
make experiments               # writes experiments/results/results_table.md  (add ARGS=--quick for a fast pass)
```

## Layout

| path | what it is |
|---|---|
| `trustchain/engine` | aggregation (A independent, B reliability-aware, C dependency-aware), cost-based actions, value of information |
| `trustchain/verifier` | independent re-computation, ablation, omission audit. Never imports the engine (enforced by a test) |
| `trustchain/audit` | hash chain, Merkle roots, ed25519-signed checkpoints |
| `trustchain/ledger` | outcome states, audit sampling, propensities, label validation |
| `trustchain/probes` | known-answer probes, per-source health, trust circuit breaker |
| `trustchain/learning` | source-health learning, update gate, decision diff, snapshots, calibration report |
| `trustchain/attribution` | counterfactual failure attribution |
| `trustchain/sim` | simulator with planted faults (the ground truth for evaluation) |
| `trustchain/runtime.py` | wires everything together |
| `docs/` | architecture, hand calculations, metrics, limitations, demo script |

Read `docs/limitations.md` before presenting. Third-party material is listed in `DISCLOSURES.md`.

## Control Room (live demo)

The first tab runs a live, simulated stream of decisions through the real engine. You can:

- **Break a source while it runs** (it misses fraud, cries wolf, goes stale, stops answering, or its upstream vendor shifts) and watch the probes, the breaker and the decisions react. The system is never told what was planted.
- **See each step** of a decision (weigh, fuse, check conflict, decide, record, re-check) with live counters.
- **Tamper with a stored decision** and watch the audit chain flag the exact entry.
- **Break the decision code itself** (a software bug, not a data fault) and watch the release gate hold the affected decisions: every decision is re-computed by the independent verifier before it is released.
- **Run the guided story**, a 10-step, 2-minute narrated walk through all of the above.

All traffic is simulated; "truth" labels are visible only because it is a simulation. The Control Room is rate-limited and capped at 8,000 cases per run. Set `LIVE_REQUIRES_ADMIN=1` to lock it behind `ADMIN_TOKEN`.
