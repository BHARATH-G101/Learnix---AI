# Learnix AI

**Self-Learning Artificial Intelligence System Using NLP and Machine Learning for Continuous Knowledge Acquisition and Predictive Analysis**

Learnix AI is an installable web application (PWA) that keeps learning from the documents and data you give it:

- **Knowledge acquisition**: PDF, DOCX, TXT/MD, CSV, JSON and manual text are extracted, cleaned, analysed with NLP, chunked, embedded and indexed, with exact and near-duplicate detection.
- **AI Assistant (RAG)**: answers questions from the knowledge base with numbered source citations, conversation memory, category filters and answer feedback.
- **NLP Analysis**: tokenization, preprocessing, stop-word removal, stemming, named entities, keywords, topic classification, sentiment, readability, summarization and text similarity.
- **Machine Learning**: classification, regression, clustering and anomaly detection with scikit-learn, evaluated on held-out data against baselines (accuracy, precision, recall, F1, ROC AUC, R², RMSE, MAE, MAPE, silhouette, …).
- **Predictive Analytics**: score CSV files or single records, time-series forecasting, confidence and prediction intervals, model comparison, exportable results.
- **Knowledge Base, Learning Activity, Reports (PDF/CSV), Settings**, JWT auth with roles, audit log, rate limiting.

> **How the system "learns".** New knowledge is added to a searchable vector index and is used by the assistant immediately. ML models learn only when you train or retrain them. Feedback on answers is stored and reported. The language model's own weights are **not** changed by conversations.

---

## Put it online

To run Learnix AI on the internet 24/7 (Render + Supabase database + Cloudflare R2 file storage, free tiers) instead of on `localhost`, follow **[DEPLOY.md](DEPLOY.md)**.

## Start here after cloning

Everything needed is in this repository. Your Python packages, JavaScript packages, built app and database are **not** stored in git (they only work on the computer that made them, and the database holds private accounts), so a one-click setup recreates them:

| | Windows | macOS / Linux |
|---|---|---|
| **1. Install once** | [Python 3.12](https://www.python.org/downloads/) (tick *Add python.exe to PATH*) and [Node.js LTS](https://nodejs.org/) | Python 3.10-3.12 and Node.js 18+ |
| **2. Set up** (first time, ~5 min) | double-click **`setup.cmd`** | `bash setup.sh` |
| **3. Start** (every time) | double-click **`start.cmd`** | `bash start.sh` |

Then open **http://localhost:8000**. Setup installs all packages, builds the app, creates `.env` with a fresh random `SECRET_KEY`, prepares the database and offers to create your admin account (or just sign up in the app: the first account becomes admin). Running setup again is safe; it never overwrites your `.env` or data.

In VS Code: open this folder, run **Terminal → Run Task → First-time setup (after cloning)** once, then press **Ctrl+Shift+B** to start the backend and the live-reloading frontend (http://localhost:5173).

## Contents

1. [Architecture](#architecture)
2. [Requirements](#requirements)
3. [Quick start (development)](#quick-start-development)
4. [Load the demo content](#load-the-demo-content)
5. [Configuration](#configuration)
6. [AI answer engines (Claude, Ollama, built-in)](#ai-answer-engines)
   - [Google sign-in](#google-sign-in)
7. [Neural embeddings (optional)](#neural-embeddings-optional)
8. [Tests](#tests)
9. [Production build (single server)](#production-build-single-server)
10. [Docker + PostgreSQL/pgvector](#docker--postgresqlpgvector)
11. [Installing as an app (PWA / desktop)](#installing-as-an-app-pwa--desktop)
12. [Roles and security](#roles-and-security)
13. [Troubleshooting](#troubleshooting)

---

## Architecture

```
frontend/  React 18 + TypeScript + Vite + Tailwind + Framer Motion + Recharts (PWA)
   │  /api (JSON, JWT bearer)
backend/   FastAPI
   ├── app/core        config, database (SQLite or PostgreSQL+pgvector), security (bcrypt, JWT, RBAC), rate limiting
   ├── app/engines
   │    ├── acquisition  extract → clean → NLP → chunk → embed → dedupe → index (background task)
   │    ├── nlp          tokenizer, NER, RAKE keywords, TextRank summaries, topic + sentiment
   │    ├── embeddings   sentence-transformers or hashing fallback; vector search (pgvector or NumPy)
   │    ├── rag          hybrid retrieval (vector + keyword) and answer generation (Claude / Ollama / extractive)
   │    ├── ml           profiling, training/evaluation, prediction with uncertainty, forecasting
   │    └── reports      PDF (ReportLab) and CSV
   ├── app/api/routes   auth, knowledge, chat, nlp, ml, insights (dashboard/activity/audit), reports
   ├── scripts          seed_demo.py, generate_samples.py, make_icons.py
   └── tests            pytest suite (API-level, uses a temporary database)
database/init.sql      enables pgvector for PostgreSQL
samples/               demo documents and datasets
```

In production the FastAPI server also serves the built frontend, so one process (one port) runs everything.

## Requirements

| Tool | Version |
|---|---|
| Python | 3.10 – 3.12 (tested on 3.12) |
| Node.js | 18+ (tested on 22 and 26) |
| Optional | Docker Desktop (for PostgreSQL/pgvector), Ollama (local LLM) |

## Quick start (development)

**1. Backend** (from the project root):

Windows (PowerShell):
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

macOS / Linux:
```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
```

The API runs at http://127.0.0.1:8000 (interactive docs: http://127.0.0.1:8000/docs). Data is stored in `backend/data/` (SQLite database, uploads, trained models). No database server is needed.

**2. Frontend** (second terminal):
```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**. Click **Create an account**: the **first account becomes the administrator**; later sign-ups get the *analyst* role.

## Load the demo content

Sample documents (`samples/knowledge`) and datasets (`samples/datasets`) are included. Either upload them from the UI (Knowledge Acquisition and Machine Learning pages), or let the seeding script do it through the API (it registers the account if it does not exist):

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\seed_demo.py --email you@example.com --password "YourPassw0rd" --name "Your Name"
```

It uploads 6 documents and 4 datasets, then trains and evaluates: 5 churn classifiers (compared), a house-price regressor with prediction intervals, an anomaly detector for machine sensors, customer clustering and a 12-month revenue forecast. Use `samples/datasets/house_prices_to_score.csv` on the Predictive Analytics page to score new rows.

The sample datasets are synthetic (generated by `scripts/generate_samples.py` with a fixed seed). Regenerate them with `python scripts/generate_samples.py`.

## Configuration

**Portable database.** The SQLite database (`backend/data/learnix.db`) stores the locations of uploads, datasets and trained models *relative* to `backend/data`, so the whole project folder can be copied or cloned to any computer and path. Databases from older versions (with full paths) are converted automatically at start-up.

Copy `.env.example` to `.env` in the project root (or `backend/.env`) and edit. All settings are read **only by the backend**; nothing secret is shipped to the browser.

| Variable | Default | Purpose |
|---|---|---|
| `ENVIRONMENT` | `development` | `production` refuses to start without a strong `SECRET_KEY` |
| `SECRET_KEY` | dev placeholder | JWT signing key: ≥ 32 random characters in production |
| `DATABASE_URL` | SQLite in `backend/data` | e.g. `postgresql+psycopg://user:pass@host:5432/learnix` |
| `CORS_ORIGINS` | `http://localhost:5173,…` | Allowed browser origins (dev server) |
| `MAX_UPLOAD_MB` | `25` | Per-file upload limit |
| `RATE_LIMIT_AUTH_PER_MINUTE` / `RATE_LIMIT_API_PER_MINUTE` | `10` / `240` | Per-IP limits |
| `EMBEDDING_BACKEND` | `auto` | `auto`, `sentence-transformers` or `hashing` |
| `LLM_PROVIDER` | `auto` | `auto`, `anthropic`, `ollama` or `extractive` |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | empty, `claude-opus-5-5` | Claude answers |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | `http://localhost:11434`, `llama3.1` | Local open-source LLM |

Generate a secret key: `python -c "import secrets; print(secrets.token_urlsafe(48))"`

## AI answer engines

The assistant always retrieves relevant knowledge first, then writes the answer with one of these engines (`LLM_PROVIDER=auto` picks the first available):

1. **Anthropic Claude** (best quality). Set `ANTHROPIC_API_KEY` in `.env` and restart the backend. Get a key from the Claude Console (console.anthropic.com). The model is told to answer only from the retrieved sources and cite them as [1], [2], …
2. **Groq** and **Google Gemini** (free tiers; several keys each, e.g. from different accounts, as comma-separated `GROQ_API_KEYS` / `GEMINI_API_KEYS`: keys are used in turn, a rate-limited key rests while the next one answers, an invalid key is skipped, and if all Groq keys are exhausted Gemini answers - order set by `LLM_ORDER`). Groq: Create a key at https://console.groq.com/keys and put it in `.env`:
   `GROQ_API_KEY=gsk_...`. Choose the model with `GROQ_MODEL` (default `llama-3.3-70b-versatile`); if Groq retires that model, Learnix automatically switches to a current one and logs which.
3. **Ollama** (local, open-source, free, private). Install from https://ollama.com, run `ollama pull llama3.1`, keep Ollama running; Learnix detects it at `OLLAMA_BASE_URL`.
4. **Built-in extractive QA** (no setup, fully offline). Selects the most relevant sentences from the sources and cites them. It does not compose new prose, and the UI labels these answers as *extractive*.

If a configured LLM fails at runtime, the answer falls back to extractive mode and is labelled accordingly. **Settings → System** shows which engine is active.

## Neural embeddings (optional)

By default (`EMBEDDING_BACKEND=auto`) the app uses `sentence-transformers/all-MiniLM-L6-v2` when installed, otherwise a built-in lexical **hashing** embedder (word + character n-grams). Hashing works well for keyword-rich text but is not truly semantic. For semantic search:

```powershell
.\.venv\Scripts\python.exe -m pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-ml.txt
```

Restart the backend, then run **Settings → System → Re-embed all entries** (admin) so existing knowledge uses the new model. Each entry records which embedding model produced it.

## Google sign-in

The login page can show **Sign in with Google** / **Sign up with Google**. It is off until you give the server a Google OAuth client ID.

1. Open [Google Cloud Console](https://console.cloud.google.com/) and select or create a project.
2. **APIs & Services → OAuth consent screen**: choose *External*, fill in the app name (Learnix AI), support email and developer email, and save. While the app is in *Testing*, add the Google accounts that may sign in under *Test users* (or publish the app).
3. **APIs & Services → Credentials → Create credentials → OAuth client ID**, type **Web application**.
4. Under **Authorized JavaScript origins** add every address you open Learnix from, for example `http://localhost:5173`, `http://localhost:8000` and your HTTPS domain. No redirect URIs are needed (the button uses a popup).
5. Copy the **Client ID** (ends in `.apps.googleusercontent.com`) into `.env`:
   ```
   GOOGLE_CLIENT_ID=1234567890-abc.apps.googleusercontent.com
   ```
6. Restart the backend. **Settings → System** shows *Google sign-in: on*, and the button appears on the login page.

How it works and what it means for accounts:
- Google returns a signed ID token to the browser; the backend checks the signature with Google's public keys, that the token was issued for *your* client ID, that it has not expired, and that Google has verified the email. No Google password ever reaches Learnix.
- First Google sign-in with a new email **creates the account** (role *analyst*; the very first account on a fresh install becomes *admin*). If an account with that email already exists, it is **linked** and the person can then use either Google or their password.
- Google-only accounts have no password; an admin can set one from **Settings → Users**. Disabled accounts cannot sign in with Google either.
- Use `localhost`, not `127.0.0.1`, during development unless you add that origin too; Google only accepts the exact origins you registered.

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```

33 API-level tests cover authentication, validation, RBAC and audit logging, NLP functions, document processing (TXT/PDF/DOCX), duplicate detection, invalid-upload rejection, keyword and semantic search, entry versioning, RAG chat with sources and follow-up context, feedback, conversation isolation, every ML task (with checks that models beat their baselines), prediction intervals, forecasting vs a naive baseline, and all PDF/CSV reports. Tests use a temporary database and never touch `backend/data`.

Frontend type-check: `cd frontend; npm run typecheck`.

## Production build (single server)

```powershell
cd frontend
npm install
npm run build
cd ..\backend
$env:ENVIRONMENT="production"; $env:SECRET_KEY="<your long random key>"   # or put them in .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open http://localhost:8000. The backend serves `frontend/dist` (with SPA routing) and the API on the same origin. Put it behind a reverse proxy with HTTPS (Caddy, nginx, IIS) for internet access; PWA installation and service workers require HTTPS except on `localhost`.

## Docker + PostgreSQL/pgvector

```bash
cp .env.example .env        # set SECRET_KEY (and optionally ANTHROPIC_API_KEY)
docker compose up --build
```

Open http://localhost:8000. Compose runs `pgvector/pgvector:pg16` (initialised by `database/init.sql`) and the app container (frontend built in a Node stage, served by FastAPI). Vector search then uses pgvector's cosine distance in SQL. Add neural embeddings to the image with `docker compose build --build-arg WITH_ML=1`. An Ollama server on the host is reachable via `host.docker.internal`.

To use an existing PostgreSQL without Docker: install the pgvector extension, run `database/init.sql`, and set `DATABASE_URL`. Tables are created automatically at start-up.

## Installing as an app (PWA / desktop)

Learnix AI is a Progressive Web App (manifest, icons, service worker, offline page). With the **production build** running:

- **Chrome / Edge (Windows, macOS, Linux, ChromeOS):** click the install icon in the address bar or **Settings → Install app** inside Learnix. It then opens in its own window from the Start menu / Dock like a desktop app.
- **Android:** browser menu → *Install app*.
- **iOS / iPadOS Safari:** Share → *Add to Home Screen*.

The service worker caches the app shell only (never API data), so the UI loads offline and shows an offline notice until the server is reachable again. The dev server (`npm run dev`) deliberately does not register the service worker.

**Launch animation and icons.** On Android the installed app opens with the system splash (the icon on the `background_color` from the manifest), then the animated Learnix splash plays: the chip core appears, traces grow outward, nodes light up, the AI badge pulses and the wordmark rises. It is inlined in `frontend/index.html`, so it paints before the JavaScript bundle loads. It plays on every fresh launch of the installed app and once per browser session on phones and tablets, follows the light/dark theme, can be skipped with a tap, and is shortened for users who enable reduced motion. Add `?splash=1` to any URL to preview it on a desktop. Icons come from `frontend/public/icons/learnix-icon-dark.svg`; after changing that file, regenerate the PNGs (including the Android maskable icon) with `python backend/scripts/make_icons.py` (uses an installed Edge or Chrome to render the SVG).

*Native installer (optional):* the PWA is the supported desktop route. If you need a standalone `.exe`/`.dmg`, wrap the production URL in a Tauri or Electron shell; the backend still has to run as a service. This wrapper is not included or tested here.

## Roles and security

| Role | Can |
|---|---|
| **viewer** | read knowledge, chat, run NLP analyses, run predictions, download reports |
| **analyst** | + add/edit/delete knowledge, upload datasets, train/delete models |
| **admin** | + manage users and roles, re-index embeddings, view the audit log |

- Passwords hashed with bcrypt; JWT (HS256) access tokens; role checked against the database on every request; deactivated users are rejected immediately.
- Pydantic validation on every input; uploads checked for extension, size and file signature, and stored under random names.
- Per-IP rate limiting (stricter on login/register), security headers, generic error messages (no stack traces).
- Audit log of sign-ins (including failures), role changes, uploads, deletions, training and re-indexing.
- API keys live only in the server's environment; the frontend never receives them.

## Troubleshooting

- **"Application Control policy has blocked this file" (Windows Smart App Control)** when installing packages: use `python -m pip …` instead of `pip.exe`. If a compiled package is blocked (this happened with `torch`/`regex` during development), skip the optional `requirements-ml.txt`; the app falls back to the hashing embedder automatically.
- **Assistant says "extractive"**: no LLM is configured or reachable; see [AI answer engines](#ai-answer-engines).
- **429 Too Many Requests**: raise the rate limits in `.env` for local load testing.
- **Changed the embedding model**: run *Re-embed all entries* in Settings → System.
- **Reset all data (development)**: stop the backend and delete `backend/data/`.
