#!/usr/bin/env python3
"""Gives Langfuse the price of every Nest model, from infra/tripnest.yaml, so each LLM call shows its cost.

Kong's LLM spans carry the model name and the tokens, not the price, and Langfuse only knows the big providers' prices.
This writes one project-level model definition per model in `ai_gateway.models` (USD per 1M tokens there, per token in
Langfuse), matched on the provider's model name that Kong reports (gen_ai.request.model / gen_ai.response.model).
Langfuse has no update: a definition whose price changed is deleted and created again. Run by
`make up-llm-observability`; safe to re-run. Needs python3 with PyYAML, like infra/billing.
"""

from __future__ import annotations

import base64
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

import yaml

INFRA = Path(__file__).resolve().parents[1]
LANGFUSE = "http://localhost:3300/api/public"


def read_env(path: Path) -> dict[str, str]:
    pairs = (line.split("=", 1) for line in path.read_text().splitlines() if "=" in line and not line.startswith("#"))
    return {k.strip(): v.strip().strip('"') for k, v in pairs}


def call(method: str, path: str, auth: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(f"{LANGFUSE}{path}", data, method=method,
                                     headers={"Authorization": auth, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as response:
        text = response.read()
    return json.loads(text) if text else {}


def main() -> None:
    secrets = read_env(INFRA / "secrets" / "demo.env")
    auth = "Basic " + base64.b64encode(f"{secrets['LANGFUSE_PUBLIC_KEY']}:{secrets['LANGFUSE_SECRET_KEY']}".encode()).decode()
    models = yaml.safe_load((INFRA / "tripnest.yaml").read_text())["ai_gateway"]["models"]

    existing = {m["modelName"]: m for m in call("GET", "/models?limit=100", auth)["data"] if not m["isLangfuseManaged"]}
    for llm in models.values():
        name = llm["model"]
        wanted = {
            "modelName": name,
            "matchPattern": f"(?i)^({re.escape(name)})$",
            "unit": "TOKENS",
            "inputPrice": llm["input_cost"] / 1_000_000,
            "outputPrice": llm["output_cost"] / 1_000_000,
        }
        current = existing.get(name)
        if current and all(current.get(k) == v for k, v in wanted.items() if k != "unit"):
            print(f"  {name}: ${llm['input_cost']} in / ${llm['output_cost']} out per 1M tokens (unchanged)")
            continue
        if current:
            call("DELETE", f"/models/{current['id']}", auth)
        call("POST", "/models", auth, wanted)
        print(f"  {name}: ${llm['input_cost']} in / ${llm['output_cost']} out per 1M tokens")


if __name__ == "__main__":
    try:
        main()
    except (urllib.error.URLError, KeyError) as error:
        sys.exit(f"Couldn't set the model prices in Langfuse ({error}): is it up (make up-llm-observability)?")
