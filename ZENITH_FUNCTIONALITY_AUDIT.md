# ZENITH AI — Functionality Audit & Diagnostic Matrix (Pre-Repair Baseline)

**Audit Scope:** Full-stack inspection of frontend UI (`frontend/src/*`), FastAPI backend (`backend/app/*`), AI Orchestrator & Planners, 17 Specialized Agents, Workflow Studio & Executor, File Processing, Security/Auth, Memory/Knowledge, Tool Adapters, Live Database (`nexus_local.db`), and Deployment Config.  
**Audit Method:** Source-code audit + empirical runtime probes against live localhost (`127.0.0.1:8001` & `:5173`) covering all 10 Phase-3 chat categories and 9+ file formats.

---

## Phase 2 — Functionality Matrix

| Feature | UI | Backend | Real execution | Status |
| --- | --- | --- | --- | --- |
| JWT Auth (Register / Login / `/me`) | Yes (`AuthScreen.tsx`) | Yes (`/api/auth/*`) | Real bcrypt/PBKDF2 + HS256 JWT + DB user isolation | WORKING |
| Theme Toggle (Dark/Light) & Mobile Nav | Yes (`App.tsx`) | N/A | Real DOM class + `localStorage` persistence + drawer | WORKING |
| Overview KPIs & Execution Analytics | Yes (`OverviewAndAnalytics.tsx`) | Yes (`/api/analytics/overview`) | Real aggregated queries over persisted DB rows | WORKING |
| ZENITH Guard Security Center & RBAC | Yes (`OverviewAndAnalytics.tsx`) | Yes (`/api/security/overview`, `/api/permissions/*`) | Real Fernet key checks, injection alerts, approval policies (note: live `nexus_local.db` `READ`/`WRITE` accidentally left toggled to `requires_approval=true`) | PARTIALLY WORKING |
| Provider API Key Testing (`/api/models/test`) | Yes (`ModelSettingsView`) | Yes (`/api/models/test`) | Runs real provider test, **BUG:** Gemini URL `?key=` leaked raw key inside `httpx.HTTPStatusError` string; `mod_gemini` held invalid OpenAI key | BROKEN |
| Chat Mode (`run_as_agent=false`) | Yes (`ChatPanel.tsx`) | Yes (`/api/chat`) | Runs local fallback or live LLM cleanly; returns contextual replies with memory/knowledge hits | WORKING |
| Agent Chat & Execution Pipeline (`run_as_agent=true`) | Yes (`ChatPanel.tsx`) | Yes (`/api/chat`, `/api/agent/*`) | Interrupted on live DB because `READ`/`WRITE` policy paused all 10 prompts at `AWAITING_APPROVAL`; missing workflow preview card & Stop in composer | BROKEN |
| Intent Routing: Images (`PNG`/`JPG`/`JPEG`) | Yes | Yes (`planner.py`) | Misrouted `[uploaded png]` to `DocumentAgent` instead of `VisionAgent` due to `document` dict tie-breaker | BROKEN |
| Intent Routing: Natural-Language Workflow Creation | Yes | Yes (`planner.py`, `WorkflowAutomationAgent`) | Misrouted `"Create a workflow..."` to `DataAgent`; did not persist/open generated workflow from Chat | BROKEN |
| Intent Routing: Project & Study Planning | Yes | Yes (`planner.py`) | Fell back to `GeneralAssistant` on `"Build a 4-week study and project plan..."` | PARTIALLY WORKING |
| Live LLM Reasoning (`Gemini` / `OpenAI` / `Groq` / `Ollama`) | Yes (`ModelSettingsView`) | Yes (`provider.py`) | Real adapters implemented; currently fails over to `local` fallback when valid provider API keys are missing/mismatched | NEEDS API CREDENTIALS |
| ResearchAgent + Live Web Sources (Wikipedia/arXiv/DuckDuckGo) | Yes (`ResearchIntelligenceView`, `ChatPanel`) | Yes (`/api/research/query`, `adapters.py`) | `/api/research/query` queries live Wikipedia/arXiv/DuckDuckGo; orchestrator `web_research` tool remains `disconnected` until endpoint or Simulated Mode enabled | PARTIALLY WORKING |
| DataAgent & Data Lab (CSV / XLSX / JSON) | Yes (`DataLabView`) | Yes (`/api/datalab/*`, `data.py`) | Real `pandas`/`numpy` profiling, anomaly detection, non-destructive clean copy & exports work; **BUG:** `tool_id="data_analyzer"` inside Workflows only listed filenames without running calculations/charts | PARTIALLY WORKING |
| DocumentAgent & Document Intelligence (`TXT`/`PDF`/`DOCX`/`JSON`) | Yes (`DocumentIntelligenceView`) | Yes (`/api/documents/*`, `/api/files/*`) | Real text & table extraction, diff comparison, and prompt-injection scan work; **BUG:** corrupted/0-byte PDF/XLSX/PNG raises HTTP `500` instead of `400` | PARTIALLY WORKING |
| Scanned PDF / Image OCR | Yes | Partial (`pymupdf` OCR hook) | Checks `tesseract` binary dynamically; currently reports `ocr_unavailable` on this host (no `tesseract` binary installed) | PARTIALLY WORKING |
| VisionAgent (`PNG`/`JPG`/`JPEG`/`WEBP` inspection) | Yes | Yes (`specialists.py`) | Reads real pixel dimensions via PyMuPDF; scene understanding requires valid `GEMINI_API_KEY`; blocked by planner routing bug on chat image attachments | PARTIALLY WORKING |
| Audio Transcription & Video Understanding (`MP3`/`WAV`/`MP4`) | No | No | Rejected cleanly as unsupported extension (`.mp3`, `.pptx`); Multimodal Phase 2 scope | NOT IMPLEMENTED |
| CodingAgent & Developer Studio | Yes (`DeveloperStudioView`) | Yes (`/api/dev/*`, `coding.py`) | Real Python AST static audit, test stub/doc generation, sandbox approval-gated write & GitHub public inspection; private repos need `GITHUB_TOKEN` | WORKING |
| EducationAgent & ProductivityAgent / Hub | Yes (`ProductivityHubView`, `AIAgentsView`) | Yes (`/api/productivity/*`, `education.py`, `productivity.py`) | Deterministic 4-week plans + persisted CRUD tasks/projects/meetings/daily summary work; Calendar/Gmail actions require OAuth or Simulated Mode | WORKING |
| PlanningAgent & SecurityAgent & KnowledgeManagementAgent | Yes (`AIAgentsView`) | Yes (`specialists.py`, `router.py`) | Real decomposition, security injection/policy audit, and scoped memory/chunk search work | WORKING |
| Content Studio (`GoogleFlowAgent`, `YouTubePublisherAgent`, `YouTubeStudioAgent`) | Yes (`ContentStudioView`) | Yes (`content_creator.py`, `adapters.py`) | Runs end-to-end in Simulated Mode with approval gate; real video generation/YouTube publishing require `GEMINI_API_KEY` + Google OAuth | NEEDS API CREDENTIALS |
| Workflow Studio (Canvas, Save, Load, Conditional Branching, Marketplace Clone) | Yes (`WorkflowBuilder.tsx`) | Yes (`/api/workflows/*`) | Canvas/DAG save, load, duplicate, conditional `true`/`false`, approval, pause/cancel/retry work; **BUGS:** Node Inspector missing fields for `prompt`/`loop`/`file_generation`/`filter`/`delay`, no workflow Delete button, no Run Input dataset selector | PARTIALLY WORKING |
| Workflow Marketplace (14+ Templates) | Yes (`WorkflowMarketplaceView`) | Yes (`/api/workflows/catalog`, `/clone`) | Cloning & opening into Studio works; cloned Data/Document templates failed at execution time if `document_ids` not passed in Run Input & `data_analyzer` lacked pandas stats | PARTIALLY WORKING |
| 3-Layer Memory (`short_term`/`long_term`/`knowledge`) & Scope/Retention | Yes (`MemoryKnowledgeHubView`) | Yes (`/api/memory/*`) | CRUD, secret blocking, `user`/`project`/`workflow` scoping, TTL expiry, and semantic search work cleanly | WORKING |
| GitHub Pages Frontend Hosting + Live Cloud Backend | Static UI (`pages.yml`) | FastAPI Cloud Hosting (`render.yaml` ready) | Localhost (`http://localhost:5173` <-> `:8001`) works; GitHub Pages static site cannot connect automatically without deployed HTTPS FastAPI + `POSTGRES` (`DATABASE_URL`) | NEEDS DEPLOYMENT |

---

## Specific Defects Discovered During Phases 1, 3, 5, 6, 7 & 8

1. **[CRITICAL SECURITY] Provider Error Key Leak (`provider.py` + `system.py`):** Failed Gemini API HTTP calls echoed `httpx.HTTPStatusError` containing the full URL with `?key=<API_KEY>` in `/api/models/test` responses.
2. **[HIGH] Live Database Policy Deadlock (`nexus_local.db` & `config.py`):** Active `nexus_local.db` had `READ` and `WRITE` policies stuck at `auto_allow=False, requires_approval=True` (blocking all 10 test prompts immediately in `AWAITING_APPROVAL`), compounded by root `./nexus_local.db` vs `backend/nexus_local.db` path drift.
3. **[HIGH] Workflow `data_analyzer` Builtin Tool Stub (`tools/executor.py`):** Calling `tool_id="data_analyzer"` from Workflow Studio returned only file metadata without executing `pandas`/`numpy` summary metrics or emitting `DataChart` specs.
4. **[HIGH] Chat Intent Misrouting (`orchestrator/planner.py`):**
   - Image attachments (`.png`/`.jpg`) with `"Analyze this PNG image..."` routed to `DocumentAgent` instead of `VisionAgent`.
   - Workflow requests (`"Create a workflow that accepts an Excel file..."`) routed to `DataAgent` instead of `WorkflowAutomationAgent`.
   - Project/study planning requests (`"Build a 4-week study and project plan..."`) fell back to `GeneralAssistant`.
5. **[MEDIUM] Workflow Studio & Chat Integration Gaps (`WorkflowBuilder.tsx`, `ChatPanel.tsx`, `ai_generator.py`, `specialists.py`):**
   - `WorkflowBuilder.tsx` had no dataset/document selector when clicking **Run Workflow**, no Delete workflow action, and lacked inspector controls for `ai_agent`/`llm_prompt` prompts, `loop.iterations`, `file_generation.filename`, `filter.keyword`, and `delay.seconds`.
   - Asking Chat to create a workflow did not synthesize multi-step clean -> duplicate -> analyze -> chart -> verification -> end DAGs or save/link a clickable **Open in Workflow Studio** workflow.
   - `ChatPanel.tsx` lacked a visible Stop button inline in the composer area during active execution and omitted image extensions in the drag-drop notice.
6. **[MEDIUM] Unhandled 500 on Malformed File Uploads (`api/files.py`):** Uploading empty (`0`-byte) or malformed `.pdf`/`.xlsx`/`.docx`/`.png`/`.jpg` files raised unhandled exceptions instead of cleaning up and returning HTTP `400`.
