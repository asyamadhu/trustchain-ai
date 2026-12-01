# Hand calculations (the golden tests)

These are in `tests/data/golden/hand_calculated_cases.json` and are checked by `tests/unit/test_aggregation_known_answers.py`.

1. **One fired source, Se 0.7, Sp 0.9, prior 0.02.** Prior odds = 0.02/0.98 = 1/49. LR+ = 0.7/0.1 = 7. Posterior odds = 1/7, so p = (1/7)/(8/7) = **0.125**.
2. **Three independent sources, LRs 150, 0.5, 0.8.** Posterior odds = (1/49) × 60 = 1.2245; p = 1.2245/2.2245 = **0.5505**. Conflict mass = 2 × (ln 2 + ln 1.25) / (ln 150 + ln 2 + ln 1.25) = **0.309**. (My first hand value for conflict was 0; the test caught the error.)
3. **Two sources with one shared upstream, each LR 7.** Counting both: odds (1/49)×49 = 1, p = **0.5**. Counting the shared upstream once: **0.125**.
4. **Equal and opposite evidence.** LR+ = 4 and LR- = 0.25 cancel, so p stays at the prior, **0.02**; conflict mass is 1.
5. **Uninformative source (Se = 1 − Sp).** LR is 1 on either answer, so nothing changes.
