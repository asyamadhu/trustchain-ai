# Benchmark (simulated data)

Reporting seeds: 100-119 (20 seeds), 1200 cases per run, B0 threshold tau=0.0736 tuned on seeds 0-9 only.
Cost is realised cost per case against ground truth; lower is better. Differences are paired by seed, with a 95% bootstrap CI over seeds.
**These results come from a simulator that shares the engine's modelling assumptions. They test the mechanism, not real-world accuracy.**

## 1. Probes and breaker: full vs no_probes (paired difference, full minus no_probes; negative = full is cheaper)

| scenario | seeds | cost/case diff | cost/case in fault window diff | detected | delay, probe rounds (median [IQR]) | delay, decisions (median) | false quarantines (full) |
|---|---|---|---|---|---|---|---|
| baseline_clean | 20 | +0.000 [+0.000, +0.000] | n/a | no fault | no fault | no fault | 0 |
| silent_wrong | 20 | +0.077 [-0.040, +0.264] | -0.027 [-0.127, +0.071] | 20/20 | 22 [18, 26] | 9 | 0 |
| threshold_fault | 20 | +0.025 [-0.022, +0.093] | +0.057 [-0.058, +0.226] | 15/20 | 441 [334, 831] | 192 | 0 |
| shared_upstream | 20 | +0.047 [-0.067, +0.226] | +0.146 [-0.228, +0.738] | 20/20 | 18 [16, 22] | 8 | 0 |
| hidden_dependence | 20 | +0.000 [+0.000, +0.000] | n/a | no fault | no fault | no fault | 0 |
| misspecified | 20 | +0.000 [+0.000, +0.000] | n/a | no fault | no fault | no fault | 0 |
| centrepiece | 20 | +0.051 [-0.072, +0.240] | -0.095 [-0.219, +0.030] | 40/40 | 24 [18, 29] | 10 | 0 |

## 2. Design choices: variant minus full (paired; positive = the variant is more expensive)

| scenario | variant | cost/case diff | cost/case in fault window diff |
|---|---|---|---|
| shared_upstream | independent_A | +0.039 [-0.005, +0.097] | +0.001 [-0.019, +0.020] |
| shared_upstream | naive_learning | -0.023 [-0.126, +0.052] | -0.133 [-0.416, +0.016] |
| hidden_dependence | independent_A | +0.008 [-0.044, +0.064] | n/a |
| hidden_dependence | naive_learning | -0.016 [-0.083, +0.036] | n/a |
| misspecified | independent_A | -0.029 [-0.103, +0.051] | n/a |
| misspecified | naive_learning | -0.010 [-0.057, +0.030] | n/a |

## 3. Baselines vs full (paired; positive = the baseline is more expensive than full)

| scenario | baseline | cost/case (mean) | diff vs full | fraud recall | false-block rate |
|---|---|---|---|---|---|
| baseline_clean | B0_prior_cost_matrix | 5.028 | +4.033 [+3.679, +4.416] | 0.633 | 0.0324 |
| baseline_clean | B0_prior_threshold | 6.466 | +5.471 [+4.777, +6.428] | 0.779 | 0.0814 |
| baseline_clean | vote>=2 | 3.789 | +2.795 [+2.608, +3.016] | 0.978 | 0.1469 |
| baseline_clean | any_fires | 7.183 | +6.189 [+5.952, +6.410] | 0.999 | 0.3780 |
| silent_wrong | B0_prior_cost_matrix | 5.028 | +3.838 [+3.547, +4.139] | 0.633 | 0.0324 |
| silent_wrong | B0_prior_threshold | 6.466 | +5.276 [+4.672, +6.041] | 0.779 | 0.0814 |
| silent_wrong | vote>=2 | 4.285 | +3.095 [+2.589, +3.790] | 0.960 | 0.1469 |
| silent_wrong | any_fires | 7.183 | +5.994 [+5.677, +6.271] | 0.999 | 0.3780 |
| threshold_fault | B0_prior_cost_matrix | 5.028 | +3.948 [+3.592, +4.350] | 0.633 | 0.0324 |
| threshold_fault | B0_prior_threshold | 6.466 | +5.386 [+4.677, +6.380] | 0.779 | 0.0814 |
| threshold_fault | vote>=2 | 4.024 | +2.945 [+2.717, +3.197] | 0.978 | 0.1613 |
| threshold_fault | any_fires | 8.115 | +7.035 [+6.774, +7.268] | 0.999 | 0.4344 |
| shared_upstream | B0_prior_cost_matrix | 5.028 | +3.933 [+3.578, +4.348] | 0.633 | 0.0324 |
| shared_upstream | B0_prior_threshold | 6.466 | +5.371 [+4.662, +6.365] | 0.779 | 0.0814 |
| shared_upstream | vote>=2 | 5.624 | +4.529 [+4.185, +4.866] | 0.977 | 0.2607 |
| shared_upstream | any_fires | 8.842 | +7.747 [+7.380, +8.066] | 0.999 | 0.4807 |
| hidden_dependence | B0_prior_cost_matrix | 4.670 | +3.456 [+3.019, +3.871] | 0.610 | 0.0306 |
| hidden_dependence | B0_prior_threshold | 6.089 | +4.874 [+4.205, +5.581] | 0.735 | 0.0763 |
| hidden_dependence | vote>=2 | 4.776 | +3.561 [+3.280, +3.884] | 0.975 | 0.1985 |
| hidden_dependence | any_fires | 6.653 | +5.439 [+5.198, +5.691] | 0.999 | 0.3514 |
| misspecified | B0_prior_cost_matrix | 4.670 | +3.214 [+2.866, +3.541] | 0.610 | 0.0306 |
| misspecified | B0_prior_threshold | 6.089 | +4.633 [+4.027, +5.257] | 0.735 | 0.0763 |
| misspecified | vote>=2 | 5.378 | +3.922 [+3.391, +4.500] | 0.933 | 0.1722 |
| misspecified | any_fires | 6.481 | +5.025 [+4.773, +5.283] | 0.992 | 0.3310 |
| centrepiece | B0_prior_cost_matrix | 5.028 | +3.814 [+3.551, +4.091] | 0.633 | 0.0324 |
| centrepiece | B0_prior_threshold | 6.466 | +5.252 [+4.652, +6.026] | 0.779 | 0.0814 |
| centrepiece | vote>=2 | 5.357 | +4.144 [+3.573, +4.868] | 0.959 | 0.2125 |
| centrepiece | any_fires | 8.173 | +6.960 [+6.597, +7.288] | 0.999 | 0.4385 |

## 4. Null controls: quarantines where nothing is wrong (full system)

A quarantine in a scenario without a planted fault is a false trip. Source-rounds are correlated, so the bound is indicative, not exact.

| scenario | runs | source-rounds | false trips | rate per 1,000 source-rounds (95% upper bound) |
|---|---|---|---|---|
| baseline_clean | 20 | 345,720 | 0 | 0.000 (0.009) |
| hidden_dependence | 20 | 345,720 | 0 | 0.000 (0.009) |
| misspecified | 20 | 345,720 | 0 | 0.000 (0.009) |

All chains valid: True.
