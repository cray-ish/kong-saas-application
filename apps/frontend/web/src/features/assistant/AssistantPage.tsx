import { useMutation, useQuery } from "@tanstack/react-query";
import { Fragment, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { aiApi, feedbackApi, type ChatModel } from "../../api/endpoints";
import { useAuth, type AuthUser } from "../../auth/AuthContext";
import { ApiError } from "../../lib/apiClient";
import { readJson, writeJson } from "../../lib/storage";
import {
  AUTO,
  explainError,
  modelLabel,
  newConversationId,
  readReply,
  toBlocks,
  toMessages,
  type Block,
  type Inline,
  type Turn,
} from "./conversation";
import { ModelPicker } from "./ModelPicker";

const SUGGESTIONS = [
  "Plan 5 days in Tokyo on a $2,000 budget",
  "Where is warm in December for a beach week?",
  "What should I pack for London in winter?",
  "Paris or Rome for a long weekend?",
];
const MODEL_KEY = "tripnest.nest.model";
const session = () => sessionStorage;
const local = () => localStorage;
let counter = 0;
const newId = () => `${Date.now()}-${++counter}`;

/**
 * Nest, TripNest's travel assistant. Every question goes to Kong's AI Gateway (/ai/chat/completions, its own origin,
 * not the API gateway) with the model the traveler
 * picked; Kong holds the provider keys, sends "auto" to the cheapest model, adds the system prompt and (from act 5)
 * the guardrails, cache and token budgets. This page has no API key and no provider SDK.
 */
export function AssistantPage() {
  const { user, ready, signIn } = useAuth();
  if (!user) {
    return (
      <section className="assistant assistant--locked">
        <div className="card assistant__gate">
          <span className="assistant__avatar" aria-hidden>
            N
          </span>
          <h1>Meet Nest</h1>
          <p className="muted">TripNest's travel assistant. Sign in to plan your next trip with the AI model of your choice.</p>
          {ready && (
            <button className="button button--primary" type="button" onClick={signIn}>
              Sign in to chat
            </button>
          )}
        </div>
      </section>
    );
  }
  return <Chat key={user.id} user={user} />; // a fresh conversation per traveler
}

function Chat({ user }: { user: AuthUser }) {
  const chatKey = `tripnest.nest.chat.${user.id}`;
  const conversationKey = `tripnest.nest.conversation.${user.id}`;
  const models = useQuery({ queryKey: ["ai-models"], queryFn: aiApi.models, retry: false, staleTime: 5 * 60_000 });
  const catalog = models.data?.data ?? [];
  const [model, setModel] = useState<string>(() => readJson(local, MODEL_KEY, AUTO));
  const [turns, setTurns] = useState<Turn[]>(() => readJson<Turn[]>(session, chatKey, []));
  // Langfuse's session: every question of this chat, until "New chat".
  const [conversationId, setConversationId] = useState<string>(() => readJson(session, conversationKey, newConversationId()));
  const [draft, setDraft] = useState("");
  const bottom = useRef<HTMLDivElement>(null);

  // A model the gateway no longer offers falls back to Auto.
  const selected = catalog.some((m) => m.id === model) ? model : AUTO;
  const choose = (id: string) => {
    setModel(id);
    writeJson(local, MODEL_KEY, id);
  };
  // Block bodies on purpose: an effect must return nothing or a cleanup function, and newer browsers make
  // scrollIntoView return a Promise, which React would then try to call on the next render.
  useEffect(() => {
    writeJson(session, chatKey, turns.length ? turns : null);
  }, [chatKey, turns]);
  useEffect(() => {
    writeJson(session, conversationKey, conversationId);
  }, [conversationKey, conversationId]);
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  const ask = useMutation({
    mutationFn: async ({ history, requested }: { history: Turn[]; requested: string }) => {
      const started = performance.now();
      const { data, headers } = await aiApi.chat(requested, toMessages(history), conversationId);
      return readReply(data, headers, requested, performance.now() - started);
    },
    onSuccess: (reply) =>
      setTurns((t) => [
        ...t,
        {
          id: newId(),
          role: "assistant",
          failed: !reply.content,
          content: reply.content || "Nest couldn't finish an answer. Please try again, or ask for something shorter.",
          meta: reply.meta,
        },
      ]),
    onError: (error) =>
      setTurns((t) => [
        ...t,
        {
          id: newId(),
          role: "assistant",
          failed: true,
          content: error instanceof ApiError ? explainError(error.status, error.message) : explainError(null),
        },
      ]),
  });

  const send = (text: string) => {
    const question = text.trim();
    if (!question || ask.isPending) return;
    const history: Turn[] = [...turns, { id: newId(), role: "user", content: question }];
    setTurns(history);
    setDraft("");
    ask.mutate({ history, requested: selected });
  };

  const newChat = () => {
    setTurns([]);
    setConversationId(newConversationId());
  };

  // Shown at once; if Langfuse can't be reached, the buttons go back to how they were.
  const rate = (turn: Turn, helpful: boolean) => {
    const traceId = turn.meta?.traceId;
    if (!traceId || turn.helpful === helpful) return;
    const mark = (value: boolean | undefined) =>
      setTurns((t) => t.map((x) => (x.id === turn.id ? { ...x, helpful: value } : x)));
    mark(helpful);
    feedbackApi.rate(traceId, helpful).catch(() => mark(turn.helpful));
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    send(draft);
  };
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send(draft);
    }
  };

  const gatewayOff = models.isError;
  const pendingLabel = catalog.find((m) => m.id === selected)?.label ?? "Auto";

  return (
    <section className="assistant">
      <header className="assistant__header">
        <div className="assistant__title">
          <span className="assistant__avatar" aria-hidden>
            N
          </span>
          <div>
            <h1>Nest</h1>
            <p className="muted">Your travel assistant</p>
          </div>
        </div>
        <div className="assistant__tools">
          <ModelPicker models={catalog} value={selected} onChange={choose} disabled={ask.isPending} />
          <button className="button button--small" type="button" onClick={newChat} disabled={!turns.length || ask.isPending}>
            New chat
          </button>
        </div>
      </header>

      {gatewayOff && (
        <div className="banner" role="status">
          Nest runs on Kong's AI Gateway, which isn't switched on yet (act 4).
        </div>
      )}

      <div className="assistant__log" aria-live="polite">
        {turns.length === 0 && (
          <div className="assistant__welcome">
            <h2>Hi {user.name.split(" ")[0]}, where are we going?</h2>
            <p className="muted">Ask about destinations, budgets, what to pack or how to get around.</p>
            <div className="assistant__suggestions">
              {SUGGESTIONS.map((s) => (
                <button key={s} type="button" className="assistant__suggestion" onClick={() => send(s)} disabled={gatewayOff}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {turns.map((turn) => (
          <article key={turn.id} className={`bubble bubble--${turn.role}${turn.failed ? " bubble--failed" : ""}`}>
            {turn.role === "assistant" && !turn.failed ? <Rendered text={turn.content} /> : <p>{turn.content}</p>}
            {turn.meta && <ReplyFooter turn={turn} meta={turn.meta} models={catalog} onRate={(helpful) => rate(turn, helpful)} />}
          </article>
        ))}

        {ask.isPending && (
          <div className="bubble bubble--assistant bubble--thinking" role="status">
            <span className="typing" aria-hidden>
              <span />
              <span />
              <span />
            </span>
            {selected === AUTO ? "Kong is picking the cheapest model…" : `Asking ${pendingLabel}…`}
          </div>
        )}
      </div>

      <form className="composer" onSubmit={submit}>
        <textarea
          value={draft}
          rows={Math.min(6, Math.max(1, draft.split("\n").length))}
          maxLength={2000}
          placeholder={gatewayOff ? "Nest is not available yet" : "Message Nest…"}
          aria-label="Message Nest"
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
          disabled={gatewayOff}
        />
        <button className="button button--primary" type="submit" disabled={!draft.trim() || ask.isPending || gatewayOff}>
          Send
        </button>
      </form>
      <p className="composer__note">Nest can make mistakes. Check prices and availability with a TripNest search.</p>
      {/* scroll target below the composer, so the sticky composer never covers the newest message */}
      <div ref={bottom} />
    </section>
  );
}

/** Which model answered, as Kong reports it, plus what the gateway did for this reply, and the traveler's verdict. */
function ReplyFooter({
  turn,
  meta,
  models,
  onRate,
}: {
  turn: Turn;
  meta: NonNullable<Turn["meta"]>;
  models: ChatModel[];
  onRate: (helpful: boolean) => void;
}) {
  const answered = modelLabel(meta.answeredBy, models);
  const parts = [
    meta.cached ? "From Kong's cache" : answered && (meta.requested === AUTO ? `Auto → ${answered}` : answered),
    meta.tokens != null && `${meta.tokens.toLocaleString()} tokens`,
    meta.cutOff && "cut off at the answer limit",
    `${(meta.elapsedMs / 1000).toFixed(1)} s`,
    meta.budgetLeft != null && `${meta.budgetLeft.toLocaleString()} tokens left this minute`,
  ].filter(Boolean);
  const canRate = feedbackApi.enabled && meta.traceId && !turn.failed;
  return (
    <footer className={`bubble__meta${meta.cached ? " bubble__meta--cached" : ""}`}>
      <span>{parts.join(" · ")}</span>
      {canRate && (
        <span className="feedback" role="group" aria-label="Was this answer helpful?">
          <button
            type="button"
            className="feedback__button"
            aria-pressed={turn.helpful === true}
            title="Helpful"
            onClick={() => onRate(true)}
          >
            👍
          </button>
          <button
            type="button"
            className="feedback__button"
            aria-pressed={turn.helpful === false}
            title="Not helpful"
            onClick={() => onRate(false)}
          >
            👎
          </button>
        </span>
      )}
    </footer>
  );
}

function Rendered({ text }: { text: string }) {
  return (
    <>
      {toBlocks(text).map((block, i) => (
        <BlockView key={i} block={block} />
      ))}
    </>
  );
}

function BlockView({ block }: { block: Block }) {
  if (block.kind === "h") {
    return (
      <h4 className="bubble__heading">
        <Spans parts={block.text} />
      </h4>
    );
  }
  if (block.kind === "table") {
    const [head, ...body] = block.rows;
    return (
      <div className="bubble__table">
        <table>
          <thead>
            <tr>
              {head.map((cell, j) => (
                <th key={j}>
                  <Spans parts={cell} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {body.map((row, i) => (
              <tr key={i}>
                {row.map((cell, j) => (
                  <td key={j}>
                    <Spans parts={cell} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }
  if (block.kind === "p") {
    return (
      <p>
        {block.lines.map((line, j) => (
          <Fragment key={j}>
            {j > 0 && <br />}
            <Spans parts={line} />
          </Fragment>
        ))}
      </p>
    );
  }
  const List = block.kind;
  return (
    <List>
      {block.items.map((item, j) => (
        <li key={j}>
          <Spans parts={item} />
        </li>
      ))}
    </List>
  );
}

function Spans({ parts }: { parts: Inline[] }) {
  return <>{parts.map((p, i) => (p.bold ? <strong key={i}>{p.text}</strong> : <Fragment key={i}>{p.text}</Fragment>))}</>;
}
