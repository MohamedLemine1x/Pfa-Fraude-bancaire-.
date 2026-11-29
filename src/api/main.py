"""FraudGuard FastAPI application."""

import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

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


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _service, _db
    _db = AlertDatabase(DB_PATH)

    if FraudDetectionService.model_available(MODELS_DIR):
        _service = FraudDetectionService(
            model_path=MODELS_DIR / "best_model.joblib",
            feature_names_path=MODELS_DIR / "feature_names.json",
            graph_features_path=DATA_DIR / "processed" / "graph_features.parquet",
        )

    sample_path = DATA_DIR / "processed" / "dashboard_sample.parquet"
    if sample_path.exists() and _service and _db.count_alerts() == 0:
        _seed_alerts_from_sample(sample_path)

    yield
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

    df = pd.DataFrame([t.model_dump() for t in req.transactions])
    scored = _service.score_transactions(df)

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
    return AlertResponse(**updated)


@app.get("/model/info", response_model=ModelInfo)
async def model_info():
    if _service is None:
        raise HTTPException(503, "Model not loaded")
    info = _service.get_model_info()
    return ModelInfo(**{k: info.get(k) for k in ModelInfo.model_fields})


@app.get("/stats", response_model=StatsResponse)
async def stats():
    db_stats = _db.get_stats()

    sample_path = DATA_DIR / "processed" / "dashboard_sample.parquet"
    total_tx = 0
    fraud_count = 0
    if sample_path.exists():
        df = pd.read_parquet(sample_path, columns=["isFraud"])
        total_tx = len(df)
        fraud_count = int(df["isFraud"].sum())

    return StatsResponse(
        total_transactions=total_tx,
        fraud_count=fraud_count,
        fraud_rate=round(fraud_count / max(total_tx, 1), 4),
        alerts_total=db_stats["total"],
        alerts_by_status=db_stats["by_status"],
        alerts_by_risk=db_stats["by_risk"],
    )
