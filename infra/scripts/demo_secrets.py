#!/usr/bin/env python3
"""Creates this laptop's demo secrets and renders the Keycloak realm from them (`make secrets`).

    infra/secrets/demo.env            generated once: demo passwords + client secrets (git-ignored, never overwritten)
    infra/secrets/realm-tripnest.json the realm Keycloak imports, rendered from infra/identity/keycloak/*.template.json
    infra/secrets/langfuse.env        Langfuse's settings (llm-observability stack), rendered from demo.env
    infra/secrets/otel-collector.env  the collector's key for Langfuse's OTLP endpoint, rendered from demo.env

Nothing secret is committed: the repo only holds the template with ${NAME} placeholders. Standard library only.
"""

from __future__ import annotations

import base64
import json
import os
import re
import secrets
import sys
from pathlib import Path

INFRA = Path(__file__).resolve().parents[1]
SECRETS = INFRA / "secrets"
DEMO_ENV = SECRETS / "demo.env"
TEMPLATE = INFRA / "identity" / "keycloak" / "realm-tripnest.template.json"
REALM = SECRETS / "realm-tripnest.json"
LANGFUSE_ENV = SECRETS / "langfuse.env"
COLLECTOR_ENV = SECRETS / "otel-collector.env"

GENERATED = {
    # who uses it: Keycloak admin console (admin / this) and Grafana admin (admin / this)
    "KC_BOOTSTRAP_ADMIN_PASSWORD": lambda: secrets.token_urlsafe(18),
    "GF_SECURITY_ADMIN_PASSWORD": lambda: secrets.token_urlsafe(18),
    # pgAdmin (admin@tripnest.dev / this)
    "PGADMIN_DEFAULT_PASSWORD": lambda: secrets.token_urlsafe(18),
    # alice, ben, mallory, dev-globetrotter, dev-skyhigh all sign in with this one demo password
    "DEMO_USER_PASSWORD": lambda: "trip-" + secrets.token_urlsafe(9),
    # Keycloak clients; Kong also reads the first two (env vault)
    "TRIPNEST_DEVELOPERS_CLIENT_SECRET": lambda: secrets.token_urlsafe(32),
    "TRIPNEST_SESSION_SECRET": lambda: secrets.token_urlsafe(32),
    "GLOBETROTTER_CLIENT_SECRET": lambda: secrets.token_urlsafe(32),
    "SKYHIGH_CLIENT_SECRET": lambda: secrets.token_urlsafe(32),
    "AGENT_CLIENT_SECRET": lambda: secrets.token_urlsafe(32),
    # Langfuse (llm-observability stack): the admin login (admin@tripnest.dev / this), the project's API keys (the
    # OTel Collector sends Kong's LLM spans with them) and its own internals. Hex, so they need no escaping in URLs.
    "LANGFUSE_ADMIN_PASSWORD": lambda: secrets.token_urlsafe(18),
    "LANGFUSE_PUBLIC_KEY": lambda: "pk-lf-" + secrets.token_hex(16),
    "LANGFUSE_SECRET_KEY": lambda: "sk-lf-" + secrets.token_hex(16),
    "LANGFUSE_NEXTAUTH_SECRET": lambda: secrets.token_hex(32),
    "LANGFUSE_SALT": lambda: secrets.token_hex(32),
    "LANGFUSE_ENCRYPTION_KEY": lambda: secrets.token_hex(32),  # 256-bit, as Langfuse requires
    "LANGFUSE_DB_PASSWORD": lambda: secrets.token_hex(16),
    "LANGFUSE_CLICKHOUSE_PASSWORD": lambda: secrets.token_hex(16),
    "LANGFUSE_REDIS_PASSWORD": lambda: secrets.token_hex(16),
    "LANGFUSE_MINIO_PASSWORD": lambda: secrets.token_hex(16),
}


def langfuse_env(v: dict[str, str]) -> tuple[str, str]:
    """The llm-observability stack's settings, under the names its containers read (Langfuse, Postgres, ClickHouse,
    Redis, MinIO), and apart from them the collector's Authorization header for Langfuse's OTLP endpoint."""
    otlp_auth = base64.b64encode(f"{v['LANGFUSE_PUBLIC_KEY']}:{v['LANGFUSE_SECRET_KEY']}".encode()).decode()
    return "\n".join([
        "# Rendered by `make secrets` from demo.env for infra/llm-observability (and the collector). Keep it private.",
        f"POSTGRES_PASSWORD={v['LANGFUSE_DB_PASSWORD']}",
        f"DATABASE_URL=postgresql://langfuse:{v['LANGFUSE_DB_PASSWORD']}@langfuse-db:5432/langfuse",
        f"CLICKHOUSE_PASSWORD={v['LANGFUSE_CLICKHOUSE_PASSWORD']}",
        f"REDIS_AUTH={v['LANGFUSE_REDIS_PASSWORD']}",
        f"MINIO_ROOT_PASSWORD={v['LANGFUSE_MINIO_PASSWORD']}",
        f"LANGFUSE_S3_EVENT_UPLOAD_SECRET_ACCESS_KEY={v['LANGFUSE_MINIO_PASSWORD']}",
        f"LANGFUSE_S3_MEDIA_UPLOAD_SECRET_ACCESS_KEY={v['LANGFUSE_MINIO_PASSWORD']}",
        f"NEXTAUTH_SECRET={v['LANGFUSE_NEXTAUTH_SECRET']}",
        f"SALT={v['LANGFUSE_SALT']}",
        f"ENCRYPTION_KEY={v['LANGFUSE_ENCRYPTION_KEY']}",
        f"LANGFUSE_INIT_PROJECT_PUBLIC_KEY={v['LANGFUSE_PUBLIC_KEY']}",
        f"LANGFUSE_INIT_PROJECT_SECRET_KEY={v['LANGFUSE_SECRET_KEY']}",
        f"LANGFUSE_INIT_USER_PASSWORD={v['LANGFUSE_ADMIN_PASSWORD']}",
    ]) + "\n", f"LANGFUSE_OTLP_AUTH=Basic {otlp_auth}\n"


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip().strip('"')
    return values


def main() -> None:
    SECRETS.mkdir(exist_ok=True)
    values = read_env(DEMO_ENV)
    added = [key for key in GENERATED if key not in values]
    for key in added:
        values[key] = GENERATED[key]()
    if added or not DEMO_ENV.exists():
        lines = ["# Generated by `make secrets` for this laptop's demo. Not committed; keep it private."]
        lines += [f"{key}={values[key]}" for key in GENERATED] + [f"{k}={v}" for k, v in values.items() if k not in GENERATED]
        DEMO_ENV.write_text("\n".join(lines) + "\n")
        DEMO_ENV.chmod(0o600)
        print(f"  generated {', '.join(added)} in {DEMO_ENV.relative_to(INFRA.parent)}")

    # The public URL comes from infra/.env (PUBLIC_URL) when set, so redirect URIs match the tunnel later.
    public_url = (read_env(INFRA / ".env").get("PUBLIC_URL") or os.environ.get("PUBLIC_URL") or "http://localhost:8000").rstrip("/")
    context = {**values, "PUBLIC_URL": public_url}
    text = TEMPLATE.read_text()
    missing = sorted(set(re.findall(r"\$\{([A-Z0-9_]+)\}", text)) - set(context))
    if missing:
        sys.exit(f"realm template needs values that don't exist: {', '.join(missing)}")
    rendered = re.sub(r"\$\{([A-Z0-9_]+)\}", lambda m: context[m.group(1)], text)
    realm = json.loads(rendered)  # fails loudly if a value broke the JSON
    realm.pop("_comment", None)
    REALM.write_text(json.dumps(realm, indent=2) + "\n")
    REALM.chmod(0o644)  # Keycloak (uid 1000 in its image) must read it; it holds only demo values
    print(f"  rendered {REALM.relative_to(INFRA.parent)} for {public_url}")

    langfuse, collector = langfuse_env(values)
    for path, text in ((LANGFUSE_ENV, langfuse), (COLLECTOR_ENV, collector)):
        path.write_text(text)
        path.chmod(0o600)


if __name__ == "__main__":
    main()
