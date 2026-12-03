"""FraudGuard FastAPI application."""

import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

log = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from src.api.fraud_service import FraudDetectionService
from src.api.schemas import (
    AlertListResponse,
    AlertResponse,
    AlertUpdate,
    ModelInfo,
    PredictRequest,
    PredictResponse,
    ScoredTransaction,
    StatsResponse,
)
from src.db.database import AlertDatabase

MODELS_DIR = PROJECT_ROOT / "models"
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "alerts.db"

_service: Optional[FraudDetectionService] = None
_db: Optional[AlertDatabase] = None
_sample_stats: Optional[dict] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _service, _db
    log.info("Starting FraudGuard API ...")
    _db = AlertDatabase(DB_PATH)
    log.info("Database connected: %s", DB_PATH)

    if FraudDetectionService.model_available(MODELS_DIR):
        _service = FraudDetectionService(
            model_path=MODELS_DIR / "best_model.joblib",
            feature_names_path=MODELS_DIR / "feature_names.json",
            graph_features_path=DATA_DIR / "processed" / "graph_features.parquet",
        )
        log.info("Model loaded: %s", MODELS_DIR / "best_model.joblib")
    else:
        log.warning("No trained model found in %s", MODELS_DIR)

    sample_path = DATA_DIR / "processed" / "dashboard_sample.parquet"
    if sample_path.exists() and _service and _db.count_alerts() == 0:
        log.info("Seeding alerts from sample ...")
        _seed_alerts_from_sample(sample_path)
        log.info("Seeded %d alerts", _db.count_alerts())

    log.info("API ready")
    yield
    log.info("Shutting down API")
    _service = None
    _db = None


def _seed_alerts_from_sample(sample_path: Path) -> None:
    df = pd.read_parquet(sample_path)
    scored = _service.score_transactions(df) if "ml_score" not in df.columns else df
    alerts_df = _service.get_alerts(scored)
    if not alerts_df.empty:
        records = alerts_df.to_dict("records")
        for r in records:
            r["timestamp"] = str(r.get("timestamp", ""))
        _db.insert_alerts(records)


app = FastAPI(
    title="FraudGuard API",
    description="API de detection de fraude bancaire",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "model_loaded": _service is not None,
    }


@app.post("/predict", response_model=PredictResponse)
async def predict(req: PredictRequest):
    if _service is None:
        raise HTTPException(503, "Model not loaded. Train the model first.")

    log.info("POST /predict — %d transaction(s)", len(req.transactions))
    df = pd.DataFrame([t.model_dump() for t in req.transactions])
    scored = _service.score_transactions(df)
    n_risky = int((scored["risk_level"] != "FAIBLE").sum())
    log.info("Scored %d transactions (%d risky)", len(scored), n_risky)

    items = [
        ScoredTransaction(
            step=int(row["step"]),
            type=str(row["type"]),
            amount=float(row["amount"]),
            nameOrig=str(row["nameOrig"]),
            nameDest=str(row["nameDest"]),
            ml_score=float(row["ml_score"]),
            risk_level=str(row["risk_level"]),
        )
        for _, row in scored.iterrows()
    ]

    alerts_df = _service.get_alerts(scored)
    if not alerts_df.empty:
        records = alerts_df.to_dict("records")
        for r in records:
            r["timestamp"] = str(r.get("timestamp", ""))
        _db.insert_alerts(records)

    return PredictResponse(count=len(items), scored_transactions=items)


@app.get("/alerts", response_model=AlertListResponse)
async def list_alerts(
    risk_level: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    filters = {}
    if risk_level:
        filters["risk_level"] = risk_level
    if status:
        filters["status"] = status
    rows = _db.get_alerts(filters=filters or None, limit=limit, offset=offset)
    total = _db.count_alerts(filters=filters or None)
    return AlertListResponse(total=total, alerts=[AlertResponse(**r) for r in rows])


@app.get("/alerts/{alert_id}", response_model=AlertResponse)
async def get_alert(alert_id: str):
    row = _db.get_alert(alert_id)
    if not row:
        raise HTTPException(404, f"Alert {alert_id} not found")
    return AlertResponse(**row)


@app.patch("/alerts/{alert_id}", response_model=AlertResponse)
async def update_alert(alert_id: str, body: AlertUpdate):
    existing = _db.get_alert(alert_id)
    if not existing:
        raise HTTPException(404, f"Alert {alert_id} not found")

    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        return AlertResponse(**existing)

    _db.update_alert(alert_id, updates)
    updated = _db.get_alert(alert_id)
    log.info("PATCH /alerts/%s — updated: %s", alert_id, list(updates.keys()))
    return AlertResponse(**updated)


@app.get("/model/info", response_model=ModelInfo)
async def model_info():
    if _service is None:
        raise HTTPException(503, "Model not loaded")
    info = _service.get_model_info()
    return ModelInfo(**{k: info.get(k) for k in ModelInfo.model_fields})


@app.get("/stats", response_model=StatsResponse)
async def stats():
    global _sample_stats
    db_stats = _db.get_stats()

    if _sample_stats is None:
        sample_path = DATA_DIR / "processed" / "dashboard_sample.parquet"
        if sample_path.exists():
            df = pd.read_parquet(sample_path, columns=["isFraud"])
            _sample_stats = {"total": len(df), "fraud": int(df["isFraud"].sum())}
        else:
            _sample_stats = {"total": 0, "fraud": 0}

    total_tx = _sample_stats["total"]
    fraud_count = _sample_stats["fraud"]

    return StatsResponse(
        total_transactions=total_tx,
        fraud_count=fraud_count,
        fraud_rate=round(fraud_count / max(total_tx, 1), 4),
        alerts_total=db_stats["total"],
        alerts_by_status=db_stats["by_status"],
        alerts_by_risk=db_stats["by_risk"],
    )
