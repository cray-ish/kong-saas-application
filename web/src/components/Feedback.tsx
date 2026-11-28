import type { ReactNode } from "react";

import { ApiError } from "../lib/apiClient";

export function Spinner({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="spinner" role="status">
      <span className="spinner__dot" aria-hidden />
      {label}
    </div>
  );
}

export function ErrorBanner({ error }: { error: unknown }) {
  const apiError = error instanceof ApiError ? error : null;
  return (
    <div className="banner banner--error" role="alert">
      <strong>{apiError?.message ?? (error instanceof Error ? error.message : "Something went wrong")}</strong>
      {apiError?.requestId && <span className="banner__meta">Request ID {apiError.requestId}</span>}
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      {children}
    </div>
  );
}
