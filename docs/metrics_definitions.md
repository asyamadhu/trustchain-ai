# Metrics

- **Cost per case:** realised cost of the chosen action against ground truth, `op + y*leak*amount + (1-y)*friction*amount`, averaged over cases.
- **Fraud recall:** share of fraud cases that were HOLD or ESCALATE.
- **False-block rate:** share of legitimate cases that were HOLD or ESCALATE.
- **Detection delay:** time from a planted fault's start to the first quarantine of an affected source.
- **False quarantine:** a quarantine of a source that had no planted fault.
- **Packages verified:** share of a sample of decision packages for which the independent verifier reports all checks passing.
- **ECE / Brier:** calibration of the stated probability on matured, propensity-weighted cases.
- **Failure (for attribution):** a decision on the wrong side of the outcome, meaning fraud that was ALLOWED or STEP_UP-ed, or a legitimate case that was HELD or ESCALATED.
- **Attribution roles:** *necessary* (removing the source repairs the decision), *individually sufficient* (had it reported the truth, the decision is repaired), *interacting* (only a pair repairs it), *contributing* (moves the probability the right way, not decisive), *unidentified*, *unverifiable* (no label).
