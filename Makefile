PYTHON ?= python3

install:
	$(PYTHON) -m pip install -e .

test:
	PYTHONPATH=src $(PYTHON) -m pytest -q

compile:
	$(PYTHON) -m compileall -q src

replay:
	PYTHONPATH=src $(PYTHON) -m fraud_platform.cli --output-dir artifacts

train:
	PYTHONPATH=src $(PYTHON) -m fraud_platform.batch.train data/sample_labeled.jsonl --artifact-dir artifacts/model

monitor:
	PYTHONPATH=src $(PYTHON) -m fraud_platform.monitoring.cli artifacts/features.jsonl artifacts/features.jsonl --field amount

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
