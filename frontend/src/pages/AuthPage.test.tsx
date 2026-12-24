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

  it("renders Dot Dot auth layout and interactive security architecture stages", () => {
    render(
      <MemoryRouter>
        <AuthPage onAuthenticated={vi.fn()} />
      </MemoryRouter>,
    );

    expect(screen.getByText("Access your workspace")).toBeInTheDocument();
    expect(screen.getByLabelText(/Email address/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Password/i, { selector: "input" })).toBeInTheDocument();
    expect(screen.getByText(/AUTH_PIPELINE \/\/ HS256/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Encrypted OAuth Vault/i }));
    expect(screen.getByText(/CREDENTIAL_VAULT \/\/ FERNET_AT_REST/i)).toBeInTheDocument();
  });

  it("toggles between Sign in and Create account modes and password visibility", () => {
    render(
      <MemoryRouter>
        <AuthPage onAuthenticated={vi.fn()} />
      </MemoryRouter>,
    );

    expect(screen.queryByLabelText(/Username/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Create account/i }));
    expect(screen.getByText("Create developer account")).toBeInTheDocument();
    expect(screen.getByLabelText(/Username/i)).toBeInTheDocument();

    const passwordInput = screen.getByLabelText(/Password/i, { selector: "input" }) as HTMLInputElement;
    expect(passwordInput.type).toBe("password");

    fireEvent.click(screen.getByRole("button", { name: /Show password/i }));
    expect(passwordInput.type).toBe("text");
    expect(screen.getByRole("button", { name: /Hide password/i })).toBeInTheDocument();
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

    fireEvent.change(screen.getByLabelText(/Email address/i), {
      target: { value: "dev@stackmind.io" },
    });
    fireEvent.change(screen.getByLabelText(/Password/i, { selector: "input" }), {
      target: { value: "supersecret123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Sign in to StackMind/i }));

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

    fireEvent.click(screen.getByRole("tab", { name: /Create account/i }));
    fireEvent.change(screen.getByLabelText(/Email address/i), {
      target: { value: "dev@stackmind.io" },
    });
    fireEvent.change(screen.getByLabelText(/Username/i), {
      target: { value: "sourav-dev" },
    });
    fireEvent.change(screen.getByLabelText(/Password/i, { selector: "input" }), {
      target: { value: "supersecret123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Create workspace account/i }));

    await waitFor(() => {
      expect(apiClient.register).toHaveBeenCalledWith({
        email: "dev@stackmind.io",
        username: "sourav-dev",
        password: "supersecret123",
      });
      expect(onAuthenticated).toHaveBeenCalledWith(mockUser);
    });

    // Error state check
    fireEvent.click(screen.getByRole("tab", { name: /Sign in/i }));
    vi.mocked(apiClient.login).mockRejectedValueOnce(new Error("Invalid credentials"));
    fireEvent.click(screen.getByRole("button", { name: /Sign in to StackMind/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid credentials");
  });
});
