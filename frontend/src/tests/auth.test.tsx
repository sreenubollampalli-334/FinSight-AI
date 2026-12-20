import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "../context/AuthContext";
import { AuthContext } from "../context/auth-state";
import { ProtectedRoute, AdminRoute } from "../routes/AppRoutes";
import { LoginPage, RegisterPage } from "../pages/Public";
import { useAuth } from "../hooks/useAuth";
import { getSession, setSession } from "../api/client";
import type { Session } from "../types";
const session: Session = {
  access_token: "test",
  csrf_token: "test",
  expires_in: 600,
  token_type: "bearer",
  user: {
    id: "test",
    email: "test@example.com",
    full_name: "Test User",
    role: "USER",
    is_active: true,
    created_at: "2026-01-01",
    updated_at: "2026-01-01",
  },
};
function wrap(node: React.ReactNode, auth: Session | null = null) {
  return render(
    <AuthContext.Provider
      value={{
        session: auth,
        loading: false,
        login: vi.fn(),
        register: vi.fn(),
        logout: vi.fn(),
      }}
    >
      <MemoryRouter>{node}</MemoryRouter>
    </AuthContext.Provider>,
  );
}
describe("Authentication screens", () => {
  it("validates email and password on login", async () => {
    wrap(<LoginPage />);
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() =>
      expect(
        screen.getByText("Enter a valid email address"),
      ).toBeInTheDocument(),
    );
  });
  it("validates registration password minimum", async () => {
    wrap(<RegisterPage />);
    fireEvent.change(screen.getByLabelText("Full name"), {
      target: { value: "Test" },
    });
    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "test@example.com" },
    });
    fireEvent.change(screen.getByPlaceholderText("At least 12 characters"), {
      target: { value: "weak" },
    });
    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "weak" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    await waitFor(() =>
      expect(
        screen.getByText("Use at least 12 characters"),
      ).toBeInTheDocument(),
    );
  });
  it("redirects unauthenticated protected routes", () => {
    wrap(
      <Routes>
        <Route element={<ProtectedRoute />}>
          <Route path="/" element={<div>Private workspace</div>} />
        </Route>
        <Route path="/login" element={<div>Login page</div>} />
      </Routes>,
    );
    expect(screen.getByText("Login page")).toBeInTheDocument();
    expect(screen.queryByText("Private workspace")).not.toBeInTheDocument();
  });
  it("blocks a normal user from the admin route", () => {
    wrap(
      <Routes>
        <Route element={<AdminRoute />}>
          <Route path="/" element={<div>Private admin</div>} />
        </Route>
        <Route path="/dashboard" element={<div>User dashboard</div>} />
      </Routes>,
      session,
    );
    expect(screen.getByText("User dashboard")).toBeInTheDocument();
  });
  it("allows administrators through the admin route", () => {
    wrap(
      <Routes>
        <Route element={<AdminRoute />}>
          <Route path="/" element={<div>Private admin</div>} />
        </Route>
      </Routes>,
      { ...session, user: { ...session.user, role: "ADMIN" } },
    );
    expect(screen.getByText("Private admin")).toBeInTheDocument();
  });
});
describe("Cache ownership", () => {
  it("clears private queries when the session is removed", async () => {
    setSession(session);
    const query = new QueryClient();
    query.setQueryData(["history"], { items: ["private"] });
    function User() {
      const auth = useAuth();
      return <span>{auth.session?.user.full_name || "Signed out"}</span>;
    }
    render(
      <QueryClientProvider client={query}>
        <AuthProvider>
          <User />
        </AuthProvider>
      </QueryClientProvider>,
    );
    expect(getSession()).not.toBeNull();
    setSession(null);
    await waitFor(() =>
      expect(query.getQueryData(["history"])).toBeUndefined(),
    );
    expect(screen.getByText("Signed out")).toBeInTheDocument();
  });
});
