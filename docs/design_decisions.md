# Design decisions

- **Plain-dict packages, not objects:** the package is hashed and re-verified, so it must be pure JSON.
- **Seeded sampling:** the B/C probability interval is sampled with a seed derived from the case id, so a replay reproduces it. The verifier checks the point estimates and the action, which are deterministic.
- **Quarantined evidence counts as nothing (LR = 1):** better than a guess about which way the source is wrong.
- **Backoff and confirmation rounds in the breaker:** a first version with a 0.95 trip and no confirmation produced a false quarantine on a healthy source. Final settings: 0.99, 3 confirmations, doubling cooldown. On 6 clean seeds there were 0 false quarantines.
- **Positive audit propensity everywhere (floor rate 3%):** without it, inverse-propensity weighting cannot recover the sensitivity of strong sources (measured: naive 0.31 vs true 0.85; with floor and weighting about 0.8).
- **The package hash covers the package only:** audit-sampling metadata is stored beside it in the chain, after a bug where adding it afterwards broke the hash.
