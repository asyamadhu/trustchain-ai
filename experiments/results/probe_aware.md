# Probe-aware adversary (5 seeds each; simulated)

| Probe honesty h | Detected | Median delay (h) | Recall in fault window | Cost/case in window | Trips on other sources |
|---|---|---|---|---|---|
| h=0.0 (probes see the fault) | 5/5 | 1.5 | 0.94 | 1.455 | 0 |
| h=0.5 | 0/5 | never | 0.93 | 1.476 | 0 |
| h=1.0 (fully aware) | 0/5 | never | 0.93 | 1.499 | 0 |

Reading: if h=1.0 shows 0 detections, probes alone cannot defend against an adversary that recognises them.
A defence needs probes indistinguishable from live traffic (canary transactions) or label-based detection; neither is built.
