import { createContext } from "react";
import type { Session } from "../types";
import type { login, register } from "../api/client";
export const AuthContext = createContext<{
  session: Session | null;
  loading: boolean;
  login: typeof login;
  register: typeof register;
  logout: () => Promise<void>;
} | null>(null);
