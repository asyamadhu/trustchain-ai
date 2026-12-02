import numpy as np

from trustchain.core.registry import Registry
from trustchain.core.config import load_sources
from trustchain.probes.label_health import LabelHealth


def _lh():
    return LabelHealth(Registry(load_sources()), half_life_s=None)


def test_few_weighted_labels_do_not_look_like_a_lot_of_evidence():
    h = _lh()
    sid = "device_risk"
    for _ in range(3):                       # three frauds, each carrying weight 10
        h.record_label(sid, 1, False, 0.0, 10.0)
    r = h.p_below_floor(sid)
    assert r["n"] < 5                        # Kish n_eff = 3, not 30
    assert r["p_any_below"] < 0.99           # three misses are not enough to condemn a source


def test_many_missed_frauds_do_lower_sensitivity():
    h = _lh()
    sid = "device_risk"
    for i in range(60):
        h.record_label(sid, 1, False, float(i), 1.0)
    assert h.p_below_floor(sid)["p_se_below"] > 0.99


def test_old_labels_fade():
    h = LabelHealth(Registry(load_sources()), half_life_s=100.0)
    for i in range(60):
        h.record_label("device_risk", 1, False, 0.0, 1.0)
    now_bad = h.p_below_floor("device_risk", 0.0)["p_se_below"]
    later = h.p_below_floor("device_risk", 2000.0)["p_se_below"]
    assert later < now_bad
