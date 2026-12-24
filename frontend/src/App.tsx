import { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { apiClient, getStoredToken, setStoredToken } from "@/api/client";
import { AnalyticsPage } from "@/pages/AnalyticsPage";
import { AuthPage } from "@/pages/AuthPage";
import { BugAnalysisPage } from "@/pages/BugAnalysisPage";
import { ChatPage } from "@/pages/ChatPage";
import { CodeRepairPage } from "@/pages/CodeRepairPage";
import { CodeReviewPage } from "@/pages/CodeReviewPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { LandingPage } from "@/pages/LandingPage";
import { RepositoriesPage } from "@/pages/RepositoriesPage";
import { RepositoryDetailPage } from "@/pages/RepositoryDetailPage";
import { TestGenPage } from "@/pages/TestGenPage";
import type { HealthResponse, UserResponse } from "@/types/api";

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [user, setUser] = useState<UserResponse | null>(null);

  const refreshHealth = useCallback(async () => {
    try {
      const data = await apiClient.getHealth();
      setHealth(data);
      setHealthError(null);
    } catch (err) {
      setHealth(null);
      setHealthError(err instanceof Error ? err.message : "Health check failed");
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
    if (getStoredToken()) {
      apiClient
        .getMe()
        .then(setUser)
        .catch(() => setStoredToken(null));
    }
  }, [refreshHealth]);

  function handleLogout() {
    setStoredToken(null);
    setUser(null);
  }

  return (
    <BrowserRouter>
      <Routes>
        <Route
          path="/"
          element={<LandingPage health={health} healthError={healthError} />}
        />
        <Route
          path="/auth"
          element={<AuthPage onAuthenticated={setUser} />}
        />
        <Route
          path="/dashboard"
          element={
            <DashboardPage
              user={user}
              health={health}
              healthError={healthError}
              onRefreshHealth={() => void refreshHealth()}
              onLogout={handleLogout}
            />
          }
        />
        <Route
          path="/repositories"
          element={<RepositoriesPage user={user} onLogout={handleLogout} />}
        />
        <Route
          path="/repositories/:repoId"
          element={<RepositoryDetailPage user={user} onLogout={handleLogout} />}
        />
        <Route
          path="/repositories/:repoId/chat"
          element={<ChatPage user={user} onLogout={handleLogout} />}
        />
        <Route
          path="/repositories/:repoId/bugs"
          element={<BugAnalysisPage user={user} onLogout={handleLogout} />}
        />
        <Route
          path="/repositories/:repoId/reviews"
          element={<CodeReviewPage user={user} onLogout={handleLogout} />}
        />
        <Route
          path="/repositories/:repoId/tests"
          element={<TestGenPage user={user} onLogout={handleLogout} />}
        />
        <Route
          path="/analytics"
          element={<AnalyticsPage user={user} onLogout={handleLogout} />}
        />
        <Route
          path="/repositories/:repoId/repairs"
          element={<CodeRepairPage user={user} onLogout={handleLogout} />}
        />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
