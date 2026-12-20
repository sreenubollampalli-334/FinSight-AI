import axios from "axios";
import type { Session } from "../types";

export const API_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000"
)
  .replace(/\/+$/, "")
  .replace(/\/api$/, "");
const base = {
  baseURL: API_URL + "/api",
  withCredentials: true,
  timeout: 45000,
};
export const api = axios.create(base);
const authApi = axios.create(base);
let session: Session | null = null;
let refreshFlight: Promise<Session> | null = null;
let generation = 0;
const listeners = new Set<(value: Session | null) => void>();
export const getSession = () => session;
export function subscribe(listener: (value: Session | null) => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
export function setSession(value: Session | null) {
  session = value;
  for (const listener of listeners) listener(value);
}
function csrfCookie() {
  return document.cookie
    .split("; ")
    .find((value) => value.startsWith("finsight_csrf="))
    ?.slice("finsight_csrf=".length);
}
function csrfHeaders() {
  const value = csrfCookie() || session?.csrf_token;
  return value ? { "X-CSRF-Token": value } : {};
}
export function refreshSession() {
  if (refreshFlight) return refreshFlight;
  const started = generation;
  refreshFlight = authApi
    .post<Session>("/auth/refresh", undefined, { headers: csrfHeaders() })
    .then(({ data }) => {
      if (started !== generation) throw new Error("Session changed");
      setSession(data);
      return data;
    })
    .catch((error) => {
      if (started === generation) {
        generation++;
        setSession(null);
      }
      throw error;
    })
    .finally(() => {
      refreshFlight = null;
    });
  return refreshFlight;
}
export async function login(email: string, password: string) {
  if (refreshFlight) await refreshFlight.catch(() => null);
  generation++;
  const { data } = await authApi.post<Session>("/auth/login", {
    email,
    password,
  });
  setSession(data);
  return data;
}
export const register = (body: {
  full_name: string;
  email: string;
  password: string;
}) => authApi.post("/auth/register", body);
export async function logout() {
  generation++;
  try {
    if (refreshFlight) await refreshFlight.catch(() => null);
    await authApi.post("/auth/logout", undefined, { headers: csrfHeaders() });
  } finally {
    setSession(null);
  }
}
api.interceptors.request.use((config) => {
  if (config.baseURL !== base.baseURL || !config.url?.startsWith("/") ||
      config.url.startsWith("//") || config.url.includes("\\")) {
    throw new Error("Untrusted API destination");
  }
  if (session)
    config.headers.set("Authorization", "Bearer " + session.access_token);
  (config as typeof config & { sessionGeneration?: number }).sessionGeneration =
    generation;
  return config;
});
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const config = error.config as
      | (typeof error.config & {
          _retried?: boolean;
          sessionGeneration?: number;
        })
      | undefined;
    if (
      !config ||
      error.response?.status !== 401 ||
      config._retried ||
      config.sessionGeneration !== generation ||
      config.url?.startsWith("/auth/")
    )
      return Promise.reject(error);
    const previous = config.headers?.get?.("Authorization");
    config._retried = true;
    try {
      if (!session || previous === "Bearer " + session.access_token)
        await refreshSession();
      if (!session || config.sessionGeneration !== generation) throw error;
      config.headers.set("Authorization", "Bearer " + session.access_token);
      return api(config);
    } catch {
      return Promise.reject(error);
    }
  },
);

export function errorMessage(error: unknown) {
  if (axios.isAxiosError(error)) {
    const status = error.response?.status;
    if (!status)
      return "Unable to reach FinSight. Check your connection and backend.";
    const messages: Record<number, string> = {
      401: "Your session is invalid or expired.",
      403: "You do not have permission for this operation.",
      404: "This resource is unavailable.",
      409: "This operation conflicts with existing data or active research.",
      413: "The request is too large.",
      422: "Check the information you entered.",
      429: "Request limit reached. Please try again later.",
      503: "The service is temporarily unavailable.",
    };
    const code = error.response?.data?.code;
    if (code === "EMAIL_EXISTS")
      return "An account with this email already exists.";
    if (code === "INVALID_CREDENTIALS") return "Invalid email or password.";
    if (code === "CONVERSATION_BUSY")
      return "A research job is already running in this conversation.";
    if (code === "AI_DISABLED")
      return "AI research is disabled in the backend configuration.";
    return messages[status] || "The request could not be completed.";
  }
  return "Something went wrong. Please try again.";
}
