"""Hand-calculated posteriors match (see tests/data/golden/hand_calculated_cases.json)."""
import json
from pathlib import Path

import pytest

from trustchain.engine.aggregation import Item, collapse_by_lineage, conflict_mass, posterior

CASES = json.loads((Path(__file__).parents[1] / "data/golden/hand_calculated_cases.json").read_text())


def items(case):
    return [Item(f"s{i}", d["lineage"], d["fired"], d["se"], d["sp"]) for i, d in enumerate(case["items"])]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_hand_calculation(case):
    its = items(case)
    assert posterior(case["prior"], its) == pytest.approx(case["expected_A"], abs=1e-6)
    kept, _ = collapse_by_lineage(its)
    assert posterior(case["prior"], kept) == pytest.approx(case["expected_C"], abs=1e-6)
    assert conflict_mass(kept) == pytest.approx(case["conflict"], abs=1e-6)
