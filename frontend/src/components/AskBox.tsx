"use client";
import { Square } from "lucide-react";
import { useId, useRef, useState } from "react";
import { useI18n } from "@/lib/i18n";
import { button, field } from "./ui";

/** Question box, used on the library page and in a conversation. */
export function AskBox({ onAsk, onStop, busy = false, label, big = false }: { onAsk: (question: string) => void; onStop?: () => void; busy?: boolean; label: string; big?: boolean }) {
  const { t } = useI18n();
  const id = useId();
  const [text, setText] = useState("");
  const asked = useRef(0);
  const submit = () => {
    if (busy || !text.trim()) return;
    asked.current = performance.now();
    onAsk(text.trim());
    setText("");
  };
  return (
    <form onSubmit={(event) => { event.preventDefault(); submit(); }}>
      <label htmlFor={id} className={big ? "mb-2 block font-display text-2xl leading-snug font-bold" : "sr-only"}>{label}</label>
      <div className={`flex items-end gap-2 ${big ? "max-sm:flex-wrap" : ""}`}>
        <textarea
          id={id}
          value={text}
          rows={big ? 2 : 1}
          maxLength={2000}
          placeholder={t(big ? "ask.placeholder" : "ask.label")}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            // While a Nepali input method is composing, Enter only accepts the word.
            if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
            event.preventDefault();
            submit();
          }}
          className={`${field} block field-sizing-content max-h-40 resize-none text-lg`}
        />
        {busy ? (
          <button
            key="stop"
            type="button"
            className={`${button.plain} shrink-0`}
            // Stop appears where Ask was, so the second click of a double click must not count.
            onClick={() => performance.now() - asked.current > 700 && onStop?.()}
          >
            <Square aria-hidden className="size-4 fill-current" />{t("ask.stop")}
          </button>
        ) : (
          <button key="ask" className={`${button.main} shrink-0 ${big ? "max-sm:w-full" : ""}`} disabled={!text.trim()}>{t("ask.submit")}</button>
        )}
      </div>
    </form>
  );
}
