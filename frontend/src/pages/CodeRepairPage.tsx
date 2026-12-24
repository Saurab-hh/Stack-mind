import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  Check,
  CheckCircle2,
  GitBranch,
  RefreshCw,
  ShieldCheck,
  Terminal,
  Wrench,
  X,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { apiClient } from "@/api/client";
import { AppHeader } from "@/components/layout/AppHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type {
  BugFindingResponse,
  PatchVerifyResponse,
  ProposedPatchResponse,
  RepositoryResponse,
  TestExecutionResponse,
  UserResponse,
} from "@/types/api";

interface CodeRepairPageProps {
  user: UserResponse | null;
  onLogout: () => void;
}

function renderDiffLines(diff: string) {
  return diff.split("\n").map((line, idx) => {
    let lineClass = "text-foreground/80";
    if (line.startsWith("+") && !line.startsWith("+++")) {
      lineClass = "bg-emerald-950/50 text-emerald-300";
    } else if (line.startsWith("-") && !line.startsWith("---")) {
      lineClass = "bg-red-950/50 text-red-300";
    } else if (line.startsWith("@@")) {
      lineClass = "text-primary";
    }
    return (
      <div key={idx} className={`px-2 ${lineClass}`}>
        {line || " "}
      </div>
    );
  });
}

export function CodeRepairPage({ user, onLogout }: CodeRepairPageProps) {
  const { repoId } = useParams<{ repoId: string }>();
  const [repo, setRepo] = useState<RepositoryResponse | null>(null);
  const [patches, setPatches] = useState<ProposedPatchResponse[]>([]);
  const [bugs, setBugs] = useState<BugFindingResponse[]>([]);
  const [selectedBugId, setSelectedBugId] = useState("");
  const [generating, setGenerating] = useState(false);
  const [decidingPatchId, setDecidingPatchId] = useState<string | null>(null);
  const [verifyingPatchId, setVerifyingPatchId] = useState<string | null>(null);
  const [verifyByPatch, setVerifyByPatch] = useState<Record<string, PatchVerifyResponse>>({});
  const [execByPatch, setExecByPatch] = useState<Record<string, TestExecutionResponse>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!repoId || !user) return;
    try {
      const [repoData, patchList, bugList, execList] = await Promise.all([
        apiClient.getRepository(repoId),
        apiClient.listPatches(repoId),
        apiClient.listBugs(repoId),
        apiClient.listExecutions(repoId),
      ]);
      setRepo(repoData);
      setPatches(patchList);
      setBugs(bugList);
      const map: Record<string, TestExecutionResponse> = {};
      for (const ex of execList) {
        if (ex.proposed_patch_id && !ex.is_baseline && !map[ex.proposed_patch_id]) {
          map[ex.proposed_patch_id] = ex;
        }
      }
      setExecByPatch(map);
      if (!selectedBugId && bugList.length > 0) {
        setSelectedBugId(bugList[0].id);
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load proposed patches");
    } finally {
      setLoading(false);
    }
  }, [repoId, user, selectedBugId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleGeneratePatch = async () => {
    if (!selectedBugId) return;
    setGenerating(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.proposeRepair(selectedBugId);
      setNotice(
        `Proposed patch generated in ${res.session.total_latency_ms} ms (awaiting human approval).`,
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate code repair patch");
    } finally {
      setGenerating(false);
    }
  };

  const handleDecision = async (patchId: string, decision: "approved" | "rejected") => {
    setDecidingPatchId(patchId);
    setError(null);
    setNotice(null);
    try {
      const updated = await apiClient.approvePatch(patchId, decision);
      setPatches((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
      setNotice(`Patch ${updated.id.slice(0, 8)} marked as ${updated.approval_status}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record patch decision");
    } finally {
      setDecidingPatchId(null);
    }
  };

  const handleVerifyPatch = async (patchId: string) => {
    setVerifyingPatchId(patchId);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.verifyPatch(patchId);
      setPatches((prev) => prev.map((p) => (p.id === res.patch.id ? res.patch : p)));
      setVerifyByPatch((prev) => ({ ...prev, [patchId]: res }));
      setExecByPatch((prev) => ({ ...prev, [patchId]: res.patched_execution }));
      setNotice(res.verification_summary);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to verify patch in Docker sandbox");
    } finally {
      setVerifyingPatchId(null);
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
              <span>Code Repair</span>
            </div>
            <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight text-foreground">
              <Wrench className="h-6 w-6 text-primary" />
              Automated Code Repair &amp; Human Review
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
            <Link to={`/repositories/${repoId}/tests`}>
              <Button size="sm" variant="outline">
                Test Gen
              </Button>
            </Link>
          </div>
        </div>

        <Card className="border-border bg-card/90">
          <CardHeader className="pb-3">
            <CardTitle className="text-base">Generate Minimal Patch Proposal</CardTitle>
            <CardDescription>
              Patches are never applied automatically to your repository; review the unified diff, impacted dependency nodes, and approve or reject explicitly.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <select
              aria-label="Select bug finding to repair"
              value={selectedBugId}
              onChange={(e) => setSelectedBugId(e.target.value)}
              className="flex-1 rounded-md border border-border bg-background/90 px-3 py-2 text-sm text-foreground/90"
            >
              {bugs.length === 0 ? (
                <option value="">No detected bug findings yet</option>
              ) : (
                bugs.map((b) => (
                  <option key={b.id} value={b.id}>
                    [{b.severity}] {b.title} — {b.file_path}:{b.start_line}
                  </option>
                ))
              )}
            </select>
            <Button
              size="sm"
              disabled={!selectedBugId || generating}
              onClick={() => void handleGeneratePatch()}
              className="gap-1.5"
            >
              {generating ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <Wrench className="h-3.5 w-3.5" />}
              {generating ? "Generating Patch..." : "Generate Patch"}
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
            Proposed Patches ({patches.length})
          </h2>
          {loading ? (
            <Card className="border-border bg-card/75 p-6 text-sm text-muted-foreground">
              Loading proposed patches...
            </Card>
          ) : patches.length === 0 ? (
            <Card className="border-border bg-card/75 p-6 text-sm text-muted-foreground">
              No patch proposals recorded yet. Select a bug finding above or click &ldquo;Propose Fix&rdquo; on the Bug Analysis page.
            </Card>
          ) : (
            patches.map((patch) => (
              <Card key={patch.id} className="border-border bg-card/90">
                <CardHeader className="pb-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="space-y-1">
                      <CardTitle className="text-sm font-medium text-foreground">
                        Patch {patch.id.slice(0, 8)} • {patch.affected_files.join(", ")}
                      </CardTitle>
                      <CardDescription className="text-xs text-muted-foreground">
                        Verification status: {patch.verification_status}
                      </CardDescription>
                    </div>
                    <Badge
                      variant={
                        patch.approval_status === "approved"
                          ? "success"
                          : patch.approval_status === "rejected"
                            ? "danger"
                            : "warning"
                      }
                    >
                      {patch.approval_status}
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3 text-sm">
                  <p className="text-foreground/80">{patch.explanation}</p>

                  {patch.impact_nodes.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                      <span className="inline-flex items-center gap-1 font-medium text-foreground/80">
                        <GitBranch className="h-3.5 w-3.5" /> Dependency Impact:
                      </span>
                      {patch.impact_nodes.map((node, idx) => (
                        <Badge key={idx} variant="secondary" className="font-mono text-[11px]">
                          {node.file_path ?? "unknown"}
                          {node.distance !== undefined ? ` (hop ${node.distance})` : ""}
                        </Badge>
                      ))}
                    </div>
                  )}

                  <pre className="overflow-x-auto rounded-md border border-border bg-background/90 py-2 font-mono text-xs">
                    <code>{renderDiffLines(patch.unified_diff)}</code>
                  </pre>

                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <Button
                      size="sm"
                      disabled={decidingPatchId === patch.id || patch.approval_status === "approved"}
                      onClick={() => void handleDecision(patch.id, "approved")}
                      className="gap-1.5"
                    >
                      <Check className="h-3.5 w-3.5" /> Approve Patch
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={decidingPatchId === patch.id || patch.approval_status === "rejected"}
                      onClick={() => void handleDecision(patch.id, "rejected")}
                      className="gap-1.5"
                    >
                      <X className="h-3.5 w-3.5" /> Reject Patch
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={
                        verifyingPatchId === patch.id || patch.approval_status !== "approved"
                      }
                      onClick={() => void handleVerifyPatch(patch.id)}
                      className="gap-1.5"
                    >
                      {verifyingPatchId === patch.id ? (
                        <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                      )}
                      {verifyingPatchId === patch.id ? "Verifying..." : "Verify in Sandbox"}
                    </Button>
                  </div>

                  {(verifyByPatch[patch.id] || execByPatch[patch.id]) && (
                    <div className="space-y-2 rounded-md border border-border bg-background/85 p-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 font-medium text-foreground/90">
                          <Terminal className="h-3.5 w-3.5" /> Sandbox Verification Report
                        </span>
                        <div className="flex items-center gap-1.5">
                          <Badge
                            variant={
                              patch.verification_status === "passed"
                                ? "success"
                                : patch.verification_status === "failed"
                                  ? "danger"
                                  : "secondary"
                            }
                          >
                            {patch.verification_status}
                          </Badge>
                          {execByPatch[patch.id]?.regression_detected && (
                            <Badge variant="danger">Regression Detected</Badge>
                          )}
                        </div>
                      </div>
                      {verifyByPatch[patch.id] && (
                        <p className="text-foreground/80">{verifyByPatch[patch.id].verification_summary}</p>
                      )}
                      {execByPatch[patch.id] && (
                        <pre className="overflow-x-auto whitespace-pre-wrap font-mono text-[11px] text-muted-foreground">
                          {execByPatch[patch.id].stdout ||
                            execByPatch[patch.id].stderr ||
                            "(no sandbox output)"}
                        </pre>
                      )}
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
