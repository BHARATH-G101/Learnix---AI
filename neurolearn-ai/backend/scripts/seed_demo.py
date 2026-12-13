"""Load the sample knowledge files and datasets into a running Learnix AI server, and train demo models.

Uses the public REST API exactly like the web UI does, so every result is real.

    python scripts/seed_demo.py --email you@example.com --password "YourPassw0rd" [--name "Your Name"] [--url http://127.0.0.1:8000]

If the account does not exist it is registered (the first account on a fresh server becomes admin).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--email", required=True)
    ap.add_argument("--password", required=True)
    ap.add_argument("--name", default="Demo User")
    ap.add_argument("--skip-models", action="store_true")
    a = ap.parse_args()

    c = httpx.Client(base_url=a.url.rstrip("/") + "/api", timeout=300)
    r = c.post("/auth/login", json={"email": a.email, "password": a.password})
    if r.status_code == 401:
        r = c.post("/auth/register", json={"email": a.email, "password": a.password, "full_name": a.name})
    if r.status_code >= 400:
        print("Authentication failed:", r.status_code, r.text)
        return 1
    c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    print(f"Signed in as {r.json()['user']['email']} ({r.json()['user']['role']})")

    files = sorted((SAMPLES / "knowledge").glob("*"))
    up = c.post("/acquisition/upload", files=[("files", (f.name, f.read_bytes())) for f in files])
    up.raise_for_status()
    print(f"Uploaded {len(up.json()['accepted'])} knowledge files; rejected {len(up.json()['rejected'])}")
    for _ in range(120):
        docs = c.get("/documents", params={"limit": 100}).json()["items"]
        busy = [d for d in docs if d["status"] in ("pending", "extracting", "analyzing", "embedding")]
        if not busy:
            break
        time.sleep(1)
    for d in docs:
        print(f"  [{d['status']:>9}] {d['title']} - {d['chunk_count']} chunks, category {d['category']}")

    datasets = {}
    for f in sorted((SAMPLES / "datasets").glob("*.csv")):
        if f.name.endswith("_to_score.csv"):
            continue
        r = c.post("/ml/datasets", files={"file": (f.name, f.read_bytes(), "text/csv")})
        r.raise_for_status()
        datasets[f.stem] = r.json()["id"]
        print(f"Uploaded dataset {f.name} ({r.json()['rows']} rows)")

    if a.skip_models:
        return 0
    jobs = [
        ("/ml/compare", {"dataset_id": datasets["customer_churn"], "task": "classification", "target": "churn"}),
        ("/ml/train", {"dataset_id": datasets["house_prices"], "task": "regression", "algorithm": "random_forest", "target": "price"}),
        ("/ml/train", {"dataset_id": datasets["machine_sensors"], "task": "anomaly", "algorithm": "isolation_forest", "target": "is_fault"}),
        ("/ml/train", {"dataset_id": datasets["customer_churn"], "task": "clustering", "algorithm": "kmeans",
                       "features": ["tenure_months", "monthly_charges", "support_tickets"]}),
        ("/ml/forecast/train", {"dataset_id": datasets["monthly_sales"], "date_column": "month", "target": "revenue", "horizon": 12}),
    ]
    for path, body in jobs:
        r = c.post(path, json=body)
        if r.status_code >= 400:
            print(f"  ! {path} failed: {r.text[:300]}")
            continue
        for m in (r.json() if isinstance(r.json(), list) else [r.json()]):
            keys = ("accuracy", "f1", "r2", "rmse", "silhouette", "anomalies", "mae", "baseline_mae")
            shown = {k: m["metrics"][k] for k in keys if k in m["metrics"]}
            print(f"  Trained #{m['id']} {m['name']}: {shown}")
    print("Done. Open the web app to explore.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
