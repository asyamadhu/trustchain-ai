# Edits to make in the written draft so it matches the code

1. Trip rule: a source is quarantined when P(Se or Sp below its contract floor) > **0.99** on **3 consecutive probe rounds** (at least 12 effective probes), not 0.95. Restore needs < 0.05 after a fresh retest; cooldown doubles up to 4 hours.
2. Probe evidence is **age-weighted** (half-life 30 minutes), and probes run on a fixed clock independent of decisions.
3. Conflict mass is **normalised**: 2 * min(pos, neg) / (pos + neg) over the kept evidence's log likelihood ratios. It is reported on every package. It changes the decision only if the optional conflict guard is enabled (off by default).
4. Merkle roots are computed **per signed checkpoint** over the whole chain. There are no per-batch roots and no consistency proofs.
5. The demo is a **replay of a simulated scenario**, not live fault injection.
6. Calibration is **reported** (ECE, Brier, reliability by band, Brier skill vs prior), not fitted. There is no conformal layer and no shadow arm (removed).
7. The verifier proves a package is **consistent and anchored**, not that its inputs were true. It does not recompute the confidence block, evidence quality, value-of-information numbers, the prior, or source parameters.
8. Probe-aware adversaries (sources that recognise probes) are **not defended against**.
9. Undeclared dependence between sources is **not detected**; only declared lineage is collapsed.
10. All numbers come from a **simulator**; say "simulated" next to every figure.
