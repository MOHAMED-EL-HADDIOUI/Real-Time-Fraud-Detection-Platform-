PYTHON ?= python3

install:
	$(PYTHON) -m pip install -e .

test:
	PYTHONPATH=src $(PYTHON) -m pytest -q

compile:
	$(PYTHON) -m compileall -q src

lint:
	$(PYTHON) -m ruff check src tests

typecheck:
	$(PYTHON) -m mypy src/fraud_platform

label-demo:
	PYTHONPATH=src $(PYTHON) -m fraud_platform.labeling

replay:
	PYTHONPATH=src $(PYTHON) -m fraud_platform.cli --output-dir artifacts

train:
	PYTHONPATH=src $(PYTHON) -m fraud_platform.batch.train data/sample_labeled.jsonl --artifact-dir artifacts/model

retrain:
	PYTHONPATH=src $(PYTHON) -m fraud_platform.batch.train data/sample_labeled.jsonl --replay-dir artifacts --artifact-dir artifacts/model

synthetic:
	PYTHONPATH=src $(PYTHON) -m fraud_platform.synthetic --output artifacts/synthetic_labeled.jsonl

train-synthetic: synthetic
	PYTHONPATH=src $(PYTHON) -m fraud_platform.batch.train artifacts/synthetic_labeled.jsonl --artifact-dir artifacts/model

snapshot-ref:
	PYTHONPATH=src $(PYTHON) -m fraud_platform.monitoring.cli artifacts/features_reference.jsonl artifacts/features.jsonl --snapshot-of artifacts/features.jsonl

monitor:
	@test -f artifacts/features_reference.jsonl || $(MAKE) snapshot-ref
	PYTHONPATH=src $(PYTHON) -m fraud_platform.monitoring.cli artifacts/features_reference.jsonl artifacts/features.jsonl --field amount

snapshot-scores:
	PYTHONPATH=src $(PYTHON) -m fraud_platform.monitoring.cli artifacts/decisions_reference.jsonl artifacts/decisions.jsonl --snapshot-of artifacts/decisions.jsonl

monitor-scores:
	@test -f artifacts/decisions_reference.jsonl || $(MAKE) snapshot-scores
	PYTHONPATH=src $(PYTHON) -m fraud_platform.monitoring.cli artifacts/decisions_reference.jsonl artifacts/decisions.jsonl --field fraud_score
	PYTHONPATH=src $(PYTHON) -m fraud_platform.monitoring.cli artifacts/decisions_reference.jsonl artifacts/decisions.jsonl --categorical decision

api:
	PYTHONPATH=src uvicorn fraud_platform.api.app:app --host 0.0.0.0 --port 8080

ui:
	cd frontend && npm run dev

ui-build:
	cd frontend && npm run build

compose-up:
	docker compose up --build

compose-down:
	docker compose down
