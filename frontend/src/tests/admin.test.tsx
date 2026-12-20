import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi, afterEach } from "vitest";
import { AuthContext } from "../context/AuthContext";
import { AdminPage } from "../pages/SettingsAdmin";
import { endpoints } from "../api/endpoints";
import type { Session } from "../types";
afterEach(() => vi.restoreAllMocks());
describe("Administrator console", () => {
  it("shows vector statistics and only discovers filings when explicitly requested", async () => {
    const session: Session = {
      access_token: "demo",
      csrf_token: "demo",
      expires_in: 900,
      token_type: "bearer",
      user: {
        id: "admin",
        email: "admin@example.com",
        full_name: "Admin",
        role: "ADMIN",
        is_active: true,
        created_at: "",
        updated_at: "",
      },
    };
    vi.spyOn(endpoints, "companies").mockResolvedValue([
      { cik: "0000320193", ticker: "AAPL", name: "Apple" },
    ]);
    vi.spyOn(endpoints, "documents").mockResolvedValue([]);
    vi.spyOn(endpoints, "indexing").mockResolvedValue({
      collection_name: "fixture-vector",
      embedding_provider: "google",
      embedding_model: "configured-model",
      embedding_dimension: 768,
      total_indexed_chunks: 42,
      indexed_companies: ["AAPL"],
      indexed_filings: [],
    });
    const discovery = vi.spyOn(endpoints, "filings").mockResolvedValue([]);
    const ingest = vi.spyOn(endpoints, "ingest");
    const index = vi.spyOn(endpoints, "indexFiling");
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={client}>
        <AuthContext.Provider
          value={{
            session,
            loading: false,
            login: vi.fn(),
            register: vi.fn(),
            logout: vi.fn(),
          }}
        >
          <MemoryRouter>
            <AdminPage />
          </MemoryRouter>
        </AuthContext.Provider>
      </QueryClientProvider>,
    );
    await waitFor(() =>
      expect(screen.getByText("fixture-vector")).toBeInTheDocument(),
    );
    expect(screen.getByText("42")).toBeInTheDocument();
    expect(discovery).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Discover filings" }));
    await waitFor(() => expect(discovery).toHaveBeenCalledWith("AAPL", "10-K"));
    expect(ingest).not.toHaveBeenCalled();
    expect(index).not.toHaveBeenCalled();
  });
});
