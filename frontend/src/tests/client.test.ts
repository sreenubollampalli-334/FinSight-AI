import { describe, it, expect, vi } from "vitest";
const mock = vi.hoisted(() => {
  const interceptors: ((config: {baseURL: string; url: string; headers: {set: ReturnType<typeof vi.fn>}}) => unknown)[] = [];
  return {post:vi.fn(),requestUse:vi.fn(callback=>interceptors.push(callback)),responseUse:vi.fn(),interceptors};
});
vi.mock("axios", () => ({
  default: {
    create: () => ({
      post: mock.post,
      interceptors: {
        request: { use: mock.requestUse },
        response: { use: mock.responseUse },
      },
    }),
    isAxiosError: (value: unknown) =>
      Boolean((value as { isAxiosError?: boolean })?.isAxiosError),
  },
}));
import {
  API_URL,
  refreshSession,
  errorMessage,
  getSession,
  setSession,
} from "../api/client";
import type { Session } from "../types";
const session: Session = {
  access_token: "test",
  csrf_token: "csrf",
  expires_in: 600,
  token_type: "bearer",
  user: {
    id: "test",
    email: "test@example.com",
    full_name: "Test User",
    role: "USER",
    is_active: true,
    created_at: "",
    updated_at: "",
  },
};
describe("Central API client", () => {
  it("refuses to attach credentials to an untrusted destination", () => {
    const intercept = mock.interceptors[0];
    const headers = { set: vi.fn() };
    setSession(session);
    expect(() => intercept({baseURL: API_URL + "/api", url: "//external.invalid/path", headers})).toThrow("Untrusted API destination");
    expect(() => intercept({baseURL: "https://external.invalid", url: "/path", headers})).toThrow("Untrusted API destination");
    expect(headers.set).not.toHaveBeenCalled();
    intercept({baseURL: API_URL + "/api", url: "/history", headers});
    expect(headers.set).toHaveBeenCalledWith("Authorization", "Bearer test");
    setSession(null);
  });
  it("shares concurrent refresh requests and clears a failed session", async () => {
    mock.post.mockResolvedValueOnce({ data: session });
    const first = refreshSession(),
      second = refreshSession();
    expect(first).toBe(second);
    await first;
    expect(mock.post).toHaveBeenCalledTimes(1);
    expect(getSession()?.access_token).toBe("test");
    mock.post.mockRejectedValueOnce(new Error("expired"));
    await expect(refreshSession()).rejects.toThrow("expired");
    expect(getSession()).toBeNull();
    setSession(null);
  });
  it("redacts raw backend messages", () => {
    expect(
      errorMessage({
        isAxiosError: true,
        response: { status: 503, data: { message: "private stack trace" } },
      }),
    ).toBe("The service is temporarily unavailable.");
    expect(
      errorMessage({
        isAxiosError: true,
        response: { status: 409, data: { code: "EMAIL_EXISTS" } },
      }),
    ).toBe("An account with this email already exists.");
  });
});
