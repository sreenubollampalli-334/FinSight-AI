import { createContext, useEffect, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  getSession,
  subscribe,
  refreshSession,
  login,
  register,
  logout,
} from "../api/client";
import type { Session } from "../types";

export const AuthContext = createContext<{
  session: Session | null;
  loading: boolean;
  login: typeof login;
  register: typeof register;
  logout: () => Promise<void>;
} | null>(null);
export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState(getSession);
  const [loading, setLoading] = useState(
    () =>
      !getSession() &&
      document.cookie
        .split("; ")
        .some((cookie) => cookie.startsWith("finsight_csrf=")),
  );
  const queryClient = useQueryClient();
  useEffect(() => {
    let owner = getSession()?.user.id;
    const unsubscribe = subscribe((next) => {
      if (owner !== next?.user.id) {
        void queryClient.cancelQueries();
        queryClient.clear();
        owner = next?.user.id;
      }
      setSession(next);
    });
    let alive = true;
    if (
      !getSession() &&
      document.cookie
        .split("; ")
        .some((cookie) => cookie.startsWith("finsight_csrf="))
    )
      refreshSession()
        .catch(() => null)
        .finally(() => {
          if (alive) setLoading(false);
        });
    return () => {
      alive = false;
      unsubscribe();
    };
  }, [queryClient]);
  const signOut = async () => {
    try {
      await logout();
    } finally {
      await queryClient.cancelQueries();
      queryClient.clear();
    }
  };
  return (
    <AuthContext.Provider
      value={{ session, loading, login, register, logout: signOut }}
    >
      {children}
    </AuthContext.Provider>
  );
}
