"""Generate the demonstration datasets and PDF/DOCX sample documents.

All datasets are SYNTHETIC (seeded random data with realistic relationships) and exist only to
demonstrate the ML and prediction features. Run:  python scripts/generate_samples.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2] / "samples"
DS = ROOT / "datasets"
KN = ROOT / "knowledge"


def churn(n=1200, rng=np.random.default_rng(7)) -> pd.DataFrame:
    tenure = rng.integers(1, 72, n)
    contract = rng.choice(["Month-to-month", "One year", "Two year"], n, p=[0.55, 0.25, 0.2])
    monthly = np.round(rng.normal(70, 25, n).clip(18, 140), 2)
    tickets = rng.poisson(1.2, n)
    internet = rng.choice(["Fiber", "DSL", "None"], n, p=[0.45, 0.4, 0.15])
    payment = rng.choice(["Credit card", "Bank transfer", "Electronic check", "Mailed check"], n)
    logit = (-1.0 + 1.4 * (contract == "Month-to-month") - 0.045 * tenure + 0.018 * (monthly - 70)
             + 0.45 * tickets + 0.5 * (internet == "Fiber") + 0.4 * (payment == "Electronic check")
             - 0.8 * (contract == "Two year"))
    p = 1 / (1 + np.exp(-logit))
    churned = np.where(rng.random(n) < p, "Yes", "No")
    return pd.DataFrame({"customer_id": [f"C{10000 + i}" for i in range(n)], "tenure_months": tenure,
                         "contract": contract, "monthly_charges": monthly,
                         "total_charges": np.round(monthly * tenure * rng.uniform(0.95, 1.05, n), 2),
                         "support_tickets": tickets, "internet_service": internet, "payment_method": payment,
                         "churn": churned})


def houses(n=900, rng=np.random.default_rng(11)) -> pd.DataFrame:
    area = rng.normal(1800, 600, n).clip(450, 5000).round()
    beds = np.clip(np.round(area / 650 + rng.normal(0, 0.7, n)), 1, 7).astype(int)
    age = rng.integers(0, 80, n)
    city = rng.choice(["Downtown", "Suburb", "Countryside"], n, p=[0.3, 0.5, 0.2])
    garage = rng.choice([0, 1, 2], n, p=[0.25, 0.45, 0.3])
    price = (50_000 + 140 * area + 9_000 * beds - 900 * age + 25_000 * garage
             + np.select([city == "Downtown", city == "Suburb"], [120_000, 40_000], 0) + rng.normal(0, 30_000, n))
    return pd.DataFrame({"area_sqft": area, "bedrooms": beds, "age_years": age, "location": city,
                         "garage_spaces": garage, "price": np.round(price, -2)})


def monthly_sales(rng=np.random.default_rng(3)) -> pd.DataFrame:
    dates = pd.date_range("2020-01-01", periods=72, freq="MS")
    t = np.arange(len(dates))
    season = 1 + 0.18 * np.sin(2 * np.pi * (t - 2) / 12) + 0.08 * np.cos(2 * np.pi * t / 6)
    sales = (42_000 + 650 * t) * season + rng.normal(0, 1800, len(t))
    return pd.DataFrame({"month": dates.strftime("%Y-%m-%d"), "region": "All", "units_sold": np.round(sales / 35),
                         "revenue": np.round(sales, 2), "marketing_spend": np.round(4000 + 30 * t + rng.normal(0, 400, len(t)), 2)})


def sensors(n=1000, rng=np.random.default_rng(5)) -> pd.DataFrame:
    temp = rng.normal(65, 4, n)
    vib = rng.normal(0.32, 0.05, n)
    pressure = rng.normal(101, 2.5, n)
    rpm = rng.normal(1500, 60, n)
    label = np.zeros(n, dtype=int)
    idx = rng.choice(n, 30, replace=False)
    temp[idx] += rng.normal(18, 4, 30)
    vib[idx] += rng.normal(0.35, 0.08, 30)
    rpm[idx[:15]] -= rng.normal(400, 50, 15)
    label[idx] = 1
    return pd.DataFrame({"machine_id": rng.choice(["M-01", "M-02", "M-03", "M-04"], n),
                         "temperature_c": temp.round(2), "vibration_mm_s": vib.round(3),
                         "pressure_kpa": pressure.round(2), "rpm": rpm.round(0), "is_fault": label})


def sample_pdf(path: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    st = getSampleStyleSheet()
    paras = [
        ("Customer Retention Playbook", "Title"),
        ("Customer churn is the share of customers who stop using a service during a period. Reducing churn is "
         "usually cheaper than acquiring new customers. Month-to-month contracts, frequent support tickets and high "
         "monthly charges are strong warning signs of churn.", "BodyText"),
        ("Retention actions include proactive outreach to at-risk customers, offering discounted annual contracts, "
         "resolving open support tickets within 48 hours, and onboarding programmes during the first 90 days.",
         "BodyText"),
        ("Teams should track the monthly churn rate, customer lifetime value and net promoter score, and retrain "
         "churn prediction models each quarter as customer behaviour changes.", "BodyText"),
    ]
    doc = SimpleDocTemplate(str(path), pagesize=A4)
    story = []
    for text, style in paras:
        story += [Paragraph(text, st[style]), Spacer(1, 10)]
    doc.build(story)


def sample_docx(path: Path) -> None:
    import docx

    d = docx.Document()
    d.add_heading("Employee Onboarding Guide", 0)
    d.add_paragraph("New employees receive their laptop and accounts on the first day. The IT help desk sets up "
                    "multi-factor authentication and the VPN during the first morning.")
    d.add_paragraph("During the first week every new hire completes security awareness training, meets their "
                    "assigned mentor and reviews the information security policy.")
    d.add_paragraph("Annual leave requests are submitted through the HR portal at least two weeks in advance and "
                    "approved by the line manager.")
    t = d.add_table(rows=3, cols=2)
    for i, (a, b) in enumerate([("Day 1", "Equipment and accounts"), ("Week 1", "Training and mentor meeting"),
                                ("Month 1", "First performance check-in")]):
        t.rows[i].cells[0].text, t.rows[i].cells[1].text = a, b
    d.save(str(path))


if __name__ == "__main__":
    DS.mkdir(parents=True, exist_ok=True)
    KN.mkdir(parents=True, exist_ok=True)
    churn().to_csv(DS / "customer_churn.csv", index=False)
    houses().to_csv(DS / "house_prices.csv", index=False)
    monthly_sales().to_csv(DS / "monthly_sales.csv", index=False)
    sensors().to_csv(DS / "machine_sensors.csv", index=False)
    houses(25, np.random.default_rng(99)).drop(columns=["price"]).to_csv(DS / "house_prices_to_score.csv", index=False)
    sample_pdf(KN / "customer_retention_playbook.pdf")
    sample_docx(KN / "employee_onboarding_guide.docx")
    print("Samples written to", ROOT)
