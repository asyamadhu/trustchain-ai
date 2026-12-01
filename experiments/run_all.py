"""Run the evaluation and write experiments/results/results_table.md.  Usage: python -m experiments.run_all [--quick]"""
from __future__ import annotations

import argparse
import json
import statistics as st
import sys

import yaml

from experiments.ablations import VARIANTS, run_variant
from experiments.baselines import any_fires, prior_only, vote
from experiments.metrics import run_cost, window
from trustchain.core.config import ROOT, load_policy
from trustchain.sim.scenarios import load_scenario
from trustchain.verifier.report import verify_package

SCENARIOS = ["baseline_clean", "silent_wrong", "shared_upstream", "stale_source", "centrepiece"]


def fault_window(sc):
    if not sc.faults:
        return None
    return min(f.start for f in sc.faults), max(f.end for f in sc.faults)


def detection_delays(res, sc) -> dict:
    ev = res["system"].breaker.events
    out = {}
    for f in sc.faults:
        if f.type == "stale":
            continue
        ids = [f.target] if f.type == "silent_wrong" else [s for s in res["system"].registry.ids()
                                                           if res["system"].registry.lineage(s) == f.target]
        firsts = [e["t"] for e in ev if e["source_id"] in ids and e["to"] == "quarantined" and e["t"] >= f.start]
        out[f"{f.type}:{f.target}"] = (min(firsts) - f.start) if firsts else None
    return out


def false_quarantines(res, sc) -> int:
    targets = set()
    for f in sc.faults:
        targets |= {f.target} if f.type != "shared_upstream" else {
            s for s in res["system"].registry.ids() if res["system"].registry.lineage(s) == f.target}
    return sum(1 for e in res["system"].breaker.events if e["to"] == "quarantined" and e["source_id"] not in targets)


def verify_sample(system, n=100) -> float:
    pk = list(system.packages.values())
    step = max(len(pk) // n, 1)
    sample = [json.loads(json.dumps(p)) for p in pk[::step][:n]]
    return sum(1 for p in sample if verify_package(p)["ok"]) / max(len(sample), 1)


def fmt(x, nd=3):
    return "n/a" if x is None or (isinstance(x, float) and x != x) else f"{x:.{nd}f}"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args(argv)
    seeds = yaml.safe_load(open(ROOT / "experiments/seeds.yaml"))["seeds"]
    n_cases = 1500 if a.quick else 2500
    if a.quick:
        seeds = seeds[:1]
    policy = load_policy()
    rows = []
    raw = []
    for name in SCENARIOS:
        for variant in VARIANTS:
            if a.quick and variant not in ("full", "no_probes"):
                continue
            per_seed = []
            for seed in seeds:
                sc = load_scenario(ROOT / "configs/scenarios" / f"{name}.yaml")
                sc.n_cases, sc.seed = n_cases, seed
                res = run_variant(sc, variant)
                fw = fault_window(sc)
                log = res["log"]
                whole = run_cost(log, policy)
                inwin = run_cost(window(log, *fw), policy) if fw else None
                m = {"cost": whole["cost_per_case"], "recall": whole["fraud_recall"], "fb": whole["false_block_rate"],
                     "cost_fault": inwin["cost_per_case"] if inwin else None,
                     "delay": detection_delays(res, sc), "false_q": false_quarantines(res, sc),
                     "verified": verify_sample(res["system"]), "chain": res["system"].chain.verify().ok}
                if variant == "full":
                    for bname, blog in (("prior_only", prior_only(log, policy)), ("vote>=2", vote(log)),
                                        ("any_fires", any_fires(log))):
                        b = run_cost(blog, policy)
                        bw = run_cost(window(blog, *fw), policy) if fw else None
                        raw.append({"scenario": name, "variant": bname, "seed": seed, "cost": b["cost_per_case"],
                                    "recall": b["fraud_recall"], "fb": b["false_block_rate"],
                                    "cost_fault": bw["cost_per_case"] if bw else None})
                per_seed.append(m)
                raw.append({"scenario": name, "variant": variant, "seed": seed, **{k: v for k, v in m.items()}})
                print(f"  {name:18s} {variant:14s} seed {seed}: cost/case {m['cost']:.3f}", file=sys.stderr)
            rows.append((name, variant, per_seed))
    out = ["# Results (simulated data)", "",
           f"{n_cases} cases per run, seeds {seeds}. Cost is realised cost per case against ground truth (lower is better).",
           "These are synthetic-world results and show the mechanism, not real-world performance.", "",
           "## System variants", "",
           "| scenario | variant | cost/case | cost/case in fault window | fraud recall | false-block rate | detection delay (h) | false quarantines | packages verified | chain |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for name, variant, ps in rows:
        def mean(k):
            v = [p[k] for p in ps if p[k] is not None]
            return st.mean(v) if v else None
        delays = [d for p in ps for d in p["delay"].values() if d is not None]
        out.append(f"| {name} | {variant} | {fmt(mean('cost'))} | {fmt(mean('cost_fault'))} | {fmt(mean('recall'))} | "
                   f"{fmt(mean('fb'))} | {fmt(st.mean(delays)/3600 if delays else None, 1)} | "
                   f"{sum(p['false_q'] for p in ps)} | {fmt(mean('verified'), 2)} | {'ok' if all(p['chain'] for p in ps) else 'BROKEN'} |")
    out += ["", "## Simple baselines (same world as `full`)", "",
            "| scenario | baseline | cost/case | cost/case in fault window | fraud recall | false-block rate |", "|---|---|---|---|---|---|"]
    for name in SCENARIOS:
        for b in ("prior_only", "vote>=2", "any_fires"):
            rs = [r for r in raw if r["scenario"] == name and r["variant"] == b]
            if not rs:
                continue
            def mean2(k):
                v = [r[k] for r in rs if r[k] is not None]
                return st.mean(v) if v else None
            out.append(f"| {name} | {b} | {fmt(mean2('cost'))} | {fmt(mean2('cost_fault'))} | {fmt(mean2('recall'))} | {fmt(mean2('fb'))} |")
    res_dir = ROOT / "experiments/results"
    (res_dir / "raw").mkdir(parents=True, exist_ok=True)
    (res_dir / "results_table.md").write_text("\n".join(out) + "\n")
    (res_dir / "raw" / "runs.json").write_text(json.dumps(raw, indent=1, default=str))
    print("\n".join(out))


if __name__ == "__main__":
    main()
