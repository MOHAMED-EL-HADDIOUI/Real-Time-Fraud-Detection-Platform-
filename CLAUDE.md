# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Local, immediately-runnable prototype of a point-in-time-correct real-time fraud detection platform. All AWS resources (Kinesis, S3, DynamoDB, SageMaker, CloudWatch) exist only as Terraform in `infra/terraform` — nothing deploys automatically. Repo documentation (README, `docs/`) is written in French.

## Commands

Python ≥ 3.11. Install once with `pip install -e .` (or `make install`); the editable install makes `PYTHONPATH=src` unnecessary, but the Makefile sets it anyway.

```bash
make test        # pytest -q (full suite)
make compile     # compileall syntax check of src/
make replay      # streaming replay over sample data -> writes artifacts/*.jsonl + metrics.json
make train       # batch training on data/sample_labeled.jsonl -> artifacts/model/
make monitor     # PSI drift check on artifacts/features.jsonl
make api         # uvicorn fraud_platform.api.app:app on :8080
make compose-up  # docker compose build + run (API only)
```

Single test: `python -m pytest -q tests/test_pipeline.py::test_duplicate_transaction_is_ignored`
(`pyproject.toml` sets `pythonpath = ["src"]`, so pytest works without `PYTHONPATH`.)

CI (`.github/workflows/ci.yml`, four jobs) runs: backend (compileall, pytest, replay → artifacts, batch train + artifact check, drift monitor), frontend (`npm ci`, lint, build in `frontend/`), infra (`terraform fmt/init/validate` in `infra/terraform`), and docker build. Terraform must be installed locally to reproduce the infra job. The backend job generates `artifacts/features.jsonl` via the replay step before the monitor step consumes it.

## Architecture

Two processing paths must stay feature-consistent — this is the core constraint of the codebase:

- **Online path**: FastAPI `POST /v1/score` (`api/app.py`) → module-level `StatefulFeatureProcessor` (`features.py`, in-memory sliding windows per customer/merchant) → scorer → `Decision` (approve/review/decline + fraud_score + model_version). A single processor instance lives per API process, so state is in-memory only.
- **Batch path**: `cli.py`/`pipeline.py` replays transactions through the same `StatefulFeatureProcessor`, archives `features.jsonl`/`decisions.jsonl`, then `batch/train.py` trains an sklearn pipeline (StandardScaler + LogisticRegression) over labeled JSONL and writes `artifacts/model/model.joblib` + metrics.

Shared invariants (tests enforce them):
- **Point-in-time correctness**: features for an event at time `t` may only use events with `event_time <= t` — windows evict by timestamp, never by arrival order. Both paths rely on `StatefulFeatureProcessor` for this.
- **Idempotency**: duplicate `transaction_id` returns `None` from the processor and must not double-count velocity aggregates.
- **Feature parity**: `feature_columns.py::FEATURE_COLUMNS` is the single column list used by both training and `ArtifactRiskScorer`; adding a feature means updating `Features` (models.py), the processor, this list, and training data in lockstep.

Scoring switch: scorers in `scoring.py` implement the same `score(features) -> Decision` interface. `BaselineRiskScorer` is a rules-based fallback; `ArtifactRiskScorer` loads the trained joblib. The API chooses at startup (`app.py` lifespan/module scope): if `FRAUD_MODEL_PATH` is set and the file exists it uses `ArtifactRiskScorer`, otherwise the baseline.

Configuration: `config.py` defines a frozen `Settings` dataclass that reads env vars **at import time** — `FRAUD_MODEL_VERSION`, `FRAUD_LOG_LEVEL`, `FRAUD_ENVIRONMENT`, `FRAUD_API_KEY`, `FRAUD_MODEL_PATH`. Tests that change auth must monkeypatch the `settings` object attributes, not env vars. Empty `FRAUD_API_KEY` means the API rejects all requests with 401 (auth is enforced whenever the header path is hit); see `test_api_key_protection`.

Supporting pieces:
- `streaming/processor.py` — `CheckpointedStreamProcessor` persists the last processed sequence number to a JSON checkpoint file so replays skip already-processed records.
- `feature_store.py` — `FileFeatureStore`, JSON persistence with atomic writes (temp file + replace).
- `monitoring/` — `drift.py` (PSI, missing-rate, alert threshold PSI ≥ 0.20), `metrics.py` (thread-safe `MetricsRegistry` exposed as Prometheus text at `/metrics`), `cli.py` (`fraud-monitor` entrypoint used by CI).
- `contracts/schemas.py` — Pydantic v2 request/response models for the API; internal domain types (`Transaction`, `Features`, `Decision`) are plain dataclasses in `models.py`. Keep the two layers distinct.

Console scripts (from `pip install -e .`): `fraud-replay`, `fraud-train`, `fraud-monitor`.

## Artifacts and outputs

`artifacts/` is generated working state, not source — it is gitignored: replay outputs (`features.jsonl`, `decisions.jsonl`, `metrics.json`) and trained model (`model/` with `model.joblib`, `manifest.json`, `training_metrics.json`). `make monitor` and the CI backend job consume `artifacts/features.jsonl`, so run `make replay` before them if the file is missing. Canonical Terraform lives in `infra/terraform/`; French-language validation/audit reports live in `docs/` (kebab-case names).

## Frontend (`frontend/`)

React 19 + Vite + TypeScript + Tailwind v4 console for the scoring API. `npm run dev` (or `make ui`) on :5173; `npm run build` type-checks then bundles (recharts is lazy-loaded into its own chunk).

- `src/lib/api.ts` mirrors `contracts/schemas.py` field-for-field — any contract change in Pydantic models must be mirrored here (TransactionEvent is `extra="forbid"` server-side, so unknown fields fail requests).
- `src/lib/sim.ts` re-implements `StatefulFeatureProcessor` window logic and `BaselineRiskScorer._score_value` coefficients verbatim for the offline "Simulate" mode. If scoring formulas or thresholds change in `scoring.py`/`features.py`, update the sim or decisions will diverge between modes.
- `src/store.ts` (zustand) holds connection settings (persisted to localStorage), mode (`api`|`sim`), the decision feed, KPIs, and 30s chart buckets. `dispatchScore` is the single scoring entry point; duplicates (409 or sim-null) and network errors are recorded as rows, not thrown.
- The API requires the `x-api-key` header whenever the backend's `FRAUD_API_KEY` is set; configure base URL + key via the Connection panel.
