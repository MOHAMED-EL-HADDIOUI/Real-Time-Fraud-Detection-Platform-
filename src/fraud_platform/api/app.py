from __future__ import annotations

import hashlib
import json
import logging
import typing
from contextlib import asynccontextmanager
import uuid
from pathlib import Path
from time import perf_counter

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from ..config import settings
from ..contracts.schemas import FeedbackEvent, ScoreRequest, ScoreResponse
from ..decisions import DecisionStore
from ..features import StatefulFeatureProcessor
from ..feedback import FeedbackStore
from ..models import Transaction
from ..monitoring.metrics import registry
from ..scoring import ArtifactRiskScorer, BaselineRiskScorer

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

_processor = StatefulFeatureProcessor()
if settings.model_path and Path(settings.model_path).exists():
    _scorer = ArtifactRiskScorer(Path(settings.model_path), model_version=settings.model_version)
else:
    _scorer = BaselineRiskScorer(model_version=settings.model_version)
_feedback_store = FeedbackStore(Path(settings.feedback_path))
_decision_store = DecisionStore(Path(settings.decisions_path))


def _authorize(api_key: str | None) -> None:
    if settings.api_key == "":
        raise HTTPException(status_code=401, detail="api key required")
    if api_key != settings.api_key:
        raise HTTPException(status_code=401, detail="invalid api key")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> typing.AsyncGenerator[None, None]:
    # Startup: verify model artifact manifest integrity
    if settings.model_path and Path(settings.model_path).exists():
        model_path = Path(settings.model_path)
        model_sha256 = hashlib.sha256(model_path.read_bytes()).hexdigest()
        manifest_path = model_path.parent / "manifest.json"
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest.get("sha256") != model_sha256:
                logger.error(
                    "model_manifest_mismatch",
                    extra={"expected": manifest.get("sha256"), "actual": model_sha256, "model_path": str(model_path)},
                )
                raise RuntimeError("Model artifact manifest mismatch - refusing to start")
        logger.info("model_verified", extra={"model_path": settings.model_path, "model_version": _scorer.model_version})
    else:
        logger.warning("no_model_path_configured", extra={"model_version": _scorer.model_version})
    yield


app = FastAPI(title="Fraud Detection Scoring API", version="1.0.0", lifespan=lifespan)


@app.middleware("http")
async def add_request_id(request: Request, call_next) -> JSONResponse:
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    logger.info("request_start", extra={"request_id": request_id, "path": request.url.path})
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    logger.info("request_end", extra={"request_id": request_id, "path": request.url.path, "status": response.status_code})
    return response


@app.exception_handler(HTTPException)
async def standardized_http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    logger.warning(
        "http_exception",
        extra={"request_id": getattr(request.state, "request_id", "unknown"), "path": request.url.path, "status": exc.status_code, "detail": exc.detail},
    )
    return JSONResponse(
        content={
            "error": exc.detail,
            "message": exc.detail,
            "path": request.url.path,
            "status_code": exc.status_code,
            "request_id": getattr(request.state, "request_id", "unknown"),
        },
        status_code=exc.status_code,
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "model_version": _scorer.model_version}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    return registry.prometheus()


@app.post("/v1/score", response_model=ScoreResponse)
def score(request: ScoreRequest, x_api_key: str | None = Header(default=None)) -> ScoreResponse:
    _authorize(x_api_key)
    started = perf_counter()
    transaction = Transaction.from_dict(request.transaction.model_dump())
    features = _processor.process(transaction)
    if features is None:
        registry.increment("fraud_duplicate_transactions_total")
        raise HTTPException(status_code=409, detail="duplicate transaction_id")
    decision = _scorer.score(features)
    _decision_store.record(decision)
    registry.increment("fraud_score_requests_total")
    registry.increment("fraud_decisions_persisted_total")
    registry.increment(f"fraud_decisions_total{{decision=\"{decision.decision}\"}}")
    registry.set_gauge("fraud_last_score", decision.fraud_score)
    return ScoreResponse(
        transaction_id=decision.transaction_id,
        fraud_score=decision.fraud_score,
        decision=decision.decision,
        model_version=decision.model_version,
        latency_ms=round((perf_counter() - started) * 1000, 4),
    )


@app.post("/v1/feedback")
def feedback(event: FeedbackEvent, x_api_key: str | None = Header(default=None)) -> dict[str, str]:
    _authorize(x_api_key)
    _feedback_store.record(event.transaction_id, event.label, event.observed_at.isoformat())
    registry.increment("fraud_feedback_events_total")
    return {"status": "accepted", "transaction_id": event.transaction_id}