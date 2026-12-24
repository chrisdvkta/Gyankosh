"use client";
import { useQueryClient } from "@tanstack/react-query";
import { PlugZap } from "lucide-react";
import { useEffect, useRef } from "react";
import { useI18n } from "@/lib/i18n";
import { useHealth } from "@/lib/queries";

/** Tells the reader, on every page, which part of the system is down and what still works. */
export function StatusBanner() {
  const { t } = useI18n();
  const client = useQueryClient();
  const { data, isError } = useHealth();
  const state = isError ? "offline" : !data ? null : !data.db ? "db" : !data.ollama_ok ? "model" : data.status !== "ok" ? "setup" : "ok";

  // Reload what failed as soon as the server or database is back.
  const down = useRef(false);
  useEffect(() => {
    if (state === "offline" || state === "db") down.current = true;
    else if (state && down.current) {
      down.current = false;
      client.invalidateQueries({ predicate: (query) => query.queryKey[0] !== "health" });
    }
  }, [client, state]);

  const problems = isError ? [] : (data?.problems ?? []);
  return (
    <div role="status">
      {state && state !== "ok" && (
        <div className="mb-6 flex gap-3 rounded-xl bg-amber-wash p-4">
          <PlugZap aria-hidden className="mt-0.5 size-5 shrink-0" />
          <div className="min-w-0">
            <p className="font-semibold">{t(`status.${state}`)}</p>
            <p>{t(`status.${state}_help`)}</p>
            {problems.length > 0 && (
              <details className="mt-1">
                <summary>{t("status.details")}</summary>
                <ul lang="en" className="list-disc pl-5">{problems.map((problem) => <li key={problem}>{problem}</li>)}</ul>
              </details>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
