import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { AlertTriangle, GitFork, Network, Radar, Route } from "lucide-react";
import { apiClient } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type {
  DependencyGraphResponse,
  DependencyPathResponse,
  GraphMetricsResponse,
  ImpactAnalysisResponse,
} from "@/types/api";

interface DependencyGraphPanelProps {
  repoId: string;
  indexed: boolean;
}

export function DependencyGraphPanel({ repoId, indexed }: DependencyGraphPanelProps) {
  const [scope, setScope] = useState<"file" | "symbol">("file");
  const [focusFile, setFocusFile] = useState("");
  const [graphData, setGraphData] = useState<DependencyGraphResponse | null>(null);
  const [metrics, setMetrics] = useState<GraphMetricsResponse | null>(null);
  const [impactTarget, setImpactTarget] = useState("");
  const [impactResult, setImpactResult] = useState<ImpactAnalysisResponse | null>(null);
  const [pathSource, setPathSource] = useState("");
  const [pathTarget, setPathTarget] = useState("");
  const [pathResult, setPathResult] = useState<DependencyPathResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const loadGraph = useCallback(async () => {
    if (!indexed) return;
    setLoading(true);
    setError(null);
    try {
      const [data, graphMetrics] = await Promise.all([
        apiClient.getDependencyGraph(repoId, {
          scope,
          focus: focusFile.trim() || undefined,
          depth: 2,
        }),
        apiClient.getGraphMetrics(repoId, 8),
      ]);
      setGraphData(data);
      setMetrics(graphMetrics);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dependency graph");
    } finally {
      setLoading(false);
    }
  }, [repoId, indexed, scope, focusFile]);

  useEffect(() => {
    void loadGraph();
  }, [loadGraph]);

  async function handleImpactSubmit(e: FormEvent) {
    e.preventDefault();
    if (!impactTarget.trim()) return;
    setError(null);
    try {
      const res = await apiClient.analyzeImpact(repoId, impactTarget.trim(), 2);
      setImpactResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impact analysis failed");
    }
  }

  async function handlePathSubmit(e: FormEvent) {
    e.preventDefault();
    if (!pathSource.trim() || !pathTarget.trim()) return;
    setError(null);
    try {
      const res = await apiClient.getDependencyPath(
        repoId,
        pathSource.trim(),
        pathTarget.trim(),
      );
      setPathResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Dependency path lookup failed");
    }
  }

  if (!indexed) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-sm text-muted-foreground">
          Run <strong>Index Repository</strong> above to generate the NetworkX dependency graph.
        </CardContent>
      </Card>
    );
  }

  const rfNodes: Node[] = (graphData?.nodes || []).map((n) => {
    const isFile = n.data.nodeType === "file";
    return {
      id: n.id,
      position: n.position,
      data: {
        label: isFile
          ? n.data.filePath || n.data.label
          : `${n.data.label} (${n.data.nodeType})`,
      },
      style: {
        background: isFile ? "#0f172a" : "#18181b",
        color: "#f4f4f5",
        border: isFile ? "1px solid #3b82f6" : "1px solid #3f3f46",
        borderRadius: "6px",
        padding: "8px 10px",
        fontSize: "11px",
        width: 220,
      },
    };
  });

  const rfEdges: Edge[] = (graphData?.edges || []).map((e) => ({
    id: e.id,
    source: e.source,
    target: e.target,
    label: e.label,
    markerEnd: { type: MarkerType.ArrowClosed },
    style: { stroke: e.label === "IMPORTS" ? "#3b82f6" : "#71717a" },
    labelStyle: { fill: "#a1a1aa", fontSize: 10 },
    labelBgStyle: { fill: "#09090b" },
  }));

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2 text-sm">
                <GitFork className="h-4 w-4 text-primary" /> Dependency Graph
              </CardTitle>
              <CardDescription>
                {graphData
                  ? `${graphData.total_nodes} total nodes · ${graphData.total_edges} total edges (showing ${rfNodes.length} nodes)`
                  : "Loading NetworkX dependency graph..."}
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                variant={scope === "file" ? "default" : "outline"}
                onClick={() => setScope("file")}
              >
                File Graph
              </Button>
              <Button
                size="sm"
                variant={scope === "symbol" ? "default" : "outline"}
                onClick={() => setScope("symbol")}
              >
                Symbol + File Graph
              </Button>
              <Input
                className="h-8 w-52"
                placeholder="Focus file path (optional)"
                value={focusFile}
                onChange={(e) => setFocusFile(e.target.value)}
              />
              <Button
                size="sm"
                variant="secondary"
                onClick={() => void loadGraph()}
                disabled={loading}
              >
                {loading ? "Loading..." : "Apply"}
              </Button>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {error && (
            <div className="mb-3 rounded-md border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
              {error}
            </div>
          )}
          <div className="h-[440px] w-full overflow-hidden rounded-md border border-border bg-zinc-950">
            <ReactFlow
              nodes={rfNodes}
              edges={rfEdges}
              fitView
              onNodeClick={(_event, node) => {
                const matched = graphData?.nodes.find((n) => n.id === node.id);
                const target = matched?.data.filePath || matched?.data.qualifiedName || node.id;
                setImpactTarget(target);
              }}
            >
              <Background color="#27272a" gap={18} />
              <Controls />
              <MiniMap nodeColor="#3b82f6" maskColor="rgba(9, 9, 11, 0.75)" />
            </ReactFlow>
          </div>
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <Radar className="h-4 w-4 text-primary" /> Impact Analysis
            </CardTitle>
            <CardDescription>
              Enter a file path or symbol (or click a graph node) to inspect downstream dependents.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <form onSubmit={handleImpactSubmit} className="flex gap-2">
              <Input
                placeholder="e.g. src/markupsafe/_native.py"
                value={impactTarget}
                onChange={(e) => setImpactTarget(e.target.value)}
              />
              <Button type="submit" size="sm">
                Analyze
              </Button>
            </form>

            {impactResult && (
              <div className="space-y-2 rounded-md border border-border bg-background p-3 text-xs">
                <div className="flex items-center gap-2">
                  <span className="font-medium">Target: {impactResult.target}</span>
                  <Badge variant={impactResult.found ? "success" : "warning"}>
                    {impactResult.found ? "Found in Graph" : "Not Found"}
                  </Badge>
                </div>
                {impactResult.found && (
                  <div className="flex flex-wrap gap-1.5">
                    {impactResult.affected_files.length === 0 ? (
                      <span className="text-muted-foreground">No downstream dependents.</span>
                    ) : (
                      impactResult.affected_files.map((af) => (
                        <Badge key={af.file_path} variant="secondary">
                          {af.file_path} (hop {af.distance})
                        </Badge>
                      ))
                    )}
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <Route className="h-4 w-4 text-primary" /> Shortest Dependency Path
            </CardTitle>
            <CardDescription>
              Trace how one module imports another through intermediate dependencies.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <form onSubmit={handlePathSubmit} className="flex flex-wrap gap-2">
              <Input
                className="min-w-[160px] flex-1"
                placeholder="From file (e.g. tests/test_escape.py)"
                value={pathSource}
                onChange={(e) => setPathSource(e.target.value)}
              />
              <Input
                className="min-w-[160px] flex-1"
                placeholder="To file (e.g. src/markupsafe/_native.py)"
                value={pathTarget}
                onChange={(e) => setPathTarget(e.target.value)}
              />
              <Button type="submit" size="sm">
                Trace
              </Button>
            </form>

            {pathResult && (
              <div className="space-y-1.5 rounded-md border border-border bg-background p-3 text-xs">
                <Badge variant={pathResult.connected ? "success" : "secondary"}>
                  {pathResult.connected ? `${pathResult.steps.length} hop path` : "No directed path"}
                </Badge>
                {pathResult.steps.map((step, i) => (
                  <div key={`${step.from_file}-${step.to_file}-${i}`} className="font-mono">
                    {step.from_file} <span className="text-primary">[{step.relationship}]→</span>{" "}
                    {step.to_file}
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {metrics && (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Network className="h-4 w-4 text-primary" /> Architectural Centrality &amp; Cycles
              </CardTitle>
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(metrics.edge_type_counts).map(([rel, cnt]) => (
                  <Badge key={rel} variant="secondary">
                    {rel}: {cnt}
                  </Badge>
                ))}
              </div>
            </div>
            <CardDescription>
              Top hub modules ranked by incoming imports &amp; PageRank centrality.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {metrics.circular_dependencies.length > 0 && (
              <div className="flex items-start gap-2 rounded-md border border-amber-500/40 bg-amber-500/10 p-2.5 text-amber-300">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <div>
                  Circular imports detected ({metrics.circular_dependencies.length}):{" "}
                  {metrics.circular_dependencies[0].join(" → ")}
                </div>
              </div>
            )}

            <div className="divide-y divide-border">
              {metrics.top_hub_files.map((hub) => (
                <div key={hub.file_path} className="flex items-center justify-between py-1.5">
                  <span className="font-mono">{hub.file_path}</span>
                  <span className="text-muted-foreground">
                    in: {hub.in_degree} · out: {hub.out_degree} · PR: {hub.pagerank.toFixed(4)}
                  </span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
