import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  FileSearch,
  GitPullRequest,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { apiClient } from "@/api/client";
import { AppHeader } from "@/components/layout/AppHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type {
  AnalysisSessionResponse,
  CodeReviewResponse,
  RepositoryResponse,
  UserResponse,
} from "@/types/api";

interface CodeReviewPageProps {
  user: UserResponse | null;
  onLogout: () => void;
}

const REVIEW_BADGE: Record<string, "danger" | "warning" | "success" | "secondary"> = {
  major: "danger",
  error: "danger",
  minor: "warning",
  warning: "warning",
  suggestion: "secondary",
  praise: "success",
  info: "secondary",
};

export function CodeReviewPage({ user, onLogout }: CodeReviewPageProps) {
  const { repoId } = useParams<{ repoId: string }>();
  const [repo, setRepo] = useState<RepositoryResponse | null>(null);
  const [comments, setComments] = useState<CodeReviewResponse[]>([]);
  const [sessions, setSessions] = useState<AnalysisSessionResponse[]>([]);
  const [targetFilesInput, setTargetFilesInput] = useState("");
  const [prNumberInput, setPrNumberInput] = useState("");
  const [running, setRunning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!repoId || !user) return;
    try {
      const [repoData, reviewList, sessionList] = await Promise.all([
        apiClient.getRepository(repoId),
        apiClient.listCodeReviews(repoId),
        apiClient.listAnalysisSessions(repoId),
      ]);
      setRepo(repoData);
      setComments(reviewList);
      setSessions(sessionList.filter((s) => s.analysis_type === "code_review"));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load code reviews");
    } finally {
      setLoading(false);
    }
  }, [repoId, user]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const parsedTargets = useMemo(() => {
    const trimmed = targetFilesInput.trim();
    if (!trimmed) return undefined;
    return trimmed
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  }, [targetFilesInput]);

  const handleRunReview = async () => {
    if (!repoId) return;
    setRunning(true);
    setError(null);
    setNotice(null);
    try {
      const parsedPr = prNumberInput.trim() ? Number.parseInt(prNumberInput.trim(), 10) : undefined;
      const res = await apiClient.runCodeReview(repoId, {
        target_files: parsedTargets,
        pr_number: Number.isFinite(parsedPr) ? parsedPr : undefined,
      });
      setNotice(
        `Code review finished in ${res.session.total_latency_ms} ms (${res.comments.length} comment(s)).`,
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run code review");
    } finally {
      setRunning(false);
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
              <span>Code Review</span>
            </div>
            <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight text-foreground">
              <FileSearch className="h-6 w-6 text-primary" />
              AI Code Review
            </h1>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link to={`/repositories/${repoId}/bugs`}>
              <Button size="sm" variant="outline">
                Bugs &amp; Security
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
            <CardTitle className="text-base">Run Code Review Agent</CardTitle>
            <CardDescription>
              Reviews maintainability, typing, error handling, and structure across indexed files or an optional PR reference.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <Input
              value={targetFilesInput}
              onChange={(e) => setTargetFilesInput(e.target.value)}
              placeholder="Optional target files (comma-separated)"
              className="flex-1 bg-background/90 border-border text-sm"
            />
            <Input
              type="number"
              value={prNumberInput}
              onChange={(e) => setPrNumberInput(e.target.value)}
              placeholder="PR # (optional)"
              className="w-36 bg-background/90 border-border text-sm"
            />
            <Button size="sm" disabled={running} onClick={() => void handleRunReview()} className="gap-1.5">
              {running ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
              {running ? "Reviewing..." : "Run Code Review"}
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

        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-4 lg:col-span-2">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
              Review Comments ({comments.length})
            </h2>
            {loading ? (
              <Card className="border-border bg-card/75 p-6 text-sm text-muted-foreground">
                Loading code review comments...
              </Card>
            ) : comments.length === 0 ? (
              <Card className="border-border bg-card/75 p-6 text-sm text-muted-foreground">
                No review comments recorded yet. Run the Code Review Agent above (requires a configured LLM provider key).
              </Card>
            ) : (
              comments.map((item) => (
                <Card key={item.id} className="border-border bg-card/90">
                  <CardHeader className="pb-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="font-mono text-xs text-foreground/90">
                        {item.file_path}
                        {item.line_number ? `:${item.line_number}` : ""}
                      </div>
                      <div className="flex items-center gap-1.5">
                        {item.pr_number && (
                          <Badge variant="secondary" className="gap-1">
                            <GitPullRequest className="h-3 w-3" /> PR #{item.pr_number}
                          </Badge>
                        )}
                        <Badge variant={REVIEW_BADGE[item.severity] ?? "secondary"}>{item.severity}</Badge>
                        <Badge variant="secondary">{item.category}</Badge>
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3 text-sm">
                    <p className="text-foreground/80">{item.comment}</p>
                    {item.suggestion_snippet && (
                      <pre className="overflow-x-auto rounded-md border border-border bg-background/90 p-3 font-mono text-xs text-emerald-300">
                        <code>{item.suggestion_snippet}</code>
                      </pre>
                    )}
                  </CardContent>
                </Card>
              ))
            )}
          </div>

          <div className="space-y-4">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
              Review Sessions ({sessions.length})
            </h2>
            {sessions.length === 0 ? (
              <Card className="border-border bg-card/75 p-4 text-xs text-muted-foreground">
                No code review sessions yet.
              </Card>
            ) : (
              sessions.slice(0, 8).map((sess) => (
                <Card key={sess.id} className="border-border bg-card/90">
                  <CardHeader className="pb-2">
                    <div className="flex items-center justify-between">
                      <Badge variant="secondary">{sess.model_name ?? "n/a"}</Badge>
                      <Badge variant={sess.status === "completed" ? "success" : "danger"}>{sess.status}</Badge>
                    </div>
                    <CardDescription className="font-mono text-[11px] text-muted-foreground">
                      commit {sess.commit_sha.slice(0, 8)} • {sess.total_latency_ms} ms
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="text-xs text-foreground/80">
                    {sess.summary ?? "No summary recorded."}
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
