# AGENTS.md

Guidance for coding agents. Deeper reference: `CLAUDE.md` (architecture), `README.md` (user docs). `docs/` reports are in **French**; code/README are English.

## Commands

Python ≥3.11, `pip install -e .` (console scripts: `fraud-replay`/`train`/`monitor`/`label-demo`/`synthetic`; `pyproject.toml:pythonpath=["src"]` so `pytest` needs no `PYTHONPATH`).

```bash
make test                 # pytest -q (full suite)
make lint                 # ruff check src tests (E501 ignored, no formatter)
make typecheck            # mypy src/fraud_platform
make compile              # python -m compileall -q src
python -m pytest -q tests/test_pipeline.py::test_duplicate_transaction_is_ignored  # single test
make replay               # fraud_platform.cli -> artifacts/*.jsonl + metrics.json + latest_features.json + stream_checkpoint
make train                # train on data/sample_labeled.jsonl -> artifacts/model/
make retrain              # train on base fixture + artifacts/labeled.jsonl (feedback labels)
make snapshot-ref         # pin artifacts/features.jsonl -> features_reference.jsonl
make monitor              # PSI drift check (threshold 0.20); auto-creates reference if missing
make api                  # uvicorn on :8080   |   make ui  -> Vite dev on :5173
```

Frontend (`frontend/`): `npm ci`, `npm run lint` (oxlint), `npm run build` (`tsc -b && vite build`).

CI (`.github/workflows/ci.yml`, 4 jobs: backend/frontend/infra/docker):
- Backend order: `ruff -> mypy -> compileall -> pytest -> replay -> batch train (/tmp) -> snapshot-ref -> monitor -> feedback-loop smoke (label-demo -> replay -> retrain -> manifest checks)`. Hermetic — no test reads gitignored `artifacts/`.
- `terraform fmt -check / init -backend=false / validate` in `infra/terraform` — needs Terraform locally.
- If you touch anything feeding `artifacts/features.jsonl`, re-run `make replay` before `make monitor` or drift compares stale data.

## Core constraint: two paths, one feature set

Online (`api/app.py` `POST /v1/score` -> `StatefulFeatureProcessor` -> scorer -> `DecisionStore`) and batch (`pipeline.py` replay + `batch/train.py`) must produce identical features. Tests enforce:

- **Point-in-time**: features at `t` use only `event_time <= t` (eviction by timestamp, never arrival order).
- **Idempotency**: duplicate `transaction_id` -> processor returns `None`; API replays original decision with `duplicate:true` (409 only if no recorded decision). No double-counting.
- **Bounded memory**: `max_seen_ids=100_000` (FIFO), `max_events_per_entity=10_000`, `sweep_interval=1_000` in `features.py::StatefulFeatureProcessor`.
- **Feature parity**: `feature_columns.py::FEATURE_COLUMNS` is sole column list. Adding a feature -> update `models.py::Features`, processor, this list, and training data together.

## Mirrors you must keep in sync

- `frontend/src/lib/api.ts` mirrors `contracts/schemas.py` field-for-field. `TransactionEvent` and `FeedbackEvent` are `extra="forbid"` — unknown fields get 422.
- `frontend/src/lib/sim.ts` re-implements `StatefulFeatureProcessor` windows, `FX_TO_EUR` table, and `BaselineRiskScorer._score_value` coefficients (`0.08/0.002/0.18/0.08/0.28/0.25`, thresholds `0.35`/`0.70`, `HIGH_AMOUNT=500`) verbatim. Changing scoring/thresholds/caps/FX rates in `scoring.py`/`features.py` without updating `sim.ts` diverges offline Simulate mode.
- `event_time` future skew >5m is rejected (`schemas.py::MAX_FUTURE_SKEW`, 422) — don't use far-future timestamps in tests/curl.

## Config & artifact gotchas

- `config.py::Settings` is frozen and reads env **at import time** (`FRAUD_MODEL_VERSION/LOG_LEVEL/ENVIRONMENT/API_KEY/MODEL_PATH/FEEDBACK_PATH/DECISIONS_PATH/CORS_ORIGINS/RATE_LIMIT_PER_MIN/FSYNC`). Tests monkeypatch `settings` attributes, not env vars.
- Empty `FRAUD_API_KEY` is **fail-closed** (rejects all requests 401), not "auth disabled". `FRAUD_RATE_LIMIT_PER_MIN=0` disables rate limiting; `FRAUD_FSYNC=0` trades per-write durability for throughput. CORS defaults to Vite dev origins.
- Scorer selection is at import: `ArtifactRiskScorer` if `FRAUD_MODEL_PATH` exists, else `BaselineRiskScorer` (`scoring.py`, `api/app.py:37`). Both the scorer and `lifespan` hook verify `model.joblib` sha256 against `manifest.json` and **refuse to start** on mismatch — retraining writes it; regenerate after manual edits.
- Dedup survives restarts: `lifespan` seeds `seen_ids` from tail of `decisions_online.jsonl` (`FRAUD_DECISIONS_PATH`). Keep that file across deploys.
- `artifacts/` is gitignored working state (`features.jsonl`, `decisions.jsonl`, `labeled.jsonl`, `metrics.json`, `stream_checkpoint`, `latest_features.json`, `features_reference.jsonl`, `feedback.jsonl`, `decisions_online.jsonl`, `model/`). Never commit or treat as source.
- Labeled rows are **raw transactions** (`{"transaction": {...}, "label": 0|1}`), not feature vectors — `batch/train.py` re-derives features and skips rows without `label` (0/1). `--replay-dir artifacts` merges `labeled.jsonl` into training.
- Replay checkpoint: `pipeline.py` writes `<output-dir>/stream_checkpoint` (last sequence); fresh `make replay` restarts, `fraud-replay --resume` / `run_pipeline(..., resume=True)` skips checkpointed sequences.

## Working demo sequence

`make label-demo` (imports `data/feedback_labels.jsonl` -> feedback store) -> `make replay` (merges -> `artifacts/labeled.jsonl`) -> `make retrain` (trains on merged set). Console Fraud/Legit buttons hit same `POST /v1/feedback` (404 if `transaction_id` has no recorded decision).

## Conventions

- Backend: FastAPI + Pydantic v2 (`contracts/schemas.py`) vs plain dataclasses (`models.py`) — keep layers distinct.
- Gates: `make lint` + `make typecheck` + `make compile` + `pytest`; no formatter (E501 ignored). Frontend: oxlint.
- Terraform in `infra/terraform` is canonical AWS IaC (S3/Kinesis/DynamoDB/SageMaker/CloudWatch) — nothing deploys automatically.
