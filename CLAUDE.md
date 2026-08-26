# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Local, immediately-runnable prototype of a point-in-time-correct real-time fraud detection platform. All AWS resources (Kinesis, S3, DynamoDB, SageMaker, CloudWatch) exist only as Terraform in `infra/terraform` — nothing deploys automatically. The README is in English; `docs/` reports are written in French.

## Commands

Python ≥ 3.11. Install once with `pip install -e .` (or `make install`); the editable install makes `PYTHONPATH=src` unnecessary, but the Makefile sets it anyway.

```bash
make test        # pytest -q (full suite)
make compile     # compileall syntax check of src/
make replay      # streaming replay over sample data -> writes artifacts/*.jsonl + metrics.json; merges feedback labels into labeled.jsonl
make train       # batch training on data/sample_labeled.jsonl -> artifacts/model/
make label-demo  # import demo labels (data/feedback_labels.jsonl) into the feedback store
make retrain     # train on base fixture + feedback labels from artifacts/labeled.jsonl
make synthetic   # deterministic synthetic labeled dataset -> artifacts/synthetic_labeled.jsonl (~1.8k rows)
make train-synthetic # train on the synthetic dataset (realistic ROC-AUC ~0.99, not the 4-row fixture's degenerate 1.0)
make snapshot-ref # pin artifacts/features.jsonl as the drift reference baseline
make monitor     # PSI drift check of artifacts/features.jsonl against features_reference.jsonl (baseline auto-created on first run)
make api         # uvicorn fraud_platform.api.app:app on :8080
make compose-up  # docker compose build + run (API only)
```

Single test: `python -m pytest -q tests/test_pipeline.py::test_duplicate_transaction_is_ignored`
(`pyproject.toml` sets `pythonpath = ["src"]`, so pytest works without `PYTHONPATH`.)

CI (`.github/workflows/ci.yml`, four jobs) runs: backend (compileall, pytest, replay → artifacts, batch train + artifact check, drift snapshot + monitor against the pinned reference, feedback-loop smoke: label-demo → replay → retrain to a temp dir + artifact checks), frontend (`npm ci`, lint, build in `frontend/`), infra (`terraform fmt/init/validate` in `infra/terraform`), and docker build. Terraform must be installed locally to reproduce the infra job. The backend job generates `artifacts/features.jsonl` via the replay step before the snapshot/monitor steps consume it.

## Architecture

Two processing paths must stay feature-consistent — this is the core constraint of the codebase:

- **Online path**: FastAPI `POST /v1/score` (`api/app.py`) → module-level `StatefulFeatureProcessor` (`features.py`, in-memory sliding windows per customer/merchant) → scorer → `Decision` (approve/review/decline + fraud_score + model_version), persisted to the append-only `DecisionStore` (`decisions.py`, `FRAUD_DECISIONS_PATH`, default `artifacts/decisions_online.jsonl`) for audit. A single processor instance lives per API process, so state is in-memory only. Sibling routes: `GET /health`, `GET /metrics` (Prometheus text), and `POST /v1/feedback` (records a 0/1 label per `transaction_id` via `FeedbackStore`, persisted to JSONL; part of the contract mirrored in `frontend/src/lib/api.ts`).
- **Batch path**: `cli.py`/`pipeline.py` replays transactions through the real `CheckpointedStreamProcessor` (saves the stream checkpoint to `<output-dir>/stream_checkpoint`; a fresh replay starts over by default, `--resume` skips already-processed sequences) and persists each customer's latest features via `FileFeatureStore` to `<output-dir>/latest_features.json`, then archives `features.jsonl`/`decisions.jsonl`. `batch/train.py` trains an sklearn pipeline (StandardScaler + LogisticRegression) over labeled JSONL and writes `artifacts/model/model.joblib` + metrics.

Shared invariants (tests enforce them):
- **Point-in-time correctness**: features for an event at time `t` may only use events with `event_time <= t` — windows evict by timestamp, never by arrival order. Both paths rely on `StatefulFeatureProcessor` for this.
- **Idempotency**: duplicate `transaction_id` returns `None` from the processor and must not double-count velocity aggregates.
- **Bounded memory**: `StatefulFeatureProcessor` caps the dedup set (`max_seen_ids`, FIFO eviction — evicted ids lose duplicate protection, the documented trade-off), each entity window (`max_events_per_entity`, oldest-first eviction), and periodically sweeps fully-expired entities (`sweep_interval`). `frontend/src/lib/sim.ts` mirrors the same caps; keep them in sync.
- **Feature parity**: `feature_columns.py::FEATURE_COLUMNS` is the single column list used by both training and `ArtifactRiskScorer`; adding a feature means updating `Features` (models.py), the processor, this list, and training data in lockstep.

Scoring switch: scorers in `scoring.py` implement the same `score(features) -> Decision` interface. `BaselineRiskScorer` is a rules-based fallback; `ArtifactRiskScorer` loads the trained joblib. The API chooses at startup (`app.py` module scope): if `FRAUD_MODEL_PATH` is set and the file exists it uses `ArtifactRiskScorer`, otherwise the baseline. The `lifespan` hook additionally verifies `model.joblib` against the sha256 in `artifacts/model/manifest.json` and **refuses to start** on mismatch — regenerate the manifest after any manual edit of the artifact.

Configuration: `config.py` defines a frozen `Settings` dataclass that reads env vars **at import time** — `FRAUD_MODEL_VERSION`, `FRAUD_LOG_LEVEL`, `FRAUD_ENVIRONMENT`, `FRAUD_API_KEY`, `FRAUD_MODEL_PATH`, `FRAUD_FEEDBACK_PATH`, `FRAUD_DECISIONS_PATH`. Tests that change auth must monkeypatch the `settings` object attributes, not env vars. Empty `FRAUD_API_KEY` means the API rejects all requests with 401 (auth is enforced whenever the header path is hit); see `test_api_key_protection`.

Supporting pieces:
- `decisions.py` — `DecisionStore`, append-only + fsync JSONL persistence of online decisions (same durability contract as `FeedbackStore`); `read_decisions()` tolerates blank/malformed lines.
- `streaming/processor.py` — `CheckpointedStreamProcessor` persists the last processed sequence number to a checkpoint file; `run_pipeline` runs the replay through it and `run_pipeline(..., resume=True)` / `fraud-replay --resume` skip already-processed sequences.
- `feature_store.py` — `FileFeatureStore`, JSON persistence with atomic writes (temp file + replace). `run_pipeline` uses it (deferred flush per replay) for latest-per-customer features; `put(..., flush=False)` batches persistence for throughput.
- `monitoring/` — `drift.py` (PSI, missing-rate, alert threshold PSI ≥ 0.20), `metrics.py` (thread-safe `MetricsRegistry` exposed as Prometheus text at `/metrics`), `cli.py` (`fraud-monitor` entrypoint; `--snapshot-of <file>` pins the drift reference baseline before comparing).
- `contracts/schemas.py` — Pydantic v2 request/response models for the API; internal domain types (`Transaction`, `Features`, `Decision`) are plain dataclasses in `models.py`. Keep the two layers distinct.

Console scripts (from `pip install -e .`): `fraud-replay`, `fraud-train`, `fraud-monitor`, `fraud-label-demo`, `fraud-synthetic`.

**Feedback loop** (label → replay → retrain → reload) is closed end-to-end and spans four modules:
- `feedback.py::FeedbackStore` — thread-safe **append-only** JSONL write + fsync per label; latest label per `transaction_id` wins at read time. `read_labels()` tolerates blank/malformed lines.
- `labeling.py` (`fraud-label-demo`) — imports `/v1/feedback`-shaped rows from `data/feedback_labels.jsonl` into the store; demo-only seeding of what an analyst would submit.
- `pipeline.py::run_pipeline(..., labels=...)` — merges labels into `artifacts/labeled.jsonl` as `{"transaction": <raw tx>, "label": n}` rows. **Rows carry raw transactions, not feature vectors** — batch training re-derives features itself.
- `batch/train.py` — `train()` skips rows without a `label`; `main --replay-dir <dir>` appends that dir's `labeled.jsonl` to the base fixture before training.

`make label-demo` → `make replay` → `make retrain` is the working demo sequence; the console's Fraud/Legit buttons call the same `/v1/feedback` endpoint in production-style usage.

## Artifacts and outputs

`artifacts/` is generated working state, not source — it is gitignored: replay outputs (`features.jsonl`, `decisions.jsonl`, `labeled.jsonl`, `metrics.json`, `stream_checkpoint`, `latest_features.json`), the drift baseline (`features_reference.jsonl`, pinned by `make snapshot-ref`), the feedback store (`feedback.jsonl`, default `FRAUD_FEEDBACK_PATH`), the online decision log (`decisions_online.jsonl`, default `FRAUD_DECISIONS_PATH`, appended by `POST /v1/score`), and trained model (`model/` with `model.joblib`, `manifest.json`, `training_metrics.json`). `make monitor` and the CI backend job consume `artifacts/features.jsonl`, so run `make replay` before them if the file is missing. Canonical Terraform lives in `infra/terraform/`; French-language validation/audit reports live in `docs/` (kebab-case names).

## Frontend (`frontend/`)

React 19 + Vite + TypeScript + Tailwind v4 console for the scoring API. `npm run dev` (or `make ui`) on :5173; `npm run lint` runs oxlint; `npm run build` type-checks then bundles (recharts is lazy-loaded into its own chunk).

- `src/lib/api.ts` mirrors `contracts/schemas.py` field-for-field — any contract change in Pydantic models must be mirrored here (TransactionEvent is `extra="forbid"` server-side, so unknown fields fail requests).
- `src/lib/sim.ts` re-implements `StatefulFeatureProcessor` window logic (including the dedup/window memory caps), the `FX_TO_EUR` currency normalization table, and `BaselineRiskScorer._score_value` coefficients verbatim for the offline "Simulate" mode. If scoring formulas, thresholds, caps, or FX rates change in `scoring.py`/`features.py`, update the sim or decisions will diverge between modes.
- `src/store.ts` (zustand) holds connection settings (persisted to localStorage), mode (`api`|`sim`), the decision feed, KPIs, and 30s chart buckets. `dispatchScore` is the single scoring entry point; duplicates (API replay with `duplicate: true`, or sim-null) and network errors are recorded as rows, not thrown.
- The API requires the `x-api-key` header whenever the backend's `FRAUD_API_KEY` is set; configure base URL + key via the Connection panel.
