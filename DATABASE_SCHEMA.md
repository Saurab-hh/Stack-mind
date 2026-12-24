# StackMind — Database Schema Design

PostgreSQL is the primary relational store, managed via **SQLAlchemy 2.0** and **Alembic** migrations. Every table uses `UUID` primary keys (`gen_random_uuid()`), `created_at`, and `updated_at` timestamps (`TIMESTAMPTZ`).

---

## 1. Entity-Relationship Overview

```mermaid
erDiagram
    users ||--o| github_accounts : links
    users ||--o{ repositories : owns
    repositories ||--o{ repository_versions : tracks
    repository_versions ||--o{ indexing_jobs : runs
    repository_versions ||--o{ code_chunks : contains
    repository_versions ||--o{ conversations : scopes
    conversations ||--o{ messages : has
    repository_versions ||--o{ analysis_sessions : runs
    analysis_sessions ||--o{ bug_findings : produces
    analysis_sessions ||--o{ code_reviews : produces
    analysis_sessions ||--o{ generated_tests : produces
    analysis_sessions ||--o{ agent_execution_logs : records
    bug_findings ||--o{ proposed_patches : fixes
    generated_tests ||--o{ test_executions : executes
    proposed_patches ||--o{ test_executions : verifies
```

---

## 2. Table Definitions

### 2.1 `users`
- `id` (UUID, PK)
- `email` (VARCHAR(255), UNIQUE, NOT NULL, indexed)
- `username` (VARCHAR(100), UNIQUE, NOT NULL)
- `password_hash` (VARCHAR(255), nullable for OAuth-only users)
- `is_active` (BOOLEAN, default `true`)
- `created_at`, `updated_at` (TIMESTAMPTZ)

### 2.2 `github_accounts`
- `id` (UUID, PK)
- `user_id` (UUID, FK -> `users.id` ON DELETE CASCADE, UNIQUE)
- `github_user_id` (BIGINT, UNIQUE, NOT NULL)
- `github_username` (VARCHAR(100), NOT NULL)
- `encrypted_access_token` (TEXT, NOT NULL — encrypted with Fernet)
- `token_scope` (VARCHAR(255))
- `created_at`, `updated_at` (TIMESTAMPTZ)

### 2.3 `repositories`
- `id` (UUID, PK)
- `owner_id` (UUID, FK -> `users.id` ON DELETE CASCADE, indexed)
- `github_repo_id` (BIGINT, nullable)
- `full_name` (VARCHAR(255), NOT NULL — e.g. `owner/repo`)
- `clone_url` (TEXT, NOT NULL)
- `default_branch` (VARCHAR(100), default `main`)
- `is_private` (BOOLEAN, default `false`)
- `primary_language` (VARCHAR(64), nullable)
- `language_stats` (JSONB, default `{}`)
- `created_at`, `updated_at` (TIMESTAMPTZ)
- **Constraint:** `UNIQUE(owner_id, full_name)`

### 2.4 `repository_versions`
- `id` (UUID, PK)
- `repository_id` (UUID, FK -> `repositories.id` ON DELETE CASCADE, indexed)
- `commit_sha` (VARCHAR(40), NOT NULL)
- `branch` (VARCHAR(100), NOT NULL)
- `local_path` (TEXT, NOT NULL)
- `graph_path` (TEXT, nullable — serialized NetworkX graph)
- `bm25_path` (TEXT, nullable — serialized BM25 index)
- `index_status` (ENUM: `pending`, `indexing`, `ready`, `failed`)
- `total_files` (INT, default 0)
- `total_chunks` (INT, default 0)
- `created_at`, `updated_at` (TIMESTAMPTZ)
- **Constraint:** `UNIQUE(repository_id, commit_sha)`

### 2.5 `indexing_jobs`
- `id` (UUID, PK)
- `repository_version_id` (UUID, FK -> `repository_versions.id` ON DELETE CASCADE, indexed)
- `status` (ENUM: `queued`, `cloning`, `parsing`, `embedding`, `graphing`, `completed`, `failed`)
- `progress_pct` (INT, default 0)
- `error_message` (TEXT, nullable)
- `started_at`, `completed_at`, `created_at`, `updated_at` (TIMESTAMPTZ)

### 2.6 `code_chunks`, `code_symbols`, `dependency_edges`, & `indexing_metadata`
- **`code_chunks`**:
  - `id` (UUID, PK), `repository_version_id` (FK -> `repository_versions.id` ON DELETE CASCADE, indexed)
  - `file_path` (TEXT, indexed), `language` (VARCHAR(64)), `chunk_type` (`function`, `method`, `class`, `interface`, `module`, `block`)
  - `symbol_name` (VARCHAR(255), indexed), `qualified_name` (TEXT), `parent_symbol` (VARCHAR(255), nullable)
  - `start_line` (INT), `end_line` (INT), `content` (TEXT), `content_hash` (VARCHAR(64), indexed), `docstring` (TEXT, nullable)
  - `imports` (JSONB), `calls` (JSONB), `chroma_id` (VARCHAR(128), UNIQUE)
- **`code_symbols`**:
  - `id` (UUID, PK), `repository_version_id` (FK CASCADE, indexed), `file_path` (TEXT), `language` (VARCHAR(64))
  - `symbol_name` (VARCHAR(255)), `qualified_name` (TEXT), `symbol_type` (`function`, `method`, `class`, `interface`, `import`, `reference`)
  - `parent_symbol` (VARCHAR(255), nullable), `start_line` (INT), `end_line` (INT), `signature` (TEXT, nullable), `docstring` (TEXT, nullable)
  - Indexes: `(repository_version_id, symbol_name)`, `(repository_version_id, file_path)`
- **`dependency_edges`**:
  - `id` (UUID, PK), `repository_version_id` (FK CASCADE, indexed), `source_node` (TEXT, indexed), `target_node` (TEXT, indexed)
  - `source_file` (TEXT, indexed), `target_file` (TEXT, nullable, indexed), `relationship_type` (`IMPORTS`, `CALLS`, `INHERITS`, `DEFINES`), `source_line` (INT, nullable), `metadata_json` (JSONB)
- **`indexing_metadata`**:
  - `id` (UUID, PK), `repository_version_id` (FK CASCADE, UNIQUE), `commit_sha` (VARCHAR(40)), `parser_version` (VARCHAR(64))
  - `embedding_provider`, `embedding_model`, `embedding_model_version`, `embedding_config` (JSONB), `retrieval_config` (JSONB)
  - `indexing_duration_ms`, `chunk_count`, `symbol_count`, `graph_node_count`, `graph_edge_count`, `embedding_count`, `indexed_at`

### 2.7 `conversations` & `messages`
- **`conversations`**:
  - `id` (UUID, PK), `user_id` (FK -> `users.id`), `repository_version_id` (FK -> `repository_versions.id`), `title` (VARCHAR(255)), `created_at`, `updated_at`
- **`messages`**:
  - `id` (UUID, PK), `conversation_id` (FK -> `conversations.id` ON DELETE CASCADE, indexed)
  - `role` (ENUM: `user`, `assistant`, `system`)
  - `content` (TEXT, NOT NULL)
  - `citations` (JSONB, default `[]` — list of `{file_path, start_line, end_line, symbol_name, score}`)
  - `retrieval_mode` (VARCHAR(64), default `dependency_hybrid`)
  - `created_at`, `updated_at` (TIMESTAMPTZ)

### 2.8 `analysis_sessions`
- `id` (UUID, PK)
- `repository_version_id` (UUID, FK -> `repository_versions.id` ON DELETE CASCADE, indexed)
- `triggered_by` (UUID, FK -> `users.id`)
- `analysis_type` (ENUM: `bug_scan`, `code_review`, `pr_review`, `security_scan`, `test_gen`, `repair`)
- `commit_sha` (VARCHAR(40), NOT NULL — denormalized for reproducibility)
- `model_provider` (VARCHAR(64), nullable)
- `model_name` (VARCHAR(128), nullable)
- `retrieval_config` (JSONB, default `{}` — `{mode, top_k, dep_hops, token_budget}`)
- `experiment_metadata` (JSONB, default `{}`)
- `target_scope` (JSONB — e.g. `{files: [...], pr_number: 42}`)
- `status` (ENUM: `queued`, `running`, `completed`, `failed`)
- `total_tokens` (INT, default 0)
- `estimated_cost_usd` (NUMERIC(10, 6), default 0.0)
- `total_latency_ms` (INT, default 0)
- `summary` (TEXT, nullable)
- `created_at`, `updated_at` (TIMESTAMPTZ)

### 2.9 `bug_findings`
- `id` (UUID, PK)
- `session_id` (UUID, FK -> `analysis_sessions.id` ON DELETE CASCADE, indexed)
- `repository_version_id` (UUID, FK -> `repository_versions.id` ON DELETE CASCADE)
- `title` (VARCHAR(255), NOT NULL)
- `severity` (ENUM: `critical`, `high`, `medium`, `low`)
- `confidence` (ENUM: `confirmed`, `suspected`)
- `category` (VARCHAR(64) — e.g. `logic_error`, `null_deref`, `security`, `concurrency`)
- `file_path` (TEXT, NOT NULL)
- `start_line` (INT, NOT NULL)
- `end_line` (INT, NOT NULL)
- `code_snippet` (TEXT, NOT NULL — verbatim evidence from source file)
- `root_cause` (TEXT, NOT NULL)
- `verification_evidence` (TEXT, nullable — static check or sandbox test trace)
- `suggested_fix` (TEXT, nullable)
- `status` (ENUM: `open`, `patched`, `dismissed`, default `open`)
- `created_at`, `updated_at` (TIMESTAMPTZ)

### 2.10 `code_reviews`
- `id` (UUID, PK)
- `session_id` (UUID, FK -> `analysis_sessions.id` ON DELETE CASCADE, indexed)
- `pr_number` (INT, nullable)
- `file_path` (TEXT, NOT NULL)
- `line_number` (INT, nullable)
- `severity` (ENUM: `major`, `minor`, `suggestion`, `praise`)
- `category` (VARCHAR(64) — `maintainability`, `performance`, `style`, `correctness`)
- `comment` (TEXT, NOT NULL)
- `suggestion_snippet` (TEXT, nullable)
- `created_at`, `updated_at` (TIMESTAMPTZ)

### 2.11 `generated_tests`
- `id` (UUID, PK)
- `session_id` (UUID, FK -> `analysis_sessions.id` ON DELETE CASCADE, indexed)
- `bug_finding_id` (UUID, FK -> `bug_findings.id` ON DELETE SET NULL, nullable)
- `target_file` (TEXT, NOT NULL)
- `test_file_path` (TEXT, NOT NULL)
- `framework` (VARCHAR(32), default `pytest`)
- `test_code` (TEXT, NOT NULL)
- `edge_cases_covered` (JSONB, default `[]`)
- `created_at`, `updated_at` (TIMESTAMPTZ)

### 2.12 `proposed_patches`
- `id` (UUID, PK)
- `bug_finding_id` (UUID, FK -> `bug_findings.id` ON DELETE CASCADE, indexed)
- `session_id` (UUID, FK -> `analysis_sessions.id` ON DELETE CASCADE)
- `unified_diff` (TEXT, NOT NULL)
- `explanation` (TEXT, NOT NULL)
- `affected_files` (JSONB, default `[]`)
- `impact_nodes` (JSONB, default `[]`)
- `approval_status` (ENUM: `pending_review`, `approved`, `rejected`, default `pending_review`)
- `approved_by` (UUID, FK -> `users.id`, nullable)
- `approved_at` (TIMESTAMPTZ, nullable)
- `verification_status` (ENUM: `unverified`, `passed`, `failed`, default `unverified`)
- `created_at`, `updated_at` (TIMESTAMPTZ)

### 2.13 `test_executions`
- `id` (UUID, PK)
- `repository_version_id` (UUID, FK -> `repository_versions.id` ON DELETE CASCADE, indexed)
- `generated_test_id` (UUID, FK -> `generated_tests.id` ON DELETE SET NULL, nullable)
- `proposed_patch_id` (UUID, FK -> `proposed_patches.id` ON DELETE SET NULL, nullable)
- `is_baseline` (BOOLEAN, default `false`)
- `status` (ENUM: `queued`, `running`, `passed`, `failed`, `timeout`, `error`)
- `exit_code` (INT, nullable)
- `stdout` (TEXT, default `""`)
- `stderr` (TEXT, default `""`)
- `duration_ms` (INT, nullable)
- `regression_detected` (BOOLEAN, default `false`)
- `created_at`, `updated_at` (TIMESTAMPTZ)

### 2.14 `agent_execution_logs`
- `id` (UUID, PK)
- `session_id` (UUID, FK -> `analysis_sessions.id` ON DELETE CASCADE, indexed)
- `agent_name` (VARCHAR(64), NOT NULL)
- `step_order` (INT, NOT NULL)
- `model_name` (VARCHAR(128), nullable)
- `input_summary` (JSONB, default `{}`)
- `output_summary` (JSONB, default `{}`)
- `prompt_tokens` (INT, default 0)
- `completion_tokens` (INT, default 0)
- `retrieval_latency_ms` (INT, default 0)
- `latency_ms` (INT, default 0)
- `estimated_cost_usd` (NUMERIC(10, 6), default 0.0)
- `status` (ENUM: `success`, `error`)
- `error_detail` (TEXT, nullable)
- `created_at`, `updated_at` (TIMESTAMPTZ)
