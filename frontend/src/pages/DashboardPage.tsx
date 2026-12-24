import { useState } from "react";
import {
  Activity,
  ArrowRight,
  Cpu,
  Database,
  RefreshCw,
  Server,
  UserCheck,
} from "lucide-react";
import { Link } from "react-router-dom";
import { AppHeader } from "@/components/layout/AppHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { HealthResponse, UserResponse } from "@/types/api";

interface DashboardPageProps {
  user: UserResponse | null;
  health: HealthResponse | null;
  healthError: string | null;
  onRefreshHealth: () => void;
  onLogout: () => void;
}

const ROADMAP_MODULES = [
  {
    id: "ingest",
    short: "Ingest",
    name: "GitHub OAuth & Repository Ingestion",
    phase: "Phase 2",
    detail: "Shallow git clone, .gitignore & secret filtering, 10-language detection.",
    to: "/repositories",
    ready: true,
  },
  {
    id: "ast",
    short: "AST + Graph",
    name: "Tree-sitter Parsing & Dependency Graph",
    phase: "Phase 3–4",
    detail: "Extracts functions/classes/imports into ChromaDB, BM25Plus, and NetworkX.",
    to: "/repositories",
    ready: true,
  },
  {
    id: "agents",
    short: "LangGraph",
    name: "7-Agent Autonomous Reasoning",
    phase: "Phase 5",
    detail: "BugDetection, Security, CodeReview, TestGen, and CodeRepair workflows.",
    to: "/repositories",
    ready: true,
  },
  {
    id: "sandbox",
    short: "Docker RO",
    name: "Isolated Verification Sandbox",
    phase: "Phase 6",
    detail: "Baseline vs. patched pytest execution in network-disabled containers.",
    to: "/repositories",
    ready: true,
  },
  {
    id: "eval",
    short: "Research",
    name: "SWE-bench & Retrieval Analytics",
    phase: "Phase 7–8",
    detail: "Precision@K, Recall@K, MRR benchmarks and Recharts telemetry.",
    to: "/analytics",
    ready: true,
  },
];

export function DashboardPage({
  user,
  health,
  healthError,
  onRefreshHealth,
  onLogout,
}: DashboardPageProps) {
  const [selectedStageId, setSelectedStageId] = useState<string>("ast");
  const selectedStage =
    ROADMAP_MODULES.find((m) => m.id === selectedStageId) ?? ROADMAP_MODULES[0];
  const isOnline = health?.status === "ok" && health?.database === "connected";

  return (
    <div className="min-h-screen pb-16 md:pb-0 text-foreground">
      <AppHeader user={user} onLogout={onLogout} />

      <main className="mx-auto max-w-[1320px] space-y-5 px-6 py-5 sm:px-10">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="font-display text-2xl font-semibold tracking-tight">
              System Control Center
            </h1>
            <p className="text-sm text-muted-foreground">
              Live FastAPI backend, PostgreSQL connectivity, and autonomous pipeline topology.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Link to="/repositories">
              <Button size="sm" className="gap-1.5">
                Open Repositories <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </Link>
            <Button variant="outline" size="sm" onClick={onRefreshHealth} className="gap-2">
              <RefreshCw className="h-3.5 w-3.5" /> Refresh Health
            </Button>
          </div>
        </div>

        {/* 3 Core Infrastructure Cards */}
        <div className="grid gap-4 md:grid-cols-3">
          <Card>
            <CardHeader className="pb-2">
              <div className="flex items-center justify-between">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <Server className="h-4 w-4 text-primary" /> Backend API
                </CardTitle>
                <Badge variant={health ? "success" : "danger"}>
                  {health ? health.status.toUpperCase() : "OFFLINE"}
                </Badge>
              </div>
              <CardDescription>FastAPI + Pydantic v2</CardDescription>
            </CardHeader>
            <CardContent className="space-y-1 font-mono text-xs text-muted-foreground">
              {health ? (
                <>
                  <div>Environment: {health.environment}</div>
                  <div>Python: {health.python_version}</div>
                </>
              ) : (
                <div className="text-rose-400">{healthError || "Unable to reach backend"}</div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <div className="flex items-center justify-between">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <Database className="h-4 w-4 text-primary" /> PostgreSQL
                </CardTitle>
                <Badge variant={health?.database === "connected" ? "success" : "danger"}>
                  {health?.database === "connected" ? "CONNECTED" : "DISCONNECTED"}
                </Badge>
              </div>
              <CardDescription>SQLAlchemy 2.0 + Alembic</CardDescription>
            </CardHeader>
            <CardContent className="font-mono text-xs text-muted-foreground">
              16 normalized tables provisioned via Alembic migrations.
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <div className="flex items-center justify-between">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <UserCheck className="h-4 w-4 text-primary" /> Session &amp; Auth
                </CardTitle>
                <Badge variant={user ? "success" : "secondary"}>
                  {user ? "AUTHENTICATED" : "GUEST"}
                </Badge>
              </div>
              <CardDescription>JWT + Argon2 + Fernet Ready</CardDescription>
            </CardHeader>
            <CardContent className="font-mono text-xs text-muted-foreground">
              {user ? (
                <div>
                  User: {user.email} (GitHub: {user.github_connected ? user.github_username : "Not linked"})
                </div>
              ) : (
                <div>Sign in to connect GitHub repositories and run ingestion.</div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Unique Interactive Illustration: Live Autonomous Pipeline Topology */}
        <Card className="relative overflow-hidden border-cyan-500/20">
          <span className="pointer-events-none absolute left-0 top-0 h-2.5 w-2.5 border-l-2 border-t-2 border-cyan-400/50" />
          <span className="pointer-events-none absolute right-0 top-0 h-2.5 w-2.5 border-r-2 border-t-2 border-cyan-400/50" />
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Cpu className="h-4 w-4 text-cyan-400" />
                <CardTitle>Autonomous Pipeline Topology</CardTitle>
              </div>
              <Badge variant={isOnline ? "success" : "warning"}>
                {isOnline ? "Telemetry: Nominal" : "Telemetry: Degraded"}
              </Badge>
            </div>
            <CardDescription>
              Interactive architecture map — select any stage node to inspect its capabilities and jump directly to it.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="rounded-lg border border-border bg-[#090B0E] p-3">
              <svg viewBox="0 0 920 120" className="h-28 w-full">
                {/* Connecting Pipeline Bus */}
                <line
                  x1="90"
                  y1="60"
                  x2="830"
                  y2="60"
                  stroke={isOnline ? "#22D3EE" : "#475569"}
                  strokeOpacity="0.35"
                  strokeWidth="2"
                  strokeDasharray="6 4"
                />

                {ROADMAP_MODULES.map((mod, idx) => {
                  const cx = 90 + idx * 185;
                  const active = selectedStageId === mod.id;
                  return (
                    <g
                      key={mod.id}
                      className="cursor-pointer"
                      onClick={() => setSelectedStageId(mod.id)}
                    >
                      <rect
                        x={cx - 72}
                        y="26"
                        width="144"
                        height="68"
                        rx="10"
                        fill={active ? "#121B29" : "#0F1218"}
                        stroke={active ? "#22D3EE" : "#263042"}
                        strokeWidth={active ? "2" : "1.2"}
                      />
                      <circle
                        cx={cx - 52}
                        cy="46"
                        r="4"
                        fill={mod.ready ? "#10B981" : "#64748B"}
                      />
                      <text
                        x={cx - 40}
                        y="50"
                        fill="#EEF2F6"
                        fontSize="12"
                        fontWeight="600"
                        fontFamily="Space Grotesk, sans-serif"
                      >
                        {mod.short}
                      </text>
                      <text
                        x={cx - 52}
                        y="74"
                        fill={active ? "#67E8F9" : "#94A3B8"}
                        fontSize="10.5"
                        fontFamily="JetBrains Mono, monospace"
                      >
                        {mod.phase}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-[#090B0E] px-4 py-3">
              <div className="space-y-0.5">
                <div className="flex items-center gap-2 text-sm font-semibold">
                  <Activity className="h-3.5 w-3.5 text-cyan-400" />
                  <span>{selectedStage.name}</span>
                  <Badge variant="default">{selectedStage.phase}</Badge>
                </div>
                <p className="text-xs text-muted-foreground">{selectedStage.detail}</p>
              </div>
              <Link to={selectedStage.to}>
                <Button size="sm" variant="outline" className="gap-1.5">
                  Open Module <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </Link>
            </div>

            {/* Compact Module Status Strip */}
            <div className="grid gap-2 sm:grid-cols-5">
              {ROADMAP_MODULES.map((mod) => (
                <button
                  key={mod.id}
                  type="button"
                  onClick={() => setSelectedStageId(mod.id)}
                  className={cn(
                    "flex items-center justify-between rounded-md border px-3 py-2 text-left text-xs transition-colors",
                    selectedStageId === mod.id
                      ? "border-cyan-400/50 bg-[#121B29] text-foreground"
                      : "border-border bg-card/60 text-muted-foreground hover:text-foreground",
                  )}
                >
                  <span className="truncate font-medium">{mod.short}</span>
                  <span className="ml-2 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-400" />
                </button>
              ))}
            </div>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
