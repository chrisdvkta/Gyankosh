"use client";
import Link from "next/link";
import { useId } from "react";
import { useI18n } from "@/lib/i18n";
import type { Source } from "@/lib/types";
import { documentHref } from "./Documents";
import { Rich } from "./Rich";
import { button, ErrorNote } from "./ui";
import { Working } from "./Working";

export interface Turn {
  id: string;
  question: string;
  text: string;
  sources: Source[];
  state: "waiting" | "writing" | "done" | "stopped" | "failed";
  abstained?: boolean;
  reason?: string | null;
  citations?: number[];
  language?: string | null;
  error?: unknown;
}

const countDocuments = (sources: Source[]) => new Set(sources.map((source) => source.document_id)).size;

export function Answer({ turn, onRetry }: { turn: Turn; onRetry?: () => void }) {
  const { t, tn } = useI18n();
  const id = useId();
  const { sources, state } = turn;
  const live = state === "waiting" || state === "writing";
  const answered = state === "done" && !turn.abstained;
  const cited = sources.filter((source) => turn.citations?.includes(source.n));
  const others = sources.filter((source) => !cited.includes(source));
  const supporting = countDocuments(cited);

  const go = (n: number) => {
    const element = document.getElementById(`${id}-${n}`);
    if (!element) return;
    const fold = element.closest("details");
    if (fold) fold.open = true;
    element.scrollIntoView({ block: "center", behavior: "smooth" });
    element.focus({ preventScroll: true });
    element.classList.remove("source-flash");
    void element.offsetWidth; // restart the animation
    element.classList.add("source-flash");
  };
  const list = (items: Source[]) => (
    <ol className="space-y-3">
      {items.map((source) => (
        <li key={source.n} id={`${id}-${source.n}`} tabIndex={-1} className="flex gap-3 rounded-xl border border-line bg-paper p-4">
          <SourceNumber n={source.n} />
          <div className="min-w-0 flex-1">
            <p className="font-semibold">
              <Link href={documentHref(source.document_id)} className="underline underline-offset-4">{source.title}</Link>
              {source.page !== null && <span className="font-normal text-soft"> · {t("doc.page", { n: source.page })}</span>}
            </p>
            <blockquote className="mt-1 whitespace-pre-line">{source.excerpt}</blockquote>
          </div>
        </li>
      ))}
    </ol>
  );

  return (
    <article className="space-y-4" aria-busy={live}>
      <h2 className="ml-auto w-fit max-w-full rounded-xl bg-sunk px-4 py-2 font-sans text-lg font-semibold whitespace-pre-line">{turn.question}</h2>

      {state === "done" && turn.abstained ? (
        <NotFound turn={turn} />
      ) : (
        turn.text && <Rich text={turn.text} lang={turn.language ?? undefined} cite={{ has: (n) => sources.some((source) => source.n === n), go }} />
      )}

      {live && (
        <Working label={t(state === "waiting" ? "ask.looking" : "ask.writing")}>
          {sources.length > 0 && <span className="block">{t("ask.found", { excerpts: tn("ask.excerpts", sources.length), documents: tn("library.documents", countDocuments(sources)) })}</span>}
          {t("ask.slow")}
        </Working>
      )}
      {state === "done" && <p role="status" className="sr-only">{t("ask.ready")}</p>}
      {state === "stopped" && <p role="status" className="rounded-xl bg-amber-wash p-4">{t("ask.stopped")} {turn.text && t("ask.incomplete")}</p>}
      {state === "failed" && (
        <>
          {turn.text && <p className="rounded-xl bg-amber-wash p-4">{t("ask.incomplete")}</p>}
          <ErrorNote error={turn.error} />
        </>
      )}
      {(state === "stopped" || state === "failed") && onRetry && <button type="button" className={button.plain} onClick={onRetry}>{t("action.retry")}</button>}

      {answered && cited.length === 0 && <p className="rounded-xl bg-amber-wash p-4">{t("ask.uncited")}</p>}
      {answered && cited.length > 0 && (
        <section aria-labelledby={`${id}-sources`}>
          <h3 id={`${id}-sources`} className="text-xl">{t("ask.sources")}</h3>
          <p className="font-semibold">{tn("ask.support", supporting)}</p>
          {supporting === 1 && <p className="text-soft">{t("ask.single")}</p>}
          <div className="mt-3">{list(cited)}</div>
        </section>
      )}
      {!live && others.length > 0 && (
        <details>
          <summary className="min-h-11 content-center font-semibold text-blue">{t(answered && cited.length > 0 ? "ask.unused" : "ask.looked_at")}</summary>
          <div className="mt-2">{list(others)}</div>
        </details>
      )}
    </article>
  );
}

function SourceNumber({ n }: { n: number }) {
  const { t, num } = useI18n();
  return (
    <span className="grid h-7 min-w-7 shrink-0 place-items-center rounded bg-marker px-1.5 font-semibold text-on-marker">
      <span aria-hidden>{num(n)}</span>
      <span className="sr-only">{t("ask.source", { n })}</span>
    </span>
  );
}

function NotFound({ turn }: { turn: Turn }) {
  const { t } = useI18n();
  const empty = turn.reason === "empty_library";
  return (
    <div className="rounded-xl border-2 border-dashed border-field bg-paper p-5">
      <h3 className="text-xl">{t(empty ? "ask.empty_title" : "ask.none_title")}</h3>
      {turn.text && <p lang={turn.language ?? undefined} className="mt-1 whitespace-pre-line">{turn.text}</p>}
      <p className="mt-1 text-soft">{t(empty ? "ask.empty_help" : "ask.none_help")}</p>
      {empty && <Link href="/" className={`${button.plain} mt-3`}>{t("error.page_home")}</Link>}
    </div>
  );
}
