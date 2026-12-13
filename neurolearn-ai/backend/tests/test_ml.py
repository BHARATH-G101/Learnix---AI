import pytest
from conftest import SAMPLES


def _upload(client, headers, name):
    r = client.post("/api/ml/datasets", files={"file": (name, (SAMPLES / "datasets" / name).read_bytes())},
                    headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture(scope="module")
def churn(client, analyst):
    return _upload(client, analyst, "customer_churn.csv")


@pytest.fixture(scope="module")
def houses(client, analyst):
    return _upload(client, analyst, "house_prices.csv")


def test_profile(churn):
    cols = {c["name"]: c["kind"] for c in churn["profile"]["columns"]}
    assert cols["customer_id"] == "id"
    assert cols["churn"] == "categorical"
    assert cols["tenure_months"] == "numeric"


def test_classification_metrics_are_real(client, analyst, churn):
    r = client.post("/api/ml/train", headers=analyst, json={
        "dataset_id": churn["id"], "task": "classification", "algorithm": "logistic_regression", "target": "churn"})
    assert r.status_code == 201, r.text
    m = r.json()["metrics"]
    for k in ("accuracy", "precision", "recall", "f1", "roc_auc", "confusion_matrix", "cv"):
        assert m[k] is not None
    assert m["test_rows"] == 240
    assert "customer_id" not in r.json()["features"]
    # the synthetic data has real signal: model must beat the majority-class baseline
    assert m["accuracy"] > m["baseline_accuracy"]
    assert sum(sum(row) for row in m["confusion_matrix"]) == m["test_rows"]

    pred = client.post(f"/api/ml/models/{r.json()['id']}/predict", headers=analyst, json={"rows": [
        {"tenure_months": 2, "contract": "Month-to-month", "monthly_charges": 110, "total_charges": 220,
         "support_tickets": 5, "internet_service": "Fiber", "payment_method": "Electronic check"},
        {"tenure_months": 70, "contract": "Two year", "monthly_charges": 40, "total_charges": 2800,
         "support_tickets": 0, "internet_service": "DSL", "payment_method": "Credit card"}]})
    assert pred.status_code == 200
    res = pred.json()["results"]
    assert res[0]["prediction"] == "Yes" and res[1]["prediction"] == "No"
    assert 0.5 <= res[0]["confidence"] <= 1.0


def test_regression_with_intervals(client, analyst, houses):
    r = client.post("/api/ml/train", headers=analyst, json={
        "dataset_id": houses["id"], "task": "regression", "algorithm": "random_forest", "target": "price"})
    assert r.status_code == 201, r.text
    m = r.json()["metrics"]
    assert m["r2"] > 0.7 and m["rmse"] < m["baseline_rmse"]
    data = (SAMPLES / "datasets" / "house_prices_to_score.csv").read_bytes()
    p = client.post(f"/api/ml/models/{r.json()['id']}/predict-file", files={"file": ("score.csv", data)},
                    headers=analyst)
    assert p.status_code == 200
    row = p.json()["results"][0]
    assert row["lower"] < row["prediction"] < row["upper"]
    run_id = p.json()["id"]
    pdf = client.get(f"/api/reports/predictions/{run_id}", headers=analyst)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    csv = client.get(f"/api/reports/predictions/{run_id}", params={"format": "csv"}, headers=analyst)
    assert csv.status_code == 200 and b"Prediction" in csv.content


def test_compare_models(client, analyst, houses):
    r = client.post("/api/ml/compare", headers=analyst, json={
        "dataset_id": houses["id"], "task": "regression", "target": "price",
        "algorithms": ["linear_regression", "ridge", "gradient_boosting"]})
    assert r.status_code == 201
    assert len(r.json()) == 3 and all(m["status"] == "ready" for m in r.json())


def test_clustering_and_anomaly(client, analyst):
    ds = _upload(client, analyst, "machine_sensors.csv")
    r = client.post("/api/ml/train", headers=analyst, json={
        "dataset_id": ds["id"], "task": "clustering", "algorithm": "kmeans",
        "features": ["temperature_c", "vibration_mm_s", "pressure_kpa", "rpm"]})
    assert r.status_code == 201 and r.json()["metrics"]["silhouette"] is not None
    r = client.post("/api/ml/train", headers=analyst, json={
        "dataset_id": ds["id"], "task": "anomaly", "algorithm": "isolation_forest", "target": "is_fault",
        "features": ["temperature_c", "vibration_mm_s", "pressure_kpa", "rpm"], "params": {"contamination": 0.03}})
    assert r.status_code == 201, r.text
    val = r.json()["metrics"]["label_validation"]
    assert val["recall"] > 0.6  # injected faults are mostly found


def test_forecast(client, analyst):
    ds = _upload(client, analyst, "monthly_sales.csv")
    r = client.post("/api/ml/forecast/train", headers=analyst, json={
        "dataset_id": ds["id"], "date_column": "month", "target": "revenue", "horizon": 6})
    assert r.status_code == 201, r.text
    m = r.json()["metrics"]
    assert m["frequency"] == "M" and len(m["forecast"]) == 6
    assert m["mae"] < m["baseline_mae"]
    run = client.post(f"/api/ml/models/{r.json()['id']}/forecast", json={"horizon": 12}, headers=analyst).json()
    assert len(run["results"]) == 12 and run["results"][0]["lower"] < run["results"][0]["forecast"]


def test_training_error_is_reported(client, analyst, churn):
    r = client.post("/api/ml/train", headers=analyst, json={
        "dataset_id": churn["id"], "task": "classification", "algorithm": "logistic_regression", "target": "nope"})
    assert r.status_code == 422


def test_reports_and_dashboard(client, analyst, knowledge_loaded):
    for path in ("/api/reports/knowledge", "/api/reports/models", "/api/reports/nlp", "/api/reports/activity"):
        r = client.get(path, headers=analyst)
        assert r.status_code == 200 and r.content[:4] == b"%PDF", path
        assert client.get(path, params={"format": "csv"}, headers=analyst).status_code == 200
    d = client.get("/api/dashboard", headers=analyst).json()
    assert d["totals"]["knowledge_entries"] > 0 and d["totals"]["models_trained"] > 0
    assert d["growth"][-1]["total_entries"] == d["totals"]["knowledge_entries"]
