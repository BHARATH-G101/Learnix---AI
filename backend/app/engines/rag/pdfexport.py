"""Turn an assistant answer (Markdown) into a clean, branded PDF."""
from __future__ import annotations

import base64
import io
import json
import re
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image, KeepTogether, ListFlowable, ListItem, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle,
)

GOLD = colors.HexColor("#B8860B")
INK = colors.HexColor("#2B2512")
MUTED = colors.HexColor("#8B805F")
LINE = colors.HexColor("#E6D9AE")

_ss = getSampleStyleSheet()
S = {
    "title": ParagraphStyle("t", parent=_ss["Title"], fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=INK,
                            alignment=0, spaceAfter=2),
    "meta": ParagraphStyle("m", parent=_ss["Normal"], fontName="Helvetica", fontSize=8.5, textColor=MUTED, spaceAfter=10),
    "h": ParagraphStyle("h", parent=_ss["Heading2"], fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=INK,
                        spaceBefore=10, spaceAfter=4),
    "h4": ParagraphStyle("h4", parent=_ss["Heading3"], fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=INK,
                         spaceBefore=8, spaceAfter=3),
    "p": ParagraphStyle("p", parent=_ss["BodyText"], fontName="Helvetica", fontSize=10.5, leading=15, textColor=INK, spaceAfter=6),
    "li": ParagraphStyle("li", parent=_ss["BodyText"], fontName="Helvetica", fontSize=10.5, leading=14.5, textColor=INK),
    "quote": ParagraphStyle("q", parent=_ss["BodyText"], fontName="Helvetica-Oblique", fontSize=10.5, leading=15,
                            textColor=MUTED, leftIndent=10, borderPadding=(4, 6, 4, 8), spaceAfter=6),
    "code": ParagraphStyle("c", parent=_ss["Code"], fontName="Courier", fontSize=8.5, leading=11,
                           backColor=colors.HexColor("#FBF6E6"), borderPadding=6, spaceAfter=8),
    "cell": ParagraphStyle("cell", parent=_ss["BodyText"], fontName="Helvetica", fontSize=9, leading=12, textColor=INK),
    "cellh": ParagraphStyle("cellh", parent=_ss["BodyText"], fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=INK),
    "note": ParagraphStyle("n", parent=_ss["BodyText"], fontName="Helvetica-Oblique", fontSize=9, textColor=MUTED, spaceAfter=6),
}


def _safe(text: str) -> str:
    """Characters outside the built-in PDF fonts become '?' instead of breaking the layout."""
    return text.encode("cp1252", errors="replace").decode("cp1252")


def _inline(text: str) -> str:
    t = escape(_safe(text.strip()))
    t = re.sub(r"\*\*\*(.+?)\*\*\*", r"<b><i>\1</i></b>", t)
    t = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: f"<b>{m.group(1) or m.group(2)}</b>", t)
    t = re.sub(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?!\w)", r"<i>\1</i>", t)
    t = re.sub(r"(?<![\w])_(?=\S)(.+?)(?<=\S)_(?![\w])", r"<i>\1</i>", t)
    t = re.sub(r"`([^`]+)`", r'<font face="Courier">\1</font>', t)
    t = re.sub(r"\[(\d+(?:\s*,\s*\d+)*)\]", r'<font color="#B8860B" size="8">[\1]</font>', t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<link href="\2" color="#B8860B">\1</link>', t)
    return t.replace("\\", "")


def _table(rows: list[list[str]], width: float) -> Table:
    head, body = rows[0], rows[1:]
    data = [[Paragraph(_inline(c), S["cellh"]) for c in head]] + [[Paragraph(_inline(c), S["cell"]) for c in r] for r in body]
    t = Table(data, colWidths=[width / len(head)] * len(head), repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F7EBC4")),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def _chart_as_table(src: str, width: float) -> list:
    try:
        spec = json.loads(re.sub(r",\s*([}\]])", r"\1", src))
        data = spec["data"]
        keys = list(data[0].keys())
        rows = [keys] + [[str(d.get(k, "")) for k in keys] for d in data[:60]]
        title = spec.get("title") or "Chart data"
        return [Paragraph(f"<b>{escape(_safe(str(title)))}</b> (chart data)", S["p"]), _table(rows, width), Spacer(1, 6)]
    except Exception:
        return [Preformatted(_safe(src), S["code"])]


def markdown_to_flowables(md: str, width: float) -> list:
    out: list = []
    lines = md.replace("\r", "").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if s.startswith("```"):
            lang = s[3:].strip().lower()
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            body = "\n".join(code)
            if lang == "chart":
                out += _chart_as_table(body, width)
            elif lang == "mermaid":
                out.append(Paragraph("Diagram - open this answer in Learnix AI to view it (it can be downloaded there as SVG).",
                                     S["note"]))
            else:
                out.append(Preformatted(_safe(body), S["code"]))
            continue
        m = re.match(r"^\s*(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if m:
            out.append(Paragraph(_inline(m.group(2)), S["h"] if len(m.group(1)) <= 2 else S["h4"]))
            i += 1
            continue
        if re.match(r"^\s*([-*_=~])(\s*\1){2,}\s*$", line) or re.match(r"^\s*[#|\\/*=~_^`.+-]{2,}\s*$", line):
            i += 1
            continue
        if re.match(r"^\s*\|.*\|\s*$", line) and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            rows = [[c.strip() for c in line.strip().strip("|").split("|")]]
            i += 2
            while i < len(lines) and re.match(r"^\s*\|.*\|\s*$", lines[i]):
                r = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if any(r):
                    rows.append((r + [""] * len(rows[0]))[: len(rows[0])])
                i += 1
            out += [_table(rows, width), Spacer(1, 6)]
            continue
        if re.match(r"^\s*>", line):
            q = []
            while i < len(lines) and re.match(r"^\s*>", lines[i]):
                q.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append(Paragraph(_inline(" ".join(q)), S["quote"]))
            continue
        lm = re.match(r"^\s*([-*+•]|\d+[.)])\s+", line)
        if lm:
            ordered = bool(re.match(r"^\s*\d", line))
            items = []
            while i < len(lines) and re.match(r"^\s*([-*+•]|\d+[.)])\s+", lines[i]):
                items.append(ListItem(Paragraph(_inline(re.sub(r"^\s*([-*+•]|\d+[.)])\s+", "", lines[i])), S["li"]),
                                      leftIndent=14, value=None))
                i += 1
            out.append(ListFlowable(items, bulletType="1" if ordered else "bullet", start="1" if ordered else None, bulletFormat="%s." if ordered else None,
                                    bulletFontSize=8 if not ordered else 9.5, bulletColor=GOLD, leftIndent=14, spaceAfter=6))
            continue
        if not s:
            i += 1
            continue
        para = []
        while i < len(lines) and lines[i].strip() and not re.match(r"^\s*(#{1,6}\s|```|>|\||([-*+•]|\d+[.)])\s)", lines[i]):
            para.append(lines[i].strip())
            i += 1
        if para:
            out.append(Paragraph(_inline(" ".join(para)), S["p"]))
        else:
            i += 1
    return out


def answer_pdf(title: str, question: str | None, answer: str, images: list[tuple[str, str]] | None = None) -> bytes:
    """images: list of (mime, base64) to place after the question (e.g. generated pictures)."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=20 * mm, bottomMargin=18 * mm,
                            title=_safe(title), author="Learnix AI")
    width = doc.width
    story: list = [Paragraph(escape(_safe(title)), S["title"]),
                   Paragraph(f"Learnix AI · {datetime.now(timezone.utc).strftime('%d %B %Y')}", S["meta"])]
    if question:
        story.append(KeepTogether([Paragraph("<b>Question</b>", S["h4"]), Paragraph(_inline(question), S["p"])]))
    for mime, b64 in images or []:
        try:
            img = Image(io.BytesIO(base64.b64decode(b64)))
            scale = min(width / img.imageWidth, (110 * mm) / img.imageHeight, 1.0)
            img.drawWidth, img.drawHeight = img.imageWidth * scale, img.imageHeight * scale
            story += [img, Spacer(1, 8)]
        except Exception:
            continue
    if answer.strip():
        story.append(Paragraph("<b>Answer</b>", S["h4"]) if question else Spacer(1, 2))
        story += markdown_to_flowables(answer, width)

    def chrome(canvas, d):
        canvas.saveState()
        canvas.setStrokeColor(GOLD)
        canvas.setLineWidth(1.2)
        canvas.line(d.leftMargin, A4[1] - 12 * mm, A4[0] - d.rightMargin, A4[1] - 12 * mm)
        canvas.setFont("Helvetica-Bold", 8.5)
        canvas.setFillColor(GOLD)
        canvas.drawString(d.leftMargin, A4[1] - 10 * mm, "Learnix AI")
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawRightString(A4[0] - d.rightMargin, 10 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=chrome, onLaterPages=chrome)
    return buf.getvalue()
