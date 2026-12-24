import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Cpu,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import { SiGithub } from "react-icons/si";

import { apiClient, setStoredToken } from "@/api/client";
import type { UserResponse } from "@/types/api";
import { StackMindMark } from "@/components/layout/AppHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

interface AuthPageProps {
  onAuthenticated: (user: UserResponse) => void;
}

type SecurityStageId = "session" | "vault" | "sandbox";

interface SecurityStage {
  id: SecurityStageId;
  code: string;
  title: string;
  summary: string;
  telemetry: string;
  detail: string;
}

const SECURITY_STAGES: SecurityStage[] = [
  {
    id: "session",
    code: "01",
    title: "JWT Session Gate",
    summary: "Short-lived bearer tokens with per-user repository isolation.",
    telemetry: "AUTH_PIPELINE // HS256 + USER_SCOPED_ACL",
    detail:
      "Every API request, RAG query, and dependency graph lookup is scoped to your authenticated user record.",
  },
  {
    id: "vault",
    code: "02",
    title: "Encrypted OAuth Vault",
    summary: "GitHub tokens encrypted at rest — never exposed to the browser.",
    telemetry: "CREDENTIAL_VAULT // FERNET_AT_REST + MIN_SCOPE",
    detail:
      "Connect public or private repositories inside the workspace using server-side OAuth token encryption.",
  },
  {
    id: "sandbox",
    code: "03",
    title: "Isolated Verification",
    summary: "Generated patches and tests run inside resource-capped Docker.",
    telemetry: "EXEC_SANDBOX // NO_HOST_EXEC + HUMAN_APPROVAL",
    detail:
      "Untrusted repository code never runs on the host; every AI repair requires explicit developer sign-off.",
  },
];

export function AuthPage({ onAuthenticated }: AuthPageProps) {
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [activeStage, setActiveStage] = useState<SecurityStageId>("session");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectedStage =
    SECURITY_STAGES.find((stage) => stage.id === activeStage) ?? SECURITY_STAGES[0];

  const handleModeChange = (nextMode: "login" | "register") => {
    setMode(nextMode);
    setError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (mode === "register") {
        await apiClient.register({ email, username, password });
      }
      const tokenResp = await apiClient.login({ email, password });
      setStoredToken(tokenResp.access_token);
      const user = await apiClient.getMe();
      onAuthenticated(user);
      navigate("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col text-foreground relative overflow-x-clip">
      {/* Top navigation bar matching Dot Dot LandingPage */}
      <header className="w-full border-b border-white/[0.06] bg-[#080a0d]/80 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1320px] items-center justify-between px-6 py-4 sm:px-10">
          <Link
            to="/"
            className="flex items-center gap-3 group focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#C8FF32] rounded-md"
          >
            <StackMindMark className="h-7 w-7 transition-transform duration-200 group-hover:scale-105" />
            <div className="flex items-baseline gap-2">
              <span className="font-display text-lg font-bold tracking-tight text-white">
                StackMind
              </span>
              <span className="hidden sm:inline font-mono text-[10px] uppercase tracking-widest text-[#8E98A8]">
                v1.0 // Auth
              </span>
            </div>
          </Link>

          <div className="flex items-center gap-3">
            <div className="hidden md:flex items-center gap-2 rounded-full border border-white/10 bg-[#0D1016] px-3 py-1 font-mono text-[11px] text-[#8E98A8]">
              <span className="h-1.5 w-1.5 rounded-full bg-[#C8FF32] shadow-[0_0_8px_#C8FF32]" />
              <span>AUTH_GATE // READY</span>
            </div>
            <Link
              to="/"
              className="inline-flex items-center gap-1.5 rounded-md border border-white/10 bg-[#0D1016] px-3 py-1.5 text-xs font-medium text-[#C5CCD6] transition-colors hover:border-[#22D3EE]/50 hover:text-white"
            >
              <ArrowLeft className="h-3.5 w-3.5 text-[#22D3EE]" />
              <span>Overview</span>
            </Link>
          </div>
        </div>
      </header>

      {/* Main full-viewport workspace */}
      <main className="flex-1 flex items-center py-8 lg:py-10">
        <div className="mx-auto grid w-full max-w-[1320px] grid-cols-1 items-stretch gap-6 px-6 sm:px-10 lg:grid-cols-12 lg:gap-8">
          {/* Right on desktop, first on mobile: Auth Console */}
          <section
            aria-label="Authentication form"
            className="order-1 lg:order-2 lg:col-span-5 flex flex-col justify-center"
          >
            <div className="relative rounded-xl border border-white/10 bg-[#0D1016]/95 p-6 sm:p-8 shadow-[0_24px_80px_rgba(0,0,0,0.65)] backdrop-blur-md">
              {/* Architectural corner reticles */}
              <span
                aria-hidden="true"
                className="pointer-events-none absolute -top-px -left-px h-3 w-3 border-t-2 border-l-2 border-[#C8FF32]"
              />
              <span
                aria-hidden="true"
                className="pointer-events-none absolute -top-px -right-px h-3 w-3 border-t-2 border-r-2 border-[#22D3EE]"
              />
              <span
                aria-hidden="true"
                className="pointer-events-none absolute -bottom-px -left-px h-3 w-3 border-b-2 border-l-2 border-[#22D3EE]"
              />
              <span
                aria-hidden="true"
                className="pointer-events-none absolute -bottom-px -right-px h-3 w-3 border-b-2 border-r-2 border-[#C8FF32]"
              />

              <div className="mb-6 flex items-start justify-between gap-4">
                <div>
                  <div className="mb-2 inline-flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-widest text-[#22D3EE]">
                    <Terminal className="h-3.5 w-3.5" />
                    <span>{mode === "login" ? "SESSION_LOGIN" : "WORKSPACE_SIGNUP"}</span>
                  </div>
                  <h1 className="font-display text-2xl font-bold tracking-tight text-white">
                    {mode === "login" ? "Access your workspace" : "Create developer account"}
                  </h1>
                  <p className="mt-1 text-xs leading-relaxed text-[#8E98A8]">
                    {mode === "login"
                      ? "Authenticate to inspect repositories, dependency graphs, and verified patches."
                      : "Provision a StackMind workspace for repository intelligence and automated repair."}
                  </p>
                </div>
              </div>

              {/* Segmented mode switcher */}
              <div
                role="tablist"
                aria-label="Authentication mode"
                className="mb-6 grid grid-cols-2 gap-1 rounded-lg border border-white/10 bg-[#080a0d] p-1"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={mode === "login"}
                  onClick={() => handleModeChange("login")}
                  className={`rounded-md px-3 py-2 text-xs font-medium transition-all ${
                    mode === "login"
                      ? "bg-[#141923] text-[#C8FF32] shadow-sm border border-[#C8FF32]/30"
                      : "text-[#8E98A8] hover:text-white border border-transparent"
                  }`}
                >
                  Sign in
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={mode === "register"}
                  onClick={() => handleModeChange("register")}
                  className={`rounded-md px-3 py-2 text-xs font-medium transition-all ${
                    mode === "register"
                      ? "bg-[#141923] text-[#C8FF32] shadow-sm border border-[#C8FF32]/30"
                      : "text-[#8E98A8] hover:text-white border border-transparent"
                  }`}
                >
                  Create account
                </button>
              </div>

              <form onSubmit={handleSubmit} className="space-y-4">
                <div className="space-y-1.5">
                  <label
                    htmlFor="email"
                    className="flex items-center justify-between text-xs font-medium text-[#C5CCD6]"
                  >
                    <span>Email address</span>
                    <span className="font-mono text-[10px] text-[#6B7280]">REQUIRED</span>
                  </label>
                  <Input
                    id="email"
                    type="email"
                    autoComplete="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="dev@stackmind.io"
                    className="h-10 border-white/10 bg-[#080a0d] text-sm text-white placeholder:text-[#556070] focus-visible:border-[#22D3EE] focus-visible:ring-[#22D3EE]/30"
                  />
                </div>

                {mode === "register" && (
                  <div className="space-y-1.5">
                    <label
                      htmlFor="username"
                      className="flex items-center justify-between text-xs font-medium text-[#C5CCD6]"
                    >
                      <span>Username</span>
                      <span className="font-mono text-[10px] text-[#6B7280]">MIN 3 CHARS</span>
                    </label>
                    <Input
                      id="username"
                      type="text"
                      autoComplete="username"
                      required
                      minLength={3}
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      placeholder="sourav-dev"
                      className="h-10 border-white/10 bg-[#080a0d] text-sm text-white placeholder:text-[#556070] focus-visible:border-[#22D3EE] focus-visible:ring-[#22D3EE]/30"
                    />
                  </div>
                )}

                <div className="space-y-1.5">
                  <label
                    htmlFor="password"
                    className="flex items-center justify-between text-xs font-medium text-[#C5CCD6]"
                  >
                    <span>Password</span>
                    <span className="font-mono text-[10px] text-[#6B7280]">MIN 8 CHARS</span>
                  </label>
                  <div className="relative">
                    <Input
                      id="password"
                      type={showPassword ? "text" : "password"}
                      autoComplete={mode === "login" ? "current-password" : "new-password"}
                      required
                      minLength={8}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••••••"
                      className="h-10 border-white/10 bg-[#080a0d] pr-10 text-sm text-white placeholder:text-[#556070] focus-visible:border-[#22D3EE] focus-visible:ring-[#22D3EE]/30"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      className="absolute inset-y-0 right-0 flex items-center px-3 text-[#8E98A8] transition-colors hover:text-white focus-visible:outline-none focus-visible:text-[#C8FF32]"
                    >
                      {showPassword ? (
                        <EyeOff className="h-4 w-4" />
                      ) : (
                        <Eye className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                </div>

                {error && (
                  <div
                    role="alert"
                    className="flex items-start gap-2.5 rounded-lg border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300"
                  >
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
                    <span>{error}</span>
                  </div>
                )}

                <Button
                  type="submit"
                  disabled={loading}
                  className="mt-2 h-10 w-full font-semibold shadow-[0_0_24px_rgba(200,255,50,0.18)]"
                >
                  <span>
                    {loading
                      ? mode === "login"
                        ? "Authenticating..."
                        : "Creating workspace..."
                      : mode === "login"
                        ? "Sign in to StackMind"
                        : "Create workspace account"}
                  </span>
                  <ArrowRight className="ml-2 h-4 w-4" />
                </Button>
              </form>

              {/* GitHub OAuth note */}
              <div className="mt-6 border-t border-white/10 pt-4">
                <div className="flex items-center justify-between gap-3 rounded-lg border border-white/[0.07] bg-[#080a0d]/80 px-3.5 py-2.5">
                  <div className="flex items-center gap-2.5">
                    <SiGithub className="h-4 w-4 text-[#C8FF32] shrink-0" />
                    <p className="text-[11px] leading-snug text-[#8E98A8]">
                      GitHub OAuth &amp; private repo access are configured inside{" "}
                      <span className="font-mono text-[#C5CCD6]">/repositories</span> after sign-in.
                    </p>
                  </div>
                  <Lock className="h-3.5 w-3.5 text-[#22D3EE] shrink-0" />
                </div>
              </div>
            </div>
          </section>

          {/* Left on desktop, second on mobile: Architectural Security & Intelligence Preview */}
          <section
            aria-label="StackMind security and intelligence architecture"
            className="order-2 lg:order-1 lg:col-span-7 flex flex-col justify-between rounded-xl border border-white/10 bg-[#0D1016]/85 p-6 sm:p-8 relative overflow-hidden backdrop-blur-md"
          >
            {/* Subtle radial cyber glow */}
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -top-24 -right-24 h-64 w-64 rounded-full bg-[#22D3EE]/10 blur-3xl"
            />
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -bottom-24 -left-24 h-64 w-64 rounded-full bg-[#C8FF32]/10 blur-3xl"
            />

            <div className="relative z-10">
              <div className="mb-4 flex flex-wrap items-center gap-2">
                <Badge
                  variant="secondary"
                  className="border-[#C8FF32]/40 bg-[#C8FF32]/10 font-mono text-[10px] uppercase tracking-widest text-[#C8FF32]"
                >
                  Dot Dot Engineering Studio
                </Badge>
                <Badge
                  variant="secondary"
                  className="border-white/10 bg-[#080a0d] font-mono text-[10px] text-[#8E98A8]"
                >
                  AST + NetworkX + Hybrid RAG
                </Badge>
              </div>

              <h2 className="font-display text-3xl font-bold tracking-tight text-white sm:text-4xl leading-[1.12]">
                Repository intelligence with{" "}
                <span className="text-[#C8FF32]">verified execution.</span>
              </h2>
              <p className="mt-3 max-w-xl text-sm leading-relaxed text-[#9AA5B5]">
                StackMind maps full codebases across AST symbols, dependency graphs, and hybrid
                retrieval—then validates every proposed patch inside an isolated Docker sandbox.
              </p>

              {/* Interactive architecture pipeline nodes */}
              <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-3">
                {SECURITY_STAGES.map((stage) => {
                  const isActive = stage.id === activeStage;
                  return (
                    <button
                      key={stage.id}
                      type="button"
                      onClick={() => setActiveStage(stage.id)}
                      className={`group text-left rounded-lg border p-3.5 transition-all focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#C8FF32] ${
                        isActive
                          ? "border-[#C8FF32]/50 bg-[#131822] shadow-[0_0_24px_rgba(200,255,50,0.08)]"
                          : "border-white/10 bg-[#080a0d]/80 hover:border-[#22D3EE]/40 hover:bg-[#11151E]"
                      }`}
                    >
                      <div className="mb-2 flex items-center justify-between">
                        <span
                          className={`font-mono text-[11px] font-semibold ${
                            isActive ? "text-[#C8FF32]" : "text-[#22D3EE]"
                          }`}
                        >
                          [{stage.code}]
                        </span>
                        <CheckCircle2
                          className={`h-3.5 w-3.5 transition-colors ${
                            isActive ? "text-[#C8FF32]" : "text-[#4B5563] group-hover:text-[#8E98A8]"
                          }`}
                        />
                      </div>
                      <div className="text-xs font-semibold text-white">{stage.title}</div>
                      <p className="mt-1 text-[11px] leading-relaxed text-[#8E98A8]">
                        {stage.summary}
                      </p>
                    </button>
                  );
                })}
              </div>

              {/* Active node live telemetry readout */}
              <div className="mt-4 rounded-lg border border-white/10 bg-[#080a0d] p-4 font-mono">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-2.5">
                  <span className="text-[11px] text-[#22D3EE]">{selectedStage.telemetry}</span>
                  <span className="inline-flex items-center gap-1.5 text-[10px] text-[#C8FF32]">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#C8FF32]" />
                    ACTIVE_GUARD
                  </span>
                </div>
                <p className="mt-2.5 font-sans text-xs leading-relaxed text-[#C5CCD6]">
                  {selectedStage.detail}
                </p>
              </div>
            </div>

            {/* Bottom verification metrics strip */}
            <div className="relative z-10 mt-6 grid grid-cols-1 gap-3 border-t border-white/10 pt-5 sm:grid-cols-3">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-md border border-white/10 bg-[#080a0d] text-[#C8FF32]">
                  <KeyRound className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-xs font-medium text-white">Scoped JWT Auth</div>
                  <div className="font-mono text-[10px] text-[#8E98A8]">Per-user isolation</div>
                </div>
              </div>

              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-md border border-white/10 bg-[#080a0d] text-[#22D3EE]">
                  <ShieldCheck className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-xs font-medium text-white">Encrypted Tokens</div>
                  <div className="font-mono text-[10px] text-[#8E98A8]">Server-side vault</div>
                </div>
              </div>

              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-md border border-white/10 bg-[#080a0d] text-[#C8FF32]">
                  <Cpu className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-xs font-medium text-white">Docker Sandbox</div>
                  <div className="font-mono text-[10px] text-[#8E98A8]">Verified patches only</div>
                </div>
              </div>
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
