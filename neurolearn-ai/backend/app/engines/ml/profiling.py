"""Dataset loading and profiling."""
from __future__ import annotations

import io
import json
import re

import numpy as np
import pandas as pd

MAX_ROWS = 200_000


def read_table(data: bytes, filename: str) -> pd.DataFrame:
    name = filename.lower()
    if name.endswith(".json"):
        df = pd.read_json(io.BytesIO(data))
    else:
        text = None
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        df = pd.read_csv(io.StringIO(text or ""), sep=None, engine="python")
    df.columns = [str(c).strip() for c in df.columns]
    if df.empty or len(df.columns) == 0:
        raise ValueError("The dataset has no rows or columns")
    if len(df) > MAX_ROWS:
        raise ValueError(f"Dataset too large ({len(df)} rows). Maximum is {MAX_ROWS} rows.")
    return df


_ID_NAME = re.compile(r"(^id$|_id$|^id_|uuid|identifier)", re.I)


def column_kind(s: pd.Series) -> str:
    n = len(s)
    nun = s.nunique(dropna=True)
    if pd.api.types.is_bool_dtype(s):
        return "categorical"
    if pd.api.types.is_numeric_dtype(s):
        if _ID_NAME.search(str(s.name)) and nun > 0.95 * n:
            return "id"
        return "numeric"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "datetime"
    sample = s.dropna().astype(str).head(50)
    if len(sample) and _looks_like_dates(sample):
        return "datetime"
    if nun > 0.95 * n and n > 20:
        return "id"
    if nun <= max(50, int(0.05 * n)):
        return "categorical"
    avg_words = sample.str.split().str.len().mean() if len(sample) else 0
    return "text" if avg_words and avg_words > 4 else "high_cardinality"


def _looks_like_dates(sample: pd.Series) -> bool:
    if not sample.str.contains(r"\d{1,4}[-/.]\d{1,2}(?:[-/.]\d{1,4})?").mean() > 0.8:
        return False
    parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
    return parsed.notna().mean() > 0.8


def profile(df: pd.DataFrame) -> dict:
    cols = []
    for c in df.columns:
        s = df[c]
        kind = column_kind(s)
        info = {
            "name": c,
            "kind": kind,
            "dtype": str(s.dtype),
            "missing": int(s.isna().sum()),
            "unique": int(s.nunique(dropna=True)),
            "sample": [str(v) for v in s.dropna().head(3).tolist()],
        }
        if kind == "numeric":
            info.update(min=_f(s.min()), max=_f(s.max()), mean=_f(s.mean()), std=_f(s.std()))
        elif kind == "categorical":
            info["top_values"] = {str(k): int(v) for k, v in s.astype(str).value_counts().head(8).items()}
        cols.append(info)
    numeric = [c["name"] for c in cols if c["kind"] == "numeric"]
    categorical = [c["name"] for c in cols if c["kind"] == "categorical"]
    datetimes = [c["name"] for c in cols if c["kind"] == "datetime"]
    suggestions = []
    if categorical:
        suggestions.append({"task": "classification", "targets": categorical})
    if numeric:
        suggestions.append({"task": "regression", "targets": numeric})
    if len(numeric) >= 2:
        suggestions.append({"task": "clustering"})
        suggestions.append({"task": "anomaly"})
    if datetimes and numeric:
        suggestions.append({"task": "forecast", "date_columns": datetimes, "targets": numeric})
    return {"rows": int(len(df)), "columns": cols, "suggestions": suggestions,
            "preview": json.loads(df.head(8).to_json(orient="records", date_format="iso"))}


def _f(v) -> float | None:
    try:
        v = float(v)
        return None if np.isnan(v) else round(v, 6)
    except (TypeError, ValueError):
        return None
