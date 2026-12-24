import { useState, type FormEvent } from "react";
import { Terminal } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { apiClient, setStoredToken } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type { UserResponse } from "@/types/api";

interface AuthPageProps {
  onAuthenticated: (user: UserResponse) => void;
}

export function AuthPage({ onAuthenticated }: AuthPageProps) {
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: FormEvent) {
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
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center px-4">
      <div className="mb-6 flex items-center gap-2">
        <Terminal className="h-5 w-5 text-primary" />
        <Link to="/" className="text-lg font-semibold tracking-tight">
          StackMind
        </Link>
      </div>

      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>{mode === "login" ? "Sign in to StackMind" : "Create developer account"}</CardTitle>
          <CardDescription>
            {mode === "login"
              ? "Authenticate with your local StackMind credentials."
              : "Register an account to access the workspace (GitHub OAuth connects in Phase 2)."}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-muted-foreground" htmlFor="email">
                Email
              </label>
              <Input
                id="email"
                type="email"
                required
                placeholder="dev@stackmind.io"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>

            {mode === "register" && (
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-muted-foreground" htmlFor="username">
                  Username
                </label>
                <Input
                  id="username"
                  type="text"
                  required
                  minLength={3}
                  placeholder="stackdev"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                />
              </div>
            )}

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-muted-foreground" htmlFor="password">
                Password
              </label>
              <Input
                id="password"
                type="password"
                required
                minLength={8}
                placeholder="Minimum 8 characters"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>

            {error && (
              <div className="rounded-md border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                {error}
              </div>
            )}

            <Button type="submit" className="w-full" disabled={loading}>
              {loading
                ? "Please wait..."
                : mode === "login"
                  ? "Sign In"
                  : "Create Account"}
            </Button>
          </form>

          <div className="mt-4 text-center text-xs text-muted-foreground">
            {mode === "login" ? (
              <button
                type="button"
                className="underline hover:text-foreground"
                onClick={() => {
                  setMode("register");
                  setError(null);
                }}
              >
                Need an account? Register
              </button>
            ) : (
              <button
                type="button"
                className="underline hover:text-foreground"
                onClick={() => {
                  setMode("login");
                  setError(null);
                }}
              >
                Already have an account? Sign in
              </button>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
