"""Time-series forecasting: Ridge regression on a linear trend plus Fourier seasonality terms.

Evaluated on the most recent 20% of periods (a chronological hold-out) and compared with a
naive "last value" baseline. Prediction intervals use the hold-out residual spread.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error

from app.engines.ml.trainer import TrainingError, _r

_SEASON = {"D": [7, 365.25], "W": [52.18], "M": [12], "Q": [4], "H": [24, 168], "Y": []}


def _freq_code(idx: pd.DatetimeIndex) -> str:
    f = pd.infer_freq(idx) if len(idx) >= 3 else None
    if f:
        f = f.upper()
        for code in ("H", "D", "W", "M", "Q", "Y", "A"):
            if f.startswith(code) or (code == "M" and f.startswith("MS")):
                return "Y" if code == "A" else code
    days = np.median(np.diff(idx.values).astype("timedelta64[h]").astype(float)) / 24 if len(idx) > 1 else 1
    if days < 0.5:
        return "H"
    if days < 3:
        return "D"
    if days < 10:
        return "W"
    if days < 45:
        return "M"
    if days < 120:
        return "Q"
    return "Y"


_OFFSET = {"H": "h", "D": "D", "W": "W", "M": "MS", "Q": "QS", "Y": "YS"}


def _features(t: np.ndarray, periods: list[float], order: int = 3) -> np.ndarray:
    cols = [t]
    for p in periods:
        for k in range(1, order + 1):
            cols.append(np.sin(2 * np.pi * k * t / p))
            cols.append(np.cos(2 * np.pi * k * t / p))
    return np.column_stack(cols)


def prepare_series(df: pd.DataFrame, date_col: str, target: str, aggregation: str = "sum") -> tuple[pd.Series, str]:
    if date_col not in df.columns or target not in df.columns:
        raise TrainingError("Date column and target column must exist in the dataset")
    d = pd.DataFrame({"date": pd.to_datetime(df[date_col], errors="coerce", format="mixed"),
                      "y": pd.to_numeric(df[target], errors="coerce")}).dropna()
    if len(d) < 8:
        raise TrainingError("At least 8 valid (date, value) rows are required for forecasting")
    freq = _freq_code(pd.DatetimeIndex(d["date"].sort_values().unique()))
    rule = _OFFSET[freq]
    agg = "mean" if aggregation == "mean" else "sum"
    series = d.set_index("date")["y"].resample(rule).agg(agg)
    series = series.interpolate(limit_direction="both")
    if len(series) < 8:
        raise TrainingError("Not enough distinct periods after aggregation (need at least 8)")
    return series, freq


def train_forecast(df: pd.DataFrame, date_col: str, target: str, horizon: int = 12,
                   aggregation: str = "sum", alpha: float = 1.0) -> tuple[dict, dict]:
    t0 = time.perf_counter()
    series, freq = prepare_series(df, date_col, target, aggregation)
    n = len(series)
    periods = [p for p in _SEASON[freq] if n >= 2 * p] or []
    t = np.arange(n, dtype=float)
    X = _features(t, periods)
    y = series.to_numpy()

    split = max(int(n * 0.8), n - max(3, int(n * 0.2)))
    split = min(split, n - 3)
    model = Ridge(alpha=alpha).fit(X[:split], y[:split])
    pred_test = model.predict(X[split:])
    naive = np.full(n - split, y[split - 1])
    resid = y[split:] - pred_test
    mae = mean_absolute_error(y[split:], pred_test)
    rmse = float(np.sqrt(mean_squared_error(y[split:], pred_test)))
    nz = y[split:] != 0
    metrics = {
        "task": "forecast", "algorithm": "ridge_seasonal", "frequency": freq, "periods": n,
        "seasonal_periods": periods, "aggregation": aggregation, "date_column": date_col, "target": target,
        "test_periods": int(n - split), "evaluation": "chronological hold-out of the most recent periods",
        "mae": _r(mae), "rmse": _r(rmse),
        "mape": _r(float(np.mean(np.abs(resid[nz] / y[split:][nz]))) * 100) if nz.any() else None,
        "baseline_mae": _r(mean_absolute_error(y[split:], naive)),
        "baseline_rmse": _r(float(np.sqrt(mean_squared_error(y[split:], naive)))),
    }
    # Refit on all data for forecasting
    final = Ridge(alpha=alpha).fit(X, y)
    resid_std = float(np.std(np.concatenate([resid, y[:split] - model.predict(X[:split])]), ddof=1))
    fitted = final.predict(X)
    metrics["residual_std"] = _r(resid_std)
    metrics["history"] = [{"date": d.strftime("%Y-%m-%d"), "actual": _r(a), "fitted": _r(f)}
                          for d, a, f in zip(series.index, y, fitted)][-400:]
    metrics["test_predictions"] = [{"date": d.strftime("%Y-%m-%d"), "actual": _r(a), "predicted": _r(p)}
                                   for d, a, p in zip(series.index[split:], y[split:], pred_test)]
    artifact = {"model": final, "spec": {"task": "forecast", "frequency": freq, "periods": periods, "n": n,
                                         "last_date": series.index[-1].isoformat(), "residual_std": resid_std,
                                         "target": target, "date_column": date_col, "aggregation": aggregation}}
    metrics["forecast"] = forecast(artifact, horizon)
    metrics["training_seconds"] = round(time.perf_counter() - t0, 3)
    return artifact, metrics


def forecast(artifact: dict, horizon: int = 12) -> list[dict]:
    spec = artifact["spec"]
    horizon = int(max(1, min(horizon, 365)))
    n = spec["n"]
    t = np.arange(n, n + horizon, dtype=float)
    pred = artifact["model"].predict(_features(t, spec["periods"]))
    dates = pd.date_range(pd.Timestamp(spec["last_date"]), periods=horizon + 1, freq=_OFFSET[spec["frequency"]])[1:]
    sd = spec["residual_std"]
    # Uncertainty grows mildly with distance from the last observation.
    widen = np.sqrt(1 + np.arange(1, horizon + 1) / max(n, 1))
    return [{"date": d.strftime("%Y-%m-%d"), "forecast": _r(p), "lower": _r(p - 1.96 * sd * w),
             "upper": _r(p + 1.96 * sd * w)} for d, p, w in zip(dates, pred, widen)]
