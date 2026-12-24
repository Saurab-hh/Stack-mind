# StackMind — Research & Experimental Evaluation Plan

## Research Title
**Dependency-Aware Hybrid Retrieval for Repository-Level Bug Localization and Automated Code Repair**

---

## 1. Research Problem & Hypothesis

### Problem Statement
Standard Retrieval-Augmented Generation (Vector RAG) retrieves isolated code chunks based purely on embedding similarity. In real software repositories, bugs and their fixes frequently span multiple files: a failing function in `service.py` may depend on a helper in `utils.py`, a data model in `schemas.py`, or a caller in `routes.py`. Isolated chunk retrieval misses these structural dependencies, leading to incomplete context, inaccurate bug localization, and broken patches.

### Hypothesis
Augmenting hybrid lexical + semantic retrieval (BM25 + dense embeddings) with **AST-aware chunking** and **1–2 hop dependency graph expansion** (over `IMPORTS` and `CALLS` edges) will improve:
1. Retrieval recall of ground-truth buggy/modified files and functions (`Recall@K`, `MRR`).
2. End-to-end bug localization accuracy.
3. Patch validation rate (passing gold tests in Docker without regressions), within an acceptable latency and token-cost budget.

*(Note: All hypotheses will be tested empirically. No improvement will be claimed without measured experimental results.)*

---

## 2. Retrieval Systems Under Comparison

All three systems operate over the exact same Tree-sitter/AST-parsed `CodeChunk` corpus and identical LLM prompt/model configuration so that retrieval is the only independent variable:

1. **System A — Baseline Vector RAG:**
   - Dense embeddings (`BAAI/bge-small-en-v1.5` via FastEmbed, or configurable Gemini/OpenAI embeddings + ChromaDB).
   - Top-$K$ cosine similarity retrieval (`mode="vector"`).
2. **System B — Hybrid BM25 + Vector RAG:**
   - Dense embeddings (ChromaDB) + identifier-aware `BM25Plus` (`rank_bm25` splitting `camelCase`, `PascalCase`, and `snake_case`) + AST symbol boost (`mode="bm25_vector"`).
   - Combined via **Reciprocal Rank Fusion (RRF)**:
     $$\text{RRF}(d) = \sum_{r \in \{\text{vec}, \text{bm25}, \text{sym}\}} \frac{w_r}{k + \text{rank}_r(d)}, \quad k = 60$$
3. **System C — Proposed Dependency-Aware Hybrid RAG:**
   - Starts with top-$M$ seed chunks from System B (`mode="dependency_hybrid"`).
   - Expands context by traversing 1–2 hops in the NetworkX dependency graph (`IMPORTS`, `CALLS`, `INHERITS`, `DEFINES`).
   - Re-ranks and deduplicates expanded chunks with attenuated neighbor weighting and full metadata logging in `indexing_metadata`.

---

## 3. Dataset & Ground Truth

- **Primary Benchmark:** A curated, reproducible subset of **SWE-bench Lite** (30–50 Python repository issues, e.g. from `requests`, `pytest`, `flask`, `sympy`, or `scikit-learn` subsets that run cleanly in Docker).
- **Why SWE-bench Lite?**
  - Each instance provides: (a) a real GitHub issue description (the query), (b) the exact base commit SHA, (c) the ground-truth developer patch (`patch` -> gives ground-truth buggy files & functions), and (d) the ground-truth `FAIL_TO_PASS` and `PASS_TO_PASS` tests for automated Docker verification.
- **Reproducibility:** The exact list of instance IDs, commit SHAs, and evaluation scripts will be committed under `research/datasets/`.

---

## 4. Evaluation Metrics

### 4.1 Retrieval Metrics (at $K \in \{5, 10, 20\}$)
- **File-Level Precision@K & Recall@K:** Fraction of retrieved files that are in the ground-truth modified files, and fraction of ground-truth files retrieved.
- **Function/Symbol-Level Recall@K:** Fraction of ground-truth modified functions/classes present in the retrieved chunks.
- **Mean Reciprocal Rank (MRR):** $\frac{1}{|Q|} \sum_{i=1}^{|Q|} \frac{1}{\text{rank}_i}$ where $\text{rank}_i$ is the position of the first ground-truth file.

### 4.2 Downstream Engineering Metrics
- **Bug Localization Accuracy:** Percentage of issues where `BugDetectAgent` identifies the exact ground-truth file (and line range overlap).
- **Fix Validation Rate (`Pass@1`):** Percentage of generated patches that pass all `FAIL_TO_PASS` tests inside the isolated Docker sandbox.
- **Regression Rate:** Percentage of patches that break existing `PASS_TO_PASS` tests.

### 4.3 Systems & Cost Metrics
- **End-to-End Latency (ms):** Retrieval time + Agent reasoning time + Docker verification time.
- **Token Usage & Estimated API Cost:** Prompt + completion tokens logged per `analysis_session`.

---

## 5. Experimental Procedure

> **Decoupled Evaluation Principle:** Retrieval evaluation (Stage 1) is executed **independently of LLM evaluation** (Stage 2) so retrieval metrics (`Precision@K`, `Recall@K`, `MRR`) are deterministic, fast, and free of LLM variance or API cost bottlenecks.

1. **Index Construction & Metadata Capture:** Clone each benchmark repo at its `base_commit`, parse with Tree-sitter + Python AST, build ChromaDB, BM25, and NetworkX graph. Record `commit_sha`, `embedding_model`, `retrieval_config` (`top_k`, `rrf_k`, `dep_hops`, `token_budget`), and `experiment_timestamp`.
2. **Stage 1 — Standalone Retrieval Evaluation (Zero LLM Calls):** Run Systems A, B, and C across all benchmark instances and score against ground-truth modified files/symbols (`Precision@K`, `Recall@K`, `MRR`, `retrieval_latency_ms`).
3. **Stage 2 — Downstream Agent & Repair Evaluation:** Feed retrieved contexts from A, B, and C into identical agent prompts (`model_name`, `temperature=0.0`) and run Docker sandbox verification. Log `prompt_tokens`, `completion_tokens`, `estimated_cost_usd`, and `latency_ms`.
4. **Statistical Reporting:** Save raw per-instance JSON logs (including full config & commit SHAs) and aggregated CSV/Markdown tables in `research/results/`. Report mean, median, failure cases, and qualitative error analysis (including cases where dependency expansion adds noise).
