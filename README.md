# StackMind

**Autonomous Repository Intelligence and Software Repair Platform**

StackMind indexes GitHub repositories with Tree-sitter AST parsing and NetworkX dependency graphs, performs dependency-aware hybrid retrieval (ChromaDB + BM25 + graph expansion), orchestrates LangGraph engineering agents, and verifies generated tests and patches inside isolated Docker sandboxes.

---

## Current Phase: Phase 8 — Platform Complete (Phases 0–8 Implemented & Verified)

### Prerequisites
- **Python 3.12** (pinned for Tree-sitter, ChromaDB, ONNX FastEmbed, and LangGraph compatibility)
- **Node.js 22+** & npm
- **Docker Desktop** & `docker-compose`

### LLM & Embedding Providers Setup
- **Embeddings (default local):** `EMBEDDING_PROVIDER=local` (`BAAI/bge-small-en-v1.5`, no API key or GPU required).
- **LLM for AI Chat & Agents:** Set `LLM_PROVIDER=gemini` with `GEMINI_API_KEY` (or `LLM_PROVIDER=openai` with `OPENAI_API_KEY`) in `.env`. Without an LLM API key, deterministic AST/regex bug and security scans still run cleanly (`llm_triage_status=skipped_no_api_key`), while generative endpoints (AI Chat, Code Review, Test Generation, Code Repair) cleanly return `503 Service Unavailable`.

### Embedding Providers & ChromaDB Setup
StackMind defaults to CPU-friendly local embeddings (`EMBEDDING_PROVIDER=local` using FastEmbed `BAAI/bge-small-en-v1.5`, no GPU required) and persistent local ChromaDB (`CHROMA_PERSIST_DIR=./data/chroma`).

To switch embedding providers in `.env`:
- **Local (default, zero API key):** `EMBEDDING_PROVIDER=local`, `LOCAL_EMBEDDING_MODEL=BAAI/bge-small-en-v1.5`
- **Google Gemini Embeddings:** `EMBEDDING_PROVIDER=gemini`, `GEMINI_API_KEY=<key>`, `GEMINI_EMBEDDING_MODEL=text-embedding-004`
- **OpenAI Embeddings:** `EMBEDDING_PROVIDER=openai`, `OPENAI_API_KEY=<key>`, `OPENAI_EMBEDDING_MODEL=text-embedding-3-small`

After changing embedding configuration, trigger **Re-index Code** (`POST /api/v1/repositories/{repo_id}/index`) to cleanly regenerate vectors for the repository version.

### Quick Start (Local Development)

1. **Configure environment variables:**
   ```bash
   cp .env.example .env
   # Generate SECRET_KEY and ENCRYPTION_KEY and set them in .env
   # Optional for private repos / GitHub OAuth picker: set GITHUB_CLIENT_ID & GITHUB_CLIENT_SECRET
   ```

2. **Start PostgreSQL via Docker Compose:**
   ```bash
   docker-compose up -d postgres
   ```

3. **Run backend migrations and start FastAPI:**
   ```bash
   cd backend
   python3.12 -m venv .venv
   .venv/bin/pip install -e ".[dev]"
   .venv/bin/alembic upgrade head
   .venv/bin/uvicorn app.main:app --reload --port 8000
   ```
   - OpenAPI docs: `http://localhost:8000/docs`
   - Health check: `http://localhost:8000/api/v1/health`

4. **Start the React + Vite frontend:**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   - Frontend URL: `http://localhost:5173`

5. **Or run the full stack via Docker Compose:**
   ```bash
   docker-compose up --build
   ```

### Running Tests & Linters

- **Backend:**
  ```bash
  cd backend
  .venv/bin/ruff check .
  .venv/bin/pytest -v
  ```
- **Frontend:**
  ```bash
  cd frontend
  npm run lint
  npm run test
  npm run build
  ```

---

## Documentation Index
- [PROJECT_PLAN.md](PROJECT_PLAN.md)
- [ARCHITECTURE.md](ARCHITECTURE.md)
- [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md)
- [API_DESIGN.md](API_DESIGN.md)
- [RESEARCH_PLAN.md](RESEARCH_PLAN.md)
- [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md)
- [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md)
