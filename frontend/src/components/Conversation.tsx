"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api, ApiError, ask } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { takePending } from "@/lib/pending";
import { useProfile } from "@/lib/profile";
import type { Message } from "@/lib/types";
import { Answer, type Turn } from "./Answer";
import { AskBox } from "./AskBox";
import { CollectionSelect } from "./Documents";
import { button, Field, PageHead } from "./ui";

/** Pairs stored messages into questions and answers. An answer that was never stored counts as stopped. */
function toTurns(messages: Message[]): Turn[] {
  const turns: Turn[] = [];
  for (const message of messages) {
    if (message.role === "user") {
      turns.push({ id: `m${message.id}`, question: message.content, text: "", sources: [], state: "stopped" });
      continue;
    }
    const turn = turns[turns.length - 1];
    if (!turn) continue;
    Object.assign(turn, { text: message.content, sources: message.sources ?? [], citations: message.citations ?? [], abstained: message.abstained ?? false, state: "done" });
  }
  return turns;
}

export function Conversation({ session = null, collection, document: documentId, messages, onNew, onSession }: {
  session?: string | null; collection: string; document: string; messages?: Message[]; onNew: () => void; onSession: (id: string) => void;
}) {
  const { t } = useI18n();
  const client = useQueryClient();
  const profile = useProfile();
  const [turns, setTurns] = useState<Turn[]>(() => toTurns(messages ?? []));
  const [scope, setScope] = useState({ collection, document: documentId });
  const sessionId = useRef(session);
  const running = useRef<AbortController | null>(null);
  const nextId = useRef(0);
  const last = useRef<HTMLLIElement>(null);
  const busy = turns.some((turn) => turn.state === "waiting" || turn.state === "writing");
  const only = useQuery({ queryKey: ["document", scope.document], queryFn: () => api.document(scope.document), enabled: scope.document !== "" });

  const send = async (question: string) => {
    if (running.current) return;
    const controller = new AbortController();
    running.current = controller;
    const id = `t${nextId.current++}`;
    const patch = (change: (turn: Turn) => Partial<Turn>) => setTurns((all) => all.map((turn) => (turn.id === id ? { ...turn, ...change(turn) } : turn)));
    setTurns((all) => [...all, { id, question, text: "", sources: [], state: "waiting" }]);
    try {
      const done = await ask(
        {
          question,
          ...(scope.document ? { document_id: scope.document } : scope.collection && { collection_id: scope.collection }),
          ...(sessionId.current && { session_id: sessionId.current }),
        },
        {
          onSources: (sources) => patch(() => ({ sources })),
          onToken: (text) => patch((turn) => ({ text: turn.text + text, state: "writing" })),
        },
        controller.signal,
      );
      patch(() => ({ text: done.answer, abstained: done.abstained, reason: done.reason, citations: done.citations ?? [], language: done.language, state: "done" }));
      client.invalidateQueries({ queryKey: ["sessions"] });
      if (done.session_id && done.session_id !== sessionId.current) {
        sessionId.current = done.session_id;
        if (!controller.signal.aborted) onSession(done.session_id);
      }
    } catch (error) {
      if (error instanceof ApiError && error.code === "not_found") {
        // The conversation or the profile was deleted elsewhere. Trying again then starts a new conversation.
        sessionId.current = null;
        client.invalidateQueries({ queryKey: ["profiles"] });
      }
      patch(() => (controller.signal.aborted ? { state: "stopped" } : { state: "failed", error }));
    } finally {
      running.current = null;
    }
  };

  // Ask the question typed on the library page, and stop the model when the reader leaves.
  const sendRef = useRef(send);
  useEffect(() => {
    const timer = setTimeout(() => {
      const question = takePending();
      if (question) sendRef.current(question);
    });
    return () => {
      clearTimeout(timer);
      running.current?.abort();
    };
  }, []);

  // Bring a new question to the top once; after that the reader decides where to look.
  const count = turns.length;
  const shown = useRef(count);
  useEffect(() => {
    if (count > shown.current) last.current?.scrollIntoView({ block: "start", behavior: "smooth" });
    shown.current = count;
  }, [count]);

  const retry = (turn: Turn) => {
    setTurns((all) => all.filter((other) => other.id !== turn.id));
    shown.current -= 1;
    send(turn.question);
  };

  return (
    <div>
      <PageHead title={t("ask.title")} lead={turns.length ? undefined : t("ask.lead")}>
        <div className="mt-4 flex flex-wrap items-end gap-3">
          {scope.document ? (
            <p className="flex min-w-0 flex-wrap items-center gap-x-3">
              <span className="line-clamp-2 min-w-0">{t("ask.only_in", { title: only.data?.title ?? "…" })}</span>
              <button type="button" className={button.text} disabled={busy} onClick={() => setScope({ collection: "", document: "" })}>{t("ask.clear_scope")}</button>
            </p>
          ) : (
            <div className="w-full max-w-sm">
              <Field label={t("collection.where")}>
                {(props) => <CollectionSelect {...props} all value={scope.collection} onChange={(next) => setScope({ collection: next, document: "" })} />}
              </Field>
            </div>
          )}
          {turns.length > 0 && <button type="button" className={button.plain} onClick={onNew}>{t("ask.new")}</button>}
        </div>
      </PageHead>
      {turns.length > 0 && (
        <ol className="mb-8 space-y-10">
          {turns.map((turn, index) => (
            <li key={turn.id} ref={index === turns.length - 1 ? last : undefined}>
              <Answer turn={turn} onRetry={index === turns.length - 1 && !busy ? () => retry(turn) : undefined} />
            </li>
          ))}
        </ol>
      )}
      <div className="sticky bottom-14 z-10 [@media(max-height:30rem)]:static -mx-4 border-t border-line bg-ground px-4 py-3 sm:-mx-6 sm:px-6 lg:bottom-0 lg:-mx-10 lg:px-10">
        <AskBox label={t("ask.label")} busy={busy} onAsk={send} onStop={() => running.current?.abort()} />
      </div>
      {!profile && <p className="mt-3 text-soft">{t("ask.guest")}</p>}
    </div>
  );
}
