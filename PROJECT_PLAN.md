# StackMind — Project Plan & Implementation Roadmap

**Project:** StackMind — Autonomous Repository Intelligence and Software Repair Platform  
**Status:** Phase 0 (Planning & Architecture — Awaiting Approval)

---

## 1. Requirements Summary

StackMind is a developer-focused AI engineering platform that goes beyond snippet-based chat:
- **Repository-wide understanding:** Ingest public/private GitHub repos, parse ASTs with Tree-sitter, and construct a NetworkX dependency graph.
- **Dependency-aware Hybrid RAG:** Combine dense embeddings (ChromaDB), lexical search (BM25), AST structure, and dependency graph expansion.
- **Multi-Agent Engineering Workflows (LangGraph):** Repository Understanding, Bug Detection, Code Review, Test Generation, Security Analysis, Code Repair, and Verification.
- **Isolated Automated Verification:** Execute generated tests and approved patches inside ephemeral, network-disabled Docker containers with strict resource limits.
- **Reproducible Research:** Benchmark Vector RAG vs. BM25+Vector vs. Dependency-Aware Hybrid RAG on a real SWE-bench Lite subset.

---

## 2. MVP vs. Advanced Features

To avoid over-engineering early and ensure a working, testable system at every milestone, features are split into **MVP (Core)** and **Advanced (Full Platform)**:

### Minimum Viable Product (Phases 1–6 Core)
- Local JWT auth + GitHub OAuth (minimum scopes: `read:user`, `user:email`, `public_repo`) & public/private repo cloning.
- **Python first** Tree-sitter & Python AST parsing (TypeScript/JS added in Phase 3/4).
- ChromaDB + BM25 + NetworkX dependency graph + Dependency-Aware Hybrid RAG.
- Repository Explorer + AI Chat with file/line citations.
- Interactive React Flow dependency graph (file-level + impact analysis).
- Incremental LangGraph agents: start with 3 core agents (`RepoUnderstand`, `BugDetect` with evidence-backed findings, `CodeRepair`) and expand to `TestGen`, `Verification`, `CodeReview`, `Security` after integration testing.
- Built-in observability (LLM tokens, retrieval latency, agent execution time, API failures, estimated cost).
- Docker sandbox runner for Python (`pytest`) with human approval gate before patch verification.

### Advanced Features (Phases 5–8 Extended)
- `CodeReviewAgent` with GitHub Pull Request diff analysis & inline comments.
- `SecurityAgent` combining static analyzers (`bandit`/`ruff`) with LLM triage.
- Multi-language Docker sandboxes (Node/TypeScript in addition to Python).
- Full Research Evaluation Pipeline (`research/`) with SWE-bench Lite subset experiments + Recharts Analytics page.
- GitHub Actions CI/CD + AWS-ready deployment manifests.

---

## 3. Phased Implementation Roadmap

| Phase | Name | Key Deliverables | Exit Criteria |
| :--- | :--- | :--- | :--- |
| **Phase 0** | **Planning & Architecture** | `PROJECT_PLAN.md`, `ARCHITECTURE.md`, `DATABASE_SCHEMA.md`, `API_DESIGN.md`, `RESEARCH_PLAN.md`, `DEVELOPMENT_LOG.md`, `.env.example` | User approval of architecture & plan. |
| **Phase 1** | **Project Foundation** | FastAPI skeleton, React+Vite+Tailwind+shadcn/ui app, PostgreSQL + Alembic initial migration, JWT auth, Pytest + ESLint/Ruff setup | Healthcheck, auth register/login, and DB migrations pass tests. |
| **Phase 2** | **GitHub & Ingestion** | GitHub OAuth, repo registration, shallow git clone, deterministic file filter, `repository_versions` & `indexing_jobs` | Can clone a real GitHub repo and browse its file tree in UI. |
| **Phase 3** | **Code Intelligence & RAG** | Tree-sitter + Python AST chunker, Sentence Transformers/API embeddings, ChromaDB, BM25, Hybrid RAG, AI Chat UI | Chat answers repo questions with verified file/line citations. |
| **Phase 4** | **Dependency Intelligence** | NetworkX graph builder (`IMPORTS`, `CALLS`, `INHERITS`), Dependency-Aware RAG expander, React Flow UI, Impact Analysis | Interactive graph renders repo dependencies & computes impact. |
| **Phase 5** | **AI Agents (LangGraph)** | Typed `StateGraph`, LLM provider abstraction (Gemini/OpenAI), Bug Detection, Code Review, Test Gen, Security, Code Repair | Agents produce structured DB-persisted findings & unified diffs. |
| **Phase 6** | **Automated Verification** | Hardened `sandbox-python` Docker image, patch applier, baseline vs. patched test runner, human approval UI | Approved patches & generated tests execute in isolated Docker. |
| **Phase 7** | **Research Evaluation** | SWE-bench Lite subset loader, Vector vs. BM25+Vector vs. Dep-Hybrid scripts, Precision@K/Recall@K/MRR/Pass@1 results | Reproducible experiment scripts & saved JSON/CSV results. |
| **Phase 8** | **Final Product & Polish** | Analytics dashboard (Recharts), integration & security tests, documentation, AWS/Docker Compose deployment setup | Full end-to-end test suite passes; README & docs complete. |

---

## 4. Technical Risks & Mitigations

1. **Python 3.12 Runtime Alignment:** Python `3.12` is pinned as the primary runtime across local `.venv` and `backend.Dockerfile` to guarantee clean prebuilt wheels for `tree-sitter`, `chromadb`, and `sentence-transformers`.
2. **Large Repository Indexing Latency:** Embedding thousands of chunks locally on CPU can be slow. *Mitigation:* Enforce `MAX_REPO_SIZE_MB`, batch embeddings, and run indexing as an asynchronous background job with progress tracking.
3. **LLM Cost & Rate Limits During Research:** Running 3 retrieval systems × 30–50 SWE-bench issues can hit free-tier quotas. *Mitigation:* Keep retrieval evaluation strictly independent of LLM evaluation (`Precision@K`, `Recall@K`, `MRR` require zero LLM calls), and cache LLM responses deterministically.
4. **Docker Sandbox Security:** Running arbitrary repo test suites is inherently risky. *Mitigation:* Strictly enforce `--network none`, `--read-only`, non-root user, memory/CPU/PID caps, and no Docker socket access.
