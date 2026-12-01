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
| `trustchain/learning` | source-health learning, update gate, decision diff, shadow arm, snapshots, conformal |
| `trustchain/attribution` | counterfactual failure attribution |
| `trustchain/sim` | simulator with planted faults (the ground truth for evaluation) |
| `trustchain/runtime.py` | wires everything together |
| `docs/` | architecture, hand calculations, metrics, limitations, demo script |

Read `docs/limitations.md` before presenting. Third-party material is listed in `DISCLOSURES.md`.
