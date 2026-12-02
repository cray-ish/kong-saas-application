import { useQueryClient } from "@tanstack/react-query";
import Keycloak, { type KeycloakTokenParsed } from "keycloak-js";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { setAuthHeaderProvider } from "../lib/apiClient";

/**
 * Authentication boundary for the whole app. Components only use `useAuth()`; they never see Keycloak.
 *
 * Travelers sign in with Keycloak (authorization code + PKCE), served through Kong at /auth. Every API call then
 * carries the access token, plus the identity headers the services read (X-User-Id, X-User-Email, X-Groups),
 * copied from that token:
 *   - acts 1-2: nothing checks the token; the services simply trust those headers (the hole Mallory uses in act 3)
 *   - act 3+:   Kong validates the token, strips identity headers sent by clients and sets them from the token
 * So the app works unchanged in every act of the demo.
 */

export interface AuthUser {
  id: string;
  name: string;
  email: string;
}

interface AuthContextValue {
  user: AuthUser | null;
  ready: boolean; // false until the existing session (if any) has been checked
  signIn: () => void;
  signUp: () => void; // Keycloak's registration page; new users join the travelers group
  signOut: () => void;
}

interface TripNestToken extends KeycloakTokenParsed {
  traveler_id?: string; // set by the tripnest-web client for people who sign in
  email?: string;
  name?: string;
  given_name?: string;
  groups?: string[];
}

const keycloak = new Keycloak({
  url: import.meta.env.VITE_KEYCLOAK_URL ?? `${window.location.origin}/auth`,
  realm: "tripnest",
  clientId: "tripnest-web",
});

let initialized: Promise<boolean> | null = null; // React StrictMode mounts twice; Keycloak must init once
function initKeycloak(): Promise<boolean> {
  initialized ??= keycloak
    .init({
      onLoad: "check-sso", // pick up an existing session without forcing a login
      silentCheckSsoRedirectUri: `${window.location.origin}/silent-check-sso.html`,
      pkceMethod: "S256",
      checkLoginIframe: false,
    })
    .catch(() => false); // Keycloak unreachable: browse signed out
  return initialized;
}

function toUser(token?: TripNestToken): AuthUser | null {
  if (!token?.traveler_id) return null;
  return { id: token.traveler_id, name: token.name ?? token.given_name ?? token.traveler_id, email: token.email ?? "" };
}

/** Headers for every API call; refreshes the access token when it is about to expire. */
async function authHeaders(): Promise<Record<string, string>> {
  if (!keycloak.authenticated) return {};
  try {
    await keycloak.updateToken(30);
  } catch {
    return {}; // the session ended: send nothing and let the API answer 401
  }
  const token = keycloak.tokenParsed as TripNestToken;
  return {
    Authorization: `Bearer ${keycloak.token}`,
    ...(token.traveler_id ? { "X-User-Id": token.traveler_id } : {}),
    ...(token.email ? { "X-User-Email": token.email } : {}),
    ...(token.groups?.length ? { "X-Groups": token.groups.join(",") } : {}),
  };
}

setAuthHeaderProvider(authHeaders); // before the first request, so even early calls carry the session

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let active = true;
    initKeycloak().then(() => {
      if (!active) return;
      setUser(toUser(keycloak.tokenParsed as TripNestToken));
      setReady(true);
    });
    keycloak.onAuthLogout = () => {
      setUser(null);
      queryClient.removeQueries({ queryKey: ["bookings"] }); // never show one user's trips to another
    };
    return () => {
      active = false;
    };
  }, [queryClient]);

  const signIn = useCallback(() => {
    void keycloak.login({ redirectUri: window.location.href });
  }, []);

  const signUp = useCallback(() => {
    void keycloak.register({ redirectUri: window.location.href });
  }, []);

  const signOut = useCallback(() => {
    queryClient.removeQueries({ queryKey: ["bookings"] });
    void keycloak.logout({ redirectUri: `${window.location.origin}/` });
  }, [queryClient]);

  const value = useMemo(() => ({ user, ready, signIn, signUp, signOut }), [user, ready, signIn, signUp, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
