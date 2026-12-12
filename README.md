# ZENITH AI — Universal Autonomous Problem Solver

> **"Understand. Plan. Execute. Verify."**

ZENITH AI is a production-oriented, modular Agentic AI platform that converts natural-language goals into structured, authorized, verifiable multi-step workflows across Research, Coding, Education, Data Analysis, Document Intelligence, Productivity, and Independent Verification.

---

## Project Architecture

```text
.
├── .env.example
├── docker-compose.yml
├── pytest.ini
├── README.md
├── backend/
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── requirements.txt
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   │       ├── 0001_initial_schema.py
│   │       ├── 0002_pgvector_support.py
│   │       ├── 0003_workflows.py
│   │       └── 0004_platform_upgrade.py
│   ├── app/
│   │   ├── main.py                # FastAPI entrypoint, SSE & WebSocket streams
│   │   ├── config.py              # Environment-driven Pydantic settings
│   │   ├── ai/                    # Provider-independent LLM gateway & prompts
│   │   ├── agents/                # 12+ modular specialized agents + collaboration router
│   │   ├── api/                   # Auth, Chat, Agent, Tools, Memory, Files, DataLab, Documents, Research, DevStudio, Productivity, Analytics/Guard, Workflows
│   │   ├── core/                  # JWT/Fernet security, path guard, injection scan, rate limit
│   │   ├── db/                    # Async SQLAlchemy ORM models & seeding
│   │   ├── memory/                # Scoped 3-layer memory manager, document parsers, pgvector search
│   │   ├── orchestrator/          # 11-stage pipeline, DAG planner, execution states
│   │   ├── schemas/               # Request/response Pydantic schemas
│   │   ├── workflows/             # Visual Workflow Engine, Marketplace blueprints, scheduler & AI generator
│   │   └── tools/                 # Universal Tool Registry, simulated tools, REST & MCP adapters
│   └── tests/                     # Phase 2–10 + platform upgrade unit, API, security & E2E tests
└── frontend/
    ├── Dockerfile
    ├── nginx.conf
    ├── package.json
    ├── tailwind.config.js
    ├── vite.config.ts
    └── src/
        ├── api/                   # Typed API client
        ├── components/            # 16-section Dashboard, Overview, Data Lab, Doc Intel, Research, Dev Studio, Productivity, Marketplace, Workflow Studio
        ├── store/                 # Zustand workflow graph & execution store
        ├── test/                  # Vitest + React Testing Library specs
        └── types/                 # TypeScript domain interfaces
```

---

## Development Milestones

- [x] **PHASE 1**: Project architecture and repository setup
- [x] **PHASE 2**: Backend, database, Alembic migrations, and JWT authentication
- [x] **PHASE 3**: Provider-independent AI abstraction and basic chat
- [x] **PHASE 4**: 11-stage Agent Orchestrator and Planning Engine
- [x] **PHASE 5**: Universal Tool Registry and simulated tools
- [x] **PHASE 6**: Three-layer Memory & Knowledge system (`pgvector` + SQLite cosine fallback)
- [x] **PHASE 7**: Seven specialized modular agents (`ResearchAgent`, `CodingAgent`, `EducationAgent`, `DataAgent`, `DocumentAgent`, `ProductivityAgent`, `VerificationAgent`) + Content Creator Studio (`ContentStrategistAgent`, `GoogleFlowAgent`, `YouTubePublisherAgent`, `YouTubeStudioAgent`)
- [x] **PHASE 8**: MCP and external REST API integration adapters
- [x] **PHASE 9**: React/TypeScript dashboard (Dark/Light theme) + Visual Drag-and-Drop Workflow Builder (`@xyflow/react`, AI-to-Graph generation, conditional branching, approvals, scheduled/webhook triggers)
- [x] **PHASE 10**: Verification, Fernet secret hardening, tenant isolation, and E2E tests
- [x] **PHASE 11**: Docker setup (`pgvector` + FastAPI + Vite/Nginx) and deployment documentation
- [x] **UPGRADE**: 16-section Platform Workspace, 12+ Collaborative Agents (`PlanningAgent`, `VisionAgent`, `WorkflowAutomationAgent`, `SecurityAgent`, `KnowledgeManagementAgent`), Workflow Marketplace (14+ templates), Data Lab, Document Intelligence, Research Intelligence, Developer Studio, Productivity Hub, Scoped/Retention Memory, Real Persisted Analytics & ZENITH Guard Security Center (see `PROJECT_AUDIT.md`, `IMPLEMENTATION_STATUS.md`, `DEPLOYMENT_GUIDE.md`)

---

## Running Locally (Without Docker)

### 1. Configure Environment

```powershell
copy .env.example .env
```

By default, ZENITH AI runs out-of-the-box with local SQLite (`backend/nexus_local.db`) and the **ZENITH Deterministic Local Engine** (`local`), without requiring paid LLM keys. Add `GEMINI_API_KEY`, `OPENAI_API_KEY`, `GROQ_API_KEY`, or `OLLAMA_BASE_URL` in `.env` (or in the **Model Settings** UI) when ready.

Default demo operator seeded on first startup for local evaluation:

- Email: `demo@zenith.ai`
- Password: `ZenithDemo2026!` (or register a new account via `/api/auth/register`)

### 2. Start Backend (FastAPI)

```powershell
.\.venv\Scripts\alembic.exe -c backend/alembic.ini upgrade head
.\.venv\Scripts\uvicorn.exe backend.app.main:app --reload --port 8000
```

API docs: `http://127.0.0.1:8000/docs`

### 3. Start Frontend (React + Vite)

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Dashboard URL: `http://localhost:5173`

---

## Running with Docker Compose (PostgreSQL + pgvector)

```powershell
copy .env.example .env
docker compose up --build
```

- Frontend Dashboard: `http://localhost:5173`
- Backend API & Swagger Docs: `http://localhost:8000/docs`
- PostgreSQL (`pgvector/pgvector:pg16`): port `5432`
- Optional Redis cache profile: `docker compose --profile cache up --build`

---

## Running Automated Tests

### Backend (`pytest`)

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

### Frontend (`tsc`, `vite build`, `vitest`)

```powershell
cd frontend
npm.cmd run build
npm.cmd test
```

---

## Integration & Configuration Status

External integrations remain explicitly `disconnected` until credentials/endpoints are configured (or toggled to **Simulated Mode** in the Tool Connections panel):

| Integration | Status Without `.env` Secrets | How to Enable |
| --- | --- | --- |
| Local Sandbox FS, File Processor, Data Analyzer, Memory, Knowledge Search | `connected` (local) | Ready out of the box |
| Gemini / OpenAI / Groq LLM | `local-fallback` | Set `GEMINI_API_KEY` / `OPENAI_API_KEY` / `GROQ_API_KEY` or configure in Model Settings |
| Ollama LLM | `disconnected` unless running | Start Ollama on `http://localhost:11434` |
| Web Research (`web_research`) | `disconnected` | Enable Simulated Mode or set custom/DuckDuckGo endpoint in Tool Connections |
| GitHub (`github_api`) | `disconnected` | Set `GITHUB_TOKEN` in `.env` or enable Simulated Mode |
| Gmail (`gmail_draft`, `gmail_send`) | `disconnected` | Configure Gmail OAuth credentials / token or enable Simulated Mode |
| Google Calendar (`google_calendar`) | `disconnected` | Configure Calendar OAuth credentials / token or enable Simulated Mode |
| MCP Client (`mcp_gateway`) | `disconnected` | Set `MCP_SERVER_URLS` or run Discovery in Tool Connections |
| PostgreSQL Inspector (`postgres_query`) | `disconnected` on SQLite | Use PostgreSQL `DATABASE_URL` (enabled automatically in `docker-compose.yml`) |
| Redis Cache | Optional | Enable `--profile cache` in Docker Compose and set `REDIS_URL` |

---

## GitHub Pages, Render Full-Stack Deploy, CI & Codespaces

- **GitHub Pages UI ([pages.yml](.github/workflows/pages.yml)):** Deploys the static React UI to `https://25a31a0356.github.io/ZENITH-AI/`. Since GitHub Pages cannot run Python/FastAPI, connect a live backend URL (Render or Cloudflare Quick Tunnel) via **Backend Server URL** on the sign-in card or append `?backend=https://your-backend-url`.
- **Permanent Full-Stack Cloud Hosting ([render.yaml](render.yaml)):** Connect `https://github.com/25A31A0356/ZENITH-AI` as a Render Blueprint to serve both FastAPI + built React UI together on one HTTPS URL. *(For persistent data across free-tier restarts, set `DATABASE_URL` to a PostgreSQL database.)*
- **1-Click GitHub Codespaces (`.devcontainer/`):** Open `https://codespaces.new/25A31A0356/ZENITH-AI` and run `./.devcontainer/start-zenith.sh` to launch both FastAPI (`:8000`) and Vite (`:5173`) in the browser.
- **Automated CI ([ci.yml](.github/workflows/ci.yml)):** Every push and pull request to `main` runs Alembic migrations + `python -m pytest -v` (`44` backend tests) and `npm ci && npm run build && npm test` (`tsc`, `vite build`, `vitest`).
