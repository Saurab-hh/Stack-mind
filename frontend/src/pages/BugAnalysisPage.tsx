import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  Bug,
  CheckCircle2,
  Clock,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Wrench,
  XCircle,
} from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { apiClient } from "@/api/client";
import { AppHeader } from "@/components/layout/AppHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type {
  AnalysisSessionResponse,
  BugFindingResponse,
  RepositoryResponse,
  UserResponse,
} from "@/types/api";

interface BugAnalysisPageProps {
  user: UserResponse | null;
  onLogout: () => void;
}

const SEVERITY_VARIANT: Record<BugFindingResponse["severity"], "danger" | "warning" | "secondary" | "default"> = {
  critical: "danger",
  high: "danger",
  medium: "warning",
  low: "secondary",
};

export function BugAnalysisPage({ user, onLogout }: BugAnalysisPageProps) {
  const { repoId } = useParams<{ repoId: string }>();
  const navigate = useNavigate();

  const [repo, setRepo] = useState<RepositoryResponse | null>(null);
  const [bugs, setBugs] = useState<BugFindingResponse[]>([]);
  const [sessions, setSessions] = useState<AnalysisSessionResponse[]>([]);
  const [targetFilter, setTargetFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [runningScan, setRunningScan] = useState<"bugs" | "security" | null>(null);
  const [repairingBugId, setRepairingBugId] = useState<string | null>(null);
  const [updatingBugId, setUpdatingBugId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!repoId || !user) return;
    try {
      const [repoData, bugList, sessionList] = await Promise.all([
        apiClient.getRepository(repoId),
        apiClient.listBugs(repoId),
        apiClient.listAnalysisSessions(repoId),
      ]);
      setRepo(repoData);
      setBugs(bugList);
      setSessions(
        sessionList.filter((s) => s.analysis_type === "bug_scan" || s.analysis_type === "security_scan"),
      );
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load bug analysis data");
    } finally {
      setLoading(false);
    }
  }, [repoId, user]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const parsedTargetFiles = useMemo(() => {
    const trimmed = targetFilter.trim();
    if (!trimmed) return undefined;
    return trimmed
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  }, [targetFilter]);

  const handleRunScan = async (kind: "bugs" | "security") => {
    if (!repoId) return;
    setRunningScan(kind);
    setError(null);
    setNotice(null);
    try {
      const res =
        kind === "bugs"
          ? await apiClient.runBugScan(repoId, parsedTargetFiles)
          : await apiClient.runSecurityScan(repoId, parsedTargetFiles);
      const llmStatus = String(res.session.experiment_metadata?.llm_triage_status ?? "");
      const suffix =
        llmStatus === "skipped_no_api_key"
          ? " (deterministic AST/regex analysis only — configure GEMINI_API_KEY or OPENAI_API_KEY for LLM triage)"
          : "";
      setNotice(
        `${kind === "bugs" ? "Bug scan" : "Security scan"} completed in ${res.session.total_latency_ms} ms with ${res.findings.length} finding(s)${suffix}.`,
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run analysis scan");
    } finally {
      setRunningScan(null);
    }
  };

  const handleToggleStatus = async (bug: BugFindingResponse, nextStatus: "open" | "dismissed") => {
    setUpdatingBugId(bug.id);
    setError(null);
    try {
      const updated = await apiClient.updateBugStatus(bug.id, nextStatus);
      setBugs((prev) => prev.map((b) => (b.id === updated.id ? updated : b)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update finding status");
    } finally {
      setUpdatingBugId(null);
    }
  };

  const handleProposeRepair = async (bugId: string) => {
    if (!repoId) return;
    setRepairingBugId(bugId);
    setError(null);
    try {
      await apiClient.proposeRepair(bugId);
      navigate(`/repositories/${repoId}/repairs`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate patch proposal");
      setRepairingBugId(null);
    }
  };

  const filteredBugs = useMemo(() => {
    return bugs.filter((bug) => {
      if (severityFilter !== "all" && bug.severity !== severityFilter) return false;
      if (categoryFilter === "security" && bug.category !== "security") return false;
      if (categoryFilter === "bug" && bug.category === "security") return false;
      return true;
    });
  }, [bugs, severityFilter, categoryFilter]);

  return (
    <div className="min-h-screen pb-16 md:pb-0 text-foreground">
      <AppHeader user={user} onLogout={onLogout} />
      <main className="mx-auto max-w-[1320px] space-y-5 px-6 py-5 sm:px-10">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <Link to={`/repositories/${repoId}`} className="inline-flex items-center gap-1 hover:text-foreground/90">
                <ArrowLeft className="h-3.5 w-3.5" /> Back to {repo?.full_name ?? "Repository"}
              </Link>
              <span>/</span>
              <span>Bug &amp; Security Analysis</span>
            </div>
            <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight text-foreground">
              <Bug className="h-6 w-6 text-primary" />
              Bug &amp; Security Analysis
            </h1>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link to={`/repositories/${repoId}/reviews`}>
              <Button size="sm" variant="outline">
                Code Review
              </Button>
            </Link>
            <Link to={`/repositories/${repoId}/tests`}>
              <Button size="sm" variant="outline">
                Test Gen
              </Button>
            </Link>
            <Link to={`/repositories/${repoId}/repairs`}>
              <Button size="sm" variant="outline">
                Code Repair
              </Button>
            </Link>
          </div>
        </div>

        <Card className="border-border bg-card/90">
          <CardHeader className="pb-3">
            <CardTitle className="text-base">Run LangGraph Analysis Workflow</CardTitle>
            <CardDescription>
              Executes deterministic AST/regex checks followed by evidence-grounded LLM triage when an API key is configured.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <Input
              value={targetFilter}
              onChange={(e) => setTargetFilter(e.target.value)}
              placeholder="Optional comma-separated target files (e.g. src/app.py, src/auth.py)"
              className="flex-1 bg-background/90 border-border text-sm"
            />
            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                disabled={runningScan !== null}
                onClick={() => void handleRunScan("bugs")}
                className="gap-1.5"
              >
                {runningScan === "bugs" ? (
                  <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Sparkles className="h-3.5 w-3.5" />
                )}
                {runningScan === "bugs" ? "Scanning Bugs..." : "Run Bug Scan"}
              </Button>
              <Button
                size="sm"
                variant="secondary"
                disabled={runningScan !== null}
                onClick={() => void handleRunScan("security")}
                className="gap-1.5"
              >
                {runningScan === "security" ? (
                  <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <ShieldAlert className="h-3.5 w-3.5 text-amber-400" />
                )}
                {runningScan === "security" ? "Scanning Security..." : "Run Security Scan"}
              </Button>
            </div>
          </CardContent>
        </Card>

        {error && (
          <div className="flex items-start gap-2 rounded-lg border border-red-900/60 bg-red-950/40 px-4 py-3 text-sm text-red-300">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}
        {notice && (
          <div className="flex items-start gap-2 rounded-lg border border-emerald-900/60 bg-emerald-950/30 px-4 py-3 text-sm text-emerald-300">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{notice}</span>
          </div>
        )}

        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-4 lg:col-span-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
                Detected Findings ({filteredBugs.length})
              </h2>
              <div className="flex items-center gap-2">
                <select
                  aria-label="Filter by category"
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
                  className="rounded-md border border-border bg-card px-2.5 py-1 text-xs text-foreground/90"
                >
                  <option value="all">All Categories</option>
                  <option value="bug">Bugs &amp; Logic</option>
                  <option value="security">Security</option>
                </select>
                <select
                  aria-label="Filter by severity"
                  value={severityFilter}
                  onChange={(e) => setSeverityFilter(e.target.value)}
                  className="rounded-md border border-border bg-card px-2.5 py-1 text-xs text-foreground/90"
                >
                  <option value="all">All Severities</option>
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
              </div>
            </div>

            {loading ? (
              <Card className="border-border bg-card/75 p-6 text-sm text-muted-foreground">
                Loading findings...
              </Card>
            ) : filteredBugs.length === 0 ? (
              <Card className="border-border bg-card/75 p-6 text-sm text-muted-foreground">
                No findings match the current filter. Run a Bug Scan or Security Scan above to inspect this repository version.
              </Card>
            ) : (
              filteredBugs.map((bug) => (
                <Card key={bug.id} className="border-border bg-card/90">
                  <CardHeader className="pb-2">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="space-y-1">
                        <CardTitle className="text-base text-foreground">{bug.title}</CardTitle>
                        <div className="font-mono text-xs text-muted-foreground">
                          {bug.file_path}:{bug.start_line}-{bug.end_line}
                        </div>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge variant={SEVERITY_VARIANT[bug.severity]}>{bug.severity}</Badge>
                        <Badge variant={bug.confidence === "confirmed" ? "success" : "warning"}>
                          {bug.confidence}
                        </Badge>
                        <Badge variant="secondary">{bug.category}</Badge>
                        <Badge variant={bug.status === "dismissed" ? "secondary" : "default"}>
                          {bug.status}
                        </Badge>
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3 text-sm">
                    <p className="text-foreground/80">{bug.root_cause}</p>

                    {bug.code_snippet && (
                      <pre className="overflow-x-auto rounded-md border border-border bg-background/90 p-3 font-mono text-xs text-foreground/90">
                        <code>{bug.code_snippet}</code>
                      </pre>
                    )}

                    {bug.verification_evidence && (
                      <div className="rounded-md border border-border/80 bg-background/80 px-3 py-2 text-xs text-muted-foreground">
                        <span className="font-medium text-foreground/80">Evidence: </span>
                        {bug.verification_evidence}
                      </div>
                    )}

                    {bug.suggested_fix && (
                      <div className="rounded-md border border-primary/30 bg-primary/10 px-3 py-2 text-xs text-primary">
                        <span className="font-medium">Suggested Fix: </span>
                        {bug.suggested_fix}
                      </div>
                    )}

                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={repairingBugId === bug.id}
                        onClick={() => void handleProposeRepair(bug.id)}
                        className="gap-1.5"
                      >
                        <Wrench className="h-3.5 w-3.5" />
                        {repairingBugId === bug.id ? "Generating Patch..." : "Propose Fix"}
                      </Button>
                      {bug.status !== "dismissed" ? (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={updatingBugId === bug.id}
                          onClick={() => void handleToggleStatus(bug, "dismissed")}
                          className="gap-1 text-muted-foreground hover:text-foreground/90"
                        >
                          <XCircle className="h-3.5 w-3.5" /> Dismiss
                        </Button>
                      ) : (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={updatingBugId === bug.id}
                          onClick={() => void handleToggleStatus(bug, "open")}
                          className="gap-1 text-muted-foreground hover:text-foreground/90"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> Reopen
                        </Button>
                      )}
                    </div>
                  </CardContent>
                </Card>
              ))
            )}
          </div>

          <div className="space-y-4">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
              Recent Scan Sessions ({sessions.length})
            </h2>
            {sessions.length === 0 ? (
              <Card className="border-border bg-card/75 p-4 text-xs text-muted-foreground">
                No bug or security analysis sessions recorded yet.
              </Card>
            ) : (
              sessions.slice(0, 8).map((sess) => (
                <Card key={sess.id} className="border-border bg-card/90">
                  <CardHeader className="pb-2">
                    <div className="flex items-center justify-between gap-2">
                      <Badge variant="secondary">{sess.analysis_type}</Badge>
                      <Badge variant={sess.status === "completed" ? "success" : "danger"}>
                        {sess.status}
                      </Badge>
                    </div>
                    <CardDescription className="font-mono text-[11px] text-muted-foreground">
                      commit {sess.commit_sha.slice(0, 8)} • {sess.model_name ?? "deterministic"}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-2 text-xs text-foreground/80">
                    {sess.summary && <p className="text-foreground/80">{sess.summary}</p>}
                    <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3" /> {sess.total_latency_ms} ms
                      </span>
                      <span>
                        {sess.total_tokens} tok • ${sess.estimated_cost_usd.toFixed(5)}
                      </span>
                    </div>
                    {sess.agent_logs.length > 0 && (
                      <div className="space-y-1 border-t border-border pt-2">
                        {sess.agent_logs.map((log) => (
                          <div key={log.id} className="flex items-center justify-between text-[11px] text-muted-foreground">
                            <span>
                              {log.step_order}. {log.agent_name}
                            </span>
                            <span>
                              {log.status} ({log.latency_ms} ms)
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </CardContent>
                </Card>
              ))
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
