"""Image generation with Google Gemini image models, using the same Gemini key pool (rotation + failover)."""
from __future__ import annotations

import logging
import re

import httpx

from app.core.config import get_settings
from app.engines.rag.keypool import AllKeysFailed, RequestRejected, get_pool
from app.engines.rag.llm import _call_transient, _raise_for, provider_keys

log = logging.getLogger("learnix.imagegen")

_model_override: dict = {"model": None}

IMAGE_INTENT = re.compile(
    r"^\s*(please\s+)?(generate|create|make|draw|design|paint|render|produce|illustrate|sketch)\b"
    r"[^.?!\n]{0,80}\b(image|picture|photo|illustration|logo|drawing|poster|wallpaper|icon|art|artwork|banner|thumbnail|sticker|portrait)s?\b",
    re.I,
)


class ImageGenError(RuntimeError):
    """A friendly, user-facing reason why no image was made."""


def wants_image(message: str) -> bool:
    return bool(IMAGE_INTENT.search(message))


def _pick_model(key: str) -> str | None:
    s = get_settings()
    r = httpx.get(f"{s.gemini_base_url}/models", headers={"x-goog-api-key": key}, params={"pageSize": 200}, timeout=15)
    if r.status_code != 200:
        return None
    names = [m.get("name", "").removeprefix("models/") for m in r.json().get("models", [])
             if "generateContent" in (m.get("supportedGenerationMethods") or [])]
    imgs = [n for n in names if "image" in n and "gemini" in n]
    return (sorted(imgs, key=lambda n: ("flash" not in n, "preview" in n, n))[0]) if imgs else None


def _with_key(key: str, prompt: str) -> tuple[bytes, str, str]:
    import base64

    s = get_settings()
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]}}
    headers = {"x-goog-api-key": key, "Content-Type": "application/json"}

    def call(model: str) -> httpx.Response:
        return _call_transient(lambda: httpx.post(f"{s.gemini_base_url}/models/{model}:generateContent",
                                                  headers=headers, json=body, timeout=180))

    model = _model_override["model"] or s.gemini_image_model
    r = call(model)
    if r.status_code == 404:
        replacement = _pick_model(key)
        if replacement and replacement != model:
            log.warning("Gemini image model %s unavailable; using %s (set GEMINI_IMAGE_MODEL to choose)", model, replacement)
            _model_override["model"] = model = replacement
            r = call(model)
    _raise_for(r, "Gemini", ("API_KEY_INVALID", "API key not valid", "API key expired"))
    cands = r.json().get("candidates") or []
    caption, image, mime = "", None, "image/png"
    for part in ((cands[0].get("content") or {}).get("parts") or []) if cands else []:
        data = part.get("inlineData") or part.get("inline_data")
        if data and data.get("data"):
            image = base64.b64decode(data["data"])
            mime = data.get("mimeType") or data.get("mime_type") or mime
        elif part.get("text"):
            caption += part["text"]
    if image is None:
        reason = (cands[0].get("finishReason") if cands else None) or (r.json().get("promptFeedback") or {}).get("blockReason")
        raise RequestRejected(f"no image returned ({reason or 'unknown reason'})")
    return image, mime, caption.strip()


def generate_image(prompt: str) -> tuple[bytes, str, str, str]:
    """Returns (image bytes, mime type, caption, model). Raises ImageGenError with a friendly reason."""
    keys = provider_keys("gemini")
    if not keys:
        raise ImageGenError("Image generation uses Google Gemini - add GEMINI_API_KEYS to turn it on.")
    try:
        (img, mime, caption), _ = get_pool("gemini", keys).run(lambda k: _with_key(k, prompt))
    except RequestRejected as exc:
        msg = str(exc)
        if "no image returned" in msg:
            raise ImageGenError("Google didn't return an image for this request (it may have been blocked by its safety "
                                "rules). Try describing it differently.") from exc
        raise ImageGenError("Google rejected this image request. The Gemini keys may not include image generation - "
                            "check in Google AI Studio that an image model is available for them.") from exc
    except AllKeysFailed as exc:
        raise ImageGenError("Google didn't create the image. Its image models have no free tier, so the Gemini key needs "
                            "billing turned on in Google AI Studio. If it already has billing, please try again later.") from exc
    return img, mime, caption, _model_override["model"] or get_settings().gemini_image_model
