import { useEffect, useState } from "react";
import {
  ArrowRight,
  Bot,
  Bug,
  CheckCircle2,
  Cpu,
  GitCommit,
  Layers,
  ShieldCheck,
  Terminal,
  X,
} from "lucide-react";
import { SiGithub } from "react-icons/si";
import { Link, useNavigate } from "react-router-dom";
import { apiClient, getStoredToken } from "@/api/client";
import { StackMindMark } from "@/components/layout/AppHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { HealthResponse } from "@/types/api";

interface LandingPageProps {
  health: HealthResponse | null;
  healthError: string | null;
}

type WorkbenchStage = "graph" | "agents" | "sandbox";

const STAGES: {
  id: WorkbenchStage;
  step: string;
  label: string;
  summary: string;
}[] = [
  {
    id: "graph",
    step: "01",
    label: "AST & Dependency Graph",
    summary: "Tree-sitter parsing + NetworkX impact traversal across modules, classes, and calls.",
  },
  {
    id: "agents",
    step: "02",
    label: "Hybrid RAG & LangGraph Agents",
    summary: "BM25 + dense embeddings + graph expansion feeding evidence-backed bug & patch agents.",
  },
  {
    id: "sandbox",
    step: "03",
    label: "Isolated Docker Verification",
    summary: "Baseline vs. patched pytest execution in network-disabled, read-only containers.",
  },
];

const RETRIEVAL_BENCHMARK = [
  { name: "Vector RAG (Baseline)", p5: 40.8, color: "bg-slate-500" },
  { name: "BM25 + Vector Hybrid", p5: 42.1, color: "bg-amber-400" },
  { name: "Dependency-Aware Hybrid", p5: 69.6, color: "bg-gradient-to-r from-[#C8FF32] to-cyan-400" },
];

function randomRoamTarget() {
  return {
    x: Math.round(6 + Math.random() * 84),
    y: Math.round(10 + Math.random() * 76),
    rotate: Math.round(-25 + Math.random() * 50),
  };
}

export function LandingPage({ health, healthError }: LandingPageProps) {
  const navigate = useNavigate();
  const [activeStage, setActiveStage] = useState<WorkbenchStage>("graph");
  const [selectedNode, setSelectedNode] = useState<string>("src/markupsafe/__init__.py");

  // Randomly roaming GitHub icon state
  const [roamPos, setRoamPos] = useState(() => ({ x: 82, y: 18, rotate: 12 }));
  const [roamPaused, setRoamPaused] = useState(false);
  const [githubPromptOpen, setGithubPromptOpen] = useState(false);
  const [githubPromptError, setGithubPromptError] = useState<string | null>(null);
  const [checkingGithub, setCheckingGithub] = useState(false);

  useEffect(() => {
    if (roamPaused) return;
    const timer = window.setInterval(() => {
      setRoamPos(randomRoamTarget());
    }, 2600);
    return () => window.clearInterval(timer);
  }, [roamPaused]);

  async function handleRoamingGithubClick() {
    setCheckingGithub(true);
    setGithubPromptError(null);
    const token = getStoredToken();
    if (!token) {
      setCheckingGithub(false);
      setGithubPromptOpen(true);
      return;
    }
    try {
      const account = await apiClient.getGitHubAccount();
      if (account.connected) {
        navigate("/repositories");
      } else {
        setGithubPromptOpen(true);
      }
    } catch {
      setGithubPromptOpen(true);
    } finally {
      setCheckingGithub(false);
    }
  }

  async function handleConnectGithubNow() {
    setGithubPromptError(null);
    const token = getStoredToken();
    if (!token) {
      navigate("/auth");
      return;
    }
    try {
      const res = await apiClient.getGitHubConnectUrl();
      window.location.href = res.authorize_url;
    } catch (err) {
      setGithubPromptError(
        err instanceof Error
          ? `${err.message} — redirecting to Repositories to connect via URL.`
          : "GitHub OAuth not configured; use public URL ingestion on Repositories.",
      );
      window.setTimeout(() => navigate("/repositories"), 1200);
    }
  }

  const isHealthy = health?.status === "ok" && health?.database?.toLowerCase() === "connected";

  return (
    <div className="relative flex min-h-screen flex-col overflow-x-hidden text-foreground lg:h-screen lg:overflow-hidden">
      {/* Randomly Roaming Clickable GitHub Icon (no antennae/legs) */}
      <button
        type="button"
        onClick={() => void handleRoamingGithubClick()}
        onMouseEnter={() => setRoamPaused(true)}
        onMouseLeave={() => setRoamPaused(false)}
        title="Click to open or connect your GitHub account"
        aria-label="Connect GitHub"
        style={{
          transform: `translate(${roamPos.x}vw, ${roamPos.y}vh) rotate(${roamPos.rotate}deg)`,
          transition: "transform 2.4s cubic-bezier(0.22, 1, 0.36, 1)",
        }}
        className="fixed left-0 top-0 z-30 hidden h-9 w-9 items-center justify-center rounded-full border border-[#C8FF32]/60 bg-[#0D1117]/90 text-[#C8FF32] shadow-[0_0_18px_rgba(200,255,50,0.38)] hover:scale-110 hover:border-cyan-400 hover:text-cyan-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#C8FF32] sm:flex motion-reduce:hidden"
      >
        <SiGithub className="h-4 w-4" />
      </button>

      {/* Connect GitHub Prompt Modal if clicked when not connected */}
      {githubPromptOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 px-4 backdrop-blur-sm">
          <div className="relative w-full max-w-md rounded-xl border border-[#C8FF32]/40 bg-[#0D1117] p-6 shadow-[0_0_36px_rgba(200,255,50,0.16)]">
            <button
              type="button"
              onClick={() => setGithubPromptOpen(false)}
              aria-label="Close prompt"
              className="absolute right-4 top-4 text-muted-foreground hover:text-foreground"
            >
              <X className="h-4 w-4" />
            </button>
            <div className="mb-3 flex items-center gap-2.5">
              <span className="flex h-9 w-9 items-center justify-center rounded-lg border border-[#C8FF32]/40 bg-[#C8FF32]/10 text-[#C8FF32]">
                <SiGithub className="h-5 w-5" />
              </span>
              <div>
                <h3 className="font-display text-base font-semibold">Connect Your GitHub</h3>
                <p className="text-xs text-muted-foreground">
                  {getStoredToken()
                    ? "Your account is signed in, but GitHub is not linked yet."
                    : "Sign in first to connect your GitHub repositories."}
                </p>
              </div>
            </div>
            {githubPromptError && (
              <p className="mb-3 rounded border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-300">
                {githubPromptError}
              </p>
            )}
            <div className="flex flex-wrap items-center justify-end gap-2 pt-2">
              <Button size="sm" variant="outline" onClick={() => navigate("/repositories")}>
                Open Repositories
              </Button>
              <Button
                size="sm"
                disabled={checkingGithub}
                onClick={() => void handleConnectGithubNow()}
                className="gap-1.5"
              >
                <SiGithub className="h-3.5 w-3.5" />
                {getStoredToken() ? "Connect GitHub Now" : "Sign In & Connect GitHub"}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Top Architectural Bar */}
      <header className="sticky top-0 z-40 h-14 shrink-0 border-b border-border bg-[#080A0D]/90 backdrop-blur-md">
        <div className="mx-auto flex h-full max-w-[1320px] items-center justify-between gap-4 px-6 sm:px-10">
          <div className="flex items-center gap-6">
            <Link to="/" className="flex items-center gap-2.5">
              <span className="flex h-8 w-8 items-center justify-center rounded-md border border-[#C8FF32]/40 bg-[#0F1218] shadow-[0_0_12px_rgba(200,255,50,0.14)]">
                <StackMindMark className="h-4 w-4" />
              </span>
              <span className="font-display text-base font-semibold tracking-tight">StackMind</span>
            </Link>
            <nav className="hidden items-center gap-5 text-sm text-muted-foreground md:flex">
              <Link to="/dashboard" className="transition-colors hover:text-[#C8FF32]">
                Workspace
              </Link>
              <Link to="/repositories" className="transition-colors hover:text-[#C8FF32]">
                Repositories
              </Link>
              <Link to="/analytics" className="transition-colors hover:text-[#C8FF32]">
                Analytics
              </Link>
            </nav>
          </div>

          <div className="flex items-center gap-3">
            <span
              className={cn(
                "hidden items-center gap-2 rounded-md border px-2.5 py-1 font-mono text-[11px] sm:inline-flex",
                isHealthy
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : "border-rose-500/30 bg-rose-500/10 text-rose-300",
              )}
            >
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  isHealthy ? "bg-emerald-400 shadow-[0_0_8px_#34d399]" : "bg-rose-400",
                )}
              />
              {health ? `API & PostgreSQL: ${health.database}` : `Offline${healthError ? `: ${healthError}` : ""}`}
            </span>
            <Link to="/auth">
              <Button size="sm" className="gap-1.5">
                Launch Studio <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </Link>
          </div>
        </div>
      </header>

      {/* Fit-to-Screen Hero & Benchmark Grid */}
      <main className="mx-auto flex w-full max-w-[1320px] flex-1 flex-col justify-between gap-4 px-6 py-4 sm:px-10 lg:py-5">
        <div className="grid flex-1 items-center gap-6 lg:grid-cols-12 lg:gap-8">
          {/* Left Narrative + Interactive Stage Switcher */}
          <div className="space-y-3.5 lg:col-span-5">
            <div className="inline-flex items-center gap-2 rounded-md border border-[#C8FF32]/35 bg-[#0F1218] px-3 py-1 font-mono text-[11px] text-[#C8FF32]">
              <Cpu className="h-3.5 w-3.5" />
              Autonomous Repository Intelligence
            </div>

            <div className="space-y-2">
              <h1 className="font-display text-3xl font-bold tracking-tight text-foreground sm:text-4xl lg:text-[38px] lg:leading-[1.1]">
                Repository-level code understanding, bug localization, and{" "}
                <span className="bg-gradient-to-r from-[#C8FF32] to-cyan-300 bg-clip-text text-transparent">
                  verified repair.
                </span>
              </h1>
              <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
                StackMind parses full GitHub repositories into AST symbols and NetworkX dependency
                graphs, locates root causes with Hybrid RAG, and proves every patch inside an
                isolated Docker sandbox.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <Link to="/auth">
                <Button className="gap-2">
                  <SiGithub className="h-4 w-4" />
                  Connect GitHub Repository
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
              <Link to="/dashboard">
                <Button variant="outline">Open Dashboard</Button>
              </Link>
            </div>

            {/* Interactive 3-Stage Architecture Selector */}
            <div className="space-y-1.5 pt-1">
              <div className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                Inspect Execution Pipeline
              </div>
              <div className="space-y-1.5">
                {STAGES.map((stage) => {
                  const active = activeStage === stage.id;
                  return (
                    <button
                      key={stage.id}
                      type="button"
                      onClick={() => setActiveStage(stage.id)}
                      className={cn(
                        "w-full rounded-lg border px-3.5 py-2 text-left transition-all",
                        active
                          ? "border-[#C8FF32]/55 bg-[#12171E] shadow-[0_0_16px_rgba(200,255,50,0.08)]"
                          : "border-border bg-[#0F1218]/80 hover:border-cyan-400/40 hover:bg-[#131822]",
                      )}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="flex items-center gap-2 text-xs font-semibold text-foreground sm:text-sm">
                          <span
                            className={cn(
                              "font-mono text-xs",
                              active ? "text-[#C8FF32]" : "text-muted-foreground",
                            )}
                          >
                            {stage.step}
                          </span>
                          {stage.label}
                        </span>
                        {active && (
                          <span className="font-mono text-[10px] text-[#C8FF32]">● ACTIVE</span>
                        )}
                      </div>
                      <p className="mt-0.5 text-[11px] text-muted-foreground">{stage.summary}</p>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Right Live Interactive Product Workbench w/ Cyberpunk HUD Reticles */}
          <div className="lg:col-span-7">
            <div className="relative overflow-hidden rounded-xl border border-cyan-400/30 bg-[#0D1016] shadow-[0_0_40px_rgba(200,255,50,0.06)]">
              <span className="pointer-events-none absolute left-0 top-0 h-3 w-3 border-l-2 border-t-2 border-[#C8FF32]" />
              <span className="pointer-events-none absolute right-0 top-0 h-3 w-3 border-r-2 border-t-2 border-cyan-400" />
              <span className="pointer-events-none absolute bottom-0 left-0 h-3 w-3 border-b-2 border-l-2 border-cyan-400" />
              <span className="pointer-events-none absolute bottom-0 right-0 h-3 w-3 border-b-2 border-r-2 border-[#C8FF32]" />

              {/* Workbench Window Chrome */}
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-[#11151E] px-4 py-2">
                <div className="flex items-center gap-2 font-mono text-xs text-muted-foreground">
                  <GitCommit className="h-3.5 w-3.5 text-[#C8FF32]" />
                  <span className="text-foreground">pallets/markupsafe</span>
                  <span className="rounded bg-secondary px-1.5 py-0.5 text-[11px] text-cyan-300">
                    4e11127
                  </span>
                </div>
                <div className="flex items-center gap-1.5">
                  <Badge variant="default">129 AST Chunks</Badge>
                  <Badge variant="secondary">479 Symbols</Badge>
                </div>
              </div>

              {/* Dynamic Stage Content */}
              <div className="p-4">
                {activeStage === "graph" && (
                  <div className="space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-medium text-muted-foreground">
                        Interactive Dependency Graph — click a module node to trace impact
                      </span>
                      <Badge variant="success">128 nodes • 194 edges</Badge>
                    </div>

                    <div className="rounded-lg border border-border bg-[#090B0E] p-2.5">
                      <svg viewBox="0 0 640 190" className="h-44 w-full">
                        <defs>
                          <filter id="cyberGlow" x="-20%" y="-20%" width="140%" height="140%">
                            <feGaussianBlur stdDeviation="2.5" result="blur" />
                            <feMerge>
                              <feMergeNode in="blur" />
                              <feMergeNode in="SourceGraphic" />
                            </feMerge>
                          </filter>
                        </defs>

                        <path
                          d="M180 95 C240 95, 250 45, 315 45"
                          fill="none"
                          stroke={selectedNode === "src/markupsafe/_native.py" ? "#C8FF32" : "#2D3646"}
                          strokeWidth="2"
                          filter={selectedNode === "src/markupsafe/_native.py" ? "url(#cyberGlow)" : undefined}
                        />
                        <path
                          d="M180 95 C240 95, 250 145, 315 145"
                          fill="none"
                          stroke={selectedNode === "tests/test_escape.py" ? "#22D3EE" : "#2D3646"}
                          strokeWidth="2"
                          filter={selectedNode === "tests/test_escape.py" ? "url(#cyberGlow)" : undefined}
                        />
                        <path
                          d="M490 45 C535 45, 535 145, 490 145"
                          fill="none"
                          stroke="#C8FF32"
                          strokeOpacity="0.35"
                          strokeWidth="1.5"
                          strokeDasharray="4 4"
                        />

                        <g
                          className="cursor-pointer"
                          onClick={() => setSelectedNode("src/markupsafe/__init__.py")}
                        >
                          <rect
                            x="18"
                            y="67"
                            width="162"
                            height="56"
                            rx="8"
                            fill="#121824"
                            stroke={selectedNode === "src/markupsafe/__init__.py" ? "#C8FF32" : "#263042"}
                            strokeWidth="1.8"
                          />
                          <text x="32" y="90" fill="#EEF2F6" fontSize="11.5" fontFamily="JetBrains Mono">
                            __init__.py
                          </text>
                          <text x="32" y="109" fill="#C8FF32" fontSize="10" fontFamily="JetBrains Mono">
                            PageRank 0.16 • Hub
                          </text>
                        </g>

                        <g
                          className="cursor-pointer"
                          onClick={() => setSelectedNode("src/markupsafe/_native.py")}
                        >
                          <rect
                            x="315"
                            y="17"
                            width="175"
                            height="56"
                            rx="8"
                            fill="#121824"
                            stroke={selectedNode === "src/markupsafe/_native.py" ? "#C8FF32" : "#263042"}
                            strokeWidth="1.8"
                          />
                          <text x="329" y="40" fill="#EEF2F6" fontSize="11.5" fontFamily="JetBrains Mono">
                            _native.py
                          </text>
                          <text x="329" y="59" fill="#F59E0B" fontSize="10" fontFamily="JetBrains Mono">
                            IMPORTS • _escape_inner
                          </text>
                        </g>

                        <g
                          className="cursor-pointer"
                          onClick={() => setSelectedNode("tests/test_escape.py")}
                        >
                          <rect
                            x="315"
                            y="117"
                            width="175"
                            height="56"
                            rx="8"
                            fill="#121824"
                            stroke={selectedNode === "tests/test_escape.py" ? "#22D3EE" : "#263042"}
                            strokeWidth="1.8"
                          />
                          <text x="329" y="140" fill="#EEF2F6" fontSize="11.5" fontFamily="JetBrains Mono">
                            test_escape.py
                          </text>
                          <text x="329" y="159" fill="#22D3EE" fontSize="10" fontFamily="JetBrains Mono">
                            Hop 2 • 12 pytest cases
                          </text>
                        </g>

                        <g>
                          <rect
                            x="518"
                            y="77"
                            width="106"
                            height="36"
                            rx="6"
                            fill="#0E1722"
                            stroke="#C8FF32"
                            strokeOpacity="0.45"
                          />
                          <text x="530" y="99" fill="#C8FF32" fontSize="10" fontFamily="JetBrains Mono">
                            2-Hop Impact
                          </text>
                        </g>
                      </svg>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-[#090B0E] px-3.5 py-2 font-mono text-xs">
                      <span className="text-muted-foreground">
                        Selected: <strong className="text-foreground">{selectedNode}</strong>
                      </span>
                      <span className="text-[#C8FF32]">Blast radius mapped</span>
                    </div>
                  </div>
                )}

                {activeStage === "agents" && (
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
                        <Bug className="h-3.5 w-3.5 text-amber-400" />
                        LangGraph Evidence-Backed Bug Finding &amp; Minimal Patch
                      </span>
                      <Badge variant="warning">Human Approval Gate</Badge>
                    </div>

                    <div className="rounded-lg border border-border bg-[#090B0E] p-3.5 font-mono text-xs">
                      <div className="mb-2 flex items-center justify-between text-muted-foreground">
                        <span>app/runner.py:4-6</span>
                        <span className="text-amber-300">confirmed • high</span>
                      </div>
                      <div className="space-y-1 rounded border border-border bg-[#0D1016] p-2.5">
                        <div className="text-rose-400">- def run_cmd(arg, cache=[]):</div>
                        <div className="text-rose-400">
                          - &nbsp;&nbsp;return subprocess.run(&quot;echo &quot; + arg, shell=True)
                        </div>
                        <div className="text-emerald-400">+ def run_cmd(arg, cache=None):</div>
                        <div className="text-emerald-400">
                          + &nbsp;&nbsp;return subprocess.run([&quot;echo&quot;, arg], shell=False, check=True)
                        </div>
                      </div>
                    </div>

                    <div className="grid grid-cols-3 gap-2 text-center font-mono text-[11px]">
                      <div className="rounded border border-border bg-[#090B0E] p-2">
                        <div className="text-muted-foreground">1. ContextRetriever</div>
                        <div className="text-cyan-400">24ms</div>
                      </div>
                      <div className="rounded border border-border bg-[#090B0E] p-2">
                        <div className="text-muted-foreground">2. StaticAnalyzer</div>
                        <div className="text-amber-300">13ms</div>
                      </div>
                      <div className="rounded border border-border bg-[#090B0E] p-2">
                        <div className="text-muted-foreground">3. CodeRepairAgent</div>
                        <div className="text-[#C8FF32]">pending_review</div>
                      </div>
                    </div>
                  </div>
                )}

                {activeStage === "sandbox" && (
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
                        <Terminal className="h-3.5 w-3.5 text-[#C8FF32]" />
                        stackmind-sandbox-python:latest — Isolated Execution
                      </span>
                      <Badge variant="success">0 Regressions</Badge>
                    </div>

                    <div className="rounded-lg border border-border bg-[#090B0E] p-3.5 font-mono text-xs leading-relaxed">
                      <div className="text-muted-foreground">
                        $ docker run --rm --network none --read-only --user 1000:1000 pytest -q
                      </div>
                      <div className="mt-2 text-rose-400">
                        [baseline] tests/test_calc.py::test_add FAILED (exit 1)
                      </div>
                      <div className="text-cyan-400">
                        [git apply] Applying human-approved patch to temp snapshot...
                      </div>
                      <div className="text-[#C8FF32]">
                        [patched] 12 passed, 12 skipped in 0.01s (exit 0 • 2111ms)
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2 font-mono text-[11px] text-muted-foreground">
                      <span className="rounded border border-border bg-[#090B0E] px-2 py-1">
                        --network none
                      </span>
                      <span className="rounded border border-border bg-[#090B0E] px-2 py-1">
                        --read-only
                      </span>
                      <span className="rounded border border-border bg-[#090B0E] px-2 py-1">
                        --cap-drop ALL
                      </span>
                      <span className="rounded border border-border bg-[#090B0E] px-2 py-1">
                        --pids-limit 64
                      </span>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Compact Benchmark & Capabilities Band — fits inside 100vh on desktop */}
        <section className="grid shrink-0 gap-3 border-t border-border pt-3.5 lg:grid-cols-12">
          <div className="rounded-xl border border-border bg-[#0F1218] p-3.5 lg:col-span-5">
            <div className="mb-2 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Layers className="h-3.5 w-3.5 text-[#C8FF32]" />
                <h3 className="font-display text-xs font-semibold uppercase tracking-wide">
                  Measured Retrieval Precision@5
                </h3>
              </div>
              <Badge variant="default">pallets/markupsafe</Badge>
            </div>
            <div className="space-y-1.5">
              {RETRIEVAL_BENCHMARK.map((item) => (
                <div key={item.name} className="space-y-0.5">
                  <div className="flex justify-between text-[11px]">
                    <span className="text-foreground">{item.name}</span>
                    <span className="font-mono text-muted-foreground">{item.p5}%</span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-[#1A202C]">
                    <div
                      className={cn("h-full rounded-full", item.color)}
                      style={{ width: `${item.p5}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-3 lg:col-span-7">
            <div className="rounded-xl border border-border bg-[#0F1218] p-3.5">
              <Bot className="mb-1.5 h-4 w-4 text-cyan-400" />
              <h3 className="font-display text-xs font-semibold">7-Agent LangGraph</h3>
              <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground">
                Deterministic AST &amp; graph tools run before every LLM call to eliminate hallucinated paths.
              </p>
            </div>
            <div className="rounded-xl border border-border bg-[#0F1218] p-3.5">
              <CheckCircle2 className="mb-1.5 h-4 w-4 text-[#C8FF32]" />
              <h3 className="font-display text-xs font-semibold">Human-in-the-Loop</h3>
              <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground">
                Proposed patches require explicit developer approval before entering Docker verification.
              </p>
            </div>
            <div className="rounded-xl border border-border bg-[#0F1218] p-3.5">
              <ShieldCheck className="mb-1.5 h-4 w-4 text-amber-400" />
              <h3 className="font-display text-xs font-semibold">Full Observability</h3>
              <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground">
                Every session logs commit SHA, retrieval config, token count, latency, and USD cost.
              </p>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
