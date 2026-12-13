"""Learnix AI - FastAPI application entry point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api.routes import auth, chat, insights, knowledge, ml, nlp, reports
from app.core.config import get_settings
from app.core.database import init_db
from app.core.rate_limit import RateLimitMiddleware

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("learnix")
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.environment == "production" and (settings.secret_key.startswith("change-me") or len(settings.secret_key) < 32):
        raise RuntimeError("Refusing to start: set SECRET_KEY to a random string of at least 32 characters in production")
    if settings.secret_key.startswith("change-me"):
        log.warning("Using the default development SECRET_KEY - set SECRET_KEY before exposing this server")
    init_db()
    log.info("Learnix AI %s started (database: %s)", __version__, settings.database_url.split("://")[0])
    yield


app = FastAPI(title="Learnix AI API", version=__version__, lifespan=lifespan,
              description="Self-learning AI platform: knowledge acquisition, NLP, RAG assistant, ML and predictive analytics.")

app.add_middleware(RateLimitMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    errors = []
    for e in exc.errors():
        loc = ".".join(str(x) for x in e.get("loc", []) if x != "body")
        errors.append({"field": loc, "message": e.get("msg", "Invalid value").replace("Value error, ", "")})
    msg = "; ".join(f"{e['field']}: {e['message']}" if e["field"] else e["message"] for e in errors)
    return JSONResponse({"detail": msg or "Invalid request", "errors": errors}, status_code=422)


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("Unhandled error")
    return JSONResponse({"detail": "An unexpected server error occurred."}, status_code=500)


for r in (auth.router, auth.users_router, auth.admin_router, knowledge.router, chat.router, nlp.router, ml.router, insights.router,
          reports.router):
    app.include_router(r)

# ---- Serve the built frontend (production / single-process mode) ----
dist = settings.frontend_dist
if dist.exists() and (dist / "index.html").exists():
    if (dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        candidate = (dist / full_path).resolve()
        if full_path and candidate.is_file() and dist.resolve() in candidate.parents:
            if candidate.suffix == ".apk":  # Android app download (see DEPLOY.md / learnix-android)
                return FileResponse(candidate, media_type="application/vnd.android.package-archive",
                                    filename=candidate.name, headers={"Cache-Control": "no-cache"})
            if candidate.name == "assetlinks.json":  # proves the Android app belongs to this site (no URL bar in the app)
                return FileResponse(candidate, media_type="application/json", headers={"Cache-Control": "no-cache"})
            headers = {"Cache-Control": "no-cache"} if candidate.name in ("sw.js", "manifest.webmanifest") else None
            return FileResponse(candidate, headers=headers)
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})
