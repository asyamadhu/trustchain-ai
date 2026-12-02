import json

from trustchain.learning.calibration import band_report


def row(p, y, prior, prop=1.0):
    return {"p": p, "label": y, "propensity": prop, "signals": json.dumps({"prior": prior})}


def test_bands_and_skill():
    rows = [row(0.001, 0, 0.02)] * 90 + [row(0.9, 1, 0.02)] * 9 + [row(0.9, 0, 0.02)]
    r = band_report(rows)
    assert r["n"] == 100
    lowest = r["bands"][0]
    assert lowest["n"] == 90 and lowest["observed"] == 0.0
    top = r["bands"][-1]
    assert top["n"] == 10 and abs(top["observed"] - 0.9) < 1e-9
    assert r["brier_skill_vs_prior"] > 0.5            # evidence beat a flat 2% prior by a wide margin


def test_unlabelled_and_non_estimable_rows_are_skipped():
    r = band_report([row(0.5, None, 0.5), row(0.5, 1, 0.5, prop=0.0)])
    assert r["n"] == 0 and r["brier_skill_vs_prior"] is None
