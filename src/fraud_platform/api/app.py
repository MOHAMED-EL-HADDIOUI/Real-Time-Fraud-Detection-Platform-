from __future__ import annotations

import hashlib
import json
import logging
import secrets
import typing
import uuid
from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from time import perf_counter

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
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
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
)
logger = logging.getLogger(__name__)

_processor = StatefulFeatureProcessor()
_scorer: BaselineRiskScorer | ArtifactRiskScorer
if settings.model_path and Path(settings.model_path).exists():
    _scorer = ArtifactRiskScorer(Path(settings.model_path), model_version=settings.model_version)
else:
    _scorer = BaselineRiskScorer(model_version=settings.model_version)
_feedback_store = FeedbackStore(Path(settings.feedback_path), fsync=settings.fsync_writes)
_decision_store = DecisionStore(Path(settings.decisions_path), fsync=settings.fsync_writes)


class SlidingWindowRateLimiter:
    """Per-client fixed-window rate limiter (in-memory, single process).

    ``limit`` requests per 60s window per client host; 0 disables limiting.
    Health and metrics endpoints are exempt so probes never get throttled.
    """

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self._lock = Lock()
        self._window_start = perf_counter()
        self._hits: dict[str, int] = defaultdict(int)

    def allow(self, client: str) -> bool:
        if self.limit <= 0:
            return True
        with self._lock:
            now = perf_counter()
            if now - self._window_start >= 60.0:
                self._window_start = now
                self._hits.clear()
            self._hits[client] += 1
            return self._hits[client] <= self.limit


_rate_limiter = SlidingWindowRateLimiter(settings.rate_limit_per_min)


def _authorize(api_key: str | None) -> None:
    # Fail-closed: an unset FRAUD_API_KEY rejects every request.
    if settings.api_key == "":
        raise HTTPException(status_code=401, detail="api key required")
    supplied = (api_key or "").encode("utf-8")
    if not secrets.compare_digest(supplied, settings.api_key.encode("utf-8")):
        raise HTTPException(status_code=401, detail="invalid api key")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> typing.AsyncGenerator[None, None]:
    # Startup: restore duplicate protection from the decision log so a restart
    # does not re-score (and double-count) transactions seen before.
    prior_ids = [str(row["transaction_id"]) for row in _decision_store.decisions()]
    if prior_ids:
        seeded = _processor.seed_seen_ids(prior_ids)
        logger.info("dedup_state_restored", extra={"count": seeded, "source": str(_decision_store.path)})
    # Verify model artifact manifest integrity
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

# The web console (Vite dev server / built SPA) runs on a different origin and
# sends the custom x-api-key header, so browser requests are preflighted.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["content-type", "x-api-key"],
)


@app.middleware("http")
async def add_request_id(request: Request, call_next) -> JSONResponse:
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    logger.info("request_start", extra={"request_id": request_id, "path": request.url.path})
    if request.url.path not in ("/health", "/metrics") and not _rate_limiter.allow(
        request.client.host if request.client else "unknown"
    ):
        logger.warning("rate_limited", extra={"request_id": request_id, "path": request.url.path})
        return JSONResponse(
            content={
                "error": "rate limit exceeded",
                "message": "too many requests",
                "path": request.url.path,
                "status_code": 429,
                "request_id": request_id,
            },
            status_code=429,
        )
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    logger.info("request_end", extra={"request_id": request_id, "path": request.url.path, "status": response.status_code})
    return response


def _error_payload(request: Request, status_code: int, message: str) -> dict[str, object]:
    return {
        "error": message,
        "message": message,
        "path": request.url.path,
        "status_code": status_code,
        "request_id": getattr(request.state, "request_id", "unknown"),
    }


@app.exception_handler(HTTPException)
async def standardized_http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    logger.warning(
        "http_exception",
        extra={"request_id": getattr(request.state, "request_id", "unknown"), "path": request.url.path, "status": exc.status_code, "detail": exc.detail},
    )
    return JSONResponse(content=_error_payload(request, exc.status_code, str(exc.detail)), status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def standardized_validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Same envelope as other errors, so clients only parse one error shape.
    summary = "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in exc.errors()
    )
    logger.warning(
        "validation_error",
        extra={"request_id": getattr(request.state, "request_id", "unknown"), "path": request.url.path, "detail": summary},
    )
    return JSONResponse(content=_error_payload(request, 422, summary), status_code=422)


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
        # Idempotent replay: return the original decision instead of an error,
        # so client retries are always safe. 409 only if the original decision
        # row is unavailable (e.g. the decision log was rotated away).
        prior = _decision_store.find(transaction.transaction_id)
        if prior is not None:
            replay = {
                "transaction_id": str(prior["transaction_id"]),
                "fraud_score": float(prior["fraud_score"]),  # type: ignore[arg-type]
                "decision": str(prior["decision"]),
                "model_version": str(prior["model_version"]),
                "latency_ms": float(prior["latency_ms"]),  # type: ignore[arg-type]
                "duplicate": True,
            }
            try:
                return ScoreResponse.model_validate(replay)
            except ValueError:
                # Stored row failed contract validation — treat as unavailable.
                raise HTTPException(status_code=409, detail="duplicate transaction_id") from None
        raise HTTPException(status_code=409, detail="duplicate transaction_id")
    decision = _scorer.score(features)
    _decision_store.record(decision)
    registry.increment("fraud_score_requests_total")
    registry.increment("fraud_decisions_persisted_total")
    registry.increment(f"fraud_decisions_total{{decision=\"{decision.decision}\"}}")
    registry.set_gauge("fraud_last_score", decision.fraud_score)
    registry.observe("fraud_score_latency_ms", (perf_counter() - started) * 1000)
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
    # Labels must annotate a decision this API actually made; otherwise the
    # retraining set silently fills with unattributable rows.
    if _decision_store.find(event.transaction_id) is None:
        raise HTTPException(status_code=404, detail="unknown transaction_id - no recorded decision")
    _feedback_store.record(event.transaction_id, event.label, event.observed_at.isoformat())
    registry.increment("fraud_feedback_events_total")
    return {"status": "accepted", "transaction_id": event.transaction_id}
