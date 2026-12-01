#!/usr/bin/env python3
"""Waits until the local Kong data plane has received a new configuration from Konnect.

    konnect_sync.py snapshot   remember each data plane's current config hash (before terraform apply)
    konnect_sync.py wait       after apply: return as soon as every data plane reports a different hash

Used by `make act`, so the next request on stage already hits the new act. Reads KONNECT_TOKEN from infra/.env and the
control plane id from Terraform's state output (infra/secrets/konnect-dp.json is not needed). Standard library only.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

INFRA = Path(__file__).resolve().parents[1]
SNAPSHOT = INFRA / "secrets" / ".konnect-sync.json"
REGION = os.environ.get("KONNECT_REGION", "sg")
TIMEOUT_S = 45


def token() -> str:
    for line in (INFRA / ".env").read_text().splitlines():
        if line.startswith("KONNECT_TOKEN="):
            return line.split("=", 1)[1].strip().strip("'\"")
    sys.exit("KONNECT_TOKEN missing in infra/.env")


def control_plane_id() -> str | None:
    state = INFRA / "api-gateway" / "kong" / "terraform.tfstate"
    if not state.exists():
        return None
    for res in json.loads(state.read_text()).get("resources", []):
        if res.get("type") == "konnect_gateway_control_plane":
            return res["instances"][0]["attributes"]["id"]
    return None


def node_hashes(cp: str) -> dict[str, str]:
    req = urllib.request.Request(
        f"https://{REGION}.api.konghq.com/v2/control-planes/{cp}/nodes",
        headers={"Authorization": f"Bearer {token()}", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as res:
        items = json.load(res).get("items", [])
    recent = time.time() - 60  # only data planes that pinged in the last minute (old containers linger in the list)
    return {n["id"]: n.get("config_hash", "") for n in items if int(n.get("last_ping", 0)) >= recent}


def kong_running() -> bool:
    out = subprocess.run(["docker", "ps", "--format", "{{.Names}}"], capture_output=True, text=True).stdout
    return "tripnest-api-gateway-kong-1" in out.split()


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    cp = control_plane_id()
    if not cp or not kong_running():
        return  # first apply, or no local data plane: nothing to wait for
    if mode == "snapshot":
        SNAPSHOT.write_text(json.dumps(node_hashes(cp)))
        return
    if mode != "wait":
        sys.exit("usage: konnect_sync.py snapshot|wait")
    before = json.loads(SNAPSHOT.read_text()) if SNAPSHOT.exists() else {}
    print("Waiting for the data plane to receive the new configuration", end="", flush=True)
    deadline = time.time() + TIMEOUT_S
    while time.time() < deadline:
        now = node_hashes(cp)
        if now and all(h and h != before.get(node) for node, h in now.items()):
            print(" received.")
            return
        print(".", end="", flush=True)
        time.sleep(2)
    print(" no new configuration seen (nothing changed, or check `docker logs tripnest-api-gateway-kong-1`).")


if __name__ == "__main__":
    main()
