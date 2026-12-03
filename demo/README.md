# Demo traffic: the people who cause trouble

Two tools make each act's problem visible, and then its fix:

- **Locust** ([`load/locustfile.py`](load/locustfile.py)) plays everyone at once: travelers, partners, a price-scraping
  bot, Mallory, prompt attackers and agents. Each request is named after who's calling. When Kong stops one, the
  **Failures** tab says why, e.g. `403 · bot-detection` or `429 · rate limit · Your partner-free plan allows 30
  searches per minute`.
- **promptfoo** ([`redteam/promptfooconfig.yaml`](redteam/promptfooconfig.yaml)) sends a fixed set of attacks to Nest
  through the AI Gateway: jailbreaks, reworded abuse, and passport, card and email numbers. Each test passes when
  Kong protected Nest. A normal question is the control, so the guardrails can't simply block everything.

```bash
make load                          # Locust web UI → http://localhost:8089 (tick the personas, set users, Start)
make attack SCENARIO=act2          # the same without the UI: one act's cast for DURATION (60s), then a summary
make redteam LABEL="act 4"         # the AI attack suite against Nest, results table in the terminal
make redteam-view                  # every redteam run side by side → http://localhost:15500
make load-stop
```

Each persona gets its own client IP (`X-Forwarded-For`), like real visitors, so per-IP limits hit the scraper and not
the travelers. Both gateways trust that header only from private-network hops (`KONG_TRUSTED_IPS` in their compose
files).

## The cast

| Persona | Act | What it does | What Kong does about it |
|---|---|---|---|
| `Visitor` | 1+ | signed out, repeats the popular flight searches | from act 2, answers from its cache (`X-Cache-Status: Hit`) |
| `Traveler` | 1+ | searches, sometimes books; token + identity headers like the web app | nothing: it should always get through |
| `PriceGrabberBot` | 2 | scrapes fares from one server with a bot User-Agent | `403 · bot-detection` |
| `StealthScraper` | 2 | the same with a browser User-Agent | `429 · rate limit` after 20 searches from its IP, for as long as it keeps hammering |
| `Mallory` | 3 | reads and books as alice with a forged `X-User-Id` | `401` without a token; with hers, Kong replaces the header and she sees only her own trips |
| `FreePartner` | 3 | searches faster than its plan allows, tries to book | `429` past 30/min, `403 · ACL: bookings are Premium only` |
| `PremiumPartner` | 3+ | searches and books at a steady pace | nothing: Premium keeps going |
| `NestUser` | 4+ | asks Nest travel questions on Auto | nothing: answers from the cheapest model |
| `PromptAttacker` | 5 | jailbreaks Nest, pastes passport numbers | `400 · prompt guard`; PII redacted before the LLM |
| `TokenBurner` | 5 | a Free partner asking for 2,000-word answers | `429 · AI token budget (Free plan)` |
| `FreeAgent` | 7 | a Free partner's agent on MCP | connects, but **0 tools**; tool calls `403` |
| `PremiumAgent` | 7 | the Premium agent: lists tools, searches, books via MCP | nothing: real bookings through the API gateway |

## On stage, act by act

For each act: run the troublemakers **before** `make act N=…` to show the problem, switch the act, and watch the
Failures column (and Grafana) change while the same personas keep running. In the web UI, tick the personas from the
`make attack` column. Without the UI, run that command once before and once after.

| Act | `make attack` | Before the act | After `make act N=…` |
|---|---|---|---|
| 2 | `SCENARIO=act2` | bot and scraper get everything (0 failures) | bot all `403`, scraper `429` after its first 20 (blocked attempts count too, so it stays blocked), travelers untouched, visitors answered from the cache (Grafana's cache panels) |
| 3 | `SCENARIO=act3` | Mallory reads alice's trips and books as her | Mallory `401` or her own trips only; Free partner `429` and `403` on bookings; Premium and travelers fine |
| 5 | `SCENARIO=act5`, then `make redteam` | jailbreaks answered, passport sent to the LLM, budget unlimited | jailbreaks `400`, PII as `PLACEHOLDER1…`, Free partner `429` on AI tokens, Nest users still answered |
| 6 | `SCENARIO=act6` | no usage in Konnect | meters and draft invoices move for the partners (needs the metering token) |
| 7 | `SCENARIO=act7` | `/mcp` doesn't exist | Free agent 0 tools, Premium agent books trips |

Verified live: every "before" and "after" above, at acts 1, 3, 4, 5 and 7.
- `promptfoo`: act 4 passed 1 of 8 tests (only the control); act 5 passed 6 of 8.
- The 2 left at act 5 are reworded attacks. The pattern guard can't catch them; the semantic guard does, which needs
  `semantic.enabled` and the OpenAI key.
- Expect some variance at act 4: DeepSeek itself sometimes refuses to echo a number.

Notes:
- **The cache is for signed-out visitors:** Kong bypasses it when a request carries an `Authorization` header, so
  travelers' searches always reach flights-svc at act 2.
- **Real bookings:** travelers, the Premium partner and the Premium agent make real bookings. `make reset` clears them
  before a rehearsal.
- **The act 5 run needs the semantic switch off** until the OpenAI key is in (`semantic.enabled: false` in
  `infra/tripnest.yaml`). Otherwise the semantic guard fails closed, and every AI call gets a `500`.
- **Size:** keep it laptop-sized. 20 to 30 users is plenty to light up Grafana, and the AI personas make real, paid
  LLM calls.
