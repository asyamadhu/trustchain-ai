# Results (simulated data)

1500 cases per run, seeds [101]. Cost is realised cost per case against ground truth (lower is better).
These are synthetic-world results and show the mechanism, not real-world performance.

## System variants

| scenario | variant | cost/case | cost/case in fault window | fraud recall | false-block rate | detection delay (h) | false quarantines | packages verified | chain |
|---|---|---|---|---|---|---|---|---|---|
| baseline_clean | full | 0.764 | n/a | 0.957 | 0.007 | n/a | 0 | 1.00 | ok |
| baseline_clean | no_probes | 0.764 | n/a | 0.957 | 0.007 | n/a | 0 | 1.00 | ok |
| silent_wrong | full | 0.794 | 0.646 | 0.957 | 0.007 | 1.4 | 0 | 1.00 | ok |
| silent_wrong | no_probes | 0.759 | 0.654 | 0.957 | 0.007 | n/a | 0 | 1.00 | ok |
| shared_upstream | full | 0.737 | 0.616 | 0.957 | 0.006 | 1.2 | 0 | 1.00 | ok |
| shared_upstream | no_probes | 0.824 | 0.913 | 0.957 | 0.010 | n/a | 0 | 1.00 | ok |
| stale_source | full | 0.746 | 0.642 | 0.963 | 0.006 | n/a | 0 | 1.00 | ok |
| stale_source | no_probes | 0.746 | 0.642 | 0.963 | 0.006 | n/a | 0 | 1.00 | ok |
| centrepiece | full | 0.830 | 0.761 | 0.957 | 0.009 | 1.5 | 0 | 1.00 | ok |
| centrepiece | no_probes | 0.819 | 0.800 | 0.957 | 0.010 | n/a | 0 | 1.00 | ok |

## Simple baselines (same world as `full`)

| scenario | baseline | cost/case | cost/case in fault window | fraud recall | false-block rate |
|---|---|---|---|---|---|
| baseline_clean | prior_only | 3.807 | n/a | 0.702 | 0.025 |
| baseline_clean | vote>=2 | 3.798 | n/a | 0.979 | 0.151 |
| baseline_clean | any_fires | 7.343 | n/a | 1.000 | 0.389 |
| silent_wrong | prior_only | 3.807 | 3.571 | 0.702 | 0.025 |
| silent_wrong | vote>=2 | 3.798 | 3.927 | 0.979 | 0.151 |
| silent_wrong | any_fires | 7.343 | 7.023 | 1.000 | 0.389 |
| shared_upstream | prior_only | 3.807 | 4.197 | 0.702 | 0.025 |
| shared_upstream | vote>=2 | 5.429 | 9.901 | 0.979 | 0.259 |
| shared_upstream | any_fires | 8.966 | 12.906 | 1.000 | 0.494 |
| stale_source | prior_only | 3.836 | 5.258 | 0.648 | 0.026 |
| stale_source | vote>=2 | 4.448 | 8.279 | 0.963 | 0.150 |
| stale_source | any_fires | 7.482 | 7.787 | 1.000 | 0.395 |
| centrepiece | prior_only | 3.807 | 3.571 | 0.702 | 0.025 |
| centrepiece | vote>=2 | 4.539 | 5.890 | 0.979 | 0.209 |
| centrepiece | any_fires | 8.109 | 9.052 | 1.000 | 0.443 |
