# ZENITH AI — Functionality Audit & Repair Report (Prompt 1 Final Report)

> **Scope & Localhost State:** All repairs are live and verified on localhost (`http://localhost:5173` <-> `http://127.0.0.1:8001`). Changes remain **local only** (uncommitted / unpushed to GitHub) pending your review before Prompt 2 and GitHub sync.

---

## 1. Problems Discovered (Root Causes)

1. **[CRITICAL SECURITY] Provider API Key Reflected in Error Responses (`provider.py`, `system.py`):**
   - `_call_gemini()` placed the Gemini key in the URL query string (`?key=...`). When HTTP calls failed (`400 Bad Request`), `httpx.HTTPStatusError` included the raw URL + API key directly in `/api/models/test` responses.
2. **[HIGH] Live Database Permission Policy Deadlock & DB Path Drift (`nexus_local.db`, `config.py`):**
   - In the root `nexus_local.db`, `READ` and `WRITE` permission policies were persisted with `auto_allow=False, requires_approval=True`, causing **10/10** initial live chat prompts to pause in `AWAITING_APPROVAL` (even read-only Q&A).
   - Meanwhile `config.py` defaulted to `backend/nexus_local.db` while `.env` referenced `./nexus_local.db` relative to working directory, allowing split local SQLite files if started from different directories.
   - `mod_gemini` in `nexus_local.db` also held a mismatched OpenAI (`sk-proj-...`) key, causing Gemini calls to return `400 Bad Request`.
3. **[HIGH] Chat Intent Misclassifications (`planner.py`, `engine.py`):**
   - Image attachments (`.png`/`.jpg`) with `"Analyze this PNG image..."` routed to `DocumentAgent` instead of `VisionAgent` because `document` dict order tied `vision` when `has_docs=True`.
   - Natural-language workflow creation (`"Create a workflow that accepts an Excel file..."`) missed the substring `"create workflow"` and routed to `DataAgent` instead of `WorkflowAutomationAgent`.
   - `"Build a 4-week study and project plan..."` fell back to `GeneralAssistant`.
4. **[HIGH] Workflow `data_analyzer` Tool Returned Only File List (`tools/executor.py`) & Studio Input Gap (`WorkflowBuilder.tsx`):**
   - Running workflows with `tool_id="data_analyzer"` from Workflow Studio returned file summaries without running real `pandas`/`numpy` statistical profiling or generating `DataChart` data.
   - `WorkflowBuilder.tsx` always sent empty `initial_input = {}` when clicking **Run Workflow**, lacked an uploaded file selector, lacked a Delete Workflow button, and missed Node Inspector fields for `loop`, `filter`, `delay`, `file_generation`, `webhook_trigger`, and output fallback messages.
5. **[MEDIUM] Inaccurate Image Pixel Sizes & Unhandled 500 on Malformed Uploads (`documents.py`, `files.py`, `specialists.py`):**
   - PyMuPDF `page.rect` returned 72-DPI PDF points (`12x7`) instead of true pixel dimensions (`16x10`), and Windows C-level MuPDF file locks caused `PermissionError` / HTTP `500` when cleaning up corrupt `.pdf` uploads instead of returning HTTP `400`.
6. **[MEDIUM] Chat Workflow Preview & Stop Control (`ChatPanel.tsx`, `specialists.py`, `ai_generator.py`):**
   - `WorkflowAutomationAgent` only returned transient text rather than saving an executable workflow record or rendering a clickable **Open in Workflow Studio** card in Chat.

---

## 2. Problems Repaired

- **Security & Secret Hygiene (`backend/app/core/security.py`, `provider.py`, `system.py`):**
  - Added `redact_secrets()` masking query keys, Bearer tokens, and provider key patterns (`sk-`, `gsk_`, `AIza`, `AQ.`, `ghp_`) in all LLM/test errors.
  - Switched Gemini REST calls from `?key=` URL query strings to `"x-goog-api-key"` HTTP header.
  - Added provider key-prefix validation on `PUT /api/models` (rejecting mismatched `sk-` keys on `gemini` with `400`).
  - Repaired `nexus_local.db`: restored `READ` & `WRITE` `auto_allow=1, requires_approval=0`, cleared stale locked `READ` approvals, cleared mismatched `mod_gemini` key, and restored `mod_local` active.
  - Added `@field_validator("database_url")` in `config.py` so relative `sqlite+aiosqlite:///./...` paths always normalize to `ROOT_DIR`.
- **Execution Engine, Planner & Agents (`planner.py`, `engine.py`, `specialists.py`, `ai_generator.py`, `executor.py`):**
  - Passed attached `document_types` from `engine.py` into `TaskPlanner.build_plan()` -> `classify_intent()`.
  - Fixed routing priorities for workflow creation (`WorkflowAutomationAgent`), attached images (`VisionAgent`), and study/project planning (`EducationAgent`) without regressing CSV document QA (`DocumentAgent`).
  - Upgraded `WorkflowAutomationAgent` to persist generated valid DAGs in the `workflows` table (`created_by_mode="ai"`) and return `workflow_id` + `workflow_graph`.
  - Upgraded `ai_generator.py` with dedicated 6- and 7-node data/document pipelines (`Trigger -> Analyze/Clean -> Agents -> Verification -> File Output -> End`).
  - Wired `data_analyzer` inside `ToolExecutor._execute_builtin` directly to `profile_dataframe` + `_load_user_dataframe` for real pandas calculations & charts inside workflows.
- **File Processing Robustness (`files.py`, `documents.py`, `specialists.py`):**
  - Reject empty (`0`-byte) files with HTTP `400`; parse PDF & images via in-memory byte streams (`pymupdf.open(stream=..., filetype="pdf")` & `pymupdf.Pixmap(bytes)`) for exact pixel dimensions and Windows lock-safe cleanup (`400 Bad Request` on malformed PDF/XLSX/PNG).
- **Frontend UI & Connections (`ChatPanel.tsx`, `WorkflowBuilder.tsx`, `App.tsx`, `.github/workflows/pages.yml`):**
  - Added dataset/document selector dropdown in Workflow Studio toolbar passed as `initial_input.document_ids`, added Delete Workflow button, and exposed full Node Inspector controls (`ai_agent` 14-agent roster + prompt, `loop`, `filter`, `delay`, `file_generation`, `webhook_trigger`, output message).
  - Added generated workflow preview + 1-click **Open in Workflow Studio** card and inline **Stop** execution button in `ChatPanel.tsx`.
  - Wired optional `VITE_API_BASE: ${{ vars.VITE_API_BASE }}` into `.github/workflows/pages.yml`.

---

## 3. Features That Now Work

- JWT Authentication, RBAC (`ZENITH Guard`), Fernet encrypted provider/OAuth secrets, secret-redacted API tests, and rate limiting.
- All 16 dashboard sections (`Overview`, `AI Command Center`, `AI Agents` + `Content Studio` + `Task Planner`, `Workflow Studio`, `Workflow Marketplace` with 14 clonable templates, `Research Intelligence`, `Data Lab`, `Document Intelligence`, `Developer Studio`, `Productivity Hub`, `Knowledge Memory`, `Integrations`, `Execution History`, `Analytics`, `Security Center`, `Settings`).
- Live Agent Chat across General Q&A, Coding (`workspace_sandbox`), PDF/DOCX/CSV/XLSX/JSON analysis, PNG/JPG/JPEG structural inspection (`VisionAgent`), natural-language **Workflow Creation** saved directly to Workflow Studio, Multi-agent collaboration (`PlanningAgent -> DataAgent -> DocumentAgent -> VerificationAgent`), and approval-gated external email pauses.
- Workflow execution with real `data_analyzer` pandas calculations & charts when a dataset is attached, conditional `true`/`false` branching, approval gates, loop/filter/delay/file generation/end nodes, Pause/Cancel/Retry.
- Live Research Intelligence queries (Wikipedia, arXiv, DuckDuckGo) + Data Lab non-destructive cleaning + exports + Productivity CRUD + AST code audit.

---

## 4. Features Still Requiring Work or Credentials

| Feature | Current Status | Notes |
| --- | --- | --- |
| Audio (`MP3`/`WAV`/`M4A`), Video (`MP4`) & `PPTX` Upload/Processing | NOT IMPLEMENTED | Rejected cleanly as unsupported format (`400`); planned for **Prompt 2** |
| Native OCR on Image-Only Scanned PDFs | PARTIALLY WORKING | PyMuPDF OCR hook is wired, but `tesseract` binary is not installed on host (`ocr_unavailable`) |
| Live Cloud LLM Reasoning & Multimodal Vision Understanding | NEEDS API CREDENTIALS | Deterministic local fallback runs cleanly; live reasoning/vision needs a valid `GEMINI_API_KEY`, `OPENAI_API_KEY`, `GROQ_API_KEY`, or running `OLLAMA_BASE_URL` |
| External Google OAuth Services (Gmail, Calendar, YouTube Publish/Studio) & Private GitHub | NEEDS API CREDENTIALS | Adapters are built & approval-gated; live calls require `GOOGLE_OAUTH_CLIENT_ID`/`SECRET` or `GITHUB_TOKEN` (or Simulated Mode) |
| Production Cloud Deployment (GitHub Pages <-> FastAPI + Managed Postgres) | NEEDS DEPLOYMENT | GitHub Pages serves only static UI (`render.yaml` & `DEPLOYMENT_GUIDE.md` ready for backend/Postgres hosting) |

---

## 5. API Credentials & 6. External Services Required

- **LLM & Vision:** `GEMINI_API_KEY` (`AIza...`), `OPENAI_API_KEY` (`sk-...`), or `GROQ_API_KEY` (`gsk_...`), or local `Ollama` service (`http://localhost:11434`).
- **Google Services (Gmail / Calendar / YouTube):** Google Cloud project OAuth Client ID + Secret (`GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`) with authorized redirect URI `<BACKEND_URL>/api/tools/oauth/google/callback`.
- **GitHub Private Repos:** `GITHUB_TOKEN`.
- **Optional OCR Binary:** Install `Tesseract OCR` (`tesseract` on system `PATH`) for scanned PDFs when no vision LLM is active.

---

## 7. Deployment Requirements

- Managed PostgreSQL (with `pgvector` extension preferred; fallback works automatically on SQLite locally) via `DATABASE_URL=postgresql+asyncpg://...`.
- HTTPS Python host (Render Blueprint `render.yaml`, Cloud Run, Railway) running `alembic -c backend/alembic.ini upgrade head && uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT`.
- `JWT_SECRET_KEY` (32+ random chars) and `CORS_ORIGINS=https://25a31a0356.github.io` configured server-side; set GitHub repo variable `VITE_API_BASE` once backend HTTPS URL is live.

---

## 8. Test & Live Probe Results (Verified Post-Repair)

- **Backend Automated Suite (`pytest -v`):** **`47 passed in 20.21s`** (including [test_audit_repairs.py](file:///c:/Users/tst20/agentic%20ai/backend/tests/test_audit_repairs.py), [test_platform_upgrade.py](file:///c:/Users/tst20/agentic%20ai/backend/tests/test_platform_upgrade.py), and all Phase 2–10 / Content Creator / Workflow tests).
- **Frontend TypeScript Build & Unit Tests (`npm.cmd run build && npm.cmd test`):**
  - `tsc && vite build` passed (`✓ built in 8.97s`)
  - Vitest: **`Test Files 1 passed (1), Tests 4 passed (4)`**
- **Live Localhost Probe (`127.0.0.1:8001` & `:5173`):**
  - File upload tests (`TXT`, `PDF`, `DOCX`, `CSV`, `XLSX`, `JSON`, `PNG`, `JPG`, `JPEG`): all returned `201` with accurate metadata/pixel sizes; `.mp3`/`.pptx`/`.exe` cleanly returned `400`.
  - Chat 10-scenario probe:
    - `1_general`, `3_coding`, `4_pdf`, `5_excel`, `6_project_plan`, `7_workflow_create` (`WorkflowAutomationAgent` saved `7`-node workflow), `8_multi_agent` (`4`-agent collaboration), and `9_image` (`VisionAgent`, `16x12 px`) all finished `COMPLETED`.
    - `2_research` completed with honest disconnected verification notice on `web_research` when unconfigured.
    - `10_external` (`Send an email...`) safely paused at `AWAITING_APPROVAL`.
  - Provider secret redaction test confirmed failed Gemini request returned HTTP `400` summary **without** `?key=` or secret leakage.

---

## 9. Exact Next Steps

1. Review the repaired local application in your browser at `http://localhost:5173` (test Level 1 prompts in Chat + Workflow Studio dataset execution).
2. Add your valid `AIza...` `GEMINI_API_KEY` (and optional `OPENAI_API_KEY`, `GITHUB_TOKEN`, `GOOGLE_OAUTH_CLIENT_ID`/`SECRET`) in **Settings -> Model Settings** or `.env` whenever you want live cloud model reasoning instead of deterministic local mode.
3. Proceed with **Prompt 2** (Multimodal ZENITH Upgrade: Audio/Video/PPTX pipelines, Universal Multimodal Chat Composer, Expanded Workflow Marketplace categories, and Workflow Output Center) whenever ready, and push to GitHub after final local approval.
