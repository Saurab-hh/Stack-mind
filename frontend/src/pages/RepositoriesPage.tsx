import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  AlertCircle,
  ExternalLink,
  FolderGit2,
  GitBranch,
  Github,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  Unlink,
} from "lucide-react";
import { Link } from "react-router-dom";
import { apiClient } from "@/api/client";
import { AppHeader } from "@/components/layout/AppHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type {
  GitHubAccountResponse,
  GitHubRepoItem,
  RepositoryResponse,
  UserResponse,
} from "@/types/api";

interface RepositoriesPageProps {
  user: UserResponse | null;
  onLogout: () => void;
}

const ACTIVE_STATUSES = new Set(["PENDING", "CLONING", "SCANNING", "FILTERING", "EXTRACTING"]);

function statusVariant(status: string): "success" | "warning" | "danger" | "secondary" {
  if (status === "COMPLETED") return "success";
  if (status === "FAILED") return "danger";
  if (ACTIVE_STATUSES.has(status)) return "warning";
  return "secondary";
}

export function RepositoriesPage({ user, onLogout }: RepositoriesPageProps) {
  const [ghAccount, setGhAccount] = useState<GitHubAccountResponse | null>(null);
  const [ghRepos, setGhRepos] = useState<GitHubRepoItem[]>([]);
  const [ghSearch, setGhSearch] = useState("");
  const [ghError, setGhError] = useState<string | null>(null);
  const [loadingGhRepos, setLoadingGhRepos] = useState(false);

  const [repositories, setRepositories] = useState<RepositoryResponse[]>([]);
  const [repoInput, setRepoInput] = useState("");
  const [connecting, setConnecting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [loadingRepos, setLoadingRepos] = useState(true);

  const loadData = useCallback(async () => {
    if (!user) {
      setLoadingRepos(false);
      return;
    }
    try {
      const [acct, repos] = await Promise.all([
        apiClient.getGitHubAccount(),
        apiClient.listRepositories(),
      ]);
      setGhAccount(acct);
      setRepositories(repos);
      setActionError(null);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to load repositories");
    } finally {
      setLoadingRepos(false);
    }
  }, [user]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Poll active ingestion jobs every 2 seconds
  useEffect(() => {
    if (!user) return;
    const hasActive = repositories.some(
      (r) => ACTIVE_STATUSES.has(r.ingestion_status) || (r.latest_job && ACTIVE_STATUSES.has(r.latest_job.status)),
    );
    if (!hasActive) return;
    const timer = window.setInterval(() => {
      void loadData();
    }, 2000);
    return () => window.clearInterval(timer);
  }, [repositories, user, loadData]);

  async function handleConnectGitHub() {
    setGhError(null);
    try {
      const { authorize_url } = await apiClient.getGitHubConnectUrl();
      window.location.href = authorize_url;
    } catch (err) {
      setGhError(err instanceof Error ? err.message : "GitHub OAuth is not configured");
    }
  }

  async function handleDisconnectGitHub() {
    setGhError(null);
    try {
      await apiClient.disconnectGitHub();
      setGhAccount({ connected: false, github_user_id: null, github_username: null, token_scope: null, connected_at: null });
      setGhRepos([]);
    } catch (err) {
      setGhError(err instanceof Error ? err.message : "Failed to disconnect GitHub");
    }
  }

  async function handleLoadGitHubRepos(searchQuery?: string) {
    setLoadingGhRepos(true);
    setGhError(null);
    try {
      const items = await apiClient.listGitHubRepos({ q: searchQuery ?? ghSearch });
      setGhRepos(items);
    } catch (err) {
      setGhError(err instanceof Error ? err.message : "Failed to fetch GitHub repositories");
    } finally {
      setLoadingGhRepos(false);
    }
  }

  async function handleConnectRepository(target: string) {
    setConnecting(true);
    setActionError(null);
    try {
      await apiClient.connectRepository({ repository: target, auto_ingest: true });
      setRepoInput("");
      await loadData();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to connect repository");
    } finally {
      setConnecting(false);
    }
  }

  async function handleSubmitUrl(e: FormEvent) {
    e.preventDefault();
    if (!repoInput.trim()) return;
    await handleConnectRepository(repoInput.trim());
  }

  async function handleIngest(repoId: string) {
    setActionError(null);
    try {
      await apiClient.triggerIngestion(repoId);
      await loadData();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to start ingestion");
    }
  }

  async function handleDelete(repoId: string) {
    setActionError(null);
    try {
      await apiClient.deleteRepository(repoId);
      await loadData();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to disconnect repository");
    }
  }

  if (!user) {
    return (
      <div className="min-h-screen pb-16 md:pb-0 text-foreground">
        <AppHeader user={null} onLogout={onLogout} />
        <main className="mx-auto max-w-3xl px-6 py-16 text-center">
          <Card>
            <CardHeader>
              <CardTitle>Authentication Required</CardTitle>
              <CardDescription>
                Sign in to connect GitHub repositories and run the ingestion engine.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Link to="/auth">
                <Button>Sign In to Continue</Button>
              </Link>
            </CardContent>
          </Card>
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen pb-16 md:pb-0 text-foreground">
      <AppHeader user={user} onLogout={onLogout} />

      <main className="mx-auto max-w-[1320px] space-y-5 px-6 py-5 sm:px-10">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Repositories &amp; Ingestion</h1>
            <p className="text-sm text-muted-foreground">
              Connect GitHub repositories, filter source files, detect languages, and track commit snapshots.
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={() => void loadData()} className="gap-2">
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </Button>
        </div>

        {/* GitHub OAuth Connection + Direct Public Repo Form */}
        <div className="grid gap-4 md:grid-cols-2">
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <Github className="h-4 w-4 text-primary" /> GitHub Account
                </CardTitle>
                <Badge variant={ghAccount?.connected ? "success" : "secondary"}>
                  {ghAccount?.connected ? "CONNECTED" : "NOT LINKED"}
                </Badge>
              </div>
              <CardDescription>
                Link GitHub OAuth for private repositories and repository browsing.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {ghAccount?.connected ? (
                <div className="space-y-3">
                  <div className="rounded-md border border-border bg-background px-3 py-2 text-xs">
                    <div>
                      Username: <strong>@{ghAccount.github_username}</strong>
                    </div>
                    <div className="text-muted-foreground">
                      Scopes: {ghAccount.token_scope || "read:user user:email public_repo"}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => void handleLoadGitHubRepos()}
                      disabled={loadingGhRepos}
                    >
                      {loadingGhRepos ? "Loading..." : "Browse GitHub Repos"}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => void handleDisconnectGitHub()}
                      className="gap-1.5"
                    >
                      <Unlink className="h-3.5 w-3.5" /> Disconnect
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="space-y-2">
                  <Button size="sm" onClick={() => void handleConnectGitHub()} className="gap-2">
                    <Github className="h-4 w-4" /> Connect GitHub
                  </Button>
                  <p className="text-xs text-muted-foreground">
                    Public repositories can also be connected directly below without OAuth.
                  </p>
                </div>
              )}

              {ghError && (
                <div className="flex items-start gap-2 rounded-md border border-amber-500/40 bg-amber-500/10 p-2.5 text-xs text-amber-300">
                  <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{ghError}</span>
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-sm">
                <Plus className="h-4 w-4 text-primary" /> Connect Repository by URL
              </CardTitle>
              <CardDescription>
                Enter a GitHub URL (https://github.com/owner/repo) or owner/repo slug.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSubmitUrl} className="flex gap-2">
                <Input
                  placeholder="https://github.com/pallets/click"
                  value={repoInput}
                  onChange={(e) => setRepoInput(e.target.value)}
                  required
                />
                <Button type="submit" disabled={connecting}>
                  {connecting ? "Connecting..." : "Connect & Ingest"}
                </Button>
              </form>
              {actionError && (
                <div className="mt-3 flex items-start gap-2 rounded-md border border-rose-500/40 bg-rose-500/10 p-2.5 text-xs text-rose-300">
                  <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{actionError}</span>
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* GitHub Repository Picker (when OAuth linked and fetched) */}
        {ghAccount?.connected && ghRepos.length > 0 && (
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <CardTitle className="text-sm">Your GitHub Repositories</CardTitle>
                  <CardDescription>Select a repository to connect and ingest.</CardDescription>
                </div>
                <div className="flex items-center gap-2">
                  <Input
                    className="h-8 w-56"
                    placeholder="Filter repositories..."
                    value={ghSearch}
                    onChange={(e) => setGhSearch(e.target.value)}
                  />
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => void handleLoadGitHubRepos(ghSearch)}
                    className="gap-1"
                  >
                    <Search className="h-3.5 w-3.5" /> Search
                  </Button>
                </div>
              </div>
            </CardHeader>
            <CardContent className="divide-y divide-border">
              {ghRepos.map((item) => (
                <div key={item.github_repo_id} className="flex items-center justify-between py-2.5">
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-2 text-sm font-medium">
                      <span>{item.full_name}</span>
                      <Badge variant="secondary">{item.is_private ? "Private" : "Public"}</Badge>
                      {item.primary_language && <Badge>{item.primary_language}</Badge>}
                    </div>
                    {item.description && (
                      <p className="text-xs text-muted-foreground">{item.description}</p>
                    )}
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={connecting}
                    onClick={() => void handleConnectRepository(item.full_name)}
                  >
                    Connect
                  </Button>
                </div>
              ))}
            </CardContent>
          </Card>
        )}

        {/* Connected Repositories & Ingestion Dashboard */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <FolderGit2 className="h-4 w-4 text-primary" /> Connected Repositories ({repositories.length})
            </CardTitle>
            <CardDescription>
              Real-time ingestion pipeline stages: PENDING → CLONING → SCANNING → FILTERING → EXTRACTING → COMPLETED.
            </CardDescription>
          </CardHeader>
          <CardContent className="divide-y divide-border">
            {loadingRepos ? (
              <div className="flex items-center gap-2 py-6 text-sm text-muted-foreground">
                <Loader2 className="h-4 w-4 animate-spin" /> Loading repositories...
              </div>
            ) : repositories.length === 0 ? (
              <div className="py-6 text-sm text-muted-foreground">
                No repositories connected yet. Paste a public GitHub repository URL above to start ingestion.
              </div>
            ) : (
              repositories.map((repo) => {
                const job = repo.latest_job;
                const status = job?.status || repo.ingestion_status;
                const isRunning = ACTIVE_STATUSES.has(status);
                const progress = job?.progress_pct ?? (status === "COMPLETED" ? 100 : 0);

                return (
                  <div key={repo.id} className="space-y-3 py-4">
                    <div className="flex flex-wrap items-start justify-between gap-4">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <Link
                            to={`/repositories/${repo.id}`}
                            className="text-sm font-semibold hover:text-primary hover:underline"
                          >
                            {repo.full_name}
                          </Link>
                          <Badge variant={statusVariant(status)}>{status}</Badge>
                          <Badge variant="secondary">{repo.is_private ? "Private" : "Public"}</Badge>
                          {repo.primary_language && <Badge>{repo.primary_language}</Badge>}
                        </div>
                        {repo.description && (
                          <p className="text-xs text-muted-foreground">{repo.description}</p>
                        )}
                        <div className="flex flex-wrap items-center gap-4 text-xs text-muted-foreground">
                          <span className="flex items-center gap-1">
                            <GitBranch className="h-3 w-3" /> {repo.default_branch}
                          </span>
                          {repo.latest_version && (
                            <>
                              <span>Commit: {repo.latest_version.commit_sha.slice(0, 7)}</span>
                              <span>
                                Files: {repo.latest_version.supported_files} / {repo.latest_version.total_files}
                              </span>
                            </>
                          )}
                          {repo.last_ingested_at && (
                            <span>Ingested: {new Date(repo.last_ingested_at).toLocaleString()}</span>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center gap-2">
                        <Link to={`/repositories/${repo.id}`}>
                          <Button size="sm" variant="secondary" className="gap-1.5">
                            Inspect <ExternalLink className="h-3 w-3" />
                          </Button>
                        </Link>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={isRunning}
                          onClick={() => void handleIngest(repo.id)}
                        >
                          {status === "FAILED" ? "Retry" : isRunning ? "Running..." : "Re-ingest"}
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => void handleDelete(repo.id)}
                          title="Disconnect repository"
                        >
                          <Trash2 className="h-3.5 w-3.5 text-muted-foreground hover:text-rose-400" />
                        </Button>
                      </div>
                    </div>

                    {/* Real Job Progress & Error Output */}
                    {job && (
                      <div className="space-y-1.5">
                        <div className="flex items-center justify-between text-xs text-muted-foreground">
                          <span>{job.stage_detail || status}</span>
                          <span>{progress}%</span>
                        </div>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary">
                          <div
                            className={`h-full transition-all ${
                              status === "FAILED"
                                ? "bg-rose-500"
                                : status === "COMPLETED"
                                  ? "bg-emerald-500"
                                  : "bg-primary"
                            }`}
                            style={{ width: `${progress}%` }}
                          />
                        </div>
                        {job.error_message && (
                          <div className="rounded-md border border-rose-500/40 bg-rose-500/10 px-3 py-1.5 text-xs text-rose-300">
                            {job.error_message}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
