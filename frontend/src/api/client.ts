import type {
  AnalysisSessionResponse,
  AnalyticsOverviewResponse,
  BugAnalysisRunResponse,
  BugFindingResponse,
  ChatTurnResponse,
  CodeReviewResponse,
  CodeReviewRunResponse,
  CodeSearchResponse,
  ConversationResponse,
  DependencyGraphResponse,
  DependencyPathResponse,
  GeneratedTestResponse,
  GitHubAccountResponse,
  GitHubRepoItem,
  GraphMetricsResponse,
  HealthResponse,
  ImpactAnalysisResponse,
  IndexingJobResponse,
  IndexingSummaryResponse,
  MessageResponse,
  PatchVerifyResponse,
  ProposedPatchResponse,
  RepairRunResponse,
  RepositoryFileContentResponse,
  RepositoryFileListResponse,
  RepositoryResponse,
  RetrievalEvalResponse,
  RetrievalMode,
  SymbolListResponse,
  TestExecutionResponse,
  TestGenRunResponse,
  TokenResponse,
  UserResponse,
} from "@/types/api";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

const TOKEN_STORAGE_KEY = "stackmind_access_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      if (data?.detail) {
        message = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // Ignore JSON parse failure
    }
    throw new Error(message);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getHealth: () => request<HealthResponse>("/health"),
  register: (payload: { email: string; username: string; password: string }) =>
    request<UserResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  login: (payload: { email: string; password: string }) =>
    request<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getMe: () => request<UserResponse>("/auth/me"),

  // GitHub Integration
  getGitHubAccount: () => request<GitHubAccountResponse>("/github/account"),
  getGitHubConnectUrl: () => request<{ authorize_url: string }>("/github/connect-url"),
  disconnectGitHub: () =>
    request<{ disconnected: boolean }>("/github/account", { method: "DELETE" }),
  listGitHubRepos: (params?: { q?: string; visibility?: string }) => {
    const sp = new URLSearchParams();
    if (params?.q) sp.set("q", params.q);
    if (params?.visibility) sp.set("visibility", params.visibility);
    const qs = sp.toString();
    return request<GitHubRepoItem[]>(`/github/repos${qs ? `?${qs}` : ""}`);
  },

  // Repositories & Ingestion
  listRepositories: () => request<RepositoryResponse[]>("/repositories"),
  connectRepository: (payload: { repository: string; auto_ingest?: boolean }) =>
    request<RepositoryResponse>("/repositories", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getRepository: (repoId: string) => request<RepositoryResponse>(`/repositories/${repoId}`),
  deleteRepository: (repoId: string) =>
    request<{ deleted: boolean }>(`/repositories/${repoId}`, { method: "DELETE" }),
  triggerIngestion: (repoId: string, branch?: string) =>
    request<IndexingJobResponse>(`/repositories/${repoId}/ingest`, {
      method: "POST",
      body: JSON.stringify(branch ? { branch } : {}),
    }),
  getIngestionJob: (repoId: string, jobId: string) =>
    request<IndexingJobResponse>(`/repositories/${repoId}/jobs/${jobId}`),
  listRepositoryFiles: (repoId: string, params?: { search?: string; language?: string }) => {
    const sp = new URLSearchParams();
    if (params?.search) sp.set("search", params.search);
    if (params?.language) sp.set("language", params.language);
    const qs = sp.toString();
    return request<RepositoryFileListResponse>(
      `/repositories/${repoId}/files${qs ? `?${qs}` : ""}`,
    );
  },
  getRepositoryFileContent: (repoId: string, filePath: string) =>
    request<RepositoryFileContentResponse>(
      `/repositories/${repoId}/files/content?path=${encodeURIComponent(filePath)}`,
    ),

  // Code Intelligence & Hybrid Retrieval (Phase 3)
  startIndexing: (repoId: string) =>
    request<IndexingJobResponse>(`/repositories/${repoId}/index`, { method: "POST" }),
  getIndexingJob: (repoId: string, jobId: string) =>
    request<IndexingJobResponse>(`/repositories/${repoId}/indexing/jobs/${jobId}`),
  getIndexingSummary: (repoId: string) =>
    request<IndexingSummaryResponse>(`/repositories/${repoId}/indexing/summary`),
  listSymbols: (
    repoId: string,
    params?: { q?: string; symbol_type?: string; file_path?: string; limit?: number },
  ) => {
    const sp = new URLSearchParams();
    if (params?.q) sp.set("q", params.q);
    if (params?.symbol_type) sp.set("symbol_type", params.symbol_type);
    if (params?.file_path) sp.set("file_path", params.file_path);
    if (params?.limit) sp.set("limit", String(params.limit));
    const qs = sp.toString();
    return request<SymbolListResponse>(`/repositories/${repoId}/symbols${qs ? `?${qs}` : ""}`);
  },
  getDependencyGraph: (
    repoId: string,
    params?: { scope?: "file" | "symbol"; focus?: string; depth?: number },
  ) => {
    const sp = new URLSearchParams();
    if (params?.scope) sp.set("scope", params.scope);
    if (params?.focus) sp.set("focus", params.focus);
    if (params?.depth) sp.set("depth", String(params.depth));
    const qs = sp.toString();
    return request<DependencyGraphResponse>(
      `/repositories/${repoId}/graph${qs ? `?${qs}` : ""}`,
    );
  },
  analyzeImpact: (repoId: string, target: string, maxDepth = 2) =>
    request<ImpactAnalysisResponse>(`/repositories/${repoId}/impact`, {
      method: "POST",
      body: JSON.stringify({ target, max_depth: maxDepth }),
    }),
  searchCode: (
    repoId: string,
    payload: {
      query: string;
      mode: RetrievalMode;
      top_k?: number;
      language_filter?: string;
    },
  ) =>
    request<CodeSearchResponse>(`/repositories/${repoId}/search`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Phase 4: Graph Metrics, Dependency Path, & Conversational RAG Chat
  getGraphMetrics: (repoId: string, topN = 8) =>
    request<GraphMetricsResponse>(`/repositories/${repoId}/graph/metrics?top_n=${topN}`),
  getDependencyPath: (repoId: string, sourceFile: string, targetFile: string) =>
    request<DependencyPathResponse>(
      `/repositories/${repoId}/graph/path?source_file=${encodeURIComponent(
        sourceFile,
      )}&target_file=${encodeURIComponent(targetFile)}`,
    ),
  createConversation: (repoId: string, title = "New Conversation") =>
    request<ConversationResponse>(`/repositories/${repoId}/conversations`, {
      method: "POST",
      body: JSON.stringify({ title }),
    }),
  listConversations: (repoId: string) =>
    request<ConversationResponse[]>(`/repositories/${repoId}/conversations`),
  deleteConversation: (convId: string) =>
    request<{ deleted: boolean }>(`/conversations/${convId}`, { method: "DELETE" }),
  listMessages: (convId: string) =>
    request<MessageResponse[]>(`/conversations/${convId}/messages`),
  sendChatMessage: (
    convId: string,
    payload: { content: string; mode: RetrievalMode; top_k?: number },
  ) =>
    request<ChatTurnResponse>(`/conversations/${convId}/messages`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Phase 5: LangGraph AI Agents & Repair
  runBugScan: (repoId: string, targetFiles?: string[]) =>
    request<BugAnalysisRunResponse>(`/repositories/${repoId}/analysis/bugs`, {
      method: "POST",
      body: JSON.stringify({ target_files: targetFiles ?? null }),
    }),
  runSecurityScan: (repoId: string, targetFiles?: string[]) =>
    request<BugAnalysisRunResponse>(`/repositories/${repoId}/analysis/security`, {
      method: "POST",
      body: JSON.stringify({ target_files: targetFiles ?? null }),
    }),
  listBugs: (repoId: string) => request<BugFindingResponse[]>(`/repositories/${repoId}/bugs`),
  updateBugStatus: (bugId: string, status: "open" | "patched" | "dismissed") =>
    request<BugFindingResponse>(`/bugs/${bugId}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),
  runCodeReview: (repoId: string, payload?: { target_files?: string[]; pr_number?: number }) =>
    request<CodeReviewRunResponse>(`/repositories/${repoId}/analysis/review`, {
      method: "POST",
      body: JSON.stringify(payload ?? {}),
    }),
  listCodeReviews: (repoId: string) =>
    request<CodeReviewResponse[]>(`/repositories/${repoId}/reviews`),
  generateTests: (repoId: string, payload?: { target_files?: string[]; bug_finding_id?: string }) =>
    request<TestGenRunResponse>(`/repositories/${repoId}/tests/generate`, {
      method: "POST",
      body: JSON.stringify(payload ?? {}),
    }),
  listGeneratedTests: (repoId: string) =>
    request<GeneratedTestResponse[]>(`/repositories/${repoId}/tests`),
  proposeRepair: (bugId: string) =>
    request<RepairRunResponse>(`/bugs/${bugId}/repair`, { method: "POST" }),
  listPatches: (repoId: string) =>
    request<ProposedPatchResponse[]>(`/repositories/${repoId}/patches`),
  approvePatch: (patchId: string, decision: "approved" | "rejected") =>
    request<ProposedPatchResponse>(`/patches/${patchId}/approve`, {
      method: "POST",
      body: JSON.stringify({ decision }),
    }),
  listAnalysisSessions: (repoId: string) =>
    request<AnalysisSessionResponse[]>(`/repositories/${repoId}/analysis/sessions`),

  // Phase 6: Automated Docker Sandbox Verification
  executeTest: (testId: string) =>
    request<TestExecutionResponse>(`/tests/${testId}/execute`, { method: "POST" }),
  verifyPatch: (patchId: string) =>
    request<PatchVerifyResponse>(`/patches/${patchId}/verify`, { method: "POST" }),
  getExecution: (executionId: string) =>
    request<TestExecutionResponse>(`/executions/${executionId}`),
  listExecutions: (repoId: string) =>
    request<TestExecutionResponse[]>(`/repositories/${repoId}/executions`),

  // Phase 8: Analytics & Retrieval Evaluation
  getAnalyticsOverview: () => request<AnalyticsOverviewResponse>("/analytics/overview"),
  getRetrievalEval: () => request<RetrievalEvalResponse>("/analytics/retrieval-eval"),
};
