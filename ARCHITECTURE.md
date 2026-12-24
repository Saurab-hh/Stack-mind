# StackMind — System Architecture

**StackMind** is an Autonomous Repository Intelligence and Software Repair Platform. It ingests GitHub repositories, builds a structural + semantic + dependency index, orchestrates specialized LangGraph AI agents for understanding, bug detection, code review, test generation, security analysis, and repair, and verifies proposed patches inside isolated Docker sandboxes.

---

## 1. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Client["Frontend (React + TypeScript + Vite)"]
        UI["Developer Dashboard (Tailwind + shadcn/ui)"]
        RF["Dependency Graph (React Flow)"]
        RC["Analytics & Eval Charts (Recharts)"]
    end

    subgraph API["Backend API Layer (FastAPI + Pydantic)"]
        Auth["Auth & GitHub OAuth (JWT + Encrypted Token)"]
        RepoAPI["Repository & Indexing API"]
        ChatAPI["RAG Chat & Search API"]
        AgentAPI["Agent Analysis & Repair API"]
        VerifyAPI["Verification & Patch Approval API"]
        AnalyticsAPI["Analytics & Research Eval API"]
    end

    subgraph Core["Core Intelligence & Orchestration"]
        Ingest["Repository Ingestion Engine (Git / GitHub REST)"]
        Parse["Code Intelligence Engine (Tree-sitter + Python AST)"]
        DepGraph["Dependency Intelligence Engine (NetworkX)"]
        HybridRAG["Dependency-Aware Hybrid RAG"]
        LangGraph["LangGraph Multi-Agent Orchestrator"]
    end

    subgraph Storage["Data & Vector Storage"]
        PG[("PostgreSQL (SQLAlchemy + Alembic)")]
        Chroma[("ChromaDB (Vector Embeddings)")]
        BM25[("BM25 Lexical Index (Per-Repo Disk/Memory)")]
        Redis[("Redis (Optional Job Queue / Cache)")]
    end

    subgraph Sandbox["Isolated Verification Engine"]
        Docker["Ephemeral Docker Runner (No Network, Resource Limits, Non-Root)"]
    end

    subgraph External["External Services"]
        GitHub["GitHub REST API & OAuth"]
        LLM["LLM Provider Abstraction (Gemini / OpenAI)"]
    end

    Client <-->|REST + SSE/JSON| API
    API --> Core
    Core <--> Storage
    Auth <--> GitHub
    Ingest <--> GitHub
    LangGraph <--> LLM
    VerifyAPI --> Docker
```

---

## 2. Core Subsystems

### 2.1 Repository Ingestion Engine
- **Inputs:** Public GitHub URL or authenticated private repository via GitHub OAuth token.
- **Process:**
  1. Shallow clone (`git clone --depth 1` or specific commit SHA) into a managed workspace volume (`STORAGE_REPOS_DIR`).
  2. Deterministic file filtering: ignore `.git/`, `node_modules/`, `venv/`, `dist/`, `build/`, lockfiles, and binary/oversized files (`> 512 KB`).
  3. Language detection by extension + Tree-sitter grammar availability.
  4. Commit SHA tracking in `repository_versions` so re-indexing only runs when `HEAD` changes.

### 2.2 Code Intelligence Engine
- Uses **Tree-sitter** (`tree-sitter` + language grammars — **Python first**, followed by TypeScript/JavaScript in Phase 3/4) and Python's built-in `ast` module for deep Python symbol resolution.
- Extracts structured **CodeChunks**:
  - `chunk_type`: `function`, `method`, `class`, `module_header`, `block`
  - `symbol_name`, `qualified_name` (e.g., `app.services.rag.HybridRetriever.retrieve`)
  - `file_path`, `start_line`, `end_line`, `language`, `content`, `docstring`, `imports`, `calls`
- Deterministic (zero LLM calls) and independently testable as a standalone Python service (`app/services/intelligence/`).

### 2.3 Dependency Intelligence Engine
- Builds a directed **NetworkX** graph `G = (V, E)` per `repository_version`:
  - **Nodes (`V`):** Files and top-level symbols (classes/functions).
  - **Edges (`E`):** `IMPORTS`, `CALLS`, `INHERITS`, `DEFINES`.
- Supports:
  - **1-hop / k-hop neighborhood expansion** for Hybrid RAG.
  - **Impact analysis:** Given a modified file or function, compute reverse-reachable dependents (who calls/imports this?).
  - **Serialization:** Exports node/edge JSON formatted directly for **React Flow** in the frontend.

### 2.4 Dependency-Aware Hybrid RAG Engine
Combines four retrieval signals instead of naive vector-only search:
1. **Semantic Retrieval:** Dense embeddings (`BAAI/bge-small-en-v1.5` via FastEmbed ONNX CPU, or Gemini/OpenAI embedding APIs) stored in **ChromaDB** filtered by `repository_id` and `repository_version_id`.
2. **Lexical Retrieval:** **BM25Plus** (`rank_bm25`) with query-term overlap gating over identifier-tokenized code (`camelCase`, `PascalCase`, and `snake_case` split) + comments, persisted as JSON (`bm25.json`).
3. **AST Structural Filtering:** Boosts exact symbol/class/file matches extracted into `code_symbols`.
4. **Dependency Graph Expansion:** Takes top-$k$ seed nodes from Reciprocal Rank Fusion (RRF) of (1) + (2) + (3), traverses 1–2 hops along `IMPORTS`, `CALLS`, `INHERITS`, and `DEFINES` edges in NetworkX, and pulls in caller/callee/module context with attenuated scores.

### 2.5 Multi-Agent System (LangGraph)
Built as explicit stateful `StateGraph` workflows with typed Pydantic state, deterministic tool nodes, and structured JSON outputs.

```mermaid
stateDiagram-v2
    [*] --> Router: User Request / Task Type
    Router --> RetrieveContext: Deterministic Hybrid RAG + Dep Graph
    RetrieveContext --> RepoUnderstandAgent: Q&A / Architecture
    RetrieveContext --> BugDetectAgent: Bug Localization
    RetrieveContext --> CodeReviewAgent: PR / Quality Review
    RetrieveContext --> SecurityAgent: Static + LLM Security Audit
    RetrieveContext --> TestGenAgent: Unit Test Generation

    BugDetectAgent --> CodeRepairAgent: Confirmed/Suspected Bug + Context
    CodeReviewAgent --> [*]: Structured Findings
    SecurityAgent --> [*]: Static + Verified Findings
    RepoUnderstandAgent --> [*]: Cited Explanation

    TestGenAgent --> VerificationNode: Run in Docker Sandbox
    CodeRepairAgent --> HumanApprovalGate: Unified Diff + Impact Analysis
    HumanApprovalGate --> VerificationNode: Approved for Sandbox Test
    VerificationNode --> VerificationAgent: Parse Logs, Exit Code, Regression Check
    VerificationAgent --> CodeRepairAgent: Retry Repair (max_retries=2)
    VerificationAgent --> [*]: Final Verified Report
```

**Design Principles:**
- **Independent, testable modules:** Parsing (`intelligence/`), graph construction (`graph/`), hybrid retrieval (`rag/`), agent orchestration (`agents/`), and Docker execution (`verification/`) are cleanly decoupled services—LangGraph orchestrates workflow state without absorbing business logic.
- **Incremental agent rollout:** Start with 3 core agents (`RepoUnderstandAgent`, `BugDetectAgent`, `CodeRepairAgent`) and expand to all 7 (`CodeReviewAgent`, `TestGenAgent`, `SecurityAgent`, `VerificationAgent`) after integration testing.
- **No unnecessary LLM calls:** File listing, AST parsing, dependency graph traversal, static security checks (`bandit` / `ruff` / regex rules), and test execution are deterministic Python tools.
- **Evidence-based bug reporting:** Every finding must include `file_path`, `start_line`/`end_line`, `code_snippet`, `root_cause` explanation, `confidence` (`confirmed` / `suspected`), and reproduction/verification evidence where available.
- **Human-in-the-loop:** `CodeRepairAgent` only produces a unified diff (`ProposedPatch`). It never writes to the user's GitHub repo or merges code automatically.
- **Observability & Reproducibility:** Every request and agent step records LLM prompt/completion tokens, retrieval latency, agent execution duration, API failure status, estimated USD cost, repository `commit_sha`, `model_name`, and `retrieval_config` in `agent_execution_logs` and `analysis_sessions`.

### 2.6 Automated Verification Engine (Docker Sandbox)
1. Copies the repository snapshot into a temporary isolated directory.
2. Applies the proposed patch (`git apply`) or writes the generated test file inside that temporary copy.
3. Launches an ephemeral Docker container with strict security controls:
   - `--network none` (no internet/LAN access)
   - `--read-only` root filesystem with writable `/tmp` tmpfs
   - `--cpus 1.0`, `--memory 512m`, `--pids-limit 64`
   - Non-root user (`--user 1000:1000`)
   - Hard timeout (e.g., 60s)
   - **No Docker socket mounted inside the container**
4. Captures `stdout`, `stderr`, `exit_code`, and duration.
5. Compares against baseline test results (if a baseline test suite exists) to detect regressions.

---

## 3. Recommended Folder Structure

```text
StackMind/
├── .env.example
├── .gitignore
├── docker-compose.yml
├── README.md
├── PROJECT_PLAN.md
├── ARCHITECTURE.md
├── DATABASE_SCHEMA.md
├── API_DESIGN.md
├── RESEARCH_PLAN.md
├── DEVELOPMENT_LOG.md
│
├── backend/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/
│   │   └── versions/
│   ├── app/
│   │   ├── main.py                  # FastAPI app factory, CORS, lifespan
│   │   ├── core/
│   │   │   ├── config.py            # Pydantic BaseSettings
│   │   │   ├── security.py          # JWT, password hashing, token encryption (Fernet)
│   │   │   ├── logging.py           # Structured logging
│   │   │   └── database.py          # SQLAlchemy async/sync engine & session
│   │   ├── models/                  # SQLAlchemy ORM models (15 tables)
│   │   ├── schemas/                 # Pydantic request/response DTOs
│   │   ├── api/
│   │   │   ├── deps.py              # Auth & DB dependencies
│   │   │   └── v1/
│   │   │       ├── auth.py
│   │   │       ├── github.py
│   │   │       ├── repositories.py
│   │   │       ├── chat.py
│   │   │       ├── analysis.py      # Bugs, reviews, security
│   │   │       ├── tests_verify.py  # Test generation & Docker execution
│   │   │       ├── patches.py       # Code repair & approval
│   │   │       ├── graph.py         # Dependency graph & impact analysis
│   │   │       └── analytics.py     # Dashboard & research eval metrics
│   │   ├── services/
│   │   │   ├── llm/                 # Provider abstraction (Gemini, OpenAI)
│   │   │   ├── github_service.py    # GitHub OAuth & REST client
│   │   │   ├── ingestion/           # Git clone, file filter, language detection
│   │   │   ├── intelligence/        # Tree-sitter, Python AST, chunker
│   │   │   ├── graph/               # NetworkX builder, impact analyzer
│   │   │   ├── rag/                 # ChromaDB, BM25, RRF, Dep-Aware expander
│   │   │   ├── agents/              # LangGraph workflows & 7 specialized agents
│   │   │   ├── verification/        # Docker sandbox runner & diff applier
│   │   │   └── jobs/                # Background task runner for indexing/analysis
│   │   └── utils/
│   └── tests/
│       ├── unit/
│       └── integration/
│
├── frontend/
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   ├── index.html
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── api/                     # Typed Axios/Fetch client + React Query hooks
│       ├── components/
│       │   ├── ui/                  # shadcn/ui primitives
│       │   ├── layout/              # Sidebar, Topbar, AuthGuard
│       │   ├── graph/               # React Flow custom nodes & controls
│       │   └── code/                # Code viewer & diff viewer
│       ├── pages/
│       │   ├── LandingPage.tsx
│       │   ├── AuthPage.tsx
│       │   ├── DashboardPage.tsx
│       │   ├── RepoExplorerPage.tsx
│       │   ├── ChatPage.tsx
│       │   ├── BugAnalysisPage.tsx
│       │   ├── CodeReviewPage.tsx
│       │   ├── TestGenPage.tsx
│       │   ├── DependencyGraphPage.tsx
│       │   ├── CodeRepairPage.tsx
│       │   └── AnalyticsPage.tsx
│       └── types/
│
├── research/
│   ├── datasets/                    # Curated SWE-bench Lite / Python bug subset scripts
│   ├── baselines/                   # Vector-only RAG, BM25+Vector RAG
│   ├── proposed/                    # Dependency-Aware Hybrid RAG
│   ├── evaluation/                  # Precision@K, Recall@K, MRR, Pass@1 scripts
│   └── results/                     # Saved JSON/CSV experiment outputs & plots
│
└── infra/
    ├── docker/
    │   ├── backend.Dockerfile
    │   ├── frontend.Dockerfile
    │   └── sandbox-python.Dockerfile # Hardened minimal test runner image
    └── github/
        └── workflows/
            └── ci.yml
```

---

## 4. Key Technology Decisions

| Area | Choice | Rationale |
| :--- | :--- | :--- |
| **Backend** | FastAPI + Pydantic v2 + SQLAlchemy 2.0 | Strong typing, automatic OpenAPI docs, clean async/background task support. |
| **Database** | PostgreSQL | Relational integrity for 15 normalized entities, JSONB for structured agent metadata. |
| **Parsing** | Tree-sitter + Python `ast` | Fast, incremental, multi-language CST/AST parsing without executing untrusted code. |
| **Graph** | NetworkX (backend) + React Flow (frontend) | Lightweight in-memory graph algorithms (BFS, PageRank, shortest path) + interactive node UI. |
| **Vector + Lexical** | ChromaDB + `rank_bm25` | Local-first, zero external vector DB SaaS needed during development; easy to benchmark reproducibly. |
| **Agents** | LangGraph | Explicit state machines, deterministic tool routing, cycles for repair-verify retry loops. |
| **LLM Abstraction** | Custom `BaseLLMProvider` (Gemini / OpenAI) | Model-independent; allows swapping Gemini and OpenAI or mocking in unit tests. |
| **Sandbox** | Ephemeral Docker containers | Isolates untrusted repo test execution from the host OS and network. |
| **Python Runtime** | Python 3.12 | Primary development runtime for reliable wheel compatibility across `tree-sitter`, `chromadb`, and `sentence-transformers`. |

---

## 5. Security Risks & Mitigation Strategies

| Risk | Severity | Mitigation |
| :--- | :--- | :--- |
| **Remote Code Execution (RCE) via untrusted repo tests** | Critical | Run all tests/patches in ephemeral Docker containers with `--network none`, `--read-only`, CPU/RAM/PID limits, non-root user, and hard timeouts. Never run `pytest` on the host for user repos. |
| **Docker socket exposure** | Critical | Backend talks to Docker only from a dedicated privileged worker/service; never mount `/var/run/docker.sock` into user-facing containers or sandbox containers. |
| **GitHub OAuth token leakage** | High | Request minimum required OAuth scopes (`read:user`, `user:email`, `public_repo`; request `repo` only when private repo access is explicitly enabled), encrypt tokens at rest using `Fernet` (`ENCRYPTION_KEY`), and never expose tokens in API responses or logs. |
| **Path traversal during repo ingestion / diff apply** | High | Canonicalize all file paths (`os.path.realpath`) and verify they remain strictly inside the repo's sandbox directory. Reject patches touching `.git/` or outside root. |
| **Prompt injection from malicious repo comments/code** | Medium | Wrap retrieved code snippets in explicit XML/delimiters, enforce Pydantic structured outputs, and require human approval before any patch or command execution. |
| **Unbounded resource usage (large repos / LLM loops)** | Medium | Enforce max repo size, file count limits, token budgets in RAG, and `max_retries=2` in LangGraph repair loops. |
