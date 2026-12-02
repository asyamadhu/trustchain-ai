"""Command line: python -m trustchain.cli <command>"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from trustchain.core.config import Settings
from trustchain.runtime import System


def cmd_simulate(a) -> int:
    from experiments.metrics import run_cost
    from trustchain.sim.runner import run_scenario
    from trustchain.sim.scenarios import load_scenario

    st = Settings.from_env()
    db = Path(st.db_path)
    if db.exists() and not a.append:
        db.unlink()
    system = System(settings=st, db_path=str(db), key_path=st.signing_key_path, checkpoint_dir=st.checkpoint_dir)
    sc = load_scenario(a.scenario)
    if a.n:
        sc.n_cases = a.n
    res = run_scenario(sc, system=system)
    cp = system.checkpoint()
    cost = run_cost(res["log"], system.policy)
    print(f"scenario        : {sc.name} ({sc.n_cases} cases)")
    print(f"cost per case   : {cost['cost_per_case']:.3f}   fraud recall: {cost['fraud_recall']:.3f}   "
          f"false-block rate: {cost['false_block_rate']:.3f}")
    print(f"label states    : {system.ledger.counts()}")
    print(f"breaker events  : {len(system.breaker.events)}")
    for e in system.breaker.events[:8]:
        print(f"   day {e['t'] / 86400:5.2f}  {e['source_id']:17s} {e['from']} -> {e['to']}")
    print(f"audit chain     : {system.chain.verify().entries} entries, valid={system.chain.verify().ok}")
    print(f"checkpoint      : seq {cp['seq']} signed, public key {cp['public_key'][:16]}...")
    print(f"database        : {db}")
    return 0


def cmd_verify_chain(a) -> int:
    st = Settings.from_env()
    if not Path(st.db_path).exists():
        print(f"no database at {st.db_path}; run `make sim` first", file=sys.stderr)
        return 2
    system = System(settings=st, db_path=st.db_path, key_path=st.signing_key_path, checkpoint_dir=st.checkpoint_dir)
    rep = system.integrity()
    print(json.dumps(rep, indent=2))
    ok = rep["chain_ok"] and all(c["ok"] for c in rep["checkpoints"])
    if not rep["key_pinned"]:
        print("WARNING: no pinned public key. Set CHECKPOINT_PUBKEY to the key you published.")
    print("INTEGRITY OK" if ok else "INTEGRITY FAILURE")
    return 0 if ok else 1


def cmd_verify_package(a) -> int:
    from trustchain.verifier.report import verify_package
    if a.file:
        pkg = json.loads(Path(a.file).read_text())
    else:
        st = Settings.from_env()
        system = System(settings=st, db_path=st.db_path, key_path=st.signing_key_path, checkpoint_dir=st.checkpoint_dir)
        pkg = system.get_package(a.package_id)
        if pkg is None:
            print("unknown package", file=sys.stderr)
            return 2
    rep = verify_package(pkg)
    for c in rep.get("replay", {}).get("checks", []):
        print(("PASS " if c["ok"] else "FAIL ") + c["name"] + (f"  {c['detail']}" if c["detail"] else ""))
    print("VERIFIED" if rep["ok"] else "NOT VERIFIED")
    return 0 if rep["ok"] else 1


def cmd_serve(a) -> int:
    import uvicorn
    uvicorn.run("trustchain.api.app:app", host=a.host, port=a.port, reload=False)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="trustchain")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("simulate", help="run a scenario into the persistent database")
    s.add_argument("--scenario", required=True)
    s.add_argument("--n", type=int, default=0, help="override number of cases")
    s.add_argument("--append", action="store_true", help="keep an existing database instead of starting fresh")
    s.set_defaults(fn=cmd_simulate)
    v = sub.add_parser("verify-chain", help="verify the audit chain and signed checkpoints")
    v.set_defaults(fn=cmd_verify_chain)
    p = sub.add_parser("verify-package", help="independently verify one decision package")
    p.add_argument("package_id", nargs="?")
    p.add_argument("--file")
    p.set_defaults(fn=cmd_verify_package)
    r = sub.add_parser("serve", help="start the API and dashboard")
    r.add_argument("--host", default="0.0.0.0")
    r.add_argument("--port", type=int, default=8000)
    r.set_defaults(fn=cmd_serve)
    a = ap.parse_args(argv)
    if a.cmd == "verify-package" and not (a.package_id or a.file):
        ap.error("give a package id or --file")
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
