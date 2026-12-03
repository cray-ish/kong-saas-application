// Unit tests for Nest's chat logic. Run with `make web-test` (node --test; Node 22.18+ runs TypeScript directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import { AUTO, explainError, MAX_HISTORY, modelLabel, readReply, toBlocks, toMessages, type Turn } from "../src/features/assistant/conversation.ts";

const CATALOG = [
  { id: "auto", label: "Auto", description: "The cheapest available model, chosen by Kong" },
  { id: "deepseek", label: "DeepSeek V3", description: "deepseek-chat · $0.27 in / $1.10 out per 1M tokens" },
  { id: "openai", label: "GPT-4.1 mini", description: "gpt-4.1-mini · $0.40 in / $1.60 out per 1M tokens" },
];

const turn = (role: Turn["role"], content: string, failed = false): Turn => ({ id: content, role, content, failed });

test("sends the conversation without errors, and never a system prompt (Kong adds it)", () => {
  const messages = toMessages([
    turn("user", "Hi"),
    turn("assistant", "Your plan's AI budget is used up.", true),
    turn("user", "Plan Tokyo"),
    turn("assistant", "Day 1: Asakusa"),
  ]);
  assert.deepEqual(messages, [
    { role: "user", content: "Hi" },
    { role: "user", content: "Plan Tokyo" },
    { role: "assistant", content: "Day 1: Asakusa" },
  ]);
  assert.ok(messages.every((m) => (m.role as string) !== "system"));
});

test("keeps only the latest turns", () => {
  const many = Array.from({ length: MAX_HISTORY + 5 }, (_, i) => turn(i % 2 ? "assistant" : "user", `m${i}`));
  const messages = toMessages(many);
  assert.equal(messages.length, MAX_HISTORY);
  assert.equal(messages.at(-1)!.content, `m${MAX_HISTORY + 4}`);
});

test("reads which model Kong used, the tokens and the remaining budget", () => {
  const headers = new Headers({
    "X-Kong-LLM-Model": "deepseek/deepseek-chat",
    "X-AI-RateLimit-Remaining-60-deepseek": "1840",
    "X-AI-RateLimit-Remaining-60-total": "920",
    "X-Trace-Id": "abcff23e34a696f031befed596bafaf7",
  });
  const reply = readReply(
    { model: "deepseek-chat", choices: [{ message: { content: "  Hello!  " } }], usage: { prompt_tokens: 40, completion_tokens: 12 } },
    headers,
    AUTO,
    850,
  );
  assert.equal(reply.content, "Hello!");
  assert.deepEqual(reply.meta, { requested: AUTO, answeredBy: "deepseek/deepseek-chat", tokens: 52, cached: false, budgetLeft: 920, elapsedMs: 850, cutOff: false, traceId: "abcff23e34a696f031befed596bafaf7" });
  assert.equal(modelLabel(reply.meta.answeredBy, CATALOG), "DeepSeek V3");
});

test("spots an answer that hit the limit, even when thinking left no text", () => {
  const reply = readReply({ choices: [{ message: { content: "" }, finish_reason: "length" }] }, [], AUTO, 10);
  assert.equal(reply.content, "");
  assert.equal(reply.meta.cutOff, true);
});

test("falls back to the reply body when Kong sends no model header, and spots cache hits", () => {
  const reply = readReply({ model: "gpt-4.1-mini-2025-04-14", choices: [] }, [["X-Cache-Status", "Hit"]], "openai", 12);
  assert.equal(reply.meta.answeredBy, "gpt-4.1-mini-2025-04-14");
  assert.equal(reply.meta.cached, true);
  assert.equal(reply.meta.tokens, null);
  assert.equal(reply.meta.budgetLeft, null);
  assert.equal(reply.meta.traceId, undefined); // no X-Trace-Id: no feedback buttons for this reply
  assert.equal(modelLabel("gpt-4.1-mini", CATALOG), "GPT-4.1 mini");
  assert.equal(modelLabel("some-new-model", CATALOG), "some-new-model");
  assert.equal(modelLabel(null, CATALOG), null);
});

test("explains the gateway's answers in the traveler's words", () => {
  assert.match(explainError(429), /AI budget/);
  assert.match(explainError(400, "cannot use own model - must be: deepseek-chat"), /model isn't available/);
  assert.match(explainError(400, "bad request"), /can't help/); // prompt guards
  assert.match(explainError(401), /API key/);
  assert.match(explainError(503), /AI Gateway/);
  assert.match(explainError(null), /unreachable/);
  assert.equal(explainError(418, "I'm a teapot"), "I'm a teapot");
});

const plain = (text: string) => [{ text, bold: false }];

test("renders headings, paragraphs, lists and bold text", () => {
  const blocks = toBlocks("## Tokyo in 5 days\nA **great** pick.\n- Day 1: Asakusa\n- Day 2: **Shibuya**\n\n1. Book flights\n2. Book a hotel");
  assert.deepEqual(blocks, [
    { kind: "h", text: plain("Tokyo in 5 days") },
    { kind: "p", lines: [[{ text: "A ", bold: false }, { text: "great", bold: true }, { text: " pick.", bold: false }]] },
    { kind: "ul", items: [plain("Day 1: Asakusa"), [{ text: "Day 2: ", bold: false }, { text: "Shibuya", bold: true }]] },
    { kind: "ol", items: [plain("Book flights"), plain("Book a hotel")] },
  ]);
  assert.deepEqual(toBlocks(""), []);
});

test("renders a Markdown table, as models write budgets", () => {
  const blocks = toBlocks("Rough budget:\n| Category | Estimate |\n|---|:---:|\n| Flight | $700–$1,100 |\n| **Hotel** | $400 |\n\n---\nEnjoy!");
  assert.deepEqual(blocks, [
    { kind: "p", lines: [plain("Rough budget:")] },
    {
      kind: "table",
      rows: [
        [plain("Category"), plain("Estimate")],
        [plain("Flight"), plain("$700–$1,100")],
        [[{ text: "Hotel", bold: true }], plain("$400")],
      ],
    },
    { kind: "p", lines: [plain("Enjoy!")] },
  ]);
});
