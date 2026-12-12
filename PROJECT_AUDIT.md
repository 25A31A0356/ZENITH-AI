# ZENITH AI — Full Codebase Audit & Upgrade Roadmap

> **Audited Scope:** Complete inspection of `frontend/`, `backend/`, `alembic/`, `docker-compose.yml`, `render.yaml`, `.github/workflows/`, and test suites (`36` backend pytest specs + `4` frontend vitest specs).
> **Constraint:** Localhost-first development. Do **not** commit or push changes to GitHub until final verification and explicit user sign-off.

---

## 1. Working Features (Verified Functional)

- **Authentication & Multi-Tenant Foundation:** JWT `HS256` auth, `bcrypt` password hashing, Fernet secret encryption (`obfuscate_secret` / `mask_secret`), role fields, sliding-window rate limiting (`rate_limiter`), and strict `user_id` ownership checks on tasks, steps, memories, uploaded documents, conversations, and workflows.
- **Database & Migrations:** Async SQLAlchemy (`aiosqlite` locally, `asyncpg` + `pgvector` for PostgreSQL) with 3 Alembic revisions (`0001_initial_schema`, `0002_pgvector_support`, `0003_workflows`) and 15 core ORM tables (`users`, `conversations`, `messages`, `agent_tasks`, `task_steps`, `tool_registry`, `tool_connections`, `memory_records`, `uploaded_documents`, `knowledge_chunks`, `execution_logs`, `approval_requests`, `model_configurations`, `permission_policies`, `workflows`, `workflow_runs`).
- **Agent Orchestrator (`backend/app/orchestrator/engine.py`, `planner.py`, `states.py`):** 11-stage DAG orchestration pipeline, bounded retries (`max_step_retries`), sequential/parallel/adaptive execution, timeout enforcement, cancellation, human approval pause/resume (`AWAITING_APPROVAL`), verification gate, and SSE (`/api/events/stream`) + WebSocket (`/ws/events`) events.
- **Modular Specialized Agents:** `ResearchAgent`, `CodingAgent`, `EducationAgent`, `DataAgent`, `DocumentAgent`, `ProductivityAgent`, `VerificationAgent`, plus Content Studio (`ContentStrategistAgent`, `GoogleFlowAgent`, `YouTubePublisherAgent`, `YouTubeStudioAgent`).
- **Universal Tool Registry & Execution (`backend/app/tools/`):** Built-in local sandbox tools (`workspace_file_read`, `workspace_file_write`, `file_processor`, `data_analyzer`, `memory_lookup`, `knowledge_search`, `postgres_query`), `jsonschema` input/output validation, real DuckDuckGo/GitHub/Gmail/Calendar/MCP/Custom REST adapters, explicit `disconnected` honesty, and opt-in `Simulated Mode`.
- **Three-Layer Memory & Knowledge RAG (`backend/app/memory/`):** `short_term`, `long_term`, `knowledge` records with secret detection, multi-format document extraction (`.pdf`, `.docx`, `.csv`, `.xlsx`, `.json`, `.txt`, `.md`, `.py`, `.ts`, `.tsx`), prompt-injection scanning (`scan_prompt_injection`), and `pgvector` / cosine retrieval.
- **Visual Workflow Builder Phase 1 (`frontend/src/components/WorkflowBuilder.tsx`, `workflowStore.ts`, `backend/app/workflows/`):** `@xyflow/react` v13 drag-and-drop canvas, `zustand` undo/redo, AI-to-Graph generator, Kahn DAG validation, conditional `true`/`false` branching, `X-Webhook-Token` endpoints, and async `WorkflowScheduler`.

---

## 2. Partially Implemented Features

| Area | Current State | Gaps Against Master Specification |
| --- | --- | --- |
| **Frontend Navigation & IA** | 12 flat sidebar items (`chat`, `workflows`, `studio`, `planner`, `knowledge`, `memory`, `activity`, `tools`, `history`, `models`, `permissions`, `health`) | Needs organized 16-section workspace: `Overview`, `AI Command Center`, `AI Agents`, `Workflow Studio`, `Workflow Marketplace`, `Research Intelligence`, `Data Lab`, `Document Intelligence`, `Developer Studio`, `Productivity Hub`, `Knowledge Memory`, `Integrations`, `Execution History`, `Analytics`, `Security Center`, `Settings`. |
| **Orchestrator & Collaboration** | Sequential/parallel step execution with dict `prior_results` | Lacks explicit `AgentMessage` collaboration trace, parallel specialist consensus comparison, conflict detection, and real-time duration/progress bars without fabricated progress. |
| **Specialized Agents** | 7 core agents + 4 Content Studio agents | Missing `VisionAgent`, `WorkflowAutomationAgent`, `PlanningAgent`, `SecurityAgent`, `KnowledgeManagementAgent`; missing formal per-agent capability cards, schemas, and permission badges in UI/API. |
| **Workflow Studio** | `manual/schedule/webhook`, `ai_agent`, `tool_action`, `condition`, `filter`, `merge`, `delay`, `output_*` | Missing `Start`, `User Input`, `End`, bounded `Loop`, `Human Approval` node, `File Generation` node, `Verification` node; missing run `cancel` & `retry` failed step APIs and live run history UI. |
| **Workflow Marketplace** | 3 starter templates (`tpl_morning_research`, `tpl_content_creator`, `tpl_conditional_triage`) | Missing 11 clonable & customizable templates (`Smart Research`, `Excel Intelligence`, `PDF Intelligence`, `Code Inspector`, `Project Builder`, `Study Automation`, `Meeting Intelligence`, `Business Intelligence`, `Manufacturing Intelligence`, `Document Automation`, `Website Monitoring`). |
| **Research Intelligence** | Single DuckDuckGo Instant Answer query in `web_research` | Missing multi-provider live research (Wikipedia + arXiv + DuckDuckGo), claim comparison / conflict notes, retrieval timestamps, markdown report export, and Save-to-Memory button. |
| **Data Lab** | Basic stats inside `DataAgent` during tasks | Missing interactive Data Lab workspace: dataset preview, column type/null/cardinality profiling, duplicate detection, missing-value report, non-destructive cleaning copy, z-score/IQR anomaly detection table, multi-metric charts, and downloadable report/CSV export. |
| **Document Intelligence** | Single upload text/summary + chunk search | Missing dedicated PDF/DOCX/CSV viewer, multi-document comparison, structured table extraction, downloadable JSON/Markdown export, and honest OCR fallback notice (image-only PDF detection). |
| **Developer Studio** | Toy starter snippets written to `workspace_sandbox` + basic GitHub issues/PRs | Missing GitHub repo tree/file browser, local/repo static code & dependency inspector (`requirements.txt`/`package.json`), bug/lint heuristics, test/doc generator, and explicit confirmation gate for repo mutations. |
| **Productivity Hub** | Only ephemeral agent text + `google_calendar` adapter | Missing persistent `ProductivityItem` backend (tasks, projects, reminders, study plans, meeting notes & extracted action items, daily progress summary) synced optionally with Google Calendar/Gmail. |
| **Knowledge Memory** | `short_term`, `long_term`, `knowledge` layers | Missing `project` and `workflow` memory scopes, retention / expiration controls, and per-record visibility/permission toggles. |
| **Analytics Dashboard** | 4 global counters in `/api/system/health` | Missing real per-user analytics derived strictly from stored `AgentTask`, `TaskStep`, `WorkflowRun`, and `ExecutionLog` rows (total workflows, success/failure counts, average duration, agent usage, workflow latency, error breakdown). |

---

## 3. Security Issues Identified During Audit

1. **`postgres_query` naive read-only check (`backend/app/tools/executor.py:270`):** Only checks `sql.lower().startswith("select")`, allowing stacked semicolons or queries against sensitive tables (`users.hashed_password`, `model_configurations.api_key_encrypted`). **Fix:** Reject semicolons/DDL/DML keywords (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `PRAGMA`, `ATTACH`) and deny querying `users` or `model_configurations`.
2. **SSRF validation gap (`backend/app/tools/adapters.py:24`):** Only rejects `is_link_local` and cloud metadata hostnames — permits private RFC1918/loopback IPs (`127.0.0.1`, `10.x`, `192.168.x`, `169.254.x`) on custom REST/MCP URLs. **Fix:** Block loopback, private, reserved, multicast IPs for external REST/MCP targets unless explicitly configured for local Ollama.
3. **Plaintext OAuth token storage in `ToolConnection.config_meta` (`backend/app/api/tools.py:263`):** `oauth_access_token` / `oauth_refresh_token` are stored raw in JSON instead of encrypted via Fernet. **Fix:** Encrypt stored OAuth tokens with `obfuscate_secret` and decrypt cleanly inside adapters (`deobfuscate_secret`).
4. **Cross-user SSE visibility (`backend/app/main.py:60`):** `/api/events/stream` streams global `event_bus` messages without user filtering. **Fix:** Attach optional `user_id` metadata on `event_bus` messages and filter SSE events per authenticated token when provided.
5. **Sensitive data & rate-limit audit visibility:** Expose structured security posture summary (RBAC role, active policies, encrypted keys/tokens count, prompt-injection detections, recent tool blocks) in **Security Center** (`ZENITH Guard`).

---

## 4. Deployment Limitations

- **GitHub Pages (`https://25a31a0356.github.io/ZENITH-AI/`)** is static hosting only; Python FastAPI, PostgreSQL/SQLite, and SSE/WebSockets cannot execute on `github.io`.
- **PostgreSQL Persistence:** Production cloud hosts (`render.yaml`, `docker-compose.yml`) require an external `DATABASE_URL` (PostgreSQL + `pgvector`) for durable storage across container restarts.
- **Unconfigured Providers:** Gemini/OpenAI/Groq API keys, Google OAuth (`YOUTUBE_*`, `GMAIL_*`, `GOOGLE_CALENDAR_*`), `GITHUB_TOKEN`, and `MCP_SERVER_URLS` are optional environment secrets; features depending on them remain explicitly `disconnected` or deterministic-local rather than fabricating external execution.

---

## 5. Recommended Implementation Sequence

1. **Backend Core & Security Hardening:** Update `models.py` + Alembic `0004_platform_upgrade` (adding `ProductivityItem`, `CollaborationTrace`, retention/project fields on `MemoryRecord`, `WorkflowRun` cancellation/retry metadata), harden `security.py` / `adapters.py` / `executor.py` / `tools.py` (Fernet OAuth tokens + strict SQL & SSRF guards).
2. **12 Specialized Agents & Multi-Agent Collaboration Engine:** Add `VisionAgent`, `WorkflowAutomationAgent`, `PlanningAgent`, `SecurityAgent`, `KnowledgeManagementAgent`, formal capability/schema metadata on `AgentRouter`, structured `AgentMessage` traces, conflict detection, and strict verification consensus.
3. **Vertical Intelligence Modules (Backend APIs + Services):**
   - `Research Intelligence` (`/api/research/*`: Wikipedia, arXiv, DuckDuckGo + comparison + save-to-memory)
   - `Data Lab` (`/api/datalab/*`: profiling, nulls, duplicates, z-score/IQR anomalies, non-destructive cleaning, chart & report export)
   - `Document Intelligence` (`/api/documents/*`: OCR capability check, multi-doc comparison, table extraction, Markdown/JSON export)
   - `Developer Studio` (`/api/dev/*`: sandbox/GitHub tree & file inspector, static bug/dependency audit, test/doc generator, confirmation-gated actions)
   - `Productivity Hub` (`/api/productivity/*`: tasks, projects, reminders, study plans, meeting summaries & action items, daily summary)
   - `Analytics & Guard` (`/api/analytics`, `/api/security/overview`)
4. **Workflow Studio & 11-Template Marketplace Upgrade:** Extend `validator.py`, `ai_generator.py`, `executor.py`, and `api/workflows.py` with `start`, `user_input`, `end`, bounded `loop`, `human_approval`, `file_generation`, `verification` nodes, `cancel` + `retry` endpoints, and 11 rich domain workflow templates.
5. **16-Section Adaptive Frontend UI (`App.tsx` + Modular Views):** Upgrade React + TypeScript + Tailwind UI cleanly with dark/light theme, responsive mobile drawer, Overview home, Command Center, AI Agents, Workflow Studio, Workflow Marketplace, Research Intelligence, Data Lab, Document Intelligence, Developer Studio, Productivity Hub, Knowledge Memory, Integrations, Execution History, Analytics, Security Center, and Settings (keeping `Content Studio` accessible inside AI Agents / Command Center / Marketplace workflows without dropping functionality).
6. **Automated Verification & Localhost Live Launch:** Expand `pytest` + `vitest` coverage across every new module, verify `alembic upgrade head`, `tsc && vite build`, `vitest run`, `pytest -v`, and restart localhost backend (`0.0.0.0:8001`) + frontend (`0.0.0.0:5173`) without touching GitHub `origin`.
