/**
 * The one place that talks HTTP. Every request goes to the same origin
 * (`/api/...`); the edge in front of the app routes it to the right service.
 */

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
    public readonly requestId?: string,
    public readonly details?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type HeaderProvider = () => Record<string, string> | Promise<Record<string, string>>; // async: may refresh a token
let authHeaders: HeaderProvider = () => ({});

/** Registered by the AuthProvider so requests carry the current identity. */
export function setAuthHeaderProvider(provider: HeaderProvider) {
  authHeaders = provider;
}

type Query = Record<string, string | number | undefined | null>;

function withQuery(path: string, query?: Query): string {
  if (!query) return path;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const qs = params.toString();
  return qs ? `${path}?${qs}` : path;
}

/** A response body together with its headers, for callers that read what the gateway says about a response. */
export interface WithHeaders<T> {
  data: T;
  headers: Headers;
}

interface SendOptions {
  query?: Query;
  body?: unknown;
  headers?: Record<string, string>; // the caller's own, sent to any origin (which must allow them: CORS)
}

async function request<T>(method: string, path: string, options: SendOptions = {}): Promise<T> {
  return (await send<T>(method, path, options)).data;
}

/**
 * Another origin (the AI Gateway) only gets the access token: it validates that itself, and the identity headers
 * (X-User-Id, X-Groups, ...) are for the API gateway's services. Sending them would also fail the CORS preflight.
 */
function headersFor(url: string, auth: Record<string, string>): Record<string, string> {
  const sameOrigin = new URL(url, window.location.href).origin === window.location.origin;
  if (sameOrigin) return auth;
  return auth.Authorization ? { Authorization: auth.Authorization } : {};
}

async function send<T>(method: string, path: string, options: SendOptions = {}): Promise<WithHeaders<T>> {
  const url = withQuery(path, options.query);
  const response = await fetch(url, {
    method,
    headers: {
      Accept: "application/json",
      ...(options.body !== undefined ? { "Content-Type": "application/json" } : {}),
      ...headersFor(url, await authHeaders()),
      ...options.headers,
    },
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });

  const text = await response.text();
  const data = text ? safeJson(text) : null;
  if (!response.ok) {
    const error = (data as { error?: { code?: string; message?: string; request_id?: string; details?: unknown } })?.error;
    throw new ApiError(
      response.status,
      error?.code ?? `http_${response.status}`,
      error?.message ?? (data as { message?: string })?.message ?? response.statusText ?? "Request failed",
      error?.request_id ?? response.headers.get("x-request-id") ?? undefined,
      error?.details,
    );
  }
  return { data: data as T, headers: response.headers };
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return { message: text.slice(0, 200) };
  }
}

export const api = {
  get: <T>(path: string, query?: Query) => request<T>("GET", path, { query }),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, { body }),
  postWithHeaders: <T>(path: string, body?: unknown, headers?: Record<string, string>) => send<T>("POST", path, { body, headers }),
};
