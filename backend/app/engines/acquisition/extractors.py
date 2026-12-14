"""Content extraction for supported file types."""
from __future__ import annotations

import io
import json
from pathlib import Path

import pandas as pd

SUPPORTED = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".txt": "txt",
    ".md": "txt",
    ".csv": "csv",
    ".json": "json",
    ".xlsx": "xlsx",
    ".xlsm": "xlsx",
    ".xls": "xls",
    ".pptx": "pptx",
    ".svg": "txt",
    ".html": "txt",
    ".htm": "txt",
    ".xml": "txt",
    ".tsv": "txt",
    ".log": "txt",
    ".yaml": "txt",
    ".yml": "txt",
    ".rtf": "txt",
    ".tex": "txt",
    ".sql": "txt",
    ".py": "txt",
    ".js": "txt",
    ".ts": "txt",
    ".java": "txt",
    ".c": "txt",
    ".cpp": "txt",
    ".cs": "txt",
    ".go": "txt",
    ".php": "txt",
    ".rb": "txt",
}

# Magic-byte checks so a renamed file can't masquerade as another type.
_MAGIC = {"pdf": b"%PDF", "docx": b"PK\x03\x04", "xlsx": b"PK\x03\x04", "pptx": b"PK\x03\x04", "xls": b"\xd0\xcf\x11\xe0"}


class ExtractionError(ValueError):
    pass


def detect_type(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED:
        raise ExtractionError(f"Unsupported file type '{ext}'. Supported: {', '.join(sorted(SUPPORTED))}")
    return SUPPORTED[ext]


def validate_content(kind: str, data: bytes) -> None:
    if not data:
        raise ExtractionError("The file is empty")
    magic = _MAGIC.get(kind)
    if magic and not data.startswith(magic):
        raise ExtractionError(f"File content does not look like a valid {kind.upper()} file")
    if kind in ("txt", "csv", "json"):
        if b"\x00" in data[:4096]:
            raise ExtractionError("Text file appears to be binary")


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def extract_pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise ExtractionError("PDF is password protected") from exc
    pages = []
    for i, page in enumerate(reader.pages):
        t = page.extract_text() or ""
        if t.strip():
            pages.append(t)
    text = "\n\n".join(pages)
    if not text.strip():
        raise ExtractionError("No extractable text found in PDF (it may be a scanned image; OCR is not enabled)")
    return text


def extract_docx(data: bytes) -> str:
    import docx  # python-docx

    d = docx.Document(io.BytesIO(data))
    parts = [p.text for p in d.paragraphs if p.text.strip()]
    for table in d.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    text = "\n\n".join(parts)
    if not text.strip():
        raise ExtractionError("No text found in DOCX document")
    return text


def tabular_to_text(df: pd.DataFrame, name: str, max_rows: int = 2000) -> str:
    """Turn a table into retrievable natural-language knowledge: a schema/statistics overview + row facts."""
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    lines = [f"Dataset '{name}' contains {len(df)} rows and {len(df.columns)} columns: {', '.join(df.columns)}."]
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_numeric_dtype(s) and s.notna().any():
            lines.append(
                f"Column '{col}' is numeric: min {s.min():.4g}, max {s.max():.4g}, mean {s.mean():.4g}, "
                f"median {s.median():.4g}, missing {int(s.isna().sum())}."
            )
        else:
            top = s.astype(str).value_counts().head(5)
            vals = ", ".join(f"{k} ({v})" for k, v in top.items())
            lines.append(f"Column '{col}' is categorical/text with {s.nunique()} distinct values; most common: {vals}.")
    lines.append("")
    for i, (_, row) in enumerate(df.head(max_rows).iterrows(), start=1):
        facts = "; ".join(f"{c}: {row[c]}" for c in df.columns if pd.notna(row[c]) and str(row[c]).strip())
        lines.append(f"Record {i} of {name}: {facts}.")
    return "\n".join(lines)


def extract_csv(data: bytes, name: str) -> str:
    try:
        df = pd.read_csv(io.StringIO(_decode(data)), sep=None, engine="python")
    except Exception as exc:
        raise ExtractionError(f"Could not parse CSV: {exc}") from exc
    if df.empty:
        raise ExtractionError("CSV has no rows")
    return tabular_to_text(df, name)


def extract_json(data: bytes, name: str) -> str:
    try:
        obj = json.loads(_decode(data))
    except json.JSONDecodeError as exc:
        raise ExtractionError(f"Invalid JSON: {exc}") from exc
    if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj):
        return tabular_to_text(pd.json_normalize(obj), name)
    if isinstance(obj, dict):
        # A dict of lists (records under a key) or a nested object
        for v in obj.values():
            if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                return tabular_to_text(pd.json_normalize(v), name)
        return "\n".join(_flatten(obj))
    if isinstance(obj, list):
        return "\n".join(str(x) for x in obj)
    return str(obj)


def _flatten(obj, prefix: str = "") -> list[str]:
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.extend(_flatten(v, f"{prefix}{k}."))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.extend(_flatten(v, f"{prefix}{i}."))
    else:
        out.append(f"{prefix.rstrip('.').replace('.', ' ')}: {obj}.")
    return out


def extract(kind: str, data: bytes, name: str) -> str:
    validate_content(kind, data)
    if kind == "pdf":
        return extract_pdf(data)
    if kind == "docx":
        return extract_docx(data)
    if kind == "csv":
        return extract_csv(data, name)
    if kind == "json":
        return extract_json(data, name)
    if kind in ("xlsx", "xls"):
        from app.engines.rag.chatfiles import _excel
        return _excel(data, ".xls" if kind == "xls" else ".xlsx")
    if kind == "pptx":
        from app.engines.rag.chatfiles import _pptx
        return _pptx(data)
    return _decode(data)
