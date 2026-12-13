"""Build the Learnix AI app icons from the brand SVGs.

Source artwork: frontend/public/icons/learnix-icon-dark.svg and learnix-icon-light.svg (1024x1024).
Writes:
  frontend/public/favicon.svg                 dark rounded tile (browser tab)
  frontend/public/icons/icon-192.png          dark rounded tile, purpose "any"
  frontend/public/icons/icon-512.png          dark rounded tile, purpose "any"
  frontend/public/icons/maskable-512.png      full-bleed tile, art inside the Android safe zone (purpose "maskable")
  frontend/public/icons/apple-touch-icon.png  180x180 full-bleed (iOS rounds it itself)

SVG is rasterised with headless Microsoft Edge or Google Chrome (no extra Python packages needed):
    python scripts/make_icons.py
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "frontend" / "public"
ICONS = PUBLIC / "icons"

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "google-chrome", "chromium", "chromium-browser", "microsoft-edge",
]


def browser() -> str:
    for b in BROWSERS:
        if os.path.isabs(b) and Path(b).exists():
            return b
        if not os.path.isabs(b) and shutil.which(b):
            return shutil.which(b)  # type: ignore[return-value]
    sys.exit("No Chrome/Edge found to rasterise SVG icons.")


def parts(svg: str) -> tuple[str, str]:
    """Return (<defs>...</defs>, inner artwork <svg ...>...</svg>) from a brand icon file."""
    svg = re.sub(r"<metadata>.*?</metadata>", "", svg, flags=re.S)
    defs = re.search(r"<defs>.*?</defs>", svg, re.S).group(0)
    start = svg.index('<svg x="100"')
    end = svg.rindex("</svg>")  # closing tag of the outer svg
    return defs, svg[start:end]


def tile(defs: str, art: str, *, rounded: bool, art_box: tuple[int, int], px: int = 1024) -> str:
    pos, size = art_box
    art = art.replace('x="100" y="100" width="824" height="824"', f'x="{pos}" y="{pos}" width="{size}" height="{size}"', 1)
    rx = ' rx="224"' if rounded else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="{px}" height="{px}">{defs}'
            f'<rect width="1024" height="1024"{rx} fill="url(#t)"/>{art}</svg>')


def render(svg: str, out: Path, size: int, exe: str) -> None:
    with tempfile.TemporaryDirectory() as td:
        html = Path(td) / "icon.html"
        html.write_text('<!doctype html><html><body style="margin:0;background:transparent;overflow:hidden">'
                        f"{svg}</body></html>", encoding="utf-8")
        shot = Path(td) / "shot.png"
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        f"--user-data-dir={Path(td) / 'profile'}", "--default-background-color=00000000",
                        f"--window-size={size},{size}", f"--screenshot={shot}", html.as_uri()],
                       check=True, capture_output=True, timeout=90)
        img = Image.open(shot).convert("RGBA")
        if img.size != (size, size):
            img = img.crop((0, 0, size, size))
        img.save(out, optimize=True)


def main() -> None:
    exe = browser()
    defs, art = parts((ICONS / "learnix-icon-dark.svg").read_text(encoding="utf-8"))
    (PUBLIC / "favicon.svg").write_text(tile(defs, art, rounded=True, art_box=(100, 824), px=64), encoding="utf-8")
    jobs = [
        ("icon-192.png", 192, True, (100, 824)),
        ("icon-512.png", 512, True, (100, 824)),
        # Maskable: Android crops to its own shape (as small as a circle of 80% diameter); keep art inside.
        ("maskable-512.png", 512, False, (212, 600)),
        ("apple-touch-icon.png", 180, False, (150, 724)),
    ]
    for name, size, rounded, box in jobs:
        render(tile(defs, art, rounded=rounded, art_box=box, px=size), ICONS / name, size, exe)
        print(name, Image.open(ICONS / name).size)


if __name__ == "__main__":
    main()
