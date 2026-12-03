/**
 * Nest, the travel assistant: what goes to the AI Gateway and how its answers are read.
 *
 * No React and no network code here, so it can be unit-tested (tests/conversation.test.ts). The system prompt is not
 * here either: Kong adds it (ai-prompt-decorator), so every app that talks to the LLMs gets the same instructions.
 */

import type { ChatCompletion, ChatModel } from "../../api/endpoints";

export const AUTO = "auto";
/** Turns sent with each question: enough context for a conversation, without sending the whole history every time. */
export const MAX_HISTORY = 12;

export interface ReplyMeta {
  requested: string; // the model the traveler picked: "auto" or an id from the gateway's list
  answeredBy: string | null; // the model that really answered, as Kong reports it
  tokens: number | null;
  cached: boolean; // answered from Kong's semantic cache (act 5), so no LLM was called
  budgetLeft: number | null; // tokens left in the traveler's AI budget (act 5, ai-rate-limiting-advanced)
  elapsedMs: number;
  cutOff?: boolean; // the model hit the answer limit (max_tokens, set at the gateway)
  traceId?: string; // Kong's trace of this request (X-Trace-Id): in Jaeger, and in Langfuse with the feedback
}

export interface Turn {
  id: string;
  role: "user" | "assistant";
  content: string;
  meta?: ReplyMeta;
  failed?: boolean; // an error shown in the chat: never sent back to the model
  helpful?: boolean; // the traveler's thumbs up (true) or down (false), sent to Langfuse
}

/** A new conversation's ID: Kong puts it on each question's trace, and Langfuse groups the questions by it. */
export function newConversationId(): string {
  return crypto.randomUUID();
}

/** The chat history as the OpenAI-style messages Kong expects. */
export function toMessages(turns: Turn[]): { role: "user" | "assistant"; content: string }[] {
  return turns
    .filter((t) => !t.failed && t.content.trim() !== "")
    .slice(-MAX_HISTORY)
    .map((t) => ({ role: t.role, content: t.content }));
}

type HeaderSource = Iterable<[string, string]>;

/** What Kong says about a reply: which model answered, whether it came from the cache, the budget left. */
export function readReply(completion: ChatCompletion, headers: HeaderSource, requested: string, elapsedMs: number): {
  content: string;
  meta: ReplyMeta;
} {
  const header = lowerCaseHeaders(headers);
  const usage = completion.usage;
  const tokens = usage?.total_tokens ?? (usage?.prompt_tokens != null || usage?.completion_tokens != null
    ? (usage?.prompt_tokens ?? 0) + (usage?.completion_tokens ?? 0)
    : null);
  const remaining = Object.entries(header)
    .filter(([name]) => name.startsWith("x-ai-ratelimit-remaining"))
    .map(([, value]) => Number(value))
    .filter((n) => Number.isFinite(n));

  return {
    content: completion.choices?.[0]?.message?.content?.trim() ?? "",
    meta: {
      requested,
      answeredBy: header["x-kong-llm-model"] || completion.model || null,
      tokens,
      cached: (header["x-cache-status"] ?? "").toLowerCase() === "hit",
      budgetLeft: remaining.length ? Math.min(...remaining) : null,
      elapsedMs,
      cutOff: completion.choices?.[0]?.finish_reason === "length",
      traceId: header["x-trace-id"] || undefined,
    },
  };
}

function lowerCaseHeaders(headers: HeaderSource): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [name, value] of headers) out[name.toLowerCase()] = value;
  return out;
}

/**
 * The picker label for the model that answered. Kong reports it as "provider/model" or just "model"; the gateway's
 * catalog describes each model as "<model> · <prices>".
 */
export function modelLabel(answeredBy: string | null, models: ChatModel[]): string | null {
  if (!answeredBy) return null;
  const name = answeredBy.includes("/") ? answeredBy.slice(answeredBy.lastIndexOf("/") + 1) : answeredBy;
  const known = models.find((m) => m.id !== AUTO && (m.id === name || m.description.split(" · ")[0] === name));
  return known ? known.label : name;
}

/** What an error from the gateway means for the traveler. */
export function explainError(status: number | null, message = ""): string {
  switch (status) {
    case 400:
      return /model/i.test(message) ? "That model isn't available. Pick another one." : "Nest can't help with that request.";
    case 401:
    case 403:
      // The page is only shown to signed-in travelers, so a 401 here comes from the provider, not from Kong's login.
      return "The model provider turned the request down. Its API key in Kong's vault is missing or wrong.";
    case 429:
      return "You've used your plan's AI budget for this minute. Try again in a moment.";
    case 404:
    case 405:
    case 503:
      return "Nest runs on Kong's AI Gateway, which isn't switched on yet.";
    case 500:
    case 502:
    case 504:
      return "The model didn't answer. Try again, or pick another model.";
    case null:
      return "Nest is unreachable right now.";
  }
  return message || "Something went wrong.";
}

// ---- Rendering the reply: the Markdown the models actually use (headings, lists, tables, **bold**) ---------------

export type Inline = { text: string; bold: boolean };
export type Block =
  | { kind: "h"; text: Inline[] }
  | { kind: "p"; lines: Inline[][] }
  | { kind: "ul" | "ol"; items: Inline[][] }
  | { kind: "table"; rows: Inline[][][] }; // the first row is the header

type LineKind = Block["kind"] | "rule";

function lineKind(line: string): LineKind {
  if (/^\s*#{1,6}\s+/.test(line)) return "h";
  if (/^\s*\|.*\|\s*$/.test(line)) return "table";
  if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) return "rule"; // ---, *** (a separator: ends the block)
  if (/^\s*[-*•]\s+/.test(line)) return "ul";
  if (/^\s*\d+[.)]\s+/.test(line)) return "ol";
  return "p";
}

/** Splits a reply into blocks. A blank line ends a block; so does a switch between kinds (text, list, table). */
export function toBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  let open: Block | null = null;
  for (const raw of text.replace(/\r\n/g, "\n").split("\n")) {
    const kind = raw.trim() === "" ? "rule" : lineKind(raw);
    if (kind === "rule") {
      open = null;
      continue;
    }
    if (kind === "h") {
      blocks.push({ kind, text: inline(raw.trim().replace(/^#{1,6}\s+/, "")) });
      open = null;
      continue;
    }
    if (kind === "table" && /^\s*\|[\s:|-]+\|\s*$/.test(raw)) continue; // |---|:---:| separates header from body
    if (!open || open.kind !== kind) {
      open = kind === "p" ? { kind, lines: [] } : kind === "table" ? { kind, rows: [] } : { kind, items: [] };
      blocks.push(open);
    }
    if (open.kind === "p") open.lines.push(inline(raw.trim()));
    else if (open.kind === "table") open.rows.push(raw.trim().slice(1, -1).split("|").map((cell) => inline(cell.trim())));
    else if (open.kind === "ul" || open.kind === "ol") open.items.push(inline(raw.replace(/^\s*(?:[-*•]|\d+[.)])\s+/, "")));
  }
  return blocks;
}

function inline(line: string): Inline[] {
  return line
    .split(/(\*\*[^*]+\*\*)/)
    .filter((part) => part !== "")
    .map((part) => (/^\*\*[^*]+\*\*$/.test(part) ? { text: part.slice(2, -2), bold: true } : { text: part, bold: false }));
}
