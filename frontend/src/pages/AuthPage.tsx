import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertCircle, ArrowLeft, Eye, EyeOff } from "lucide-react";
import { SiGithub } from "react-icons/si";

import { apiClient, setStoredToken } from "@/api/client";
import { StackMindMark } from "@/components/layout/AppHeader";
import type { UserResponse } from "@/types/api";

interface AuthPageProps {
  onAuthenticated: (user: UserResponse) => void;
}

const ORBITAL_NODES = [
  { cx: 740, cy: 400, label: "auth.py", color: "#22D3EE" },
  { cx: 570, cy: 694, label: "api.ts", color: "#C8FF32" },
  { cx: 230, cy: 694, label: "models.py", color: "#22D3EE" },
  { cx: 60, cy: 400, label: "security.py", color: "#C8FF32" },
  { cx: 230, cy: 106, label: "database.py", color: "#22D3EE" },
  { cx: 570, cy: 106, label: "LoginPage.tsx", color: "#C8FF32" },
];

export function AuthPage({ onAuthenticated }: AuthPageProps) {
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [githubNote, setGithubNote] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleModeToggle = () => {
    setMode((prev) => (prev === "login" ? "register" : "login"));
    setError(null);
    setGithubNote(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setGithubNote(false);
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
    <div className="relative flex min-h-screen w-full items-center justify-center overflow-hidden text-[#EEF2F6]">
      {/* Concentric orbital rings rotating in alternate directions, synced to Dot Dot palette */}
      <svg
        viewBox="0 0 800 800"
        aria-hidden="true"
        fill="none"
        className="pointer-events-none absolute left-1/2 top-1/2 h-[640px] w-[640px] -translate-x-1/2 -translate-y-1/2 sm:h-[820px] sm:w-[820px] lg:h-[900px] lg:w-[900px]"
      >
        {/* Ring 1 (outer dotted): Clockwise */}
        <circle
          cx="400"
          cy="400"
          r="390"
          stroke="rgba(34, 211, 238, 0.35)"
          strokeWidth="2"
          strokeDasharray="2 14"
          style={{
            transformOrigin: "400px 400px",
            animation: "orbit-spin 120s linear infinite",
          }}
        />
        {/* Ring 2 (node orbit track): Counter-clockwise */}
        <circle
          cx="400"
          cy="400"
          r="340"
          stroke="rgba(255, 255, 255, 0.14)"
          strokeWidth="1.5"
          strokeDasharray="26 10"
          style={{
            transformOrigin: "400px 400px",
            animation: "orbit-spin 80s linear infinite reverse",
          }}
        />
        {/* Ring 3 (Signal Volt segmented arc): Clockwise */}
        <circle
          cx="400"
          cy="400"
          r="300"
          stroke="rgba(200, 255, 50, 0.7)"
          strokeWidth="5"
          strokeDasharray="180 60 30 60"
          style={{
            transformOrigin: "400px 400px",
            animation: "orbit-spin 40s linear infinite",
          }}
        />
        {/* Ring 4 (inner Cyber Cyan dashed): Counter-clockwise */}
        <circle
          cx="400"
          cy="400"
          r="262"
          stroke="rgba(34, 211, 238, 0.65)"
          strokeWidth="2"
          strokeDasharray="4 8"
          style={{
            transformOrigin: "400px 400px",
            animation: "orbit-spin 60s linear infinite reverse",
          }}
        />

        {/* Repository file nodes on the outer orbit */}
        {ORBITAL_NODES.map((node) => (
          <g key={node.label}>
            <circle cx={node.cx} cy={node.cy} r="6.5" fill={node.color} />
            <text
              x={node.cx}
              y={node.cy - 16}
              textAnchor="middle"
              fill="#C5CCD6"
              fontSize="14"
              style={{ fontFamily: "'JetBrains Mono', monospace" }}
            >
              {node.label}
            </text>
          </g>
        ))}
      </svg>

      {/* Top brand & overview bar matching LandingPage */}
      <header className="absolute inset-x-0 top-0 z-20 mx-auto flex max-w-[1320px] items-center justify-between px-6 py-5 sm:px-10">
        <Link
          to="/"
          className="flex items-center gap-2.5 rounded-md focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#C8FF32]"
        >
          <StackMindMark className="h-7 w-7" />
          <span className="font-display text-xl font-bold tracking-tight text-white">
            StackMind
          </span>
        </Link>
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-[#0D1016]/90 px-3.5 py-1.5 text-xs font-medium text-[#C5CCD6] transition-colors hover:border-[#22D3EE]/60 hover:text-white"
        >
          <ArrowLeft className="h-3.5 w-3.5 text-[#22D3EE]" />
          <span>Overview</span>
        </Link>
      </header>

      {/* Centered orbital auth console */}
      <main className="relative z-10 flex w-[340px] max-w-[calc(100%-32px)] flex-col gap-4 py-20 text-center">
        <h1 className="m-0 font-display text-[30px] font-bold leading-[1.15] tracking-tight text-white sm:text-[34px]">
          {mode === "login"
            ? "Enter the mind of your code"
            : "Create your pilot account"}
        </h1>

        <form onSubmit={handleSubmit} className="flex flex-col gap-3.5">
          <div className="flex flex-col gap-1.5">
            <label htmlFor="email" className="text-xs font-medium uppercase tracking-wider text-[#9AA5B5] font-mono">
              Pilot email
            </label>
            <input
              id="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="h-12 w-full rounded-full border border-white/20 bg-[#0D1016]/95 px-5 text-center text-[15px] text-white placeholder:text-[#5E6A7D] transition-colors focus:border-[#C8FF32] focus:outline-none focus:ring-2 focus:ring-[#C8FF32]/25"
            />
          </div>

          {mode === "register" && (
            <div className="flex flex-col gap-1.5">
              <label htmlFor="username" className="text-xs font-medium uppercase tracking-wider text-[#9AA5B5] font-mono">
                Username
              </label>
              <input
                id="username"
                type="text"
                autoComplete="username"
                required
                minLength={3}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="pilot-handle"
                className="h-12 w-full rounded-full border border-white/20 bg-[#0D1016]/95 px-5 text-center text-[15px] text-white placeholder:text-[#5E6A7D] transition-colors focus:border-[#C8FF32] focus:outline-none focus:ring-2 focus:ring-[#C8FF32]/25"
              />
            </div>
          )}

          <div className="flex flex-col gap-1.5">
            <label htmlFor="password" className="text-xs font-medium uppercase tracking-wider text-[#9AA5B5] font-mono">
              Access key
            </label>
            <div className="relative">
              <input
                id="password"
                type={showPassword ? "text" : "password"}
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Your password"
                className="h-12 w-full rounded-full border border-white/20 bg-[#0D1016]/95 px-11 text-center text-[15px] text-white placeholder:text-[#5E6A7D] transition-colors focus:border-[#C8FF32] focus:outline-none focus:ring-2 focus:ring-[#C8FF32]/25"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                className="absolute inset-y-0 right-1 flex items-center px-3 text-[#8E98A8] transition-colors hover:text-[#C8FF32] focus-visible:outline-none focus-visible:text-[#C8FF32]"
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
              className="flex items-center justify-center gap-2 rounded-2xl border border-red-500/40 bg-red-950/60 px-4 py-2.5 text-xs text-red-200"
            >
              <AlertCircle className="h-4 w-4 shrink-0 text-red-400" />
              <span>{error}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="mt-1 h-[50px] w-full cursor-pointer rounded-full border-0 bg-[#C8FF32] font-display text-[17px] font-bold text-[#080a0d] shadow-[0_0_24px_rgba(200,255,50,0.22)] transition-all hover:bg-[#d4ff5c] hover:shadow-[0_0_30px_rgba(200,255,50,0.4)] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading
              ? mode === "login"
                ? "Launching..."
                : "Creating account..."
              : mode === "login"
                ? "Launch"
                : "Create account"}
          </button>
        </form>

        <button
          type="button"
          onClick={() => setGithubNote((prev) => !prev)}
          className="flex h-[50px] w-full cursor-pointer items-center justify-center gap-2.5 rounded-full border border-[#22D3EE]/50 bg-[#0D1016]/95 font-display text-[16px] font-semibold text-white transition-all hover:border-[#22D3EE] hover:bg-[#131822] hover:shadow-[0_0_20px_rgba(34,211,238,0.25)]"
        >
          <SiGithub className="h-4 w-4 text-[#22D3EE]" />
          <span>Dock with GitHub</span>
        </button>

        {githubNote && (
          <p className="rounded-2xl border border-[#22D3EE]/35 bg-[#0D1016]/95 px-4 py-2.5 text-xs leading-relaxed text-[#C5CCD6]">
            Sign in with your StackMind pilot credentials first, then connect your GitHub OAuth account inside{" "}
            <span className="font-mono text-[#C8FF32]">/repositories</span>.
          </p>
        )}

        <div className="text-sm text-[#9AA5B5]">
          {mode === "login" ? (
            <>
              New pilot?{" "}
              <button
                type="button"
                onClick={handleModeToggle}
                className="cursor-pointer border-0 bg-transparent p-0 text-sm font-medium text-[#C8FF32] underline underline-offset-4 transition-colors hover:text-white"
              >
                Create an account
              </button>
            </>
          ) : (
            <>
              Already have an account?{" "}
              <button
                type="button"
                onClick={handleModeToggle}
                className="cursor-pointer border-0 bg-transparent p-0 text-sm font-medium text-[#C8FF32] underline underline-offset-4 transition-colors hover:text-white"
              >
                Sign in
              </button>
            </>
          )}
        </div>
      </main>
    </div>
  );
}
