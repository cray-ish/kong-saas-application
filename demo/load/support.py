"""Shared plumbing for the TripNest load personas: Keycloak tokens, client IPs, outcomes, demo data.

How to read Locust during the demo: a request that gets through (2xx) is a success; a request Kong stops is a
failure, and the Failures tab names the reason ("403 · bot-detection", "429 · rate limit", "401 · no valid token").
For attackers, failures are the good news.
"""

from __future__ import annotations

import itertools
import os
import random
import threading
import time
from datetime import date, timedelta

import requests

API_GATEWAY = os.environ.get("API_GATEWAY", "http://kong:8000")
AI_GATEWAY = os.environ.get("AI_GATEWAY", "http://ai-gateway:8000")
KEYCLOAK = os.environ.get("KEYCLOAK", "http://keycloak:8080/auth")
TOKEN_URL = f"{KEYCLOAK}/realms/{os.environ.get('KEYCLOAK_REALM', 'tripnest')}/protocol/openid-connect/token"

# ---- Identities (secrets come from infra/secrets/demo.env, loaded as environment variables) -------------------------
TRAVELERS = ["alice", "ben"]
CLIENTS = {  # Keycloak client → (secret variable, plan)
    "globetrotter-agency": ("GLOBETROTTER_CLIENT_SECRET", "partner-free"),
    "skyhigh-travel": ("SKYHIGH_CLIENT_SECRET", "partner-premium"),
    "tripnest-agent": ("AGENT_CLIENT_SECRET", "partner-premium"),
}

_tokens: dict[str, tuple[str, float]] = {}
_lock = threading.Lock()


def _fetch(form: dict) -> tuple[str, float]:
    r = requests.post(TOKEN_URL, data=form, timeout=10)
    r.raise_for_status()
    body = r.json()
    return body["access_token"], time.time() + body.get("expires_in", 300) - 30


def user_token(username: str) -> str:
    """A traveler's access token (password grant on the demo-cli client), cached until shortly before it expires."""
    with _lock:
        tok, exp = _tokens.get(username, ("", 0.0))
        if time.time() < exp:
            return tok
        tok, exp = _fetch({"grant_type": "password", "client_id": "demo-cli", "username": username,
                           "password": os.environ["DEMO_USER_PASSWORD"]})
        _tokens[username] = (tok, exp)
        return tok


def client_token(client_id: str) -> str:
    """A partner's or the agent's access token (client credentials), cached until shortly before it expires."""
    with _lock:
        tok, exp = _tokens.get(client_id, ("", 0.0))
        if time.time() < exp:
            return tok
        tok, exp = _fetch({"grant_type": "client_credentials", "client_id": client_id,
                           "client_secret": os.environ[CLIENTS[client_id][0]]})
        _tokens[client_id] = (tok, exp)
        return tok


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ---- Client IPs: every persona looks like its own client to Kong (X-Forwarded-For) ---------------------------------
_residential = itertools.cycle(random.sample(range(1, 255), 254))


def residential_ip() -> str:
    """The next client address: one per simulated visitor or traveler, so no two share a per-IP limit."""
    return f"198.51.100.{next(_residential)}"


BOT_IP = "203.0.113.66"       # the scraper's server
FLOOD_IP = "203.0.113.77"     # a stealthier scraper with a browser User-Agent
ATTACKER_IP = "203.0.113.13"  # Mallory and the prompt attacker


# ---- Outcomes ----------------------------------------------------------------------------------------------------
REASONS = {
    400: "rejected (validation or prompt guard)",
    401: "no valid token",
    402: "no credit",
    403: "forbidden",
    404: "not routed (act not on yet)",
    429: "rate limit",
    500: "server error",
    502: "bad gateway",
    503: "unavailable",
}


def judge(response, ok=(200, 201, 202, 204), reasons: dict | None = None) -> None:
    """Mark a catch_response request: 2xx = got through; otherwise a failure named after what Kong said.

    `reasons` names the Kong rule a persona expects to hit when Kong's own message is terse, e.g. {403: "bot-detection"}.
    """
    status = response.status_code
    if status in ok:
        response.success()
        return
    try:
        body = response.json()
        detail = body.get("message") or body.get("error", {}).get("message") or ""
    except Exception:  # noqa: BLE001 - not JSON
        detail = (response.text or "")[:80]
    if detail.lstrip().startswith("<"):  # an HTML error page says nothing useful in a table
        detail = ""
    reason = (reasons or {}).get(status) or REASONS.get(status, "error")
    response.failure(f"{status} · {reason}" + (f" · {detail[:70]}" if detail else ""))


# ---- Demo data ---------------------------------------------------------------------------------------------------
ROUTES = [("DXB", "LHR"), ("LHR", "DXB"), ("DAC", "DXB"), ("JFK", "LHR"), ("CDG", "JFK"), ("DXB", "DAC")]
CITIES = ["London", "Dubai", "Paris", "Bangkok", "Amsterdam", "Barcelona", "Tokyo", "Singapore"]
POPULAR_SEARCHES = [("DXB", "LHR", 14), ("DAC", "DXB", 14), ("JFK", "LHR", 21)]  # route + days from today
SCRAPED_AIRPORTS = ["DXB", "LHR", "DAC", "JFK", "CDG", "SIN", "BKK", "AMS", "FRA", "DOH", "IST", "HND"]


def day(offset: int) -> str:
    return (date.today() + timedelta(days=offset)).isoformat()


def passenger(first: str, last: str) -> dict:
    return {"first_name": first, "last_name": last, "date_of_birth": "1990-04-12", "nationality": "BD",
            "passport_number": "A0" + str(random.randint(1000000, 9999999))}
