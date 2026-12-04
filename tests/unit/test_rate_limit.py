"""The per-client rate limiter must actually trip at its stated limit, including limits above 64."""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from trustchain.api import deps


def _req(ip):
    return SimpleNamespace(headers={}, client=SimpleNamespace(host=ip))


@pytest.mark.parametrize("limit", [5, 20, 90])
def test_blocks_at_the_limit(limit):
    req = _req(f"10.0.0.{limit}")
    for _ in range(limit):
        deps.rate_limit(f"t{limit}", req, limit, 60.0)
    with pytest.raises(HTTPException) as e:
        deps.rate_limit(f"t{limit}", req, limit, 60.0)
    assert e.value.status_code == 429


def test_clients_are_counted_separately():
    a, b = _req("10.1.1.1"), _req("10.1.1.2")
    for _ in range(3):
        deps.rate_limit("sep", a, 3, 60.0)
    deps.rate_limit("sep", b, 3, 60.0)          # a different client is unaffected
