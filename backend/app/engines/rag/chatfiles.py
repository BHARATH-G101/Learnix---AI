"""Read files attached in the chat: documents, spreadsheets, slides, code/text and images.

Returns text for the AI to read, and for images a compact JPEG (base64) for vision-capable models.
"""
from __future__ import annotations

import base64
import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

from app.engines.acquisition.extractors import ExtractionError, extract, extract_docx, extract_pdf

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".heic", ".heif"}
EXCEL_EXT = {".xlsx", ".xlsm", ".xls"}
TEXT_EXT = {
    ".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".xml", ".svg", ".html", ".htm", ".log", ".yaml", ".yml", ".ini",
    ".cfg", ".toml", ".rtf", ".tex", ".sql", ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".c", ".h", ".cpp", ".hpp", ".cs",
    ".go", ".rb", ".php", ".rs", ".kt", ".swift", ".r", ".m", ".sh", ".bat", ".ps1", ".css", ".scss", ".vue", ".dart", ".ipynb",
}
MAX_IMAGE_SIDE = 1600
# Never read as text, whatever they contain (programs, archives, media, disk images).
BLOCKED_EXT = {
    ".exe", ".dll", ".msi", ".bat.exe", ".com", ".scr", ".bin", ".iso", ".img", ".dmg", ".apk", ".aab", ".jar", ".class",
    ".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".mp4", ".mov",
    ".avi", ".mkv", ".webm", ".wmv", ".so", ".o", ".pyc", ".db", ".sqlite",
}


@dataclass
class ChatFile:
    kind: str                 # pdf, docx, xlsx, pptx, csv, json, svg, text, image ...
    text: str                 # what the AI reads ("" for images)
    image_b64: str | None = None
    mime: str | None = None


def _decode_text(data: bytes) -> str:
    if b"\x00" in data[:4096]:
        raise ExtractionError("This file is not text")
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _image(data: bytes, name: str) -> ChatFile:
    from PIL import Image, ImageOps

    try:
        img = Image.open(io.BytesIO(data))
        img.seek(0)  # first frame of GIFs
        img = ImageOps.exif_transpose(img)
    except Exception as exc:
        raise ExtractionError("This image could not be opened") from exc
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1])
        img = bg
    else:
        img = img.convert("RGB")
    img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85, optimize=True)
    return ChatFile(kind="image", text="", image_b64=base64.b64encode(out.getvalue()).decode(), mime="image/jpeg")


def _excel(data: bytes, ext: str) -> str:
    import pandas as pd

    try:
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, engine="xlrd" if ext == ".xls" else "openpyxl")
    except Exception as exc:
        raise ExtractionError("This spreadsheet could not be read") from exc
    parts = []
    for sheet, df in sheets.items():
        df = df.dropna(how="all").dropna(axis=1, how="all")
        if df.empty:
            continue
        note = f" (first 2000 of {len(df)} rows)" if len(df) > 2000 else ""
        parts.append(f"Sheet: {sheet}{note}\n{df.head(2000).to_csv(index=False)}")
    if not parts:
        raise ExtractionError("The spreadsheet is empty")
    return "\n\n".join(parts)


def _pptx(data: bytes) -> str:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ExtractionError("This presentation could not be opened") from exc
    slides = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                    key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[-1]).group(1)))
    out = []
    for i, n in enumerate(slides, 1):
        xml = z.read(n).decode("utf-8", errors="replace")
        paras = []
        for p in re.findall(r"<a:p>(.*?)</a:p>", xml, flags=re.S):
            t = "".join(re.findall(r"<a:t>(.*?)</a:t>", p, flags=re.S)).strip()
            if t:
                paras.append(t)
        if paras:
            out.append(f"Slide {i}:\n" + "\n".join(paras))
    if not out:
        raise ExtractionError("No text was found in this presentation")
    import html
    return html.unescape("\n\n".join(out))


def read_chat_file(name: str, data: bytes) -> ChatFile:
    """Read any supported attachment. Raises ExtractionError with a friendly message otherwise."""
    if not data:
        raise ExtractionError("The file is empty")
    ext = Path(name).suffix.lower()
    if ext in BLOCKED_EXT:
        raise ExtractionError("Learnix can't read this kind of file (programs, archives, audio and video aren't supported)")
    if ext in IMAGE_EXT:
        return _image(data, name)
    if ext == ".pdf":
        if not data.startswith(b"%PDF"):
            raise ExtractionError("This does not look like a valid PDF")
        return ChatFile(kind="pdf", text=extract_pdf(data))
    if ext == ".docx":
        return ChatFile(kind="docx", text=extract_docx(data))
    if ext in EXCEL_EXT:
        return ChatFile(kind="xls" if ext == ".xls" else "xlsx", text=_excel(data, ext))
    if ext == ".pptx":
        return ChatFile(kind="pptx", text=_pptx(data))
    if ext in (".csv", ".json"):
        return ChatFile(kind=ext[1:], text=extract(ext[1:], data, name))
    if ext == ".svg":
        return ChatFile(kind="svg", text="SVG image source:\n" + _decode_text(data))
    if ext in TEXT_EXT:
        return ChatFile(kind=ext[1:] or "text", text=_decode_text(data))
    if ext in (".doc", ".ppt"):
        raise ExtractionError(f"Old {ext} files aren't supported - save it as {ext}x and attach that")
    # Anything else: accept if it is readable text (e.g. other code or config files)
    try:
        return ChatFile(kind="text", text=_decode_text(data))
    except ExtractionError:
        raise ExtractionError("Learnix can't read this kind of file yet") from None
