import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  FlaskConical,
  Play,
  RefreshCw,
  Sparkles,
  Terminal,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { apiClient } from "@/api/client";
import { AppHeader } from "@/components/layout/AppHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type {
  BugFindingResponse,
  GeneratedTestResponse,
  RepositoryFileSummary,
  RepositoryResponse,
  TestExecutionResponse,
  UserResponse,
} from "@/types/api";

interface TestGenPageProps {
  user: UserResponse | null;
  onLogout: () => void;
}

export function TestGenPage({ user, onLogout }: TestGenPageProps) {
  const { repoId } = useParams<{ repoId: string }>();
  const [repo, setRepo] = useState<RepositoryResponse | null>(null);
  const [files, setFiles] = useState<RepositoryFileSummary[]>([]);
  const [bugs, setBugs] = useState<BugFindingResponse[]>([]);
  const [tests, setTests] = useState<GeneratedTestResponse[]>([]);
  const [executionsByTest, setExecutionsByTest] = useState<Record<string, TestExecutionResponse>>({});
  const [selectedFile, setSelectedFile] = useState("");
  const [selectedBugId, setSelectedBugId] = useState("");
  const [generating, setGenerating] = useState(false);
  const [runningTestId, setRunningTestId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!repoId || !user) return;
    try {
      const [repoData, filesRes, bugList, testList, execList] = await Promise.all([
        apiClient.getRepository(repoId),
        apiClient.listRepositoryFiles(repoId, {}),
        apiClient.listBugs(repoId),
        apiClient.listGeneratedTests(repoId),
        apiClient.listExecutions(repoId),
      ]);
      setRepo(repoData);
      setFiles(filesRes.items);
      setBugs(bugList);
      setTests(testList);
      const latestMap: Record<string, TestExecutionResponse> = {};
      for (const ex of execList) {
        if (ex.generated_test_id && !latestMap[ex.generated_test_id]) {
          latestMap[ex.generated_test_id] = ex;
        }
      }
      setExecutionsByTest(latestMap);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load test generation workspace");
    } finally {
      setLoading(false);
    }
  }, [repoId, user]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleRunInSandbox = async (testId: string) => {
    setRunningTestId(testId);
    setError(null);
    setNotice(null);
    try {
      const ex = await apiClient.executeTest(testId);
      setExecutionsByTest((prev) => ({ ...prev, [testId]: ex }));
      setNotice(
        `Docker sandbox finished with status '${ex.status}' (exit code ${ex.exit_code ?? "n/a"}, ${ex.duration_ms ?? 0} ms).`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to execute test in sandbox");
    } finally {
      setRunningTestId(null);
    }
  };

  const handleGenerate = async () => {
    if (!repoId) return;
    setGenerating(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.generateTests(repoId, {
        target_files: selectedFile ? [selectedFile] : undefined,
        bug_finding_id: selectedBugId || undefined,
      });
      setNotice(
        `Generated ${res.test.framework} suite at ${res.test.test_file_path} in ${res.session.total_latency_ms} ms.`,
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate tests");
    } finally {
      setGenerating(false);
    }
  };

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
              <span>Test Generation</span>
            </div>
            <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight text-foreground">
              <FlaskConical className="h-6 w-6 text-primary" />
              Unit Test Generation
            </h1>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link to={`/repositories/${repoId}/bugs`}>
              <Button size="sm" variant="outline">
                Bugs &amp; Security
              </Button>
            </Link>
            <Link to={`/repositories/${repoId}/reviews`}>
              <Button size="sm" variant="outline">
                Code Review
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
            <CardTitle className="text-base">Generate Framework-Appropriate Tests</CardTitle>
            <CardDescription>
              Generates standalone unit and regression test suites grounded in AST symbols and optional bug findings.
              Sandbox execution in Docker will be enabled in Phase 6.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-3">
            <select
              aria-label="Target source file"
              value={selectedFile}
              onChange={(e) => setSelectedFile(e.target.value)}
              className="rounded-md border border-border bg-background/90 px-3 py-2 text-sm text-foreground/90"
            >
              <option value="">Auto-select top indexed source file</option>
              {files.map((f) => (
                <option key={f.id} value={f.file_path}>
                  {f.file_path}
                </option>
              ))}
            </select>

            <select
              aria-label="Optional bug finding"
              value={selectedBugId}
              onChange={(e) => setSelectedBugId(e.target.value)}
              className="rounded-md border border-border bg-background/90 px-3 py-2 text-sm text-foreground/90"
            >
              <option value="">Optional: Link to a Bug Finding</option>
              {bugs.map((b) => (
                <option key={b.id} value={b.id}>
                  [{b.severity}] {b.title} ({b.file_path})
                </option>
              ))}
            </select>

            <Button size="sm" disabled={generating} onClick={() => void handleGenerate()} className="gap-1.5">
              {generating ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
              {generating ? "Generating Tests..." : "Generate Test Suite"}
            </Button>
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

        <div className="space-y-4">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
            Generated Test Suites ({tests.length})
          </h2>
          {loading ? (
            <Card className="border-border bg-card/75 p-6 text-sm text-muted-foreground">
              Loading generated tests...
            </Card>
          ) : tests.length === 0 ? (
            <Card className="border-border bg-card/75 p-6 text-sm text-muted-foreground">
              No generated tests yet. Select a file above and run test generation (requires a configured LLM provider key).
            </Card>
          ) : (
            tests.map((t) => (
              <Card key={t.id} className="border-border bg-card/90">
                <CardHeader className="pb-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle className="font-mono text-sm text-foreground">{t.test_file_path}</CardTitle>
                      <CardDescription className="text-xs text-muted-foreground">
                        Target: <span className="font-mono">{t.target_file}</span>
                      </CardDescription>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="secondary">{t.framework}</Badge>
                      {executionsByTest[t.id] && (
                        <Badge
                          variant={
                            executionsByTest[t.id].status === "passed"
                              ? "success"
                              : executionsByTest[t.id].status === "failed" ||
                                  executionsByTest[t.id].status === "error" ||
                                  executionsByTest[t.id].status === "timeout"
                                ? "danger"
                                : "secondary"
                          }
                        >
                          sandbox: {executionsByTest[t.id].status}
                        </Badge>
                      )}
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={runningTestId === t.id}
                        onClick={() => void handleRunInSandbox(t.id)}
                        className="gap-1.5"
                      >
                        {runningTestId === t.id ? (
                          <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Play className="h-3.5 w-3.5" />
                        )}
                        {runningTestId === t.id ? "Running..." : "Run in Sandbox"}
                      </Button>
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3">
                  {t.edge_cases_covered.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {t.edge_cases_covered.map((ec, idx) => (
                        <Badge key={idx} variant="secondary" className="text-xs text-foreground/80">
                          {ec}
                        </Badge>
                      ))}
                    </div>
                  )}
                  <pre className="overflow-x-auto rounded-md border border-border bg-background/90 p-3 font-mono text-xs text-foreground/90">
                    <code>{t.test_code}</code>
                  </pre>
                  {executionsByTest[t.id] && (
                    <div className="rounded-md border border-border bg-background/85 p-3 text-xs">
                      <div className="mb-1.5 flex items-center justify-between text-muted-foreground">
                        <span className="inline-flex items-center gap-1.5 font-medium text-foreground/90">
                          <Terminal className="h-3.5 w-3.5" /> Docker Sandbox Output
                        </span>
                        <span>
                          exit {executionsByTest[t.id].exit_code ?? "n/a"} •{" "}
                          {executionsByTest[t.id].duration_ms ?? 0} ms
                        </span>
                      </div>
                      <pre className="overflow-x-auto whitespace-pre-wrap font-mono text-[11px] text-foreground/80">
                        {(executionsByTest[t.id].stdout || executionsByTest[t.id].stderr || "(no output)")}
                      </pre>
                    </div>
                  )}
                </CardContent>
              </Card>
            ))
          )}
        </div>
      </main>
    </div>
  );
}
