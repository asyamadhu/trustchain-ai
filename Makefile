.RECIPEPREFIX = >
PY := .venv/bin/python
.PHONY: setup test run sim experiments verify lint clean

setup:
> python3 -m venv .venv
> $(PY) -m pip install -U pip
> $(PY) -m pip install -r requirements-dev.txt
> $(PY) -m pip install -e .

test:
> $(PY) -m pytest -q

run:
> $(PY) -m uvicorn trustchain.api.app:app --host 0.0.0.0 --port 8000 --reload

sim:
> $(PY) -m trustchain.cli simulate --scenario configs/scenarios/centrepiece.yaml

experiments:
> $(PY) -m experiments.run_all $(ARGS)

verify:
> $(PY) -m trustchain.cli verify-chain

lint:
> $(PY) -m ruff check .

clean:
> rm -rf .pytest_cache .ruff_cache build *.egg-info
