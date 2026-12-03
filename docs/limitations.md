# Limitations (say these before a judge finds them)

- **Everything is synthetic.** Results show the mechanism works in a simulated world with known ground truth. They are not evidence of real-world fraud performance.
- **Binary evidence.** Each source is reduced to fired / not fired. Real scores carry more information.
- **Conditional independence between lineages is assumed.** Sources in the same lineage are collapsed; dependence between different lineages is not modelled.
- **Method C keeps the strongest member of a lineage.** This is conservative, not optimal.
- **Selective labels are reduced, not solved.** Blocked cases reveal labels only through random audits. Inverse-propensity weights are capped at 50, which trades a little bias for stability. With few audited fraud cases the estimates are noisy (the test uses 4 seeds).
- **Probe truth is only as good as the probes.** If real probes don't look like real traffic, a source could pass probes and still fail in production.
- **The update gate is conservative.** It refuses single steps larger than 0.15; abrupt change is the breaker's job. It also scores on recent matured cases that the current parameters may already have seen, which favours the status quo.
- **Hash chain and checkpoints show tampering, not truth.** They are only as strong as where checkpoints are published; keep them somewhere the operator cannot rewrite.
- **Attribution searches singles and pairs among the top three sources.** A failure caused by a triple is reported as unidentified.
- **Not production software:** no authentication, one process, SQLite.
- **Failure attribution does not locate broken sources.** It explains which evidence a decision hinged on and favours the strongest sources. Scored against planted faults it was no better than chance at naming the broken one (`experiments/results/attribution.md`).
- **The release gate fails closed.** If the engine or verifier is wrong, affected cases are held for a person (availability is traded for safety). It checks only what the verifier recomputes; the prior, confidence, value of information and source parameters are not re-derived.
- **Sanity checks (metamorphic) are not a proof of correctness.** They test that input changes that should not matter do not matter, and that evidence toward fraud never lowers P(fraud).
