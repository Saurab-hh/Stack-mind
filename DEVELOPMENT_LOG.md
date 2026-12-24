# StackMind — Development Log

---

## Phase 0: Planning & Architecture
**Date:** 2026-12-09  
**Status:** Completed (Pending User Approval)

### Summary
- Inspected empty workspace at `/Users/souravsingh/Desktop/StackMind` and verified local toolchain (`Python 3.14.7`, `Node v22.12.0`, `npm 11.1.0`, `Docker 29.10.1`, `Git 2.50.1`).
- Designed the end-to-end system architecture, folder structure, 14-table PostgreSQL schema, REST API contracts, LangGraph multi-agent workflow, Docker sandbox security model, and SWE-bench Lite research evaluation methodology.

### Files Created
- `ARCHITECTURE.md`
- `DATABASE_SCHEMA.md`
- `API_DESIGN.md`
- `RESEARCH_PLAN.md`
- `PROJECT_PLAN.md`
- `DEVELOPMENT_LOG.md`
- `.env.example`

### Next Step
- Obtain user approval on the architecture, folder structure, database schema, and phased roadmap before starting **Phase 1: Project Foundation**.

---

## Phase 1: Project Foundation
**Date:** 2026-12-09  
**Status:** Completed & Verified

### Refinements Applied Before Phase 1
- Pinned **Python 3.12** (`python@3.12` local `.venv` + `python:3.12-slim` Dockerfile).
- Added observability foundation (`RequestLatencyMiddleware`, token/cost/latency columns in `analysis_sessions` and `agent_execution_logs`).
- Added evidence-backed fields (`code_snippet`, `verification_evidence`) to `bug_findings` and reproducibility metadata (`commit_sha`, `model_name`, `retrieval_config`, `experiment_metadata`) to `analysis_sessions`.
- Enforced minimum GitHub OAuth scopes (`read:user user:email public_repo`) and Fernet token encryption helpers.
- Kept `ingestion`, `intelligence`, `graph`, `rag`, `agents`, `verification`, `llm` as separate service modules.
- Updated `RESEARCH_PLAN.md` to decouple standalone retrieval evaluation from LLM evaluation.

### Summary of Work
- Created modular `backend/` (FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Argon2 + JWT + Fernet security, 15 normalized models, `/health` + `/auth/*` endpoints).
- Created `frontend/` (React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui-style components, Landing, Auth, and System Status Dashboard pages).
- Created `docker-compose.yml`, `infra/docker/backend.Dockerfile`, `infra/docker/frontend.Dockerfile`, `.env.example`, `.gitignore`, `README.md`, and `IMPLEMENTATION_STATUS.md`.
- Resolved Homebrew Python 3.12 setup, npm cache disk-space exhaustion (`ENOENT/ENOSPC` resolved via `npm cache clean --force`), and frontend unit test async `act()` assertion.

### Verification Results
- **Database:** Started `stackmind-postgres` (`postgres:16-alpine`), generated & ran Alembic migration `974087799f2a_initial_schema.py`, verified all 16 relations (`15` app tables + `alembic_version`) in PostgreSQL.
- **Backend Lint & Tests:** `ruff check .` (0 errors), `pytest -v` (`8 passed in 0.60s`).
- **Frontend Lint, Tests & Build:** `npm run lint` (0 errors), `npm run test` (`1 passed`), `npm run build` (`tsc -b && vite build` succeeded).
- **Live API & UI:** Verified `GET /api/v1/health` (`200 OK`, `"database":"connected"`), `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me` against live PostgreSQL, and verified `http://localhost:5173` end-to-end (Landing -> Sign In -> Dashboard) via browser subagent.

### Next Step
- Await user review of Phase 1 summary before beginning **Phase 2: GitHub Integration and Repository Ingestion**.

---

## Phase 2: GitHub Integration & Repository Ingestion Engine
**Date:** 2026-12-11  
**Status:** Completed & Verified

### Summary of Work
- Applied Alembic migration `ac0efd73edb5_phase2_ingestion_fields_and_files.py` adding `repository_files`, repository metadata fields (`html_url`, `description`, `size_kb`, `last_ingested_at`, `ingestion_status`), `repository_versions.supported_files`, and `indexing_jobs.stage_detail`.
- Implemented GitHub OAuth flow (`/auth/github/login`, `/auth/github/callback`, `/github/connect-url`, `/github/account`, `/github/repos`) with minimum scopes (`read:user user:email public_repo`), signed JWT state, and Fernet token encryption at rest.
- Implemented modular ingestion services under `app/services/ingestion/` (`url_validator.py`, `git_runner.py`, `file_filter.py`, `language_detector.py`, `ingestor.py`) and FastAPI `BackgroundTasks` runner (`app/services/jobs/ingestion_runner.py`).
- Implemented protected `/api/v1/repositories*` endpoints for connect, list, detail, disconnect, ingest/retry, job polling, extracted file listing, and safe content retrieval.
- Implemented Phase 2 frontend pages (`RepositoriesPage.tsx`, `RepositoryDetailPage.tsx`, `AppHeader.tsx`) with live job polling, language distribution pills, and extracted source viewer.

### Verification Results
- **Backend Lint & Tests:** `ruff check .` (0 errors), `pytest -v` (**27 passed** covering unit tests for URL validation, language detection, `.gitignore`/secret/oversized/binary filtering, local git clone & SHA extraction, plus integration tests for OAuth token encryption, revoked tokens, duplicate blocking, cross-user 403 access control, ingestion lifecycle, and `FAILED` clone handling).
- **Frontend Lint, Tests & Build:** `npm run lint` (0 errors), `npm run test` (**1 passed**), `npm run build` (`tsc -b && vite build` succeeded).
- **Live End-to-End Test (`pallets/markupsafe`):** Connected and ingested real public repository `https://github.com/pallets/markupsafe` via the live frontend at `http://localhost:5173/repositories`; verified `COMPLETED` status (`47` scanned, `27` supported files retained at commit `4e11127`), language breakdown (`Python 54.32%`, `YAML 20.25%`, `TOML 10%`, `C 8.04%`, `Markdown 6.57%`, `JSON 0.82%`), and source file viewer (`src/markupsafe/__init__.py`) in the browser with 0 console or HTTP errors.

### Next Step
- Await user review of Phase 2 before starting **Phase 3: Code Intelligence and RAG**.

---

## Phase 3: Code Intelligence & Repository Indexing Engine
**Date:** 2026-12-11  
**Status:** Completed & Verified

### Summary of Work
- Applied Alembic migration `2c56fd77ce81_phase3_code_intelligence_symbols_graph_metadata.py` adding `code_symbols`, `dependency_edges`, `indexing_metadata`, `code_chunks.parent_symbol`, `code_chunks.content_hash`, and `indexing_jobs.job_type`.
- Implemented Tree-sitter AST parsers (`Python`, `JavaScript`, `TypeScript`/`TSX`) and structural chunker under `app/services/intelligence/`.
- Implemented NetworkX dependency graph builder, JSON serializer, file dependency lookup, React Flow exporter, and multi-hop impact analyzer under `app/services/graph/builder.py`.
- Implemented configurable embedding providers (`local` FastEmbed ONNX, `gemini`, `openai`, and `hash_test`), repository-isolated ChromaDB vector store, identifier-aware `BM25Plus` lexical index, and modular `HybridRetriever` (`vector`, `bm25`, `bm25_vector`, `dependency_hybrid`) under `app/services/rag/`.
- Implemented idempotent background indexing pipeline (`app/services/intelligence/indexer.py`, `app/services/jobs/indexing_runner.py`) and 8 new `/api/v1/repositories/{repo_id}/*` REST endpoints in `app/api/v1/intelligence.py`.
- Extended `RepositoryDetailPage.tsx` and added `DependencyGraphPanel.tsx` (`@xyflow/react`) for indexing controls, Hybrid Code Search, Symbols Browser, and interactive Dependency Graph + Impact Analysis.

### Verification Results
- **Backend Lint & Tests:** `ruff check .` (0 errors), `pytest -v` (**33 passed** covering AST parsing, syntax error resilience, chunking boundaries, graph serialization & impact analysis, BM25/ChromaDB/mocked embedding retries, idempotent indexing, cross-user isolation, and failed-job retry).
- **Frontend Lint, Tests & Build:** `npm run lint` (0 errors), `npm run test` (**1 passed**), `npm run build` (`tsc -b && vite build` succeeded).
- **Live Verification (`pallets/markupsafe` @ `4e11127`):** Indexed live via `/api/v1/repositories/{id}/index` using local FastEmbed `BAAI/bge-small-en-v1.5` (`129` chunks, `479` symbols, `128` graph nodes, `194` edges, `129` embeddings, re-indexed idempotently in `16621ms`), verified Impact Analysis on `src/markupsafe/_native.py` (`src/markupsafe/__init__.py` at hop 1 + 6 test files at hop 2), verified `vector`, `bm25`, and `dependency_hybrid` search results, and verified all UI tabs + React Flow graph in the browser with 0 console or HTTP 4xx/5xx errors.

### Next Step
- Await user review of Phase 3 before starting **Phase 4**.

---

## Phase 4: Dependency Intelligence & Conversational RAG
**Date:** 2026-12-16  
**Status:** Completed & Verified

### Summary of Work
- Applied Alembic migration `3843e385a637_phase4_message_observability.py` adding LLM/retrieval observability columns (`model_provider`, `model_name`, `prompt_tokens`, `completion_tokens`, `retrieval_latency_ms`, `llm_latency_ms`, `estimated_cost_usd`) to `messages`.
- Implemented `app/services/llm/provider.py` (`GeminiLLMProvider`, `OpenAILLMProvider`, retry/backoff, token & cost tracking) and `app/services/rag/chat_service.py` (hybrid RAG + `<code_context>` prompt-injection delimiters + grounded file/line citations).
- Extended `app/services/graph/builder.py` with pure-Python PageRank centrality, circular dependency cycle detection (`analyze_graph_metrics`), and shortest directed import path tracing (`find_dependency_path`).
- Implemented `/api/v1/repositories/{repo_id}/conversations`, `/api/v1/conversations/{conv_id}/messages`, `/api/v1/repositories/{repo_id}/graph/metrics`, and `/api/v1/repositories/{repo_id}/graph/path`.
- Built `ChatPage.tsx` and enhanced `DependencyGraphPanel.tsx` with Shortest Dependency Path and Architectural Centrality & Cycles cards.

### Verification Results
- **Backend Lint & Tests:** `ruff check .` (0 errors), `pytest -v` (**36 passed** covering graph cycles/shortest path, LLM provider config/retry/token observability, conversation CRUD, `<code_context>` prompt wrapping, `503` without API key, and cross-user `403` isolation).
- **Frontend Lint, Tests & Build:** `npm run lint` (0 errors), `npm run test` (**1 passed**), `npm run build` (`tsc -b && vite build` succeeded).
- **Live Verification (`pallets/markupsafe`):** Verified `/graph/metrics` (`128` nodes, `194` edges, `0` cycles, top hub `src/markupsafe/__init__.py` `in: 6, out: 2, PR: 0.1636`), `/graph/path` (`tests/test_escape.py` → `src/markupsafe/__init__.py` → `src/markupsafe/_native.py`), and `ChatPage` UI in the browser with 0 console errors.

### Next Step
- Await user review of Phase 4 before starting **Phase 5: AI Agents (LangGraph)**.

---

## Phase 5: AI Agents (LangGraph)
**Date:** 2026-12-16  
**Status:** Completed & Verified

### Summary of Work
- Installed `langgraph` (`>=1.0.0`, installed `1.3.3`) in Python 3.12 virtualenv and added it to `backend/pyproject.toml`.
- Implemented deterministic AST/regex pre-scan (`app/services/agents/static_analyzer.py`) detecting Python mutable defaults, bare `except:`, `eval`/`exec`, `os.system`/`subprocess(..., shell=True)`, unsafe `pickle`/`yaml.load`, TLS `verify=False`, formatted SQL `.execute()`, hardcoded secrets, and JS/TS `eval`/DOM XSS/`child_process.exec` risks.
- Built LangGraph `StateGraph` orchestration (`app/services/agents/workflows.py`) with `ContextRetriever` (`HybridRetriever` + NetworkX `analyze_impact`), `DeterministicStaticAnalyzer`, `BugDetectionAgent`, `SecurityAnalysisAgent`, `CodeReviewAgent`, `TestGenerationAgent`, and `CodeRepairAgent`.
- Enforced verbatim line grounding on bug findings, diff path-traversal rejection (`_validate_diff_paths`), human-in-the-loop patch approval (`pending_review` -> `approved`/`rejected`), and honest fallback behavior (`skipped_no_api_key` for deterministic scans; `503 Service Unavailable` when LLM keys are unconfigured for generative tasks).
- Implemented `execute_agent_workflow` (`app/services/agents/orchestrator.py`), Pydantic schemas (`app/schemas/analysis.py`), and 13 `/api/v1` endpoints (`app/api/v1/analysis.py`) persisting `AnalysisSession`, `AgentExecutionLog`, `BugFinding`, `CodeReview`, `GeneratedTest`, and `ProposedPatch`.
- Built React UI pages (`BugAnalysisPage.tsx`, `CodeReviewPage.tsx`, `TestGenPage.tsx`, `CodeRepairPage.tsx`) wired in `App.tsx`, `RepositoryDetailPage.tsx`, and `DashboardPage.tsx`.

### Verification Results
- **Backend Lint & Tests:** `ruff check .` (0 errors), `pytest -v` (**42 passed**: 36 existing + 5 unit tests in `test_agents_unit.py` + 1 end-to-end integration test in `test_phase5_agents_api.py`).
- **Frontend Lint, Tests & Build:** `npm run lint` (0 errors), `npm run test` (**1 passed**), `npm run build` (`tsc -b && vite build` succeeded).
- **Live Verification (`pallets/markupsafe` @ `4e11127`):** Verified live `/analysis/bugs`, `/analysis/security`, and `503` guard on `/analysis/review` without keys, plus full UI walkthrough across `/reviews`, `/tests`, `/repairs`, and `/bugs` (398 ms static scan, 3 LangGraph step logs recorded, 0 console/network errors).

### Next Step
- Await user review of Phase 5 before starting **Phase 6: Automated Verification (Docker Sandbox)**.

---

## Phase 6: Automated Verification (Docker Sandbox & VerificationAgent)
**Date:** 2026-12-16  
**Status:** Completed & Verified

### Summary of Work
- Created hardened minimal sandbox image (`infra/docker/sandbox-python.Dockerfile`) built as `stackmind-sandbox-python:latest` with non-root UID/GID `1000:1000`, `pytest==8.3.4`, and `git`.
- Implemented `app/services/verification/diff_applier.py` (`validate_relative_path`, `validate_unified_diff_headers`, `stage_repository_snapshot`, `apply_unified_diff`) rejecting path traversal and `.git/` writes and applying diffs strictly in isolated temp directories.
- Implemented `app/services/verification/sandbox_runner.py` (`DockerSandboxRunner`) launching ephemeral containers with `--rm`, `--network none`, `--read-only`, `--tmpfs /tmp:rw,noexec,nosuid,size=64m`, `--cpus`, `--memory`, `--pids-limit 64`, `--cap-drop ALL`, `--security-opt no-new-privileges`, `--user 1000:1000`, `:ro` workspace bind, hard timeout handling, and no Docker socket mount.
- Implemented `app/services/verification/verifier.py` (`execute_generated_test`, `verify_approved_patch`) enforcing `approval_status == "approved"` before verification, running baseline + patched comparisons to detect regressions, and persisting `TestExecution`, `AnalysisSession`, and `AgentExecutionLog` (`DockerSandboxRunner` + `VerificationAgent`).
- Added schemas and 4 REST endpoints (`app/schemas/verification.py`, `app/api/v1/verification.py`): `POST /tests/{test_id}/execute`, `POST /patches/{patch_id}/verify`, `GET /executions/{execution_id}`, `GET /repositories/{repo_id}/executions`.
- Extended `TestGenPage.tsx` (`Run in Sandbox` + terminal output panel), `CodeRepairPage.tsx` (`Verify in Sandbox` + baseline/regression status report), and `DashboardPage.tsx` (`Phase 6 -> Active`).

### Verification Results
- **Backend Lint & Tests:** `ruff check .` (0 errors), `pytest -v` (**48 passed**: 42 existing + 5 unit tests in `test_verification_unit.py` + 1 integration suite in `test_phase6_verification_api.py`).
- **Frontend Lint, Tests & Build:** `npm run lint` (0 errors), `npm run test` (**1 passed**), `npm run build` (`tsc -b && vite build` succeeded).
- **Real Docker Sandbox Verification (`pallets/markupsafe`):** Staged `pallets/markupsafe` from PostgreSQL and executed `tests/test_escape.py` inside `stackmind-sandbox-python:latest` (`status: passed`, `exit_code: 0`, `12 passed, 12 skipped in 0.01s`, `duration_ms: 2111`).
- **UI Verification:** Verified `/dashboard`, `/tests`, and `/repairs` in the browser with HTTP 200 responses and 0 console errors.

### Next Step
- Await user review of Phase 6 before starting **Phase 7: Research Evaluation**.

---

## Phase 7 & Phase 8: Research Evaluation, Analytics Dashboard, CI/CD & Final Polish
**Date:** 2026-12-16  
**Status:** Completed & Verified

### Summary of Work
- **Phase 7 (`research/`):**
  - Implemented deterministic retrieval metrics (`research/evaluation/metrics.py`: `precision_at_k`, `recall_at_k`, `reciprocal_rank`, `mean_reciprocal_rank`) and SWE-bench Lite dataset loader + patch file parser (`research/datasets/swebench_loader.py`).
  - Curated 8 reproducible localization queries (`research/datasets/markupsafe_issues.json`) and executed `research/evaluation/run_retrieval_eval.py` against live `pallets/markupsafe` (`4e11127`):
    - `vector`: `Precision@5=0.4083`, `Recall@5=0.8125`, `Recall@10=0.8125`, `MRR=0.9375`, `Avg Latency=158.33ms`
    - `bm25_vector`: `Precision@5=0.4208`, `Recall@5=0.8125`, `Recall@10=0.8750`, `MRR=0.8542`, `Avg Latency=24.07ms`
    - `dependency_hybrid`: `Precision@5=0.6958`, `Recall@5=0.7500`, `Recall@10=0.8125`, `MRR=0.8542`, `Avg Latency=24.58ms`
  - Saved raw outputs to `research/results/retrieval_eval_results.json` and `research/results/RETRIEVAL_EVAL_REPORT.md`.
- **Phase 8 (Analytics, CI/CD & Security):**
  - Implemented `GET /api/v1/analytics/overview` and `GET /api/v1/analytics/retrieval-eval` (`app/api/v1/analytics.py`, `app/schemas/analytics.py`).
  - Built `AnalyticsPage.tsx` with Recharts `BarChart` visualizations (Bug Findings by Severity & Stage-1 Retrieval Evaluation comparison) linked from `AppHeader.tsx` and routed at `/analytics`.
  - Added GitHub Actions CI pipeline (`.github/workflows/ci.yml`) covering Ruff, Pytest, ESLint, Vitest, Vite build, and `sandbox-python.Dockerfile` build.
  - Added `tests/unit/test_research_metrics.py` and `tests/integration/test_phase8_analytics_and_security.py`.

### Verification Results
- **Backend Lint & Tests:** `ruff check .` (0 errors), `pytest -v` (**52 passed**).
- **Frontend Lint, Tests & Build:** `npm run lint` (0 errors), `npm run test` (**1 passed**), `npm run build` (`tsc -b && vite build` succeeded).

---

## Phase 3 Pipeline Debugging & Fix (Ingestion vs. Indexing Status)
**Date:** 2026-12-21  
**Status:** Resolved & Verified

### Root Cause
- `app/services/ingestion/ingestor.py` was updating `RepositoryVersion.index_status` during repository ingestion (`SCANNING`, `FILTERING`, `EXTRACTING`, and finally `COMPLETED`) even though code intelligence indexing (`app/services/intelligence/indexer.py`) had not run yet. Consequently, newly ingested repositories appeared in the UI with `Index: COMPLETED` alongside `0` chunks, `0` symbols, `0` graph nodes/edges, and `0` vectors.

### Fixes Implemented
- Updated `app/services/ingestion/ingestor.py` so ingestion only updates `repo.ingestion_status` and `IndexingJob` (`job_type="ingestion"`), keeping `RepositoryVersion.index_status = "PENDING"` until `run_repository_indexing` completes.
- Added strict artifact validation in `app/services/intelligence/indexer.py` (non-empty chunks, vector upsert count parity, and on-disk `graph.json` / `bm25.json` verification) before setting `index_status = "COMPLETED"`.
- Guarded `GET /api/v1/repositories/{repo_id}/indexing/summary` (`app/api/v1/intelligence.py`) to never report `COMPLETED` if `IndexingMetadata` is absent.
- Added regression assertion in `tests/integration/test_github_and_repositories.py` verifying `index_status == "PENDING"` after ingestion.

### Live Verification (`pallets/markupsafe` @ `4e111271b149`)
- Reset stale unindexed versions in PostgreSQL to `PENDING` and verified all 27 source files (`src/markupsafe/__init__.py`, `src/markupsafe/_native.py`, `tests/test_escape.py`, etc.).
- Executed `run_repository_indexing` twice on `acb571bf-ed3a-46b2-87e0-ae4d8fac8b0f`:
  - Run 1 & Run 2 identical (idempotent): `chunks=129`, `symbols=479`, `edges=196`, `graph_nodes=128`, `graph_edges=194`, `embeddings=129`.
- Verified `bm25`, `vector`, and `dependency_hybrid` search returning `src/markupsafe/__init__.py` (`src.markupsafe.escape_silent`) and `tests/test_markupsafe.py`.




