# Failure attribution scored against planted faults (8 seeds per scenario; simulated)

Hit = the attribution's top-ranked source is one we actually broke. Identified = it named any source.

| Scenario | Failures happening | n | Identified | Top-1 = planted source | Naive baseline (biggest wrong-way LR) | Random baseline |
|---|---|---|---|---|---|---|
| silent_wrong (probes on) | in fault, source still trusted (planted source used in 0 of 0) | 0 | n/a | n/a | n/a | n/a |
| silent_wrong (probes on) | in fault, source quarantined (planted source used in 0 of 55) | 55 | 100% | 0% | 0% | 0% |
| silent_wrong (probes on) | no fault active (planted source used in 53 of 57) | 57 | 100% | 4% | 5% | 19% |
| silent_wrong (probes off) | in fault, source still trusted (planted source used in 47 of 47) | 47 | 100% | 2% | 6% | 20% |
| silent_wrong (probes off) | in fault, source quarantined (planted source used in 0 of 0) | 0 | n/a | n/a | n/a | n/a |
| silent_wrong (probes off) | no fault active (planted source used in 56 of 56) | 56 | 100% | 4% | 5% | 20% |
| threshold_fault (probes on) | in fault, source still trusted (planted source used in 38 of 38) | 38 | 100% | 8% | 8% | 20% |
| threshold_fault (probes on) | in fault, source quarantined (planted source used in 3 of 24) | 24 | 100% | 4% | 4% | 3% |
| threshold_fault (probes on) | no fault active (planted source used in 53 of 57) | 57 | 100% | 4% | 7% | 19% |
| threshold_fault (probes off) | in fault, source still trusted (planted source used in 65 of 65) | 65 | 100% | 6% | 6% | 20% |
| threshold_fault (probes off) | in fault, source quarantined (planted source used in 0 of 0) | 0 | n/a | n/a | n/a | n/a |
| threshold_fault (probes off) | no fault active (planted source used in 55 of 55) | 55 | 100% | 4% | 7% | 20% |
| probe_aware_10 (probes on) | in fault, source still trusted (planted source used in 44 of 44) | 44 | 100% | 2% | 7% | 20% |
| probe_aware_10 (probes on) | in fault, source quarantined (planted source used in 0 of 0) | 0 | n/a | n/a | n/a | n/a |
| probe_aware_10 (probes on) | no fault active (planted source used in 56 of 56) | 56 | 100% | 4% | 9% | 20% |
| centrepiece (probes on) | in fault, source still trusted (planted source used in 0 of 0) | 0 | n/a | n/a | n/a | n/a |
| centrepiece (probes on) | in fault, source quarantined (planted source used in 30 of 60) | 60 | 100% | 0% | 0% | 12% |
| centrepiece (probes on) | no fault active (planted source used in 58 of 58) | 58 | 100% | 3% | 7% | 39% |

How to read it: in the first row of each scenario a high top-1 rate beats the baselines if attribution works. In the 'quarantined' and 'no fault' rows the planted source is not the cause, so a high rate there is a false accusation.
