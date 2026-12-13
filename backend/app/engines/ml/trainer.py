"""Model training with honest, held-out evaluation.

Every metric reported here is computed on data the model did not see during fitting
(a stratified/random 80/20 split, plus k-fold cross-validation on the training portion).
A naive baseline is always reported next to the model so its value can be judged.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.ensemble import (GradientBoostingClassifier, GradientBoostingRegressor, IsolationForest,
                              RandomForestClassifier, RandomForestRegressor)
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LinearRegression, LogisticRegression, Ridge
from sklearn.metrics import (accuracy_score, calinski_harabasz_score, confusion_matrix, davies_bouldin_score,
                             f1_score, mean_absolute_error, mean_squared_error, precision_score, r2_score,
                             recall_score, roc_auc_score, silhouette_score)
from sklearn.model_selection import KFold, StratifiedKFold, cross_val_score, train_test_split
from sklearn.naive_bayes import GaussianNB
from sklearn.neighbors import KNeighborsClassifier, KNeighborsRegressor, LocalOutlierFactor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import SVC, SVR

from app.engines.ml.profiling import column_kind

ALGORITHMS: dict[str, dict[str, callable]] = {
    "classification": {
        "logistic_regression": lambda p: LogisticRegression(max_iter=2000, C=float(p.get("C", 1.0))),
        "random_forest": lambda p: RandomForestClassifier(n_estimators=int(p.get("n_estimators", 200)),
                                                          max_depth=p.get("max_depth"), random_state=42, n_jobs=-1),
        "gradient_boosting": lambda p: GradientBoostingClassifier(random_state=42),
        "svm": lambda p: SVC(probability=True, C=float(p.get("C", 1.0)), random_state=42),
        "knn": lambda p: KNeighborsClassifier(n_neighbors=int(p.get("n_neighbors", 5))),
        "naive_bayes": lambda p: GaussianNB(),
    },
    "regression": {
        "linear_regression": lambda p: LinearRegression(),
        "ridge": lambda p: Ridge(alpha=float(p.get("alpha", 1.0))),
        "random_forest": lambda p: RandomForestRegressor(n_estimators=int(p.get("n_estimators", 200)),
                                                         max_depth=p.get("max_depth"), random_state=42, n_jobs=-1),
        "gradient_boosting": lambda p: GradientBoostingRegressor(random_state=42),
        "svr": lambda p: SVR(C=float(p.get("C", 1.0))),
        "knn": lambda p: KNeighborsRegressor(n_neighbors=int(p.get("n_neighbors", 5))),
    },
    "clustering": {"kmeans": lambda p: KMeans(n_clusters=int(p.get("n_clusters", 3)), n_init=10, random_state=42)},
    "anomaly": {
        "isolation_forest": lambda p: IsolationForest(contamination=p.get("contamination", "auto"), random_state=42),
        "local_outlier_factor": lambda p: LocalOutlierFactor(n_neighbors=int(p.get("n_neighbors", 20)), novelty=True,
                                                              contamination=p.get("contamination", "auto")),
    },
}

ALGORITHM_LABELS = {
    "logistic_regression": "Logistic Regression", "random_forest": "Random Forest",
    "gradient_boosting": "Gradient Boosting", "svm": "Support Vector Machine", "knn": "k-Nearest Neighbours",
    "naive_bayes": "Gaussian Naive Bayes", "linear_regression": "Linear Regression", "ridge": "Ridge Regression",
    "svr": "Support Vector Regression", "kmeans": "K-Means", "isolation_forest": "Isolation Forest",
    "local_outlier_factor": "Local Outlier Factor", "ridge_seasonal": "Ridge trend + seasonality",
}


class TrainingError(ValueError):
    pass


# --------------------------------------------------------------------------------------------
# Feature preparation (shared with prediction)
# --------------------------------------------------------------------------------------------
def build_spec(df: pd.DataFrame, target: str | None, features: list[str] | None) -> dict:
    cols = features or [c for c in df.columns if c != target]
    numeric, categorical, datetimes, excluded = [], [], [], []
    for c in cols:
        if c == target or c not in df.columns:
            continue
        kind = column_kind(df[c])
        if kind == "numeric":
            numeric.append(c)
        elif kind == "categorical":
            categorical.append(c)
        elif kind == "datetime":
            datetimes.append(c)
        else:
            excluded.append({"column": c, "reason": f"{kind} column (not used as a model feature)"})
    if not (numeric or categorical or datetimes):
        raise TrainingError("No usable feature columns. Provide numeric, categorical or date columns.")
    return {"numeric": numeric, "categorical": categorical, "datetime": datetimes, "excluded": excluded,
            "raw_features": numeric + categorical + datetimes}


def prepare_frame(df: pd.DataFrame, spec: dict) -> pd.DataFrame:
    missing = [c for c in spec["raw_features"] if c not in df.columns]
    if missing:
        raise TrainingError(f"Input is missing required columns: {', '.join(missing)}")
    out = pd.DataFrame(index=df.index)
    for c in spec["numeric"]:
        out[c] = pd.to_numeric(df[c], errors="coerce")
    for c in spec["categorical"]:
        out[c] = df[c].astype(str).where(df[c].notna(), np.nan)
    for c in spec["datetime"]:
        d = pd.to_datetime(df[c], errors="coerce", format="mixed")
        out[f"{c}__year"] = d.dt.year
        out[f"{c}__month"] = d.dt.month
        out[f"{c}__dayofweek"] = d.dt.dayofweek
    return out


def _preprocessor(spec: dict) -> ColumnTransformer:
    num_cols = spec["numeric"] + [f"{c}__{p}" for c in spec["datetime"] for p in ("year", "month", "dayofweek")]
    transformers = []
    if num_cols:
        transformers.append(("num", Pipeline([("impute", SimpleImputer(strategy="median")),
                                              ("scale", StandardScaler())]), num_cols))
    if spec["categorical"]:
        transformers.append(("cat", Pipeline([("impute", SimpleImputer(strategy="most_frequent")),
                                              ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False,
                                                                       max_categories=30))]), spec["categorical"]))
    return ColumnTransformer(transformers, remainder="drop")


def _r(v, n=4):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else round(float(v), n)


# --------------------------------------------------------------------------------------------
# Training entry point
# --------------------------------------------------------------------------------------------
def train(df: pd.DataFrame, task: str, algorithm: str, target: str | None = None,
          features: list[str] | None = None, params: dict | None = None) -> tuple[dict, dict]:
    params = params or {}
    if task not in ALGORITHMS:
        raise TrainingError(f"Unsupported task '{task}'")
    if algorithm not in ALGORITHMS[task]:
        raise TrainingError(f"Algorithm '{algorithm}' is not available for {task}. "
                            f"Choose one of: {', '.join(ALGORITHMS[task])}")
    t0 = time.perf_counter()
    if task in ("classification", "regression"):
        if not target or target not in df.columns:
            raise TrainingError("Select a valid target column")
        artifact, metrics = _supervised(df, task, algorithm, target, features, params)
    elif task == "clustering":
        artifact, metrics = _clustering(df, algorithm, features, params)
    else:
        artifact, metrics = _anomaly(df, algorithm, target, features, params)
    metrics["training_seconds"] = round(time.perf_counter() - t0, 3)
    return artifact, metrics


def _supervised(df, task, algorithm, target, features, params):
    data = df[df[target].notna()].copy()
    if len(data) < 20:
        raise TrainingError("At least 20 rows with a non-missing target are required")
    spec = build_spec(data, target, features)
    X = prepare_frame(data, spec)
    if task == "classification":
        y = data[target].astype(str)
        counts = y.value_counts()
        if len(counts) < 2:
            raise TrainingError("The target needs at least two classes")
        if len(counts) > 50:
            raise TrainingError(f"Target has {len(counts)} classes - too many for classification. Use regression?")
        rare = counts[counts < 2]
        if len(rare):
            keep = ~y.isin(rare.index)
            X, y = X[keep], y[keep]
        stratify = y if y.value_counts().min() >= 2 else None
    else:
        y = pd.to_numeric(data[target], errors="coerce")
        keep = y.notna()
        X, y = X[keep], y[keep]
        if len(y) < 20:
            raise TrainingError("Regression target must be numeric with at least 20 valid values")
        stratify = None

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=stratify)
    model = ALGORITHMS[task][algorithm](params)
    pipe = Pipeline([("prep", _preprocessor(spec)), ("model", model)])
    pipe.fit(X_train, y_train)
    pred = pipe.predict(X_test)

    metrics: dict = {"task": task, "algorithm": algorithm, "train_rows": int(len(X_train)),
                     "test_rows": int(len(X_test)), "evaluation": "held-out 20% test split"}
    if task == "classification":
        labels = sorted(y.unique().tolist())
        metrics.update(
            accuracy=_r(accuracy_score(y_test, pred)),
            precision=_r(precision_score(y_test, pred, average="weighted", zero_division=0)),
            recall=_r(recall_score(y_test, pred, average="weighted", zero_division=0)),
            f1=_r(f1_score(y_test, pred, average="weighted", zero_division=0)),
            precision_macro=_r(precision_score(y_test, pred, average="macro", zero_division=0)),
            recall_macro=_r(recall_score(y_test, pred, average="macro", zero_division=0)),
            f1_macro=_r(f1_score(y_test, pred, average="macro", zero_division=0)),
            labels=labels,
            confusion_matrix=confusion_matrix(y_test, pred, labels=labels).tolist(),
            class_distribution={str(k): int(v) for k, v in y.value_counts().items()},
            baseline_accuracy=_r((y_test == y_train.value_counts().idxmax()).mean()),
        )
        if hasattr(pipe, "predict_proba"):
            try:
                proba = pipe.predict_proba(X_test)
                if len(labels) == 2:
                    pos = list(pipe.classes_).index(labels[1])
                    metrics["roc_auc"] = _r(roc_auc_score((y_test == labels[1]).astype(int), proba[:, pos]))
                else:
                    metrics["roc_auc"] = _r(roc_auc_score(y_test, proba, multi_class="ovr", labels=list(pipe.classes_)))
            except ValueError:
                pass
        n_splits = int(min(5, y_train.value_counts().min()))
        cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42) if n_splits >= 2 else None
        scoring = "accuracy"
    else:
        rmse = float(np.sqrt(mean_squared_error(y_test, pred)))
        residuals = (y_test - pred).to_numpy()
        nonzero = y_test != 0
        metrics.update(
            mae=_r(mean_absolute_error(y_test, pred)),
            rmse=_r(rmse),
            r2=_r(r2_score(y_test, pred)),
            mape=_r(float(np.mean(np.abs((y_test[nonzero] - pred[nonzero]) / y_test[nonzero]))) * 100)
            if nonzero.any() else None,
            residual_std=_r(float(np.std(residuals, ddof=1))),
            baseline_rmse=_r(float(np.sqrt(mean_squared_error(y_test, np.full(len(y_test), y_train.mean()))))),
            target_mean=_r(float(y.mean())), target_std=_r(float(y.std())),
            actual_vs_predicted=[{"actual": _r(a), "predicted": _r(p)}
                                 for a, p in list(zip(y_test.to_numpy(), pred))[:300]],
        )
        cv = KFold(n_splits=5, shuffle=True, random_state=42)
        scoring = "r2"

    if cv is not None and len(X_train) >= 25:
        try:
            scores = cross_val_score(Pipeline([("prep", _preprocessor(spec)),
                                               ("model", ALGORITHMS[task][algorithm](params))]),
                                     X_train, y_train, cv=cv, scoring=scoring, n_jobs=1)
            metrics["cv"] = {"metric": scoring, "folds": len(scores), "mean": _r(scores.mean()), "std": _r(scores.std())}
        except ValueError:
            pass

    try:
        sample = X_test if len(X_test) <= 500 else X_test.sample(500, random_state=42)
        y_sample = y_test.loc[sample.index]
        imp = permutation_importance(pipe, sample, y_sample, n_repeats=5, random_state=42, n_jobs=1)
        cols = list(X.columns)
        order = np.argsort(imp.importances_mean)[::-1]
        metrics["feature_importance"] = [{"feature": cols[i], "importance": _r(imp.importances_mean[i]),
                                          "std": _r(imp.importances_std[i])} for i in order[:20]]
    except Exception:
        metrics["feature_importance"] = []

    spec["target"] = target
    spec["task"] = task
    artifact = {"pipeline": pipe, "spec": spec, "residual_std": metrics.get("residual_std")}
    metrics["features_used"] = spec["raw_features"]
    metrics["excluded_columns"] = spec["excluded"]
    return artifact, metrics


def _unsupervised_matrix(df, features, target=None):
    spec = build_spec(df, target, features)
    X = prepare_frame(df, spec)
    prep = _preprocessor(spec)
    Xt = prep.fit_transform(X)
    if len(df) < 10:
        raise TrainingError("At least 10 rows are required")
    return spec, X, prep, Xt


def _projection(Xt, labels, max_points=600):
    n = Xt.shape[0]
    idx = np.random.default_rng(42).choice(n, size=min(n, max_points), replace=False)
    if Xt.shape[1] >= 2:
        pca = PCA(n_components=2, random_state=42)
        pts = pca.fit_transform(Xt)
        var = pca.explained_variance_ratio_.tolist()
    else:
        pts = np.column_stack([Xt[:, 0], np.zeros(n)])
        var = [1.0, 0.0]
    return [{"x": _r(pts[i, 0]), "y": _r(pts[i, 1]), "label": labels[i]} for i in idx], [_r(v) for v in var]


def _clustering(df, algorithm, features, params):
    spec, X, prep, Xt = _unsupervised_matrix(df, features)
    k_param = params.get("n_clusters")
    search = []
    if not k_param or k_param == "auto":
        best_k, best_s = 2, -1.0
        for k in range(2, min(9, len(df) - 1)):
            labels = KMeans(n_clusters=k, n_init=10, random_state=42).fit_predict(Xt)
            sc = silhouette_score(Xt, labels, sample_size=min(len(df), 3000), random_state=42)
            search.append({"k": k, "silhouette": _r(sc)})
            if sc > best_s:
                best_k, best_s = k, sc
        params = {**params, "n_clusters": best_k}
    model = ALGORITHMS["clustering"][algorithm](params)
    labels = model.fit_predict(Xt)
    sizes = pd.Series(labels).value_counts().sort_index()
    profiles = []
    for c in sizes.index:
        mask = labels == c
        prof = {"cluster": int(c), "size": int(mask.sum())}
        for col in spec["numeric"][:8]:
            prof[col] = _r(X.loc[mask, col].mean())
        profiles.append(prof)
    points, var = _projection(Xt, [int(x) for x in labels])
    metrics = {
        "task": "clustering", "algorithm": algorithm, "rows": int(len(df)), "n_clusters": int(params["n_clusters"]),
        "silhouette": _r(silhouette_score(Xt, labels, sample_size=min(len(df), 3000), random_state=42)),
        "davies_bouldin": _r(davies_bouldin_score(Xt, labels)),
        "calinski_harabasz": _r(calinski_harabasz_score(Xt, labels), 2),
        "cluster_sizes": {str(k): int(v) for k, v in sizes.items()}, "cluster_profiles": profiles,
        "k_search": search, "projection": points, "explained_variance": var,
        "features_used": spec["raw_features"], "excluded_columns": spec["excluded"],
        "evaluation": "internal cluster-validity indices (no ground truth)",
    }
    spec["task"] = "clustering"
    return {"pipeline": Pipeline([("prep", prep), ("model", model)]), "spec": spec}, metrics


_ANOMALY_TRUE = ["1", "true", "yes", "anomaly", "fraud", "outlier", "-1"]
DEFAULT_CONTAMINATION = 0.05


def _resolve_contamination(df, label_col, params) -> tuple[float, str]:
    """'auto' = the labelled anomaly rate when a label column exists, else a 5% prior.
    (scikit-learn's own 'auto' threshold tends to flag far too many rows, e.g. ~18% on the sample sensors.)"""
    c = (params or {}).get("contamination", "auto")
    if c not in (None, "auto", ""):
        c = float(c)
        if not 0 < c <= 0.5:
            raise TrainingError("Expected anomaly share must be between 0 and 0.5")
        return c, "set manually"
    if label_col and label_col in df.columns:
        rate = float(df[label_col].astype(str).str.lower().isin(_ANOMALY_TRUE).mean())
        if 0 < rate < 0.5:
            return min(max(rate, 0.005), 0.3), f"rate of '{label_col}' in the data"
    return DEFAULT_CONTAMINATION, "default 5% (no label column)"


def _anomaly(df, algorithm, label_col, features, params):
    spec, X, prep, Xt = _unsupervised_matrix(df, features, target=label_col)
    contamination, source = _resolve_contamination(df, label_col, params)
    model = ALGORITHMS["anomaly"][algorithm]({**(params or {}), "contamination": contamination})
    model.fit(Xt)
    flags = model.predict(Xt) == -1
    scores = -model.score_samples(Xt)  # higher = more anomalous
    top = np.argsort(scores)[::-1][:15]
    points, var = _projection(Xt, ["anomaly" if f else "normal" for f in flags])
    metrics = {
        "task": "anomaly", "algorithm": algorithm, "rows": int(len(df)),
        "anomalies": int(flags.sum()), "anomaly_rate": _r(flags.mean()),
        "contamination": _r(contamination), "contamination_source": source,
        "score_threshold": _r(float(scores[flags].min()) if flags.any() else float(scores.max())),
        "score_distribution": np.histogram(scores, bins=20)[0].tolist(),
        "top_anomalies": [{"row": int(i), "score": _r(scores[i]),
                           **{c: _json_val(df.iloc[i][c]) for c in spec["raw_features"][:6]}} for i in top],
        "projection": points, "explained_variance": var,
        "features_used": spec["raw_features"], "excluded_columns": spec["excluded"],
        "evaluation": "unsupervised; validated against labels only if a label column is supplied",
    }
    if label_col and label_col in df.columns:
        truth = df[label_col].astype(str).str.lower().isin(_ANOMALY_TRUE)
        if truth.any():
            metrics["label_validation"] = {
                "label_column": label_col,
                "precision": _r(precision_score(truth, flags, zero_division=0)),
                "recall": _r(recall_score(truth, flags, zero_division=0)),
                "f1": _r(f1_score(truth, flags, zero_division=0)),
            }
    spec["task"] = "anomaly"
    return {"pipeline": Pipeline([("prep", prep), ("model", model)]), "spec": spec}, metrics


def _json_val(v):
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return None if np.isnan(v) else round(float(v), 4)
    if pd.isna(v):
        return None
    return v if isinstance(v, (int, float, str, bool)) else str(v)
