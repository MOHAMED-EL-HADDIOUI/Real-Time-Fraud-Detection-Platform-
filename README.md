# Real-Time Fraud Detection Platform

<p align="center">
<img width="150" height="150" alt="logo" src="https://github.com/user-attachments/assets/59735100-4fe2-40f3-bdf3-d9febb30a00a" />
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" role="img" aria-labelledby="logoTitle">
  <title id="logoTitle">Real-Time Fraud Detection Platform</title>
  <defs>
    <linearGradient id="shieldFill" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#3b82f6"/>
      <stop offset="1" stop-color="#1e3a8a"/>
    </linearGradient>
    <linearGradient id="shieldRim" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#93c5fd"/>
      <stop offset="1" stop-color="#2563eb"/>
    </linearGradient>
  </defs>

  <!-- Shield -->
  <path d="M128 14 L234 52 V122 C234 192 192 234 128 252 C64 234 22 192 22 122 V52 Z"
        fill="url(#shieldFill)" stroke="url(#shieldRim)" stroke-width="6" stroke-linejoin="round"/>

  <!-- Radar arcs -->
  <g fill="none" stroke="#ffffff" stroke-width="11" stroke-linecap="round" opacity="0.95">
    <path d="M105.5 127 A26 26 0 0 1 150.5 127"/>
    <path d="M88.2 117 A46 46 0 0 1 167.8 117"/>
    <path d="M70.8 107 A66 66 0 0 1 185.2 107"/>
  </g>

  <!-- Radar sweep arm + detected anomaly blip -->
  <line x1="128" y1="140" x2="103" y2="97" stroke="#ffffff" stroke-width="5" stroke-linecap="round" opacity="0.55"/>
  <circle cx="103" cy="97" r="8" fill="#fbbf24"/>

  <!-- Radar origin -->
  <circle cx="128" cy="140" r="10" fill="#ffffff"/>
</svg>
</p>

A complete reference implementation of a real-time fraud detection platform: low-latency online decisioning, stateful event processing, batch features consistent with the online stream, supervised training, a local feature store, contract validation, drift monitoring, containerization, Terraform infrastructure, CI/CD, and a web console.

Developed by **[Mohamed El Haddioui](https://www.linkedin.com/in/mohamed-el-haddioui-ba8ba8170/)** — [LinkedIn](https://www.linkedin.com/in/mohamed-el-haddioui-ba8ba8170/) · [Portfolio](https://mohamedelhaddioui.netlify.app/) · [E-mail](mailto:mohamedelhaddiouioffcile@gmail.com)

![Python](https://img.shields.io/badge/python-3.11+-blue)
![Node](https://img.shields.io/badge/node-20+-green)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![License](https://img.shields.io/badge/license-private-lightgrey)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Mohamed%20El%20Haddioui-0A66C2?logo=linkedin&logoColor=white)](https://www.linkedin.com/in/mohamed-el-haddioui-ba8ba8170/)
[![Portfolio](https://img.shields.io/badge/Portfolio-netlify.app-00C7B7?logo=netlify&logoColor=white)](https://mohamedelhaddioui.netlify.app/)

> The local code runs out of the box. AWS resources are described as infrastructure-as-code, but no cloud deployment is launched automatically.

---

## Table of Contents

- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Quick Start](#quick-start)
- [Web Console](#web-console)
- [Common Commands](#common-commands)
- [API](#api)
- [Batch Training](#batch-training)
- [Drift Monitoring](#drift-monitoring)
- [Docker](#docker)
- [Infrastructure & CI/CD](#infrastructure--cicd)
- [Tests & Validation](#tests--validation)
- [Security & Operations](#security--operations)
- [Documentation](#documentation)
- [Remaining Limitations](#remaining-limitations)
- [Author](#author)

---

## Architecture

The local prototype and the AWS target share the same responsibilities layer by layer:

| Domain | Local implementation | Production equivalent |
|---|---|---|
| Contracts | Versioned Pydantic `TransactionEvent` | Avro / JSON Schema registry |
| Scoring | FastAPI `/v1/score` | SageMaker endpoint or ECS/EKS service |
| Ingestion | JSONL replay | Kinesis Data Streams |
| Streaming | `CheckpointedStreamProcessor` | Flink with checkpoints and watermarks |
| Online features | Atomic `FileFeatureStore` | DynamoDB or SageMaker Feature Store |
| Batch ML | Pandas + logistic regression | Glue/Spark + SageMaker Training |
| Archive | JSONL | S3 + Glue Data Catalog |
| Monitoring | PSI, missing values, JSON metrics | CloudWatch, Model Monitor, Grafana |
| Web console | React + Vite (API or simulation mode) | Deployed internal application |
| Infrastructure | Terraform | AWS S3, Kinesis, DynamoDB, SageMaker, CloudWatch |
| Delivery | GitHub Actions | CI/CD with validation, tests, and image build |

The central constraint: **the online path and the batch path must compute the same features**, respecting point-in-time correctness (no temporal leakage) and idempotency by `transaction_id`. See [`docs/architecture.md`](docs/architecture.md).

## Project Structure

```
├── src/fraud_platform/       # Python backend (installable package)
│   ├── api/                  #   FastAPI: /health, /metrics, /v1/score, /v1/feedback
│   ├── batch/                #   Supervised training (sklearn)
│   ├── contracts/            #   Versioned Pydantic schemas
│   ├── monitoring/           #   Drift (PSI), Prometheus metrics, CLI
│   ├── streaming/            #   Stateful processor with checkpoints
│   ├── features.py           #   Point-in-time sliding windows
│   ├── scoring.py            #   Baseline scorer + artifact-based scorer
│   └── pipeline.py, cli.py   #   Local replay and orchestration
├── frontend/                 # React web console (Vite + TypeScript + Tailwind)
├── tests/                    # pytest suite
├── data/                     # Training and replay fixtures
├── docker/                   # API Dockerfile
├── infra/terraform/          # Reference AWS resources (IaC)
├── docs/                     # Architecture, runbook, validation reports
├── .github/workflows/        # CI (compile, tests, Terraform, Docker)
├── artifacts/                # Generated outputs (not versioned)
├── Makefile                  # make entry points
└── docker-compose.yml        # Local stack (API)
```

> `artifacts/` is working state generated by `make replay` / `make train` / `make monitor`. It is not versioned (see `.gitignore`).

## Quick Start

Prerequisites: Python ≥ 3.11, Node ≥ 20, Docker (optional), Terraform (optional).

```bash
# 1. Clone the repository
git clone https://github.com/MOHAMED-EL-HADDIOUI/Real-Time-Fraud-Detection-Platform-.git
cd Real-Time-Fraud-Detection-Platform-

# 2. Install the backend (editable mode)
pip install -e .

# 3. Start the scoring API
make api
# → http://localhost:8080

# 4. Start the web console (separate terminal)
make ui
# → http://localhost:5173
```

Or everything at once with Docker:

```bash
make compose-up
```

## Web Console

The `frontend/` folder contains a React console (Vite + TypeScript + Tailwind v4) that drives the platform.

- **Score** — submit transactions to `/v1/score`, replay the fixtures from `sample_data.py`, and simulate a continuous event stream.
- **Dashboard** — volume per 30-second bucket, decision mix, score histogram, and a decision feed with feedback labeling to `/v1/feedback`.
- **Two modes** — `API` (real calls with the `x-api-key` header) and `Simulate` (offline reproduction of the `BaselineRiskScorer` rules and the `features.py` windows).

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

The API URL and API key are configured in the console's **Connection** panel. Production build: `npm run build`. The `make ui` and `make ui-build` targets wrap these commands.

## Common Commands

| Target | Description |
|---|---|
| `make install` | Install the backend in editable mode |
| `make api` | Start the FastAPI server on port 8080 |
| `make ui` | Start the web console (dev) on port 5173 |
| `make ui-build` | Production build of the console |
| `make replay` | Local streaming replay → `artifacts/*.jsonl` + `metrics.json` |
| `make train` | Batch training on `data/sample_labeled.jsonl` |
| `make monitor` | PSI drift check on `artifacts/features.jsonl` |
| `make test` | Run the pytest suite |
| `make compile` | Compilation check of `src/` |
| `make compose-up` / `make compose-down` | Local Docker stack |

## API

| Method | Route | Description |
|---|---|---|
| `GET` | `/health` | Status + model version |
| `GET` | `/metrics` | Metrics in Prometheus format |
| `POST` | `/v1/score` | Score a transaction (API key required if `FRAUD_API_KEY` is set) |
| `POST` | `/v1/feedback` | Record a `0`/`1` label for a transaction |

Example request:

```bash
curl -X POST http://localhost:8080/v1/score \
  -H 'content-type: application/json' \
  -H "x-api-key: $FRAUD_API_KEY" \
  -d '{"transaction":{"transaction_id":"curl-001","customer_id":"cust-1","event_time":"2026-01-01T10:00:00Z","amount":42.5,"currency":"EUR","country":"FR","merchant_id":"m-1","channel":"web"}}'
```

Response: `transaction_id`, `fraud_score`, `decision` (`approve`/`review`/`decline`), `model_version`, `latency_ms`. An already-processed `transaction_id` returns `409`.

## Batch Training

The job reads JSONL events containing a transaction and a `0` or `1` label, computes the same temporal features as the online stream, trains a class-calibrated logistic regression, and writes `model.joblib` along with evaluation metrics.

```bash
make train
# or
PYTHONPATH=src python3 -m fraud_platform.batch.train \
  data/sample_labeled.jsonl --artifact-dir artifacts/model
```

> `data/sample_labeled.jsonl` is a demonstration fixture. For a serious evaluation, use a validated business dataset, a strict temporal split, and labels with a documented operational definition.

## Drift Monitoring

```bash
make monitor
# or
fraud-monitor <reference.jsonl> <current.jsonl> --field amount
```

Computes a PSI and returns an `ok` or `alert` status (threshold 0.20), usable by a CI step or an operational collector.

## Docker

The API image is defined in `docker/Dockerfile` (base `python:3.11-slim`, non-root user). The service is orchestrated by `docker-compose.yml` with a health check on `/health`.

```bash
docker compose up --build
```

Non-secret variables are documented in `.env.example`. To enable the API's lightweight authentication, set `FRAUD_API_KEY`. To load the batch model into the API, set `FRAUD_MODEL_PATH=artifacts/model/model.joblib` and `FRAUD_MODEL_VERSION=logistic-v1`.

## Infrastructure & CI/CD

The `infra/terraform` folder defines the reference resources: S3 bucket, Kinesis stream, DynamoDB table, SageMaker model, and CloudWatch log group. Sensitive variables (SageMaker IAM role, ECR image, model URI) are injected by the deployment environment.

The workflow `.github/workflows/ci.yml` compiles the code, runs the tests, validates Terraform, checks the frontend build, and builds the Docker image. Terraform must be installed on the CI runner to execute the infrastructure commands.

## Tests & Validation

```bash
make test
```

The suite covers API contracts, duplicate handling, point-in-time correctness, the feature store, replay checkpoints, monitoring, HTTP metrics, and API key protection. The last validated run contains **9 passing tests**. See [`docs/final-validation-report.md`](docs/final-validation-report.md).

## Security & Operations

In production: least privilege on IAM roles, encryption at rest and in transit, logs without unnecessary personal data, stable event partitioning, durable checkpoints, backward-compatible schemas, and retention of the exact model and feature version with every decision.

The decision threshold must not be chosen on accuracy alone: it should be calibrated according to the cost of false positives, the cost of missed fraud, manual review capacity, and the maximum acceptable latency. See [`docs/operations-runbook.md`](docs/operations-runbook.md).

## Documentation

| Document | Content |
|---|---|
| [`docs/architecture.md`](docs/architecture.md) | Reference architecture, contracts, build order |
| [`docs/project-overview.md`](docs/project-overview.md) | Functional overview |
| [`docs/operations-runbook.md`](docs/operations-runbook.md) | Operations and threshold procedures |
| [`docs/completeness-matrix.md`](docs/completeness-matrix.md) | Capabilities validated locally vs. externally |
| [`docs/final-validation-report.md`](docs/final-validation-report.md) | Final validation report |
| [`docs/audit-multidisciplinaire.docx`](docs/audit-multidisciplinaire.docx) | Multidisciplinary audit report |

## Remaining Limitations

This version does not deploy AWS and does not actually connect to Kinesis or SageMaker from the sandbox. Terraform contains an IAM role reference, storage resources, a SageMaker endpoint, and alarms. The local processor assumes a reasonably ordered stream; Flink will need watermarks and an explicit late-event strategy. The trained model is usable by the API via `FRAUD_MODEL_PATH`, but a model registry, business calibration, canary releases, and automated rollback remain production validations.

---

## Author

**Mohamed El Haddioui** — design and development of the platform.

| Contact | Link |
|---|---|
| 💼 LinkedIn | [linkedin.com/in/mohamed-el-haddioui-ba8ba8170](https://www.linkedin.com/in/mohamed-el-haddioui-ba8ba8170/) |
| ✉️ E-mail | [mohamedelhaddiouioffcile@gmail.com](mailto:mohamedelhaddiouioffcile@gmail.com) |
| 🌐 Portfolio | [mohamedelhaddioui.netlify.app](https://mohamedelhaddioui.netlify.app/) |
| 🐙 GitHub | [github.com/MOHAMED-EL-HADDIOUI](https://github.com/MOHAMED-EL-HADDIOUI) |

> ⭐ If this project is useful to you, feel free to leave a star on the repository.
