from trustchain.sim.live import LiveSim


def _run(sim, n):
    for _ in range(n):
        sim._step()


def test_planted_fault_is_detected_contained_and_cleared():
    sim = LiveSim(seed=5)
    _run(sim, 120)
    assert sim.system.registry.trust["device_risk"].value == "trusted"
    sim.inject("silent_wrong", "device_risk", 0.1)
    for _ in range(900):
        sim._step()
        if sim.system.registry.trust["device_risk"].value == "quarantined":
            break
    assert sim.system.registry.trust["device_risk"].value == "quarantined"
    assert sim.clear_faults() == 1
    for _ in range(2500):
        sim._step()
        if sim.system.registry.trust["device_risk"].value == "trusted":
            break
    assert sim.system.registry.trust["device_risk"].value == "trusted"
    assert sim.selfcheck["failed"] == 0 and sim.selfcheck["checked"] > 0


def test_tamper_is_detected_and_restore_heals():
    sim = LiveSim(seed=6)
    _run(sim, 200)
    sim._check_chain()
    assert sim.chain_status["ok"]
    t = sim.tamper()
    assert t["ok"] and not sim.chain_status["ok"] and sim.chain_status["first_bad_seq"] == t["seq"]
    assert sim.tamper()["ok"] is False               # one forgery at a time
    assert sim.restore()["ok"] and sim.chain_status["ok"]


def test_unknown_fault_inputs_are_rejected():
    sim = LiveSim(seed=7)
    for args in (("nope", "device_risk"), ("outage", "no_such_source")):
        try:
            sim.inject(*args)
        except ValueError:
            continue
        raise AssertionError("accepted a bad fault")
