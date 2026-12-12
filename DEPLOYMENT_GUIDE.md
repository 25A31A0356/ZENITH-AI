# ZENITH AI — Production Deployment Guide

> **Current Localhost Status:** All upgrades are running locally for verification before any commit/push to GitHub (`main`). Push to GitHub only after you review the upgraded localhost app and approve syncing to remote.

---

## Architecture Overview

GitHub Pages (`https://25a31a0356.github.io/ZENITH-AI/`) hosts only static HTML/JS/CSS and **cannot execute Python, FastAPI, or PostgreSQL**. Therefore, production hosting splits cleanly into two deployment models:

1. **Option A (Recommended Single-Origin Blueprint via Render):** Serves both the FastAPI backend + Alembic PostgreSQL migrations + built Vite React SPA together on one HTTPS origin.
2. **Option B (Split Frontend + Backend):** GitHub Pages serves `frontend/dist` (via `.github/workflows/pages.yml` with `VITE_BASE_PATH=/ZENITH-AI/`) while FastAPI runs on Render / Cloud Run / Railway and connects via CORS + `VITE_API_BASE` or `?backend=<BACKEND_URL>`.

---

## 1. PostgreSQL + pgvector Setup (Persistent Production Database)

1. Provision a PostgreSQL instance (e.g., Render Managed PostgreSQL, Neon, Supabase, or Docker `pgvector/pgvector:pg16`).
2. Obtain the SQLAlchemy async connection string:
   ```text
   postgresql+asyncpg://USER:PASSWORD@HOST:5432/DB_NAME
   ```
3. Run Alembic migrations before starting Uvicorn:
   ```powershell
   .\.venv\Scripts\alembic.exe -c backend/alembic.ini upgrade head
   ```
   On Linux/Render:
   ```bash
   alembic -c backend/alembic.ini upgrade head
   ```
   *(Migrations included: `0001_initial_schema` -> `0002_pgvector_support` -> `0003_workflows` -> `0004_platform_upgrade`.)*

---

## 2. Environment Variables (Backend Secrets Never in Frontend)

Set the following on your hosting provider (never commit `.env`):

| Variable | Required? | Purpose |
| --- | --- | --- |
| `APP_ENV` | Yes (`production`) | Disables dev defaults and enables production behavior |
| `JWT_SECRET_KEY` | **Required** | Strong 32+ char random secret for JWT & Fernet key derivation |
| `DATABASE_URL` | **Required** | `postgresql+asyncpg://...` for persistent storage |
| `CORS_ORIGINS` | **Required** | Comma-separated frontend origins, e.g. `https://25a31a0356.github.io` |
| `GEMINI_API_KEY` | Optional | Enables live Google Gemini models + Google Flow / Veo |
| `OPENAI_API_KEY` | Optional | Enables live OpenAI GPT models |
| `GROQ_API_KEY` | Optional | Enables live Groq models |
| `GITHUB_TOKEN` | Optional | Authenticated GitHub inspection & higher API rate limits |
| `GOOGLE_OAUTH_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_SECRET` | Optional | Live Gmail, Google Calendar, and YouTube Data/Studio OAuth |
| `RATE_LIMIT_PER_MINUTE` | Optional (`60`) | Request quota per user/IP |

---

## 3. Deploying Backend to Render (`render.yaml`)

1. Sign in to [Render](https://dashboard.render.com) with GitHub.
2. Click **New -> Blueprint** and select `25A31A0356/ZENITH-AI`.
3. Render reads `render.yaml`, builds frontend (`npm run build`), installs Python dependencies (`backend/requirements.txt`), runs database schema init, and launches Uvicorn cleanly on HTTPS.
4. Once live, copy your HTTPS service URL (for example `https://zenith-ai-backend.onrender.com`).

---

## 4. Connecting GitHub Pages Frontend (`pages.yml`)

Once your backend HTTPS URL is live:

1. Either set repository Variable `VITE_API_BASE` in GitHub Repo **Settings -> Secrets and variables -> Actions** and update `.github/workflows/pages.yml` build env (`VITE_API_BASE: ${{ vars.VITE_API_BASE }}`), **OR**
2. Visit `https://25a31a0356.github.io/ZENITH-AI/` and enter the live backend URL under **Backend Server URL** (stored in browser `localStorage`) or open:
   ```text
   https://25a31a0356.github.io/ZENITH-AI/?backend=https://your-backend-url.onrender.com
   ```
3. Ensure the backend `CORS_ORIGINS` includes `https://25a31a0356.github.io`.

---

## 5. Production Verification Checklist (Execute After Deploy)

Before declaring production live, test every item against the deployed HTTPS URLs:

- [ ] `GET https://<backend>/api/system/health` returns `{"status": "healthy"}` with `database.connected: true`
- [ ] User sign-up (`/api/auth/register`) and login (`/api/auth/login`) succeed over HTTPS
- [ ] Creating a Workflow in **Workflow Studio** or cloning from **Workflow Marketplace** persists across browser refresh
- [ ] Uploading a CSV to **Data Lab** returns Data Quality Score and exports `.md` / `.json` / `.csv`
- [ ] Uploading a document to **Document Intelligence** inspects text/tables cleanly
- [ ] Executing a multi-agent task in **AI Command Center** streams live SSE progress events on `/api/events/stream`
- [ ] **Analytics** KPIs update from persisted DB executions and **Security Center** reports RBAC & Fernet status
- [ ] Mobile viewport drawer navigation renders cleanly without horizontal overflow
