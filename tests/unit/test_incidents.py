from trustchain.probes.incidents import group_incidents


def ev(t, sid, a, b):
    return {"t": t, "source_id": sid, "from": a, "to": b}


def test_cycles_collapse_into_one_incident_until_trusted_again():
    e = [ev(1, "x", "trusted", "quarantined"), ev(2, "x", "quarantined", "retesting"),
         ev(3, "x", "retesting", "quarantined"), ev(4, "x", "quarantined", "retesting"),
         ev(5, "x", "retesting", "trusted"), ev(9, "x", "trusted", "quarantined")]
    inc = group_incidents(e)
    assert len(inc) == 2
    assert inc[0] == {"source_id": "x", "start": 1, "end": 5, "transitions": 5, "failed_retests": 1}
    assert inc[1]["end"] is None                       # still open


def test_sources_are_independent_and_midstream_history_is_ignored():
    e = [ev(1, "a", "retesting", "quarantined"), ev(2, "a", "trusted", "quarantined"), ev(3, "b", "trusted", "quarantined")]
    assert [i["source_id"] for i in group_incidents(e)] == ["a", "b"]
