"""Inference with trained models, including confidence / uncertainty where justified."""
from __future__ import annotations

import io

import joblib
import numpy as np
import pandas as pd

from app.core.storage import cached_artifact, save_file
from app.engines.ml.trainer import TrainingError, _json_val, prepare_frame


def save_artifact(artifact: dict, key: str) -> str:
    """Serialize a trained model and store it (R2 or local disk). Returns the storage key."""
    buf = io.BytesIO()
    joblib.dump(artifact, buf)
    return save_file(key, buf.getvalue(), "application/octet-stream")


def load_artifact(stored: str | None) -> dict:
    if not stored:
        raise TrainingError("This model has no saved file; retrain the model")
    try:
        return cached_artifact(stored, lambda data: joblib.load(io.BytesIO(data)))
    except FileNotFoundError:
        raise TrainingError("Model artifact file is missing; retrain the model")


def predict(artifact: dict, df: pd.DataFrame, max_rows: int = 10_000) -> tuple[list[dict], dict]:
    spec = artifact["spec"]
    task = spec["task"]
    if task == "forecast":
        raise TrainingError("Use the forecast endpoint for forecasting models")
    if len(df) > max_rows:
        raise TrainingError(f"At most {max_rows} rows can be scored per request")
    pipe = artifact["pipeline"]
    X = prepare_frame(df, spec)
    rows_out: list[dict] = []
    inputs = [{c: _json_val(df.iloc[i][c]) for c in spec["raw_features"]} for i in range(len(df))]

    if task == "classification":
        pred = pipe.predict(X)
        proba = pipe.predict_proba(X) if hasattr(pipe, "predict_proba") else None
        classes = [str(c) for c in pipe.classes_]
        for i, p in enumerate(pred):
            r = {"row": i, "input": inputs[i], "prediction": str(p)}
            if proba is not None:
                r["confidence"] = round(float(proba[i].max()), 4)
                r["probabilities"] = {c: round(float(v), 4) for c, v in zip(classes, proba[i])}
            rows_out.append(r)
        dist = pd.Series(pred).astype(str).value_counts()
        summary = {"task": task, "rows": len(df), "prediction_distribution": {k: int(v) for k, v in dist.items()},
                   "mean_confidence": round(float(proba.max(axis=1).mean()), 4) if proba is not None else None,
                   "uncertainty_method": "class probability from the model's predict_proba"}
    elif task == "regression":
        pred = pipe.predict(X)
        model = pipe.named_steps["model"]
        lower = upper = None
        method = None
        if hasattr(model, "estimators_") and model.__class__.__name__ == "RandomForestRegressor":
            Xt = pipe.named_steps["prep"].transform(X)
            per_tree = np.stack([t.predict(Xt) for t in model.estimators_])
            # Combine ensemble spread with irreducible error from held-out residuals.
            res = artifact.get("residual_std") or 0.0
            sd = np.sqrt(per_tree.std(axis=0) ** 2 + res ** 2)
            lower, upper = pred - 1.96 * sd, pred + 1.96 * sd
            method = "approx. 95% interval: tree-ensemble spread combined with held-out residual std"
        elif artifact.get("residual_std"):
            sd = artifact["residual_std"]
            lower, upper = pred - 1.96 * sd, pred + 1.96 * sd
            method = "approx. 95% interval from held-out residual standard deviation"
        for i, p in enumerate(pred):
            r = {"row": i, "input": inputs[i], "prediction": round(float(p), 4)}
            if lower is not None:
                r["lower"] = round(float(lower[i]), 4)
                r["upper"] = round(float(upper[i]), 4)
            rows_out.append(r)
        summary = {"task": task, "rows": len(df), "mean_prediction": round(float(np.mean(pred)), 4),
                   "min_prediction": round(float(np.min(pred)), 4), "max_prediction": round(float(np.max(pred)), 4),
                   "uncertainty_method": method}
    elif task == "clustering":
        Xt = pipe.named_steps["prep"].transform(X)
        model = pipe.named_steps["model"]
        labels = model.predict(Xt)
        dists = model.transform(Xt)
        for i, c in enumerate(labels):
            rows_out.append({"row": i, "input": inputs[i], "prediction": int(c),
                             "distance_to_centroid": round(float(dists[i, c]), 4)})
        summary = {"task": task, "rows": len(df),
                   "cluster_counts": {str(k): int(v) for k, v in pd.Series(labels).value_counts().items()}}
    else:  # anomaly
        Xt = pipe.named_steps["prep"].transform(X)
        model = pipe.named_steps["model"]
        flags = model.predict(Xt) == -1
        scores = -model.score_samples(Xt)
        for i in range(len(df)):
            rows_out.append({"row": i, "input": inputs[i], "prediction": "anomaly" if flags[i] else "normal",
                             "anomaly_score": round(float(scores[i]), 4)})
        summary = {"task": task, "rows": len(df), "anomalies": int(flags.sum()),
                   "anomaly_rate": round(float(flags.mean()), 4)}
    return rows_out, summary
