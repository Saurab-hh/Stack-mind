export interface HealthResponse {
  status: string;
  app_name: string;
  environment: string;
  database: string;
  python_version: string;
  timestamp: string;
}

export interface UserResponse {
  id: string;
  email: string;
  username: string;
  is_active: boolean;
  created_at: string;
  github_connected: boolean;
  github_username: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface GitHubAccountResponse {
  connected: boolean;
  github_user_id: number | null;
  github_username: string | null;
  token_scope: string | null;
  connected_at: string | null;
}

export interface GitHubRepoItem {
  github_repo_id: number;
  full_name: string;
  clone_url: string;
  html_url: string;
  description: string | null;
  default_branch: string;
  is_private: boolean;
  primary_language: string | null;
  size_kb: number;
}

export interface IndexingJobResponse {
  id: string;
  repository_version_id: string;
  status: string;
  progress_pct: number;
  stage_detail: string | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface RepositoryVersionResponse {
  id: string;
  commit_sha: string;
  branch: string;
  index_status: string;
  total_files: number;
  supported_files: number;
  created_at: string;
}

export interface LanguageStat {
  files: number;
  bytes: number;
  pct: number;
}

export interface RepositoryResponse {
  id: string;
  github_repo_id: number | null;
  full_name: string;
  html_url: string | null;
  clone_url: string;
  description: string | null;
  default_branch: string;
  is_private: boolean;
  size_kb: number | null;
  primary_language: string | null;
  language_stats: Record<string, LanguageStat>;
  ingestion_status: string;
  last_ingested_at: string | null;
  created_at: string;
  latest_version: RepositoryVersionResponse | null;
  latest_job: IndexingJobResponse | null;
}

export interface RepositoryFileSummary {
  id: string;
  file_path: string;
  language: string;
  size_bytes: number;
  line_count: number;
}

export interface RepositoryFileListResponse {
  repository_id: string;
  commit_sha: string | null;
  total: number;
  items: RepositoryFileSummary[];
}

export interface RepositoryFileContentResponse {
  file_path: string;
  language: string;
  size_bytes: number;
  line_count: number;
  content: string;
}

export interface IndexingSummaryResponse {
  repository_id: string;
  repository_version_id: string;
  commit_sha: string;
  index_status: string;
  parser_version: string | null;
  embedding_provider: string | null;
  embedding_model: string | null;
  embedding_model_version: string | null;
  embedding_config: Record<string, unknown>;
  retrieval_config: Record<string, unknown>;
  indexing_duration_ms: number;
  chunk_count: number;
  symbol_count: number;
  graph_node_count: number;
  graph_edge_count: number;
  embedding_count: number;
  indexed_at: string | null;
}

export interface CodeSymbolItem {
  id: string;
  file_path: string;
  language: string;
  symbol_name: string;
  qualified_name: string;
  symbol_type: string;
  parent_symbol: string | null;
  start_line: number;
  end_line: number;
  signature: string | null;
  docstring: string | null;
}

export interface SymbolListResponse {
  repository_id: string;
  commit_sha: string;
  total: number;
  items: CodeSymbolItem[];
}

export interface DependencyGraphResponse {
  repository_id: string;
  commit_sha: string;
  total_nodes: number;
  total_edges: number;
  nodes: Array<{
    id: string;
    position: { x: number; y: number };
    data: {
      label: string;
      nodeType: string;
      filePath?: string | null;
      qualifiedName?: string | null;
      startLine?: number | null;
    };
  }>;
  edges: Array<{
    id: string;
    source: string;
    target: string;
    label: string;
    data: {
      relationshipType: string;
      sourceLine?: number | null;
    };
  }>;
}

export interface ImpactAnalysisResponse {
  target: string;
  found: boolean;
  affected_files: Array<{ file_path: string; distance: number }>;
  affected_symbols: Array<{
    node_id: string;
    symbol_name: string;
    qualified_name: string;
    file_path: string;
    distance: number;
    relationship: string;
  }>;
}

export type RetrievalMode = "dependency_hybrid" | "bm25_vector" | "vector" | "bm25";

export interface RetrievedChunkItem {
  chunk_id: string;
  file_path: string;
  language: string;
  chunk_type: string;
  symbol_name: string | null;
  qualified_name: string | null;
  start_line: number;
  end_line: number;
  content: string;
  score: number;
  retrieval_method: string;
  retrieval_reason: string;
}

export interface CodeSearchResponse {
  repository_id: string;
  commit_sha: string;
  mode: string;
  latency_ms: number;
  retrieval_config: Record<string, unknown>;
  total: number;
  results: RetrievedChunkItem[];
}

export interface GraphMetricsResponse {
  repository_id: string;
  commit_sha: string;
  total_nodes: number;
  total_edges: number;
  file_count: number;
  edge_type_counts: Record<string, number>;
  circular_dependencies: string[][];
  top_hub_files: Array<{
    file_path: string;
    in_degree: number;
    out_degree: number;
    pagerank: number;
  }>;
}

export interface DependencyPathResponse {
  source_file: string;
  target_file: string;
  connected: boolean;
  steps: Array<{
    from_file: string;
    to_file: string;
    relationship: string;
  }>;
}

export interface ConversationResponse {
  id: string;
  repository_version_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface CitationItem {
  chunk_id: string;
  file_path: string;
  start_line: number;
  end_line: number;
  symbol_name: string | null;
  qualified_name: string | null;
  score: number;
  retrieval_method: string;
  retrieval_reason: string;
  snippet_preview: string;
}

export interface MessageResponse {
  id: string;
  conversation_id: string;
  role: string;
  content: string;
  citations: CitationItem[];
  retrieval_mode: string;
  model_provider: string | null;
  model_name: string | null;
  prompt_tokens: number;
  completion_tokens: number;
  retrieval_latency_ms: number;
  llm_latency_ms: number;
  estimated_cost_usd: number;
  created_at: string;
}

export interface ChatTurnResponse {
  conversation: ConversationResponse;
  user_message: MessageResponse;
  assistant_message: MessageResponse;
}

export interface AgentExecutionLogItem {
  id: string;
  agent_name: string;
  step_order: number;
  model_name: string | null;
  input_summary: Record<string, unknown>;
  output_summary: Record<string, unknown>;
  prompt_tokens: number;
  completion_tokens: number;
  retrieval_latency_ms: number;
  latency_ms: number;
  estimated_cost_usd: number;
  status: string;
  error_detail: string | null;
  created_at: string;
}

export interface AnalysisSessionResponse {
  id: string;
  repository_version_id: string;
  analysis_type: string;
  commit_sha: string;
  model_provider: string | null;
  model_name: string | null;
  retrieval_config: Record<string, unknown>;
  experiment_metadata: Record<string, unknown>;
  target_scope: Record<string, unknown>;
  status: string;
  total_tokens: number;
  estimated_cost_usd: number;
  total_latency_ms: number;
  summary: string | null;
  created_at: string;
  agent_logs: AgentExecutionLogItem[];
}

export interface BugFindingResponse {
  id: string;
  session_id: string;
  repository_version_id: string;
  title: string;
  severity: "critical" | "high" | "medium" | "low";
  confidence: "confirmed" | "suspected";
  category: string;
  file_path: string;
  start_line: number;
  end_line: number;
  code_snippet: string;
  root_cause: string;
  verification_evidence: string | null;
  suggested_fix: string | null;
  status: "open" | "patched" | "dismissed";
  created_at: string;
}

export interface CodeReviewResponse {
  id: string;
  session_id: string;
  pr_number: number | null;
  file_path: string;
  line_number: number | null;
  severity: string;
  category: string;
  comment: string;
  suggestion_snippet: string | null;
  created_at: string;
}

export interface GeneratedTestResponse {
  id: string;
  session_id: string;
  bug_finding_id: string | null;
  target_file: string;
  test_file_path: string;
  framework: string;
  test_code: string;
  edge_cases_covered: string[];
  created_at: string;
}

export interface ProposedPatchResponse {
  id: string;
  bug_finding_id: string;
  session_id: string;
  unified_diff: string;
  explanation: string;
  affected_files: string[];
  impact_nodes: Array<{ file_path?: string; distance?: number }>;
  approval_status: "pending_review" | "approved" | "rejected";
  approved_by: string | null;
  approved_at: string | null;
  verification_status: string;
  created_at: string;
}

export interface BugAnalysisRunResponse {
  session: AnalysisSessionResponse;
  findings: BugFindingResponse[];
}

export interface CodeReviewRunResponse {
  session: AnalysisSessionResponse;
  comments: CodeReviewResponse[];
}

export interface TestGenRunResponse {
  session: AnalysisSessionResponse;
  test: GeneratedTestResponse;
}

export interface RepairRunResponse {
  session: AnalysisSessionResponse;
  patch: ProposedPatchResponse;
}

export interface TestExecutionResponse {
  id: string;
  repository_version_id: string;
  generated_test_id: string | null;
  proposed_patch_id: string | null;
  is_baseline: boolean;
  status: "queued" | "running" | "passed" | "failed" | "timeout" | "error";
  exit_code: number | null;
  stdout: string;
  stderr: string;
  duration_ms: number | null;
  regression_detected: boolean;
  created_at: string;
}

export interface PatchVerifyResponse {
  patch: ProposedPatchResponse;
  patched_execution: TestExecutionResponse;
  baseline_execution: TestExecutionResponse | null;
  verification_summary: string;
}

export interface SeverityCountItem {
  severity: string;
  count: number;
}

export interface AnalyticsOverviewResponse {
  repositories_count: number;
  indexed_repositories_count: number;
  total_chunks: number;
  total_symbols: number;
  total_bugs: number;
  bugs_by_severity: SeverityCountItem[];
  total_reviews: number;
  total_tests: number;
  total_executions: number;
  test_pass_rate: number;
  total_patches: number;
  approved_patches: number;
  verified_patches: number;
  total_sessions: number;
  total_tokens: number;
  total_cost_usd: number;
  avg_latency_ms: number;
}

export interface RetrievalSystemMetrics {
  mode: string;
  precision_at_5: number;
  recall_at_5: number;
  precision_at_10: number;
  recall_at_10: number;
  mrr: number;
  avg_latency_ms: number;
}

export interface RetrievalEvalResponse {
  available: boolean;
  experiment_name: string | null;
  repository: string | null;
  commit_sha: string | null;
  embedding_model: string | null;
  num_queries: number;
  generated_at: string | null;
  systems: RetrievalSystemMetrics[];
}
