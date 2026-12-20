import {
  act,
  fireEvent,
  render,
  renderHook,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthContext } from "../context/AuthContext";
import { setSession } from "../api/client";
import { endpoints } from "../api/endpoints";
import { useResearchStream } from "../hooks/useResearchStream";
import { ResearchPage } from "../pages/Research";
import { BookmarkButton } from "../components/Report";
import type { Job, Session } from "../types";

const session: Session = {
  access_token: "token",
  csrf_token: "csrf",
  expires_in: 600,
  token_type: "bearer",
  user: {
    id: "owner",
    email: "test@example.com",
    full_name: "Test",
    role: "USER",
    is_active: true,
    created_at: "",
    updated_at: "",
  },
};
const running: Job = {
  research_id: "job",
  conversation_id: "conversation",
  status: "running",
  question: "Apple revenue",
  created_at: "",
  started_at: "",
  completed_at: null,
  error_code: null,
  execution_progress: 0,
  report_available: false,
  saved: false,
};
const completed: Job = {
  ...running,
  status: "completed",
  report_available: false,
};
const frame = (sequence: number, final = false) =>
  "id: " +
  sequence +
  "\nevent: " +
  (final ? "research_completed" : "planning_started") +
  "\ndata: " +
  JSON.stringify({
    research_id: "job",
    sequence,
    event_type: final ? "research_completed" : "planning_started",
    agent_name: "supervisor",
    timestamp: "2026-01-01T00:00:00Z",
    final_status: final ? "completed" : null,
  }) +
  "\n\n";
function response(body: string) {
  return new Response(
    new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(body));
        controller.close();
      },
    }),
    { status: 200 },
  );
}
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  setSession(null);
});
const wrapper = ({ children }: { children: React.ReactNode }) => (
  <QueryClientProvider
    client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
  >
    {children}
  </QueryClientProvider>
);
describe("Research workflow", () => {
  it("reconnects using the last processed event and ignores replay duplicates", async () => {
    setSession(session);
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(response(frame(0)))
      .mockResolvedValueOnce(response(frame(0) + frame(1, true)));
    vi.stubGlobal("fetch", fetchMock);
    vi.spyOn(endpoints, "job")
      .mockResolvedValueOnce(running)
      .mockResolvedValue(completed);
    const { result, unmount } = renderHook(
      () => useResearchStream("job", true, "owner"),
      { wrapper },
    );
    await waitFor(
      () =>
        expect(result.current.events.map((e) => e.sequence)).toEqual([0, 1]),
      { timeout: 5000 },
    );
    expect(fetchMock.mock.calls[1][1].headers["Last-Event-ID"]).toBe("0");
    expect(fetchMock.mock.calls[1][1].headers.Authorization).toBe(
      "Bearer token",
    );
    unmount();
  });
  it("submits the exact question on the authenticated research route", async () => {
    vi.spyOn(endpoints, "companies").mockResolvedValue([
      { cik: "0000320193", ticker: "AAPL", name: "Apple Inc." },
    ]);
    vi.spyOn(endpoints, "conversations").mockResolvedValue({
      items: [],
      total: 0,
      offset: 0,
      limit: 30,
    });
    const submit = vi
      .spyOn(endpoints, "submit")
      .mockResolvedValue({
        ...running,
        conversation_id: "conversation",
        status: "queued",
      });
    vi.spyOn(endpoints, "conversation").mockResolvedValue({
      id: "conversation",
      user_id: "owner",
      title: "Apple",
      archived: false,
      status: "active",
      created_at: "",
      updated_at: "",
      history: { items: [], total: 0, offset: 0, limit: 20 },
    });
    vi.spyOn(endpoints, "job").mockResolvedValue(running);
    vi.spyOn(endpoints, "events").mockResolvedValue({
      research_id: "job",
      events: [],
    });
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    const { unmount } = render(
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
          <MemoryRouter initialEntries={["/research"]}>
            <Routes>
              <Route
                path="/research/:conversationId?"
                element={<ResearchPage />}
              />
            </Routes>
          </MemoryRouter>
        </AuthContext.Provider>
      </QueryClientProvider>,
    );
    fireEvent.change(
      screen.getByRole("textbox", { name: "Research question" }),
      { target: { value: "Apple revenue FY 2026" } },
    );
    fireEvent.click(screen.getByRole("button", { name: "Submit research" }));
    await waitFor(() =>
      expect(submit).toHaveBeenCalledWith({
        question: "Apple revenue FY 2026",
        retrieval_mode: "hybrid",
      }),
    );
    unmount();
    client.clear();
  });
  it("invalidates owned bookmark state and calls remove for a saved report", async () => {
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    const invalidate = vi.spyOn(client, "invalidateQueries");
    const save = vi.spyOn(endpoints, "save").mockResolvedValue({ saved: true });
    const unsave = vi
      .spyOn(endpoints, "unsave")
      .mockResolvedValue({} as Awaited<ReturnType<typeof endpoints.unsave>>);
    const view = render(
      <QueryClientProvider client={client}>
        <BookmarkButton
          item={{ research_id: "job", status: "completed", saved: false }}
        />
      </QueryClientProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Save report" }));
    await waitFor(() => expect(save).toHaveBeenCalledWith("job"));
    await waitFor(() =>
      expect(invalidate).toHaveBeenCalledWith({ queryKey: ["saved"] }),
    );
    await act(async () => {
      view.rerender(
        <QueryClientProvider client={client}>
          <BookmarkButton
            item={{ research_id: "job", status: "completed", saved: true }}
          />
        </QueryClientProvider>,
      );
    });
    fireEvent.click(screen.getByRole("button", { name: "Saved" }));
    await waitFor(() => expect(unsave).toHaveBeenCalledWith("job"));
  });
});
