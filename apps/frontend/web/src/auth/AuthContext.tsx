import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

import { setAuthHeaderProvider } from "../lib/apiClient";
import { readJson, writeJson } from "../lib/storage";

/**
 * Authentication boundary for the whole app. Components only use `useAuth()`;
 * they never know how sign-in works.
 *
 * TEMPORARY (local development): you "sign in" by picking a demo traveler and
 * the identity headers the gateway would normally inject are sent directly.
 * The Keycloak phase replaces this provider with OIDC sign-in that sends a
 * Bearer token, and the gateway will strip any identity headers from clients.
 */

export interface AuthUser {
  id: string;
  name: string;
  email: string;
}

export const DEV_TRAVELERS: AuthUser[] = [
  { id: "alice", name: "Alice Rahman", email: "alice@tripnest.dev" },
  { id: "ben", name: "Ben Carter", email: "ben@tripnest.dev" },
];

interface AuthContextValue {
  user: AuthUser | null;
  signIn: (userId: string) => void;
  signOut: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);
const STORAGE_KEY = "tripnest.devUser";
const local = () => window.localStorage;

/** Applied synchronously, so even the very first requests carry the identity. */
function applyIdentity(user: AuthUser | null) {
  const headers: Record<string, string> = user ? { "X-User-Id": user.id, "X-User-Email": user.email, "X-Groups": "travelers" } : {};
  setAuthHeaderProvider(() => headers);
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<AuthUser | null>(() => {
    const id = readJson<string | null>(local, STORAGE_KEY, null);
    const initial = DEV_TRAVELERS.find((u) => u.id === id) ?? null;
    applyIdentity(initial);
    return initial;
  });

  const switchTo = useCallback(
    (next: AuthUser | null) => {
      writeJson(local, STORAGE_KEY, next?.id ?? null);
      applyIdentity(next);
      setUser(next);
      queryClient.removeQueries({ queryKey: ["bookings"] }); // never show one user's trips to another
    },
    [queryClient],
  );

  const signIn = useCallback((userId: string) => switchTo(DEV_TRAVELERS.find((u) => u.id === userId) ?? null), [switchTo]);
  const signOut = useCallback(() => switchTo(null), [switchTo]);

  const value = useMemo(() => ({ user, signIn, signOut }), [user, signIn, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
