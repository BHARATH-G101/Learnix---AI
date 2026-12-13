"""Machine learning: datasets, training, evaluation, predictions and forecasting."""
from __future__ import annotations

import time
import uuid
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.serializers import dataset_out, model_out, prediction_out
from app.core.config import get_settings
from app.core.paths import resolve_stored, to_stored
from app.core.database import get_db
from app.core.deps import get_current_user, require_analyst
from app.db.models import Dataset, MLModel, PredictionRun, User
from app.engines.ml import forecasting
from app.engines.ml.predictor import load_artifact, predict, save_artifact
from app.engines.ml.profiling import profile, read_table
from app.engines.ml.trainer import ALGORITHM_LABELS, ALGORITHMS, TrainingError, train
from app.schemas import CompareIn, ForecastIn, ForecastTrainIn, PredictIn, TrainIn
from app.services.logs import record_activity, record_audit

router = APIRouter(prefix="/api/ml", tags=["machine-learning"])


def _load_df(ds: Dataset) -> pd.DataFrame:
    return read_table(resolve_stored(ds.stored_path).read_bytes(), ds.filename)


def _get_dataset(db: Session, dataset_id: int) -> Dataset:
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(404, "Dataset not found")
    return ds


def _get_model(db: Session, model_id: int) -> MLModel:
    m = db.get(MLModel, model_id)
    if m is None:
        raise HTTPException(404, "Model not found")
    return m


@router.get("/algorithms")
def algorithms(_: User = Depends(get_current_user)):
    out = {task: [{"id": a, "label": ALGORITHM_LABELS.get(a, a)} for a in algos] for task, algos in ALGORITHMS.items()}
    out["forecast"] = [{"id": "ridge_seasonal", "label": ALGORITHM_LABELS["ridge_seasonal"]}]
    return out


# ------------------------------------------------------------------ datasets
@router.post("/datasets", status_code=201)
async def upload_dataset(request: Request, file: UploadFile = File(...), name: str | None = Form(None),
                         user: User = Depends(require_analyst), db: Session = Depends(get_db)):
    s = get_settings()
    fname = Path(file.filename or "dataset.csv").name
    if Path(fname).suffix.lower() not in (".csv", ".json"):
        raise HTTPException(400, "Datasets must be CSV or JSON files")
    data = await file.read(s.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(400, f"File exceeds the {s.max_upload_mb} MB limit")
    if not data.strip():
        raise HTTPException(400, "The file is empty")
    try:
        df = read_table(data, fname)
        prof = profile(df)
    except Exception as exc:
        raise HTTPException(400, f"Could not read dataset: {exc}")
    path = s.dataset_dir / f"{uuid.uuid4().hex}{Path(fname).suffix.lower()}"
    path.write_bytes(data)
    ds = Dataset(name=(name or Path(fname).stem)[:200], filename=fname, stored_path=to_stored(path), rows=len(df),
                 profile=prof, uploaded_by=user.id)
    db.add(ds)
    db.commit()
    db.refresh(ds)
    record_audit(db, "dataset.upload", user_id=user.id, request=request, resource="dataset", resource_id=ds.id)
    return dataset_out(ds)


@router.get("/datasets")
def list_datasets(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [dataset_out(d) for d in db.scalars(select(Dataset).order_by(Dataset.created_at.desc()))]


@router.get("/datasets/{dataset_id}")
def get_dataset(dataset_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return dataset_out(_get_dataset(db, dataset_id))


@router.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: int, request: Request, user: User = Depends(require_analyst),
                   db: Session = Depends(get_db)):
    ds = _get_dataset(db, dataset_id)
    resolve_stored(ds.stored_path).unlink(missing_ok=True)
    db.delete(ds)
    db.commit()
    record_audit(db, "dataset.delete", user_id=user.id, request=request, resource="dataset", resource_id=dataset_id)


# ------------------------------------------------------------------ training
def _train_and_store(db: Session, ds: Dataset, df: pd.DataFrame, user: User, task: str, algorithm: str,
                     target: str | None, features: list[str] | None, params: dict | None, name: str | None) -> MLModel:
    m = MLModel(name=(name or f"{ALGORITHM_LABELS.get(algorithm, algorithm)} - {target or ds.name}")[:200],
                dataset_id=ds.id, task=task, algorithm=algorithm, target=target, features=features or [],
                params=params or {}, status="training", created_by=user.id)
    db.add(m)
    db.commit()
    try:
        artifact, metrics = train(df, task, algorithm, target, features, params)
        path = get_settings().model_dir / f"model_{m.id}.joblib"
        save_artifact(artifact, path)
        m.artifact_path = to_stored(path)
        m.metrics = metrics
        m.features = metrics.get("features_used", [])
        m.training_seconds = metrics.get("training_seconds")
        m.status = "ready"
        db.commit()
        headline = _headline(task, metrics)
        record_activity(db, "model_trained", f"Trained {m.name} on '{ds.name}' ({headline})", user_id=user.id,
                        details={"model_id": m.id, "task": task, "algorithm": algorithm})
    except TrainingError as exc:
        m.status, m.error = "failed", str(exc)
        db.commit()
        record_activity(db, "error", f"Training failed for {m.name}: {exc}", level="error", user_id=user.id,
                        details={"model_id": m.id})
    except Exception as exc:  # unexpected sklearn/data errors
        m.status, m.error = "failed", f"{type(exc).__name__}: {exc}"[:2000]
        db.commit()
        record_activity(db, "error", f"Training failed for {m.name}: {exc}", level="error", user_id=user.id,
                        details={"model_id": m.id})
    return m


def _headline(task: str, m: dict) -> str:
    if task == "classification":
        return f"accuracy {m.get('accuracy')}, F1 {m.get('f1')}"
    if task == "regression":
        return f"R² {m.get('r2')}, RMSE {m.get('rmse')}"
    if task == "clustering":
        return f"{m.get('n_clusters')} clusters, silhouette {m.get('silhouette')}"
    if task == "anomaly":
        return f"{m.get('anomalies')} anomalies ({m.get('anomaly_rate')})"
    return f"MAE {m.get('mae')}"


@router.post("/train", status_code=201)
def train_model(body: TrainIn, request: Request, user: User = Depends(require_analyst), db: Session = Depends(get_db)):
    ds = _get_dataset(db, body.dataset_id)
    df = _load_df(ds)
    m = _train_and_store(db, ds, df, user, body.task, body.algorithm, body.target, body.features, body.params, body.name)
    record_audit(db, "model.train", user_id=user.id, request=request, resource="ml_model", resource_id=m.id)
    if m.status == "failed":
        raise HTTPException(422, {"message": m.error, "model": model_out(m)})
    return model_out(m)


@router.post("/compare", status_code=201)
def compare_models(body: CompareIn, request: Request, user: User = Depends(require_analyst),
                   db: Session = Depends(get_db)):
    ds = _get_dataset(db, body.dataset_id)
    df = _load_df(ds)
    algos = body.algorithms or [a for a in ALGORITHMS[body.task] if a not in ("svm", "svr")]
    results = []
    for a in algos:
        if a not in ALGORITHMS[body.task]:
            raise HTTPException(400, f"Unknown algorithm '{a}' for {body.task}")
        results.append(_train_and_store(db, ds, df, user, body.task, a, body.target, body.features, None, None))
    record_audit(db, "model.compare", user_id=user.id, request=request, details={"models": [m.id for m in results]})
    return [model_out(m, include_heavy=False) for m in results]


@router.post("/forecast/train", status_code=201)
def train_forecast(body: ForecastTrainIn, request: Request, user: User = Depends(require_analyst),
                   db: Session = Depends(get_db)):
    ds = _get_dataset(db, body.dataset_id)
    df = _load_df(ds)
    m = MLModel(name=(body.name or f"Forecast - {body.target}")[:200], dataset_id=ds.id, task="forecast",
                algorithm="ridge_seasonal", target=body.target, features=[body.date_column],
                params={"horizon": body.horizon, "aggregation": body.aggregation}, status="training",
                created_by=user.id)
    db.add(m)
    db.commit()
    try:
        artifact, metrics = forecasting.train_forecast(df, body.date_column, body.target, body.horizon, body.aggregation)
        path = get_settings().model_dir / f"model_{m.id}.joblib"
        save_artifact(artifact, path)
        m.artifact_path, m.metrics, m.status = to_stored(path), metrics, "ready"
        m.training_seconds = metrics["training_seconds"]
        db.commit()
        record_activity(db, "model_trained", f"Trained forecast model for '{body.target}' on '{ds.name}' "
                        f"(hold-out MAE {metrics['mae']} vs naive {metrics['baseline_mae']})",
                        user_id=user.id, details={"model_id": m.id, "task": "forecast"})
    except (TrainingError, ValueError) as exc:
        m.status, m.error = "failed", str(exc)
        db.commit()
        record_activity(db, "error", f"Forecast training failed: {exc}", level="error", user_id=user.id)
        raise HTTPException(422, {"message": str(exc), "model": model_out(m)})
    record_audit(db, "model.train", user_id=user.id, request=request, resource="ml_model", resource_id=m.id)
    return model_out(m)


@router.get("/models")
def list_models(task: str | None = None, dataset_id: int | None = None, _: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    stmt = select(MLModel).order_by(MLModel.created_at.desc(), MLModel.id.desc())
    if task:
        stmt = stmt.where(MLModel.task == task)
    if dataset_id:
        stmt = stmt.where(MLModel.dataset_id == dataset_id)
    return [model_out(m, include_heavy=False) for m in db.scalars(stmt)]


@router.get("/models/{model_id}")
def get_model(model_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return model_out(_get_model(db, model_id))


@router.delete("/models/{model_id}", status_code=204)
def delete_model(model_id: int, request: Request, user: User = Depends(require_analyst), db: Session = Depends(get_db)):
    m = _get_model(db, model_id)
    if m.artifact_path:
        resolve_stored(m.artifact_path).unlink(missing_ok=True)
    db.delete(m)
    db.commit()
    record_audit(db, "model.delete", user_id=user.id, request=request, resource="ml_model", resource_id=model_id)


# ------------------------------------------------------------------ predictions
def _store_run(db: Session, m: MLModel, user: User, n: int, results: list, summary: dict) -> PredictionRun:
    run = PredictionRun(model_id=m.id, input_rows=n, results=results, summary=summary, created_by=user.id)
    db.add(run)
    db.commit()
    db.refresh(run)
    record_activity(db, "prediction", f"Generated {n} predictions with '{m.name}'", user_id=user.id,
                    details={"model_id": m.id, "run_id": run.id})
    return run


def _ready(m: MLModel) -> None:
    if m.status != "ready" or not m.artifact_path:
        raise HTTPException(400, "Model is not ready for predictions")


@router.post("/models/{model_id}/predict")
def predict_rows(model_id: int, body: PredictIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _get_model(db, model_id)
    _ready(m)
    try:
        results, summary = predict(load_artifact(resolve_stored(m.artifact_path)), pd.DataFrame(body.rows))
    except TrainingError as exc:
        raise HTTPException(400, str(exc))
    run = _store_run(db, m, user, len(body.rows), results, summary)
    return prediction_out(run)


@router.post("/models/{model_id}/predict-file")
async def predict_file(model_id: int, file: UploadFile = File(...), user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    m = _get_model(db, model_id)
    _ready(m)
    data = await file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    try:
        df = read_table(data, file.filename or "input.csv")
        results, summary = predict(load_artifact(resolve_stored(m.artifact_path)), df)
    except (TrainingError, ValueError) as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        raise HTTPException(400, f"Could not score file: {exc}")
    run = _store_run(db, m, user, len(df), results, summary)
    return prediction_out(run)


@router.post("/models/{model_id}/forecast")
def run_forecast(model_id: int, body: ForecastIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _get_model(db, model_id)
    _ready(m)
    if m.task != "forecast":
        raise HTTPException(400, "This model is not a forecasting model")
    t0 = time.perf_counter()
    fc = forecasting.forecast(load_artifact(resolve_stored(m.artifact_path)), body.horizon)
    summary = {"task": "forecast", "horizon": body.horizon, "rows": len(fc),
               "mean_forecast": round(sum(r["forecast"] for r in fc) / len(fc), 4),
               "uncertainty_method": "approx. 95% interval from hold-out residual std, widening with horizon",
               "seconds": round(time.perf_counter() - t0, 3)}
    run = _store_run(db, m, user, len(fc), fc, summary)
    return prediction_out(run)


@router.get("/predictions")
def list_predictions(model_id: int | None = None, limit: int = Query(50, ge=1, le=200),
                     _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(PredictionRun).order_by(PredictionRun.created_at.desc()).limit(limit)
    if model_id:
        stmt = stmt.where(PredictionRun.model_id == model_id)
    return [prediction_out(r, include_results=False) for r in db.scalars(stmt)]


@router.get("/predictions/{run_id}")
def get_prediction(run_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(PredictionRun, run_id)
    if r is None:
        raise HTTPException(404, "Prediction run not found")
    return prediction_out(r)
