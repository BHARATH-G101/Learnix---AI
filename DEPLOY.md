# Put Learnix AI online (Render + Supabase)

Result: a permanent HTTPS address such as `https://learnix-ai.onrender.com` that works from any phone or laptop
(and installs as an app on Android), with no need to run anything on your PC.

| Part | Service | Cost |
|---|---|---|
| App (website + API, built from this repository's `Dockerfile`) | [Render](https://render.com) | Free |
| Database (accounts, knowledge, chats, models, logs) | [Supabase](https://supabase.com) PostgreSQL + pgvector | Free |
| Uploaded files, datasets, trained models | [Cloudflare R2](https://dash.cloudflare.com/?to=/:account/r2) | Free (10 GB) |
| AI answers (optional) | [Groq](https://console.groq.com/keys) | Free tier |

Time: about 15 minutes. Every later `git push` redeploys automatically.

---

## 1. Supabase: get the database connection string

1. Open your project on supabase.com and click **Connect** (top bar).
2. Choose **Session pooler** (works from Render and every network) and copy the URI. It looks like
   `postgresql://postgres.abcdefgh:[YOUR-PASSWORD]@aws-0-<region>.pooler.supabase.com:5432/postgres`
3. Replace `[YOUR-PASSWORD]` with your database password (Project Settings → Database → reset it if you forgot).
   If the password contains `@ : / ? # %`, use only letters and numbers, or URL-encode those characters.
4. Note the region in the address (e.g. `ap-south-1` = Mumbai); pick the nearest Render region in step 3.

You paste this string only into Render (and, for step 2, into your own terminal). Never commit it to git.

## 2. (Optional) Copy your current local data into Supabase

Skip this to start online with an empty app (the first account you register becomes admin).
To keep your existing accounts, knowledge, chats and model results, run this on your PC (backend folder):

```powershell
cd "C:\Users\mguru\Downloads\NEW\neurolearn-ai\backend"
$env:TARGET_DATABASE_URL = "postgresql://postgres.abcdefgh:YOUR-PASSWORD@aws-0-region.pooler.supabase.com:5432/postgres"
.\.venv\Scripts\python.exe scripts\copy_to_postgres.py
```

It prints the number of rows copied per table. The Supabase database must be empty (the script refuses otherwise).
Uploaded files and trained models are copied separately into R2 (step 2b).

## 2b. Cloudflare R2: storage for uploaded files (so nothing is ever lost)

1. Cloudflare dashboard → **R2 Object Storage** → **Create bucket**, name it e.g. `learnix-files`
   (location: Automatic; leave it private, no public access needed).
2. On the R2 overview page copy your **Account ID**.
3. **Manage R2 API Tokens** (or *API* → *Manage API tokens*) → **Create API token**:
   permission **Object Read & Write**, apply to **Specific bucket → learnix-files** → Create.
   Copy the **Access Key ID** and **Secret Access Key** (shown once).
4. Put these four values into Render (step 3): `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`.
5. (Optional) to move the files already on your PC into the bucket, add the same four lines to your local `.env`
   and run from the backend folder: `.\.venv\Scripts\python.exe scripts\copy_files_to_r2.py`
   (files from before R2 are also copied automatically the first time the app reads them).

## 3. Render: create the web service

1. Sign in at [render.com](https://render.com) with your GitHub account and allow access to the
   **Learnix-AI** repository (private repositories are fine).
2. **New → Blueprint**, choose the **Learnix-AI** repository. Render reads `render.yaml` and proposes a
   web service called `learnix-ai`.
3. Fill in the values it asks for:
   - `DATABASE_URL`: the Supabase connection string from step 1
   - `GROQ_API_KEY`: your Groq key (or leave empty for extractive answers)
   - `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`: from step 2b
   - `GOOGLE_CLIENT_ID`: leave empty unless you use Google sign-in
   (`SECRET_KEY` is generated automatically.)
4. **Apply**. The first build takes about 5-8 minutes (it installs everything and builds the app).
   When the log shows `Application startup complete`, open the address Render shows at the top.

(Alternative without the Blueprint: **New → Web Service**, pick the repo, Runtime **Docker**, plan **Free**,
health check path `/api/health`, and add the environment variables listed in `render.yaml` by hand.)

## 4. After the first deploy

- **Sign in** (or register: on an empty database the first account becomes admin).
- **Settings → Users → Who can sign up**: choose *Needs approval* or *Closed* so strangers who find the link
  cannot create accounts.
- **Settings → System** should show *database: postgresql, vector search: pgvector*, *File storage: Cloudflare R2*
  and your AI engine.
- **Service already created before R2 was added?** Render → your service → **Environment** → add the four `R2_*`
  variables → Save (the app restarts and uses R2 from then on).
- **Install on Android**: open the address in Chrome → menu → *Install app*.
- **Google sign-in** (optional): in Google Cloud Console add `https://<your-app>.onrender.com` to
  *Authorized JavaScript origins*, then set `GOOGLE_CLIENT_ID` in Render → Environment.

## Updating

Commit and `git push` as usual: Render rebuilds and redeploys automatically (about 5 minutes).
Change secrets or settings in Render → your service → **Environment** (it restarts the app).

## Free-plan limits (and the paid fixes)

| Limit | Effect | Fix |
|---|---|---|
| Sleeps after 15 minutes without visitors | the next visit takes ~1 minute to wake up | Render Starter plan ($7/month) |
| No permanent disk | without R2, uploaded files and trained models are lost on each restart | **set the `R2_*` variables** (free); with Supabase + R2 nothing is lost |
| 512 MB memory | fine for normal use; very large uploads or training on big datasets may be slow | larger instance |
| Supabase free project pauses after a week of no activity | Supabase emails you; restore it from the dashboard | Supabase Pro |

## Troubleshooting

- **Build fails**: open the Render build log; the last red lines say why. Paste them to your assistant.
- **"Application failed to respond" / health check fails**: check the runtime log for a database error;
  usually `DATABASE_URL` is wrong (password, or Transaction pooler port 6543 instead of the Session pooler 5432).
- **Refusing to start: set SECRET_KEY**: make sure `SECRET_KEY` exists in Render → Environment
  (Blueprint creates it; manual setups need a random 32+ character value).
- **Answers say "extractive"**: `GROQ_API_KEY` is missing or wrong (Settings → System shows the active engine).
