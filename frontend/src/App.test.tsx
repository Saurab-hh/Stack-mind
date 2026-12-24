import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "@/App";

describe("App", () => {
  it("renders StackMind landing page and displays live health status", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          status: "ok",
          app_name: "StackMind",
          environment: "test",
          database: "connected",
          python_version: "3.12.16",
          timestamp: new Date().toISOString(),
        }),
      }),
    );

    render(<App />);
    expect(screen.getByText("StackMind")).toBeInTheDocument();
    expect(
      screen.getByText(/Repository-level code understanding/i),
    ).toBeInTheDocument();
    expect(
      await screen.findByText(/API & PostgreSQL: connected/i),
    ).toBeInTheDocument();
  });
});
