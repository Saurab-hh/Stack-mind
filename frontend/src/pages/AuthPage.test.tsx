import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiClient, setStoredToken } from "@/api/client";
import { AuthPage } from "@/pages/AuthPage";

const mockNavigate = vi.fn();

vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual<typeof import("react-router-dom")>("react-router-dom");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

vi.mock("@/api/client", async () => {
  const actual = await vi.importActual<typeof import("@/api/client")>("@/api/client");
  return {
    ...actual,
    setStoredToken: vi.fn(),
    apiClient: {
      ...actual.apiClient,
      login: vi.fn(),
      register: vi.fn(),
      getMe: vi.fn(),
    },
  };
});

describe("AuthPage", () => {
  const mockUser = {
    id: "user-1",
    email: "dev@stackmind.io",
    username: "sourav-dev",
    is_active: true,
    github_connected: false,
    github_username: null,
    created_at: "2026-12-24T00:00:00Z",
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders orbital ring layout with alternating ring rotations and file nodes", () => {
    const { container } = render(
      <MemoryRouter>
        <AuthPage onAuthenticated={vi.fn()} />
      </MemoryRouter>,
    );

    expect(screen.getByText("Enter the mind of your code")).toBeInTheDocument();
    expect(screen.getByLabelText(/Pilot email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Access key/i, { selector: "input" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Launch$/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Dock with GitHub/i })).toBeInTheDocument();

    // Verify orbital nodes
    for (const label of ["auth.py", "api.ts", "models.py", "security.py", "database.py", "LoginPage.tsx"]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }

    // Verify 4 concentric rings alternate direction (CW, CCW, CW, CCW)
    const rings = container.querySelectorAll("svg circle[style*='orbit-spin']");
    expect(rings).toHaveLength(4);
    expect((rings[0] as SVGCircleElement).style.animation).not.toContain("reverse");
    expect((rings[1] as SVGCircleElement).style.animation).toContain("reverse");
    expect((rings[2] as SVGCircleElement).style.animation).not.toContain("reverse");
    expect((rings[3] as SVGCircleElement).style.animation).toContain("reverse");
  });

  it("toggles between login and registration modes, GitHub note, and password visibility", () => {
    render(
      <MemoryRouter>
        <AuthPage onAuthenticated={vi.fn()} />
      </MemoryRouter>,
    );

    expect(screen.queryByLabelText(/Username/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Create an account/i }));
    expect(screen.getByText("Create your pilot account")).toBeInTheDocument();
    expect(screen.getByLabelText(/Username/i)).toBeInTheDocument();

    const passwordInput = screen.getByLabelText(/Access key/i, {
      selector: "input",
    }) as HTMLInputElement;
    expect(passwordInput.type).toBe("password");

    fireEvent.click(screen.getByRole("button", { name: /Show password/i }));
    expect(passwordInput.type).toBe("text");
    expect(screen.getByRole("button", { name: /Hide password/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Dock with GitHub/i }));
    expect(screen.getByText(/connect your GitHub OAuth account/i)).toBeInTheDocument();
  });

  it("authenticates existing user and navigates to /dashboard", async () => {
    const onAuthenticated = vi.fn();
    vi.mocked(apiClient.login).mockResolvedValueOnce({
      access_token: "jwt-token-123",
      token_type: "bearer",
    });
    vi.mocked(apiClient.getMe).mockResolvedValueOnce(mockUser);

    render(
      <MemoryRouter>
        <AuthPage onAuthenticated={onAuthenticated} />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText(/Pilot email/i), {
      target: { value: "dev@stackmind.io" },
    });
    fireEvent.change(screen.getByLabelText(/Access key/i, { selector: "input" }), {
      target: { value: "supersecret123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Launch$/i }));

    await waitFor(() => {
      expect(apiClient.login).toHaveBeenCalledWith({
        email: "dev@stackmind.io",
        password: "supersecret123",
      });
      expect(setStoredToken).toHaveBeenCalledWith("jwt-token-123");
      expect(apiClient.getMe).toHaveBeenCalledTimes(1);
      expect(onAuthenticated).toHaveBeenCalledWith(mockUser);
      expect(mockNavigate).toHaveBeenCalledWith("/dashboard");
    });
  });

  it("registers a new user, logs in, and displays error alert on failure", async () => {
    const onAuthenticated = vi.fn();
    vi.mocked(apiClient.register).mockResolvedValueOnce(mockUser);
    vi.mocked(apiClient.login).mockResolvedValueOnce({
      access_token: "jwt-reg-456",
      token_type: "bearer",
    });
    vi.mocked(apiClient.getMe).mockResolvedValueOnce(mockUser);

    render(
      <MemoryRouter>
        <AuthPage onAuthenticated={onAuthenticated} />
      </MemoryRouter>,
    );

    fireEvent.click(screen.getByRole("button", { name: /Create an account/i }));
    fireEvent.change(screen.getByLabelText(/Pilot email/i), {
      target: { value: "dev@stackmind.io" },
    });
    fireEvent.change(screen.getByLabelText(/Username/i), {
      target: { value: "sourav-dev" },
    });
    fireEvent.change(screen.getByLabelText(/Access key/i, { selector: "input" }), {
      target: { value: "supersecret123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Create account$/i }));

    await waitFor(() => {
      expect(apiClient.register).toHaveBeenCalledWith({
        email: "dev@stackmind.io",
        username: "sourav-dev",
        password: "supersecret123",
      });
      expect(onAuthenticated).toHaveBeenCalledWith(mockUser);
    });

    fireEvent.click(screen.getByRole("button", { name: /Sign in/i }));
    vi.mocked(apiClient.login).mockRejectedValueOnce(new Error("Invalid credentials"));
    fireEvent.click(screen.getByRole("button", { name: /^Launch$/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid credentials");
  });
});
