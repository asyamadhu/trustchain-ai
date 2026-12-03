"""Score failure attribution against PLANTED faults (claim 13).

For every wrong decision (missed fraud or an over-block) we ask the attribution which source it blames and compare
with the source we actually broke. Failures are split by when they happened:
  pre_quarantine   fault active, source not yet quarantined (its evidence was used: attribution CAN find it)
  post_quarantine  fault active, source quarantined (its evidence was dropped: blaming it would be wrong)
  outside          no fault active (blaming the planted source here is a false accusation)
Baselines: random among the sources whose evidence was used; and 'largest |log LR| pointing the wrong way'.
Usage: python -m experiments.attribution_score --seeds 100-107 --out experiments/results/attribution.md
"""
from __future__ import annotations

import argparse
from multiprocessing import Pool

import numpy as np

from experiments.ablations import run_variant
from experiments.benchmark import parse_seeds
from trustchain.attribution.interventions import is_failure, live_items
from trustchain.attribution.search import attribute
from trustchain.core.config import ROOT
from trustchain.sim.scenarios import load_scenario

# (scenario, variant). Probes-off and probe-aware runs leave the fault undetected for days, which is where
# attribution has real work to do; the others show what happens when the breaker contains the fault quickly.
CASES = [("silent_wrong", "full"), ("silent_wrong", "no_probes"), ("threshold_fault", "full"), ("threshold_fault", "no_probes"),
         ("probe_aware_10", "full"), ("centrepiece", "full")]


def planted_sources(sc, system) -> set[str]:
    out = set()
    for f in sc.faults:
        if f.type == "shared_upstream":
            out |= {s for s, sp in system.registry.specs.items() if sp.lineage == f.target}
        else:
            out.add(f.target)
    return out


def one(args):
    (name, variant), seed = args
    sc = load_scenario(ROOT / "configs/scenarios" / f"{name}.yaml")
    sc.n_cases, sc.seed = 1500, seed
    sc.duration_s = 864000.0
    res = run_variant(sc, variant)
    sys_ = res["system"]
    planted = planted_sources(sc, sys_)
    win = [(f.start, f.end) for f in sc.faults]
    start, end = min(w[0] for w in win), max(w[1] for w in win)
    q_times = [e["t"] for e in sys_.breaker.events if e["to"] == "quarantined" and e["source_id"] in planted and e["t"] >= start]
    q = min(q_times) if q_times else end
    rng = np.random.default_rng(seed)
    rows = []
    for r in res["log"]:
        if not is_failure(r["action"], r["truth"]):
            continue
        pkg = sys_.packages.get("pkg_" + r["case_id"])
        if pkg is None:
            continue
        live = [i.source_id for i in live_items(pkg) if pkg_state(pkg, i.source_id) == "used"]
        zone = "outside" if not (start <= r["t"] < end) else ("pre_quarantine" if r["t"] < q else "post_quarantine")
        res_a = attribute(pkg, r["truth"], sys_.policy)
        ranked = [s for s, v in res_a["sources"].items() if v["label"] != "unidentified"]
        top = ranked[0] if ranked else None
        wrong_way = [(abs(e["log_lr"]), e["source_id"]) for e in pkg["evidence"]
                     if e["state"] == "used" and e["log_lr"] and ((e["log_lr"] > 0) != (r["truth"] == 1))]
        naive = max(wrong_way)[1] if wrong_way else None
        rows.append({"zone": zone, "involved": bool(planted & set(live)), "n_live": len(live),
                     "top_hit": top in planted, "any_hit": bool(planted & set(ranked)), "identified": top is not None,
                     "naive_hit": naive in planted, "rand_hit": float(len(planted & set(live)) / max(len(live), 1))})
    return (name, variant), rows


def pkg_state(pkg, sid):
    return next((e["state"] for e in pkg["evidence"] if e["source_id"] == sid), None)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="100-107")
    ap.add_argument("--out", default="experiments/results/attribution.md")
    a = ap.parse_args(argv)
    seeds = parse_seeds(a.seeds)
    with Pool(4) as p:
        out = p.map(one, [(c, s) for c in CASES for s in seeds])
    lines = [f"# Failure attribution scored against planted faults ({len(seeds)} seeds per scenario; simulated)", "",
             "Hit = the attribution's top-ranked source is one we actually broke. Identified = it named any source.", "",
             "| Scenario | Failures happening | n | Identified | Top-1 = planted source | Naive baseline (biggest wrong-way LR) | Random baseline |",
             "|---|---|---|---|---|---|---|"]
    for name in CASES:
        rows = [r for n, rs in out if n == name for r in rs]
        tag = f"{name[0]} ({'probes on' if name[1] == 'full' else 'probes off'})"
        for zone, label in (("pre_quarantine", "in fault, source still trusted"), ("post_quarantine", "in fault, source quarantined"), ("outside", "no fault active")):
            z = [r for r in rows if r["zone"] == zone]
            inv = [r for r in z if r["involved"]]
            def rate(k, rr):
                return f"{100 * np.mean([r[k] for r in rr]):.0f}%" if rr else "n/a"
            lines.append(f"| {tag} | {label} (planted source used in {len(inv)} of {len(z)}) | {len(z)} | {rate('identified', z)} | "
                         f"{rate('top_hit', z)} | {rate('naive_hit', z)} | {rate('rand_hit', z)} |")
    lines += ["", "How to read it: in the first row of each scenario a high top-1 rate beats the baselines if attribution works. "
              "In the 'quarantined' and 'no fault' rows the planted source is not the cause, so a high rate there is a false accusation."]
    txt = "\n".join(lines)
    (ROOT / a.out).write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
