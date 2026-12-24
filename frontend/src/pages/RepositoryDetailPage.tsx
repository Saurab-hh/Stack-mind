import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  ArrowLeft,
  Braces,
  Bug,
  Code2,
  Cpu,
  FileCode2,
  FileSearch,
  FlaskConical,
  GitBranch,
  GitCommit,
  GitFork,
  MessageSquare,
  RefreshCw,
  Search,
  Sparkles,
  Wrench,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { apiClient } from "@/api/client";
import { DependencyGraphPanel } from "@/components/graph/DependencyGraphPanel";
import { AppHeader } from "@/components/layout/AppHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type {
  CodeSearchResponse,
  CodeSymbolItem,
  IndexingJobResponse,
  IndexingSummaryResponse,
  RepositoryFileContentResponse,
  RepositoryFileSummary,
  RepositoryResponse,
  RetrievalMode,
  UserResponse,
} from "@/types/api";

interface RepositoryDetailPageProps {
  user: UserResponse | null;
  onLogout: () => void;
}

const ACTIVE_INGEST_STATUSES = new Set(["PENDING", "CLONING", "SCANNING", "FILTERING", "EXTRACTING"]);
const ACTIVE_INDEX_STATUSES = new Set(["PENDING", "PARSING", "GRAPHING", "EMBEDDING", "BM25_INDEXING"]);
const RUNNING_VERSION_INDEX_STATUSES = new Set(["PARSING", "GRAPHING", "EMBEDDING", "BM25_INDEXING"]);

type WorkspaceTab = "files" | "search" | "symbols" | "graph";

export function RepositoryDetailPage({ user, onLogout }: RepositoryDetailPageProps) {
  const { repoId } = useParams<{ repoId: string }>();
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("files");

  const [repo, setRepo] = useState<RepositoryResponse | null>(null);
  const [files, setFiles] = useState<RepositoryFileSummary[]>([]);
  const [search, setSearch] = useState("");
  const [selectedLang, setSelectedLang] = useState<string>("");
  const [selectedFile, setSelectedFile] = useState<RepositoryFileContentResponse | null>(null);

  const [indexSummary, setIndexSummary] = useState<IndexingSummaryResponse | null>(null);
  const [activeIndexJob, setActiveIndexJob] = useState<IndexingJobResponse | null>(null);

  // Symbols tab state
  const [symbols, setSymbols] = useState<CodeSymbolItem[]>([]);
  const [symbolsTotal, setSymbolsTotal] = useState(0);
  const [symbolQuery, setSymbolQuery] = useState("");
  const [symbolType, setSymbolType] = useState("");

  // Search tab state
  const [codeQuery, setCodeQuery] = useState("");
  const [retrievalMode, setRetrievalMode] = useState<RetrievalMode>("dependency_hybrid");
  const [searchResults, setSearchResults] = useState<CodeSearchResponse | null>(null);
  const [searching, setSearching] = useState(false);

  const [error, setError] = useState<string | null>(null);

  const loadRepo = useCallback(async () => {
    if (!repoId || !user) return;
    try {
      const [repoData, fileData] = await Promise.all([
        apiClient.getRepository(repoId),
        apiClient.listRepositoryFiles(repoId, {
          search: search || undefined,
          language: selectedLang || undefined,
        }),
      ]);
      setRepo(repoData);
      setFiles(fileData.items);

      if (repoData.latest_version) {
        try {
          const summary = await apiClient.getIndexingSummary(repoId);
          setIndexSummary(summary);
        } catch {
          setIndexSummary(null);
        }
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load repository details");
    }
  }, [repoId, user, search, selectedLang]);

  const loadSymbols = useCallback(async () => {
    if (!repoId || !user || indexSummary?.index_status !== "COMPLETED") return;
    try {
      const data = await apiClient.listSymbols(repoId, {
        q: symbolQuery || undefined,
        symbol_type: symbolType || undefined,
        limit: 150,
      });
      setSymbols(data.items);
      setSymbolsTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load symbols");
    }
  }, [repoId, user, indexSummary?.index_status, symbolQuery, symbolType]);

  useEffect(() => {
    void loadRepo();
  }, [loadRepo]);

  useEffect(() => {
    if (activeTab === "symbols") {
      void loadSymbols();
    }
  }, [activeTab, loadSymbols]);

  // Poll active ingestion or indexing jobs
  useEffect(() => {
    if (!repo || !repoId) return;
    const ingestRunning = ACTIVE_INGEST_STATUSES.has(
      repo.latest_job?.status || repo.ingestion_status,
    );
    const indexRunning =
      activeIndexJob !== null && ACTIVE_INDEX_STATUSES.has(activeIndexJob.status);

    if (!ingestRunning && !indexRunning) return;
    const timer = window.setInterval(() => {
      void loadRepo();
      if (activeIndexJob) {
        apiClient
          .getIndexingJob(repoId, activeIndexJob.id)
          .then((job) => {
            setActiveIndexJob(job);
            if (!ACTIVE_INDEX_STATUSES.has(job.status)) {
              void loadRepo();
            }
          })
          .catch(() => {});
      }
    }, 1500);
    return () => window.clearInterval(timer);
  }, [repo, repoId, activeIndexJob, loadRepo]);

  async function handleSelectFile(filePath: string) {
    if (!repoId) return;
    try {
      const content = await apiClient.getRepositoryFileContent(repoId, filePath);
      setSelectedFile(content);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load file content");
    }
  }

  async function handleReingest() {
    if (!repoId) return;
    setError(null);
    try {
      await apiClient.triggerIngestion(repoId);
      await loadRepo();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to trigger ingestion");
    }
  }

  async function handleStartIndexing() {
    if (!repoId) return;
    setError(null);
    try {
      const job = await apiClient.startIndexing(repoId);
      setActiveIndexJob(job);
      await loadRepo();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start indexing");
    }
  }

  async function handleCodeSearch(e: FormEvent) {
    e.preventDefault();
    if (!repoId || !codeQuery.trim()) return;
    setSearching(true);
    setError(null);
    try {
      const res = await apiClient.searchCode(repoId, {
        query: codeQuery.trim(),
        mode: retrievalMode,
        top_k: 10,
        language_filter: selectedLang || undefined,
      });
      setSearchResults(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Code search failed");
    } finally {
      setSearching(false);
    }
  }

  if (!user) {
    return (
      <div className="min-h-screen pb-16 md:pb-0 text-foreground">
        <AppHeader user={null} onLogout={onLogout} />
        <main className="mx-auto max-w-3xl px-6 py-16 text-center">
          <Link to="/auth">
            <Button>Sign In to View Repository</Button>
          </Link>
        </main>
      </div>
    );
  }

  const languageEntries = Object.entries(repo?.language_stats || {});
  const isIndexed = indexSummary?.index_status === "COMPLETED";
  const isIndexing =
    (activeIndexJob !== null && ACTIVE_INDEX_STATUSES.has(activeIndexJob.status)) ||
    (indexSummary !== null && RUNNING_VERSION_INDEX_STATUSES.has(indexSummary.index_status));

  return (
    <div className="min-h-screen pb-16 md:pb-0 text-foreground">
      <AppHeader user={user} onLogout={onLogout} />

      <main className="mx-auto max-w-[1320px] space-y-5 px-6 py-5 sm:px-10">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <Link
              to="/repositories"
              className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> Back to Repositories
            </Link>
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-2xl font-semibold tracking-tight">
                {repo?.full_name || "Loading repository..."}
              </h1>
              {repo && (
                <>
                  <Badge variant={repo.ingestion_status === "COMPLETED" ? "success" : "warning"}>
                    Ingest: {repo.latest_job?.status || repo.ingestion_status}
                  </Badge>
                  {indexSummary && (
                    <Badge variant={isIndexed ? "success" : "secondary"}>
                      Index: {activeIndexJob?.status || indexSummary.index_status}
                    </Badge>
                  )}
                  <Badge variant="secondary">{repo.is_private ? "Private" : "Public"}</Badge>
                </>
              )}
            </div>
            {repo?.description && (
              <p className="text-sm text-muted-foreground">{repo.description}</p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" variant="outline" onClick={() => void loadRepo()} className="gap-1.5">
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </Button>
            <Button size="sm" variant="outline" onClick={() => void handleReingest()}>
              Re-ingest
            </Button>
            <Button
              size="sm"
              disabled={!repo?.latest_version || isIndexing}
              onClick={() => void handleStartIndexing()}
              className="gap-1.5"
            >
              <Cpu className="h-3.5 w-3.5" />
              {isIndexing ? "Indexing..." : isIndexed ? "Re-index Code" : "Index Repository"}
            </Button>
            {isIndexed && repo && (
              <>
                <Link to={`/repositories/${repo.id}/chat`}>
                  <Button size="sm" variant="secondary" className="gap-1.5">
                    <MessageSquare className="h-3.5 w-3.5" /> AI Chat
                  </Button>
                </Link>
                <Link to={`/repositories/${repo.id}/bugs`}>
                  <Button size="sm" variant="outline" className="gap-1.5">
                    <Bug className="h-3.5 w-3.5" /> Bugs &amp; Security
                  </Button>
                </Link>
                <Link to={`/repositories/${repo.id}/reviews`}>
                  <Button size="sm" variant="outline" className="gap-1.5">
                    <FileSearch className="h-3.5 w-3.5" /> Review
                  </Button>
                </Link>
                <Link to={`/repositories/${repo.id}/tests`}>
                  <Button size="sm" variant="outline" className="gap-1.5">
                    <FlaskConical className="h-3.5 w-3.5" /> Tests
                  </Button>
                </Link>
                <Link to={`/repositories/${repo.id}/repairs`}>
                  <Button size="sm" variant="outline" className="gap-1.5">
                    <Wrench className="h-3.5 w-3.5" /> Repair
                  </Button>
                </Link>
              </>
            )}
          </div>
        </div>

        {error && (
          <div className="rounded-md border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
            {error}
          </div>
        )}

        {/* Active Indexing Job Progress */}
        {activeIndexJob && (
          <Card>
            <CardContent className="space-y-2 pt-5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium">
                  Indexing Pipeline: {activeIndexJob.stage_detail || activeIndexJob.status}
                </span>
                <span>{activeIndexJob.progress_pct}%</span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary">
                <div
                  className={`h-full transition-all ${
                    activeIndexJob.status === "FAILED"
                      ? "bg-rose-500"
                      : activeIndexJob.status === "COMPLETED"
                        ? "bg-emerald-500"
                        : "bg-primary"
                  }`}
                  style={{ width: `${activeIndexJob.progress_pct}%` }}
                />
              </div>
              {activeIndexJob.error_message && (
                <div className="text-xs text-rose-400">{activeIndexJob.error_message}</div>
              )}
            </CardContent>
          </Card>
        )}

        {repo && (
          <>
            {/* Metadata & Code Intelligence Statistics */}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card>
                <CardHeader className="pb-2">
                  <CardDescription className="flex items-center gap-1.5 text-xs">
                    <GitCommit className="h-3.5 w-3.5 text-primary" /> Commit SHA
                  </CardDescription>
                  <CardTitle className="font-mono text-sm">
                    {repo.latest_version ? repo.latest_version.commit_sha.slice(0, 12) : "Pending"}
                  </CardTitle>
                </CardHeader>
                <CardContent className="text-xs text-muted-foreground">
                  <span className="inline-flex items-center gap-1">
                    <GitBranch className="h-3 w-3" /> Branch:{" "}
                    {repo.latest_version?.branch || repo.default_branch}
                  </span>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <CardDescription className="text-xs">AST Chunks &amp; Symbols</CardDescription>
                  <CardTitle className="text-xl">
                    {indexSummary?.chunk_count ?? 0}{" "}
                    <span className="text-xs font-normal text-muted-foreground">chunks</span>
                  </CardTitle>
                </CardHeader>
                <CardContent className="text-xs text-muted-foreground">
                  {indexSummary?.symbol_count ?? 0} symbols across{" "}
                  {repo.latest_version?.supported_files ?? 0} files
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <CardDescription className="text-xs">Dependency Graph</CardDescription>
                  <CardTitle className="text-xl">
                    {indexSummary?.graph_node_count ?? 0}{" "}
                    <span className="text-xs font-normal text-muted-foreground">nodes</span>
                  </CardTitle>
                </CardHeader>
                <CardContent className="text-xs text-muted-foreground">
                  {indexSummary?.graph_edge_count ?? 0} edges (IMPORTS / CALLS / INHERITS / DEFINES)
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <CardDescription className="text-xs">Vectors &amp; Embeddings</CardDescription>
                  <CardTitle className="text-xl">
                    {indexSummary?.embedding_count ?? 0}{" "}
                    <span className="text-xs font-normal text-muted-foreground">vectors</span>
                  </CardTitle>
                </CardHeader>
                <CardContent className="truncate text-xs text-muted-foreground">
                  {indexSummary?.embedding_model
                    ? `${indexSummary.embedding_model} (${indexSummary.indexing_duration_ms}ms)`
                    : "Not indexed yet"}
                </CardContent>
              </Card>
            </div>

            {/* Workspace Mode Tabs */}
            <div className="flex flex-wrap items-center gap-2 border-b border-border pb-3">
              <Button
                size="sm"
                variant={activeTab === "files" ? "default" : "outline"}
                onClick={() => setActiveTab("files")}
                className="gap-1.5"
              >
                <FileCode2 className="h-3.5 w-3.5" /> Files ({files.length})
              </Button>
              <Button
                size="sm"
                variant={activeTab === "search" ? "default" : "outline"}
                onClick={() => setActiveTab("search")}
                className="gap-1.5"
              >
                <Sparkles className="h-3.5 w-3.5" /> Hybrid Code Search
              </Button>
              <Button
                size="sm"
                variant={activeTab === "symbols" ? "default" : "outline"}
                onClick={() => setActiveTab("symbols")}
                className="gap-1.5"
              >
                <Braces className="h-3.5 w-3.5" /> Symbols ({indexSummary?.symbol_count ?? 0})
              </Button>
              <Button
                size="sm"
                variant={activeTab === "graph" ? "default" : "outline"}
                onClick={() => setActiveTab("graph")}
                className="gap-1.5"
              >
                <GitFork className="h-3.5 w-3.5" /> Dependency Graph
              </Button>
            </div>

            {/* TAB 1: Files & Code Viewer */}
            {activeTab === "files" && (
              <div className="space-y-4">
                {languageEntries.length > 0 && (
                  <Card>
                    <CardHeader className="pb-3">
                      <CardTitle className="text-sm">Language Distribution</CardTitle>
                    </CardHeader>
                    <CardContent className="flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        variant={selectedLang === "" ? "default" : "outline"}
                        onClick={() => setSelectedLang("")}
                      >
                        All
                      </Button>
                      {languageEntries.map(([lang, stat]) => (
                        <Button
                          key={lang}
                          size="sm"
                          variant={selectedLang === lang ? "default" : "outline"}
                          onClick={() => setSelectedLang(lang)}
                        >
                          {lang} ({stat.files} · {stat.pct}%)
                        </Button>
                      ))}
                    </CardContent>
                  </Card>
                )}

                <div className="grid gap-4 lg:grid-cols-12">
                  <Card className="lg:col-span-5">
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2 text-sm">
                        <FileCode2 className="h-4 w-4 text-primary" /> Extracted Source Files (
                        {files.length})
                      </CardTitle>
                      <div className="relative pt-1">
                        <Search className="absolute left-2.5 top-3.5 h-3.5 w-3.5 text-muted-foreground" />
                        <Input
                          className="pl-8"
                          placeholder="Filter by path..."
                          value={search}
                          onChange={(e) => setSearch(e.target.value)}
                        />
                      </div>
                    </CardHeader>
                    <CardContent className="max-h-[480px] divide-y divide-border overflow-y-auto">
                      {files.length === 0 ? (
                        <div className="py-4 text-xs text-muted-foreground">
                          No extracted files match the current filter.
                        </div>
                      ) : (
                        files.map((f) => (
                          <button
                            key={f.id}
                            type="button"
                            onClick={() => void handleSelectFile(f.file_path)}
                            className={`flex w-full items-center justify-between py-2 text-left text-xs transition-colors hover:text-primary ${
                              selectedFile?.file_path === f.file_path
                                ? "font-medium text-primary"
                                : ""
                            }`}
                          >
                            <span className="truncate pr-2 font-mono">{f.file_path}</span>
                            <span className="shrink-0 text-muted-foreground">
                              {f.language} · {f.line_count}L
                            </span>
                          </button>
                        ))
                      )}
                    </CardContent>
                  </Card>

                  <Card className="lg:col-span-7">
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2 text-sm">
                        <Code2 className="h-4 w-4 text-primary" />
                        {selectedFile ? selectedFile.file_path : "Source File Viewer"}
                      </CardTitle>
                      {selectedFile && (
                        <CardDescription>
                          {selectedFile.language} · {selectedFile.line_count} lines ·{" "}
                          {selectedFile.size_bytes} bytes
                        </CardDescription>
                      )}
                    </CardHeader>
                    <CardContent>
                      {selectedFile ? (
                        <pre className="max-h-[480px] overflow-auto rounded-md border border-border bg-background p-4 font-mono text-xs leading-relaxed text-foreground">
                          <code>{selectedFile.content}</code>
                        </pre>
                      ) : (
                        <div className="py-12 text-center text-xs text-muted-foreground">
                          Select an extracted file from the left to inspect its filtered source
                          content.
                        </div>
                      )}
                    </CardContent>
                  </Card>
                </div>
              </div>
            )}

            {/* TAB 2: Hybrid Code Search */}
            {activeTab === "search" && (
              <div className="space-y-4">
                <Card>
                  <CardHeader>
                    <CardTitle className="text-sm">Repository Code Search</CardTitle>
                    <CardDescription>
                      Compare Vector RAG, BM25 Lexical Search, Hybrid RRF, and Dependency-Aware
                      Hybrid Retrieval.
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    {!isIndexed ? (
                      <div className="text-sm text-muted-foreground">
                        Run <strong>Index Repository</strong> above before searching code chunks.
                      </div>
                    ) : (
                      <form onSubmit={handleCodeSearch} className="space-y-3">
                        <div className="flex flex-wrap gap-2">
                          <Input
                            className="min-w-[260px] flex-1"
                            placeholder="Search functions, classes, logic, or error handling (e.g. escape HTML)"
                            value={codeQuery}
                            onChange={(e) => setCodeQuery(e.target.value)}
                            required
                          />
                          <select
                            className="h-9 rounded-md border border-input bg-background px-3 text-sm text-foreground"
                            value={retrievalMode}
                            onChange={(e) => setRetrievalMode(e.target.value as RetrievalMode)}
                          >
                            <option value="dependency_hybrid">Dependency-Aware Hybrid</option>
                            <option value="bm25_vector">BM25 + Vector (RRF)</option>
                            <option value="vector">Vector Only (ChromaDB)</option>
                            <option value="bm25">BM25 Lexical Only</option>
                          </select>
                          <Button type="submit" disabled={searching}>
                            {searching ? "Searching..." : "Search"}
                          </Button>
                        </div>
                      </form>
                    )}
                  </CardContent>
                </Card>

                {searchResults && (
                  <div className="space-y-3">
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>
                        Returned {searchResults.total} chunks via{" "}
                        <strong className="text-foreground">{searchResults.mode}</strong>
                      </span>
                      <span>Latency: {searchResults.latency_ms} ms</span>
                    </div>

                    {searchResults.results.length === 0 ? (
                      <Card>
                        <CardContent className="py-6 text-sm text-muted-foreground">
                          No matching code chunks found for that query.
                        </CardContent>
                      </Card>
                    ) : (
                      searchResults.results.map((item) => (
                        <Card key={item.chunk_id}>
                          <CardHeader className="pb-2">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-mono text-xs font-semibold text-primary">
                                  {item.file_path}:{item.start_line}-{item.end_line}
                                </span>
                                {item.symbol_name && <Badge>{item.symbol_name}</Badge>}
                                <Badge variant="secondary">{item.chunk_type}</Badge>
                                <Badge variant="secondary">{item.language}</Badge>
                              </div>
                              <span className="text-xs text-muted-foreground">
                                Score: {item.score.toFixed(4)}
                              </span>
                            </div>
                            <CardDescription className="text-xs">
                              {item.retrieval_reason}
                            </CardDescription>
                          </CardHeader>
                          <CardContent>
                            <pre className="max-h-64 overflow-auto rounded-md border border-border bg-background p-3 font-mono text-xs">
                              <code>{item.content}</code>
                            </pre>
                          </CardContent>
                        </Card>
                      ))
                    )}
                  </div>
                )}
              </div>
            )}

            {/* TAB 3: Symbols Browser */}
            {activeTab === "symbols" && (
              <Card>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <CardTitle className="text-sm">
                        Extracted AST Symbols ({symbolsTotal})
                      </CardTitle>
                      <CardDescription>
                        Functions, classes, methods, interfaces, imports, and call references.
                      </CardDescription>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Input
                        className="h-8 w-52"
                        placeholder="Search symbol name..."
                        value={symbolQuery}
                        onChange={(e) => setSymbolQuery(e.target.value)}
                      />
                      <select
                        className="h-8 rounded-md border border-input bg-background px-2 text-xs text-foreground"
                        value={symbolType}
                        onChange={(e) => setSymbolType(e.target.value)}
                      >
                        <option value="">All types</option>
                        <option value="function">function</option>
                        <option value="class">class</option>
                        <option value="method">method</option>
                        <option value="interface">interface</option>
                        <option value="import">import</option>
                        <option value="reference">reference</option>
                      </select>
                      <Button size="sm" variant="secondary" onClick={() => void loadSymbols()}>
                        Filter
                      </Button>
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="max-h-[520px] divide-y divide-border overflow-y-auto">
                  {!isIndexed ? (
                    <div className="py-6 text-sm text-muted-foreground">
                      Run <strong>Index Repository</strong> above to inspect AST symbols.
                    </div>
                  ) : symbols.length === 0 ? (
                    <div className="py-6 text-sm text-muted-foreground">
                      No symbols match the current filter.
                    </div>
                  ) : (
                    symbols.map((sym) => (
                      <div key={sym.id} className="space-y-1 py-2.5 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <Badge variant="secondary">{sym.symbol_type}</Badge>
                            <span className="font-mono font-semibold">{sym.qualified_name}</span>
                          </div>
                          <span className="font-mono text-muted-foreground">
                            {sym.file_path}:{sym.start_line}-{sym.end_line}
                          </span>
                        </div>
                        {sym.signature && (
                          <div className="truncate font-mono text-muted-foreground">
                            {sym.signature}
                          </div>
                        )}
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            )}

            {/* TAB 4: React Flow Dependency Graph */}
            {activeTab === "graph" && <DependencyGraphPanel repoId={repo.id} indexed={isIndexed} />}
          </>
        )}
      </main>
    </div>
  );
}
