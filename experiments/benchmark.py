"""Paired benchmark. Usage:
    python -m experiments.benchmark --seeds 100-119 --out experiments/results/benchmark.md
Seeds 0-9 are TUNING seeds (used only to pick the B0 threshold); report on seeds you have not tuned on.
Runs are cached in experiments/results/raw/bench_runs.jsonl, so an interrupted run resumes.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from experiments.ablations import run_variant
from experiments.baselines import any_fires, prior_only, vote
from experiments.metrics import run_cost, window
from trustchain.core.config import ROOT, load_policy
from trustchain.sim.scenarios import load_scenario

N_CASES = 1200
SCEN = {  # scenario -> variants run on it
    "baseline_clean": ["full", "no_probes"],
    "silent_wrong": ["full", "no_probes"],
    "threshold_fault": ["full", "no_probes"],
    "shared_upstream": ["full", "no_probes", "independent_A", "naive_learning"],
    "hidden_dependence": ["full", "no_probes", "independent_A", "naive_learning"],
    "misspecified": ["full", "no_probes", "independent_A", "naive_learning"],
    "centrepiece": ["full", "no_probes"],
}
INTERVAL = 300.0
RAW = ROOT / "experiments/results/raw/bench_runs.jsonl"


def parse_seeds(s: str) -> list[int]:
    out = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def threshold_policy_actions(log, tau):
    return [{**r, "action": "HOLD" if r["prior"] >= tau else "ALLOW"} for r in log]


def one_run(args):
    scen, variant, seed, tau = args
    sc = load_scenario(ROOT / "configs/scenarios" / f"{scen}.yaml")
    sc.n_cases, sc.seed = N_CASES, seed
    res = run_variant(sc, variant)
    policy, log, ev = res["system"].policy, res["log"], res["system"].breaker.events
    fw = (min(f.start for f in sc.faults), max(f.end for f in sc.faults)) if sc.faults else None
    whole = run_cost(log, policy)
    inwin = run_cost(window(log, *fw), policy) if fw else None
    targets: dict[str, list[str]] = {}
    for f in sc.faults:
        if f.type == "stale":
            continue
        reg = res["system"].registry
        targets[f"{f.type}:{f.target}"] = [f.target] if f.type == "silent_wrong" else [
            s for s in reg.ids() if reg.lineage(s) == f.target]
    delays = {}
    for f in sc.faults:
        key = f"{f.type}:{f.target}"
        if key not in targets:
            continue
        firsts = [e["t"] for e in ev if e["source_id"] in targets[key] and e["to"] == "quarantined" and e["t"] >= f.start]
        if firsts:
            td = min(firsts)
            delays[key] = {"s": td - f.start, "rounds": (td - f.start) / INTERVAL,
                           "decisions": sum(1 for r in log if f.start <= r["t"] < td)}
        else:
            delays[key] = None
    flat = {s for v in targets.values() for s in v}
    quarantines = [e for e in ev if e["to"] == "quarantined"]
    out = {"scenario": scen, "variant": variant, "seed": seed, "cost": whole["cost_per_case"],
           "recall": whole["fraud_recall"], "false_block": whole["false_block_rate"],
           "cost_fault": inwin["cost_per_case"] if inwin else None, "delays": delays,
           "false_quarantines": sum(1 for e in quarantines if e["source_id"] not in flat),
           "quarantines": len(quarantines), "source_rounds": int(sc.duration_s // INTERVAL + 1) * len(res["system"].registry.ids()),
           "chain_ok": res["system"].chain.verify().ok}
    if variant == "full":
        for name, blog in (("B0_prior_cost_matrix", prior_only(log, policy)), ("vote>=2", vote(log)),
                           ("any_fires", any_fires(log)), ("B0_prior_threshold", threshold_policy_actions(log, tau))):
            b = run_cost(blog, policy)
            bw = run_cost(window(blog, *fw), policy) if fw else None
            out.setdefault("baselines", {})[name] = {"cost": b["cost_per_case"], "cost_fault": bw["cost_per_case"] if bw else None,
                                                     "recall": b["fraud_recall"], "false_block": b["false_block_rate"]}
    return out


def tune_tau(seeds):
    """Pick the B0 prior threshold on TUNING seeds only (baseline_clean + misspecified, `full` logs)."""
    logs = []
    for scen in ("baseline_clean", "misspecified"):
        for seed in seeds:
            sc = load_scenario(ROOT / "configs/scenarios" / f"{scen}.yaml")
            sc.n_cases, sc.seed = N_CASES, seed
            logs += run_variant(sc, "full")["log"]
    policy = load_policy()
    grid = np.quantile([r["prior"] for r in logs], np.linspace(0.80, 0.995, 40))
    costs = [(run_cost(threshold_policy_actions(logs, t), policy)["cost_per_case"], float(t)) for t in grid]
    return min(costs)[1]


def boot_ci(diffs, n=10000, seed=0):
    d = np.asarray([x for x in diffs if x is not None and not math.isnan(x)], dtype=float)
    if len(d) < 2:
        return (float("nan"),) * 3
    rng = np.random.default_rng(seed)
    means = d[rng.integers(0, len(d), (n, len(d)))].mean(axis=1)
    return float(d.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def clopper_pearson_upper(k, n, alpha=0.05):
    from scipy.stats import beta
    return 1.0 if k >= n else float(beta.ppf(1 - alpha, k + 1, n - k))


def fmt_ci(t, nd=3):
    m, lo, hi = t
    return "n/a" if math.isnan(m) else f"{m:+.{nd}f} [{lo:+.{nd}f}, {hi:+.{nd}f}]"


def report(rows, seeds, tau):
    by = {}
    for r in rows:
        by.setdefault((r["scenario"], r["variant"]), {})[r["seed"]] = r

    def paired(scen, a, b, key):
        A, B = by.get((scen, a), {}), by.get((scen, b), {})
        return [(A[s][key] - B[s][key]) if (s in B and A[s][key] is not None and B[s][key] is not None) else None for s in seeds if s in A]

    out = ["# Benchmark (simulated data)", "",
           f"Reporting seeds: {seeds[0]}-{seeds[-1]} ({len(seeds)} seeds), {N_CASES} cases per run, B0 threshold tau={tau:.4f} tuned on seeds 0-9 only.",
           "Cost is realised cost per case against ground truth; lower is better. Differences are paired by seed, with a 95% bootstrap CI over seeds.",
           "**These results come from a simulator that shares the engine's modelling assumptions. They test the mechanism, not real-world accuracy.**", "",
           "## 1. Probes and breaker: full vs no_probes (paired difference, full minus no_probes; negative = full is cheaper)", "",
           "| scenario | seeds | cost/case diff | cost/case in fault window diff | detected | delay, probe rounds (median [IQR]) | delay, decisions (median) | false quarantines (full) |",
           "|---|---|---|---|---|---|---|---|"]
    for scen in SCEN:
        F = by.get((scen, "full"), {})
        if not F:
            continue
        dels = [list(F[s]["delays"].values()) for s in F if F[s]["delays"]]
        flat = [d for lst in dels for d in lst]
        det = [d for d in flat if d]
        if flat:
            rounds = [d["rounds"] for d in det]
            q = np.percentile(rounds, [25, 50, 75]) if rounds else [float("nan")] * 3
            dr = f"{q[1]:.0f} [{q[0]:.0f}, {q[2]:.0f}]" if rounds else "n/a"
            dd = f"{np.median([d['decisions'] for d in det]):.0f}" if det else "n/a"
            dc = f"{len(det)}/{len(flat)}"
        else:
            dr = dd = dc = "no fault"
        out.append(f"| {scen} | {len(F)} | {fmt_ci(boot_ci(paired(scen, 'full', 'no_probes', 'cost')))} | "
                   f"{fmt_ci(boot_ci(paired(scen, 'full', 'no_probes', 'cost_fault'))) if any(r['cost_fault'] is not None for r in F.values()) else 'n/a'} | "
                   f"{dc} | {dr} | {dd} | {sum(F[s]['false_quarantines'] for s in F)} |")
    out += ["", "## 2. Design choices: variant minus full (paired; positive = the variant is more expensive)", "",
            "| scenario | variant | cost/case diff | cost/case in fault window diff |", "|---|---|---|---|"]
    for scen, vs in SCEN.items():
        for v in vs:
            if v in ("full", "no_probes"):
                continue
            cf = paired(scen, v, "full", "cost_fault")
            out.append(f"| {scen} | {v} | {fmt_ci(boot_ci(paired(scen, v, 'full', 'cost')))} | "
                       f"{fmt_ci(boot_ci(cf)) if any(x is not None for x in cf) else 'n/a'} |")
    out += ["", "## 3. Baselines vs full (paired; positive = the baseline is more expensive than full)", "",
            "| scenario | baseline | cost/case (mean) | diff vs full | fraud recall | false-block rate |", "|---|---|---|---|---|---|"]
    for scen in SCEN:
        F = by.get((scen, "full"), {})
        if not F:
            continue
        for b in ("B0_prior_cost_matrix", "B0_prior_threshold", "vote>=2", "any_fires"):
            d = [F[s]["baselines"][b]["cost"] - F[s]["cost"] for s in F]
            out.append(f"| {scen} | {b} | {np.mean([F[s]['baselines'][b]['cost'] for s in F]):.3f} | {fmt_ci(boot_ci(d))} | "
                       f"{np.mean([F[s]['baselines'][b]['recall'] for s in F]):.3f} | {np.mean([F[s]['baselines'][b]['false_block'] for s in F]):.4f} |")
    out += ["", "## 4. Null controls: quarantines where nothing is wrong (full system)", "",
            "A quarantine in a scenario without a planted fault is a false trip. Source-rounds are correlated, so the bound is indicative, not exact.", "",
            "| scenario | runs | source-rounds | false trips | rate per 1,000 source-rounds (95% upper bound) |", "|---|---|---|---|---|"]
    for scen in ("baseline_clean", "hidden_dependence", "misspecified"):
        F = by.get((scen, "full"), {})
        if not F:
            continue
        k = sum(F[s]["quarantines"] for s in F)
        n = sum(F[s]["source_rounds"] for s in F)
        out.append(f"| {scen} | {len(F)} | {n:,} | {k} | {1000 * k / n:.3f} ({1000 * clopper_pearson_upper(k, n):.3f}) |")
    out += ["", f"All chains valid: {all(r['chain_ok'] for r in rows)}."]
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="100-119")
    ap.add_argument("--tuning-seeds", default="0-4")
    ap.add_argument("--out", default=str(ROOT / "experiments/results/benchmark.md"))
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--only", default="", help="comma list of scenarios (default all)")
    a = ap.parse_args(argv)
    seeds, tune = parse_seeds(a.seeds), parse_seeds(a.tuning_seeds)
    assert not set(seeds) & set(tune), "reporting seeds must not overlap tuning seeds"
    scen_list = [s for s in SCEN if not a.only or s in a.only.split(",")]
    RAW.parent.mkdir(parents=True, exist_ok=True)
    done = {}
    if RAW.exists():
        for line in RAW.read_text().splitlines():
            r = json.loads(line)
            done[(r["scenario"], r["variant"], r["seed"])] = r
    tau_file = RAW.parent / "bench_tau.json"
    if tau_file.exists():
        tau = json.loads(tau_file.read_text())["tau"]
    else:
        print("tuning B0 threshold on tuning seeds...", file=sys.stderr)
        tau = tune_tau(tune)
        tau_file.write_text(json.dumps({"tau": tau, "seeds": tune}))
    jobs = [(sc, v, s, tau) for sc in scen_list for v in SCEN[sc] for s in seeds if (sc, v, s) not in done]
    print(f"{len(jobs)} runs to do, {len(done)} cached", file=sys.stderr)
    with Pool(a.procs) as pool, RAW.open("a") as fh:
        for i, r in enumerate(pool.imap_unordered(one_run, jobs), 1):
            done[(r["scenario"], r["variant"], r["seed"])] = r
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            if i % 10 == 0:
                print(f"  {i}/{len(jobs)}", file=sys.stderr, flush=True)
    rows = [r for (sc, v, s), r in done.items() if s in seeds and sc in SCEN and v in SCEN[sc]]
    Path(a.out).write_text(report(rows, seeds, tau))
    print(Path(a.out).read_text())


if __name__ == "__main__":
    main()
