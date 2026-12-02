"""Probe-aware adversary: live traffic is faulted, known-answer probes are answered honestly with prob h.
Usage: python -m experiments.probe_aware --seeds 100-104 --out experiments/results/probe_aware.md
Reports: detection rate, and fraud recall inside the fault window (what the fault actually costs)."""
from __future__ import annotations

import argparse
from multiprocessing import Pool

from experiments.ablations import run_variant
from experiments.benchmark import parse_seeds
from experiments.metrics import run_cost, window
from trustchain.core.config import ROOT
from trustchain.sim.scenarios import load_scenario

LEVELS = {"h=0.0 (probes see the fault)": "silent_wrong", "h=0.5": "probe_aware_05", "h=1.0 (fully aware)": "probe_aware_10"}


def one(args):
    name, seed = args
    sc = load_scenario(ROOT / "configs/scenarios" / f"{name}.yaml")
    sc.n_cases, sc.seed = 1500, seed
    sc.duration_s = 864000.0
    res = run_variant(sc, "full")
    f = sc.faults[0]
    ev = [e for e in res["system"].breaker.events if e["source_id"] == f.target and e["to"] == "quarantined" and e["t"] >= f.start]
    inwin = run_cost(window(res["log"], f.start, f.end), res["system"].policy)
    false_trips = [e for e in res["system"].breaker.events if e["to"] == "quarantined" and e["source_id"] != f.target]
    return {"detected": bool(ev), "delay_s": (min(e["t"] for e in ev) - f.start) if ev else None,
            "recall": inwin["fraud_recall"], "cost": inwin["cost_per_case"], "other_trips": len(false_trips)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="100-104")
    ap.add_argument("--out", default="experiments/results/probe_aware.md")
    a = ap.parse_args(argv)
    seeds = parse_seeds(a.seeds)
    jobs = [(n, s) for n in LEVELS.values() for s in seeds]
    with Pool(4) as p:
        out = p.map(one, jobs)
    lines = [f"# Probe-aware adversary ({len(seeds)} seeds each; simulated)", "",
             "| Probe honesty h | Detected | Median delay (h) | Recall in fault window | Cost/case in window | Trips on other sources |",
             "|---|---|---|---|---|---|"]
    k = 0
    for label in LEVELS:
        rs = out[k:k + len(seeds)]; k += len(seeds)
        det = [r for r in rs if r["detected"]]
        delays = sorted(r["delay_s"] for r in det)
        med = f"{delays[len(delays)//2] / 3600:.1f}" if delays else "never"
        rec = sum(r["recall"] for r in rs) / len(rs)
        cost = sum(r["cost"] for r in rs) / len(rs)
        lines.append(f"| {label} | {len(det)}/{len(rs)} | {med} | {rec:.2f} | {cost:.3f} | {sum(r['other_trips'] for r in rs)} |")
    lines += ["", "Reading: if h=1.0 shows 0 detections, probes alone cannot defend against an adversary that recognises them.",
              "A defence needs probes indistinguishable from live traffic (canary transactions) or label-based detection; neither is built."]
    txt = "\n".join(lines)
    (ROOT / a.out).write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
