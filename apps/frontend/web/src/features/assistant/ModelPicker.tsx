import { useEffect, useId, useRef, useState } from "react";

import type { ChatModel } from "../../api/endpoints";

/**
 * The model menu at the top of the chat, like the ones in ChatGPT and Claude. The list comes from the gateway
 * (GET /ai/models): Kong decides which models exist; this only shows them.
 */
export function ModelPicker({
  models,
  value,
  onChange,
  disabled,
}: {
  models: ChatModel[];
  value: string;
  onChange: (id: string) => void;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const root = useRef<HTMLDivElement>(null);
  const current = models.find((m) => m.id === value);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  return (
    <div className="model-picker" ref={root}>
      <button
        type="button"
        className="model-picker__button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={menuId}
        disabled={disabled || models.length === 0}
        onClick={() => setOpen((o) => !o)}
      >
        <span className="model-picker__caption">Model</span>
        <strong>{current?.label ?? "Auto"}</strong>
        <span aria-hidden className="model-picker__chevron">
          ▾
        </span>
      </button>
      {open && (
        <div className="model-picker__menu" role="menu" id={menuId}>
          {models.map((m) => (
            <button
              key={m.id}
              type="button"
              role="menuitemradio"
              aria-checked={m.id === value}
              className="model-picker__option"
              onClick={() => {
                onChange(m.id);
                setOpen(false);
              }}
            >
              <span className="model-picker__label">
                {m.label}
                {m.id === value && <span aria-hidden> ✓</span>}
              </span>
              <span className="model-picker__description">{m.description}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
