import math

from trustchain.core.config import load_sources
from trustchain.evidence.ingestion import ingest
from trustchain.evidence.normalisation import normalise

SPEC = load_sources()[0]  # threshold 0.5


def test_threshold_and_bool():
    assert normalise(SPEC, 0.83, 1.0).fired is True
    assert normalise(SPEC, 0.2, 1.0).fired is False
    assert normalise(SPEC, True, 1.0).fired is True
    assert normalise(SPEC, {"score": 0.9}, 1.0).fired is True


def test_bad_payloads_rejected():
    for bad in (None, "high", float("nan"), [1], {}):
        assert normalise(SPEC, bad, 1.0) is None
    assert normalise(SPEC, 0.9, math.inf) is None


def test_ingest_reports_problems(registry):
    good, bad = ingest([{"source_id": "device_risk", "raw": 0.9, "observed_at": 1.0},
                        {"source_id": "nope", "raw": 1, "observed_at": 1.0},
                        {"source_id": "device_risk", "raw": "x", "observed_at": 1.0}], registry)
    assert len(good) == 1
    assert [b["problem"] for b in bad] == ["unknown_source", "invalid_payload"]
