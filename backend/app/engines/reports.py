"""PDF (ReportLab) and CSV report generation from real application data."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = colors.HexColor("#0B1437")
BLUE = colors.HexColor("#4F7CFF")
PURPLE = colors.HexColor("#8B5CF6")
LIGHT = colors.HexColor("#EEF2FF")

_styles = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=_styles["Title"], textColor=NAVY, fontSize=20, spaceAfter=6, alignment=0)
H2 = ParagraphStyle("h2", parent=_styles["Heading2"], textColor=BLUE, fontSize=13, spaceBefore=10, spaceAfter=4)
BODY = ParagraphStyle("body", parent=_styles["BodyText"], fontSize=9.5, leading=13)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, textColor=colors.HexColor("#64748B"))
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8, leading=10)


def _p(text, style=BODY):
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)


def _table(header: list[str], rows: list[list], widths=None) -> Table:
    data = [[_p(h, ParagraphStyle("th", parent=CELL, textColor=colors.white)) for h in header]]
    data += [[_p("" if v is None else v, CELL) for v in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(NAVY)
    canvas.rect(0, A4[1] - 8 * mm, A4[0], 8 * mm, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 9)
    canvas.drawString(15 * mm, A4[1] - 5.5 * mm, "Learnix AI")
    canvas.setFillColor(colors.HexColor("#64748B"))
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(15 * mm, 8 * mm, f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}")
    canvas.drawRightString(A4[0] - 15 * mm, 8 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_pdf(title: str, subtitle: str, sections: list[dict]) -> bytes:
    """sections: [{"heading": str, "paragraphs": [str], "table": {"header": [...], "rows": [[...]]}, "page_break": bool}]"""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title=title, author="Learnix AI")
    story = [_p(title, H1), _p(subtitle, SMALL), Spacer(1, 6)]
    for sec in sections:
        if sec.get("page_break"):
            story.append(PageBreak())
        story.append(_p(sec["heading"], H2))
        for para in sec.get("paragraphs", []):
            story.append(_p(para))
            story.append(Spacer(1, 3))
        tbl = sec.get("table")
        if tbl and tbl.get("rows"):
            story.append(_table(tbl["header"], tbl["rows"], tbl.get("widths")))
        elif tbl is not None:
            story.append(_p("No data available.", SMALL))
        story.append(Spacer(1, 6))
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _csv_cell(v):
    """Neutralise spreadsheet formulas in text cells (CSV injection); numbers are left as they are."""
    if v is None:
        return ""
    if isinstance(v, str) and v.startswith(_FORMULA_START):
        return "'" + v
    return v


def build_csv(header: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in rows:
        w.writerow([_csv_cell(v) for v in r])
    return buf.getvalue().encode("utf-8-sig")


def metric_rows(metrics: dict, keys: list[str]) -> list[list]:
    labels = {"accuracy": "Accuracy", "precision": "Precision (weighted)", "recall": "Recall (weighted)",
              "f1": "F1-score (weighted)", "f1_macro": "F1-score (macro)", "roc_auc": "ROC AUC",
              "baseline_accuracy": "Baseline accuracy (majority class)", "mae": "MAE", "rmse": "RMSE",
              "r2": "R²", "mape": "MAPE (%)", "baseline_rmse": "Baseline RMSE (predict mean)",
              "baseline_mae": "Baseline MAE (naive last value)", "silhouette": "Silhouette score",
              "davies_bouldin": "Davies-Bouldin index", "calinski_harabasz": "Calinski-Harabasz index",
              "n_clusters": "Clusters", "anomalies": "Anomalies detected", "anomaly_rate": "Anomaly rate",
              "train_rows": "Training rows", "test_rows": "Test rows", "training_seconds": "Training time (s)",
              "test_periods": "Hold-out periods", "periods": "Periods", "frequency": "Frequency"}
    return [[labels.get(k, k), metrics[k]] for k in keys if metrics.get(k) is not None]
