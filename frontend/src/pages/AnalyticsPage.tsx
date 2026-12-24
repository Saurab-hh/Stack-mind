import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  BarChart3,
  Bug,
  CheckCircle2,
  FlaskConical,
  GitFork,
  Layers,
  Wrench,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiClient } from "@/api/client";
import { AppHeader } from "@/components/layout/AppHeader";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type {
  AnalyticsOverviewResponse,
  RetrievalEvalResponse,
  UserResponse,
} from "@/types/api";

interface AnalyticsPageProps {
  user: UserResponse | null;
  onLogout: () => void;
}

export function AnalyticsPage({ user, onLogout }: AnalyticsPageProps) {
  const [overview, setOverview] = useState<AnalyticsOverviewResponse | null>(null);
  const [evalData, setEvalData] = useState<RetrievalEvalResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback(async () => {
    if (!user) return;
    try {
      const [ov, ev] = await Promise.all([
        apiClient.getAnalyticsOverview(),
        apiClient.getRetrievalEval(),
      ]);
      setOverview(ov);
      setEvalData(ev);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load analytics");
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  return (
    <div className="min-h-screen pb-16 md:pb-0 text-foreground">
      <AppHeader user={user} onLogout={onLogout} />
      <main className="mx-auto max-w-[1320px] space-y-5 px-6 py-5 sm:px-10">
        <div className="space-y-1">
          <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight text-foreground">
            <BarChart3 className="h-6 w-6 text-primary" />
            Platform Analytics &amp; Research Evaluation
          </h1>
          <p className="text-sm text-muted-foreground">
            Live repository intelligence telemetry alongside reproducible Stage-1 retrieval benchmark results.
          </p>
        </div>

        {error && (
          <div className="flex items-start gap-2 rounded-lg border border-red-900/60 bg-red-950/40 px-4 py-3 text-sm text-red-300">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {loading ? (
          <Card className="border-border bg-card/75 p-6 text-sm text-muted-foreground">
            Loading analytics...
          </Card>
        ) : (
          <>
            {overview && (
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <Card className="border-border bg-card/90">
                  <CardHeader className="pb-2">
                    <CardDescription className="flex items-center gap-1.5 text-xs">
                      <GitFork className="h-3.5 w-3.5 text-primary" /> Indexed Repositories
                    </CardDescription>
                    <CardTitle className="text-2xl">
                      {overview.indexed_repositories_count} / {overview.repositories_count}
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="text-xs text-muted-foreground">
                    {overview.total_chunks} AST chunks • {overview.total_symbols} symbols
                  </CardContent>
                </Card>

                <Card className="border-border bg-card/90">
                  <CardHeader className="pb-2">
                    <CardDescription className="flex items-center gap-1.5 text-xs">
                      <Bug className="h-3.5 w-3.5 text-amber-400" /> Bugs &amp; Reviews
                    </CardDescription>
                    <CardTitle className="text-2xl">{overview.total_bugs}</CardTitle>
                  </CardHeader>
                  <CardContent className="text-xs text-muted-foreground">
                    {overview.total_reviews} code review comments • {overview.total_sessions} sessions
                  </CardContent>
                </Card>

                <Card className="border-border bg-card/90">
                  <CardHeader className="pb-2">
                    <CardDescription className="flex items-center gap-1.5 text-xs">
                      <FlaskConical className="h-3.5 w-3.5 text-emerald-400" /> Sandbox Pass Rate
                    </CardDescription>
                    <CardTitle className="text-2xl">{overview.test_pass_rate}%</CardTitle>
                  </CardHeader>
                  <CardContent className="text-xs text-muted-foreground">
                    {overview.total_executions} sandbox run(s) • {overview.total_tests} generated suite(s)
                  </CardContent>
                </Card>

                <Card className="border-border bg-card/90">
                  <CardHeader className="pb-2">
                    <CardDescription className="flex items-center gap-1.5 text-xs">
                      <Wrench className="h-3.5 w-3.5 text-primary" /> Patches &amp; Cost
                    </CardDescription>
                    <CardTitle className="text-2xl">
                      {overview.verified_patches} / {overview.total_patches}
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="text-xs text-muted-foreground">
                    {overview.total_tokens} tok • ${overview.total_cost_usd.toFixed(5)} • avg{" "}
                    {overview.avg_latency_ms} ms
                  </CardContent>
                </Card>
              </div>
            )}

            <div className="grid gap-6 lg:grid-cols-2">
              <Card className="border-border bg-card/90">
                <CardHeader>
                  <CardTitle className="text-base">Bug Findings by Severity</CardTitle>
                  <CardDescription>
                    Distribution across your connected repositories.
                  </CardDescription>
                </CardHeader>
                <CardContent className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={overview?.bugs_by_severity ?? []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
                      <XAxis dataKey="severity" stroke="#a1a1aa" fontSize={12} />
                      <YAxis stroke="#a1a1aa" fontSize={12} allowDecimals={false} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#09090b",
                          borderColor: "#27272a",
                          color: "#f4f4f5",
                        }}
                      />
                      <Bar dataKey="count" name="Findings" fill="#3B82F6" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>

              <Card className="border-border bg-card/90">
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle className="flex items-center gap-2 text-base">
                        <Layers className="h-4 w-4 text-emerald-400" />
                        Stage-1 Retrieval Evaluation
                      </CardTitle>
                      <CardDescription>
                        {evalData?.available
                          ? `${evalData.repository} (${evalData.commit_sha?.slice(0, 8)}) • ${evalData.num_queries} queries • ${evalData.embedding_model}`
                          : "Run research/evaluation/run_retrieval_eval.py to populate benchmark metrics."}
                      </CardDescription>
                    </div>
                    {evalData?.available && (
                      <Badge variant="success" className="gap-1">
                        <CheckCircle2 className="h-3 w-3" /> Measured
                      </Badge>
                    )}
                  </div>
                </CardHeader>
                <CardContent className="h-72">
                  {evalData?.available ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={evalData.systems}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
                        <XAxis dataKey="mode" stroke="#a1a1aa" fontSize={12} />
                        <YAxis stroke="#a1a1aa" fontSize={12} domain={[0, 1]} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "#09090b",
                            borderColor: "#27272a",
                            color: "#f4f4f5",
                          }}
                        />
                        <Legend />
                        <Bar
                          dataKey="precision_at_5"
                          name="Precision@5"
                          fill="#3B82F6"
                          radius={[4, 4, 0, 0]}
                        />
                        <Bar
                          dataKey="recall_at_10"
                          name="Recall@10"
                          fill="#10B981"
                          radius={[4, 4, 0, 0]}
                        />
                        <Bar dataKey="mrr" name="MRR" fill="#F59E0B" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  ) : (
                    <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
                      No saved retrieval evaluation results found.
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
