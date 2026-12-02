"""Run a scenario end to end against the full system."""
from __future__ import annotations

import heapq
from typing import Optional

import numpy as np

from trustchain.core.schemas import Case, Evidence
from trustchain.runtime import System
from trustchain.sim.generator import draw_case, fit_scorer
from trustchain.sim.outcome_clock import label_arrival, pick_stream
from trustchain.sim.probe_truth import make_probe_fn
from trustchain.sim.scenarios import Scenario
from trustchain.sim.sources import SimWorld


def run_scenario(sc: Scenario, system: Optional[System] = None, learn_every_s: float = 86400.0,
                 use_probes: bool = True, use_learning: bool = True, quiet: bool = True) -> dict:
    sys_ = system or System()
    sys_.cfg["labels"].update(sc.label_overrides)
    sys_.ledger.cfg = sys_.cfg
    rng = np.random.default_rng(sc.seed)
    world = SimWorld(sys_.registry, sc.faults, rho=sc.rho,
                     true_params={k: (v["se"], v["sp"]) for k, v in sc.true_params.items()},
                     hidden_corr=sc.hidden_corr, probe_shift=sc.probe_shift)
    under_rng = np.random.default_rng(sc.seed + 3)
    scorer = fit_scorer(sc.seed, sc.base_rate)
    probe_fn = make_probe_fn(world, np.random.default_rng(sc.seed + 1))
    probe_rng = np.random.default_rng(sc.seed + 2)

    times = np.sort(rng.uniform(0, sc.duration_s, sc.n_cases))
    arrivals: list[tuple[float, str, int]] = []
    truths: dict[str, int] = {}
    log: list[dict] = []
    next_learn = learn_every_s
    attack_done = False

    def deliver(upto: float):
        while arrivals and arrivals[0][0] <= upto:
            t, cid, y = heapq.heappop(arrivals)
            sys_.submit_label(cid, y, "reviewer_pool", t)

    for i, t in enumerate(times):
        t = float(t)
        deliver(t)
        fa = sc.feedback_attack
        if fa and not attack_done and t >= fa["start"]:
            attack_done = True
            pending = [r for r in sys_.ledger.all() if r["state"] == "pending"][: int(fa["count"])]
            for r in pending:
                sys_.submit_label(r["case_id"], int(fa["label"]), fa["reviewer"], t)
        if use_probes:
            sys_.run_probes(probe_fn, t, probe_rng)
        if use_learning and t >= next_learn:
            sys_.refresh_calibration()
            sys_.learn_and_gate(t)
            next_learn += learn_every_s
        c = draw_case(rng, sc.base_rate)
        cid = f"{sc.name}-{i:06d}"
        prior = scorer.predict(c["features"])
        sig = world.signals(c["truth"], t, rng)
        evs = [Evidence(source_id=s, fired=v["fired"], observed_at=v["observed_at"]) for s, v in sig.items()]
        sys_.unavailable = {s for s in sys_.registry.ids() if not world.is_available(s, t)}
        stream = pick_stream(rng)
        pkg = sys_.decide_case(Case(case_id=cid, amount=c["amount"], prior=prior, created_at=t), evs, t, stream)
        truths[cid] = c["truth"]
        reported = c["truth"]
        if sc.underreport and reported == 1 and pkg["action"] in ("ALLOW", "STEP_UP") and under_rng.random() < sc.underreport:
            reported = 0                            # the fraud was never noticed: the label says legit
        heapq.heappush(arrivals, (label_arrival(c["truth"], stream, t, sys_.cfg["labels"], rng), cid, reported))
        log.append({"case_id": cid, "t": t, "truth": c["truth"], "action": pkg["action"], "p": pkg["p"],
                    "amount": c["amount"], "prior": prior,
                    "fired": {k: v["fired"] for k, v in sig.items()}})
    if use_probes:
        sys_.run_probes(probe_fn, sc.duration_s, probe_rng)
    deliver(sc.duration_s + sys_.ledger.horizon("slow") + 1)
    return {"system": sys_, "world": world, "log": log, "truths": truths, "scenario": sc}
